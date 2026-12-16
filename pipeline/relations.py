"""Signed, regulatory, shared-annotation, ligand, interaction and co-expression evidence."""

import gzip
import io
import re
import zipfile
from bisect import bisect_left, bisect_right
from collections import defaultdict
from itertools import combinations
from math import isfinite, log
from urllib.parse import unquote
from xml.etree import ElementTree as ET

import numpy as np
import pandas as pd

from inputs import input_path, input_version
from tables import records, rows, obo, pair_key

TYPES = (
    "Direct relation",
    "Curated path",
    "Ligand–receptor",
    "Transcriptional regulation",
    "Protein family",
    "Shared GO-MF",
    "Shared GO-CC",
    "Shared pathway",
    "Cell types",
    "Protein complex",
    "Physical interaction",
    "Experimental protein links",
    "Co-expression",
    "Shared other IMPC abnormalities",
    "Shared HPO terms",
)
# relations with a direction (source -> target); the parallel type shares a role without a direction
DIRECTED_TYPES = ("Direct relation", "Curated path", "Ligand–receptor", "Transcriptional regulation")
PARALLEL_TYPES = ("Protein family",)
# The evidence types were chosen with the double-mutant rewind test (TSUGIITO-experiments,
# 20261203-03-double-mutant-evidence): each separates reported double mutants from matched comparison pairs
# in the deciding and the confirming pairs, and links fewer than 5% of the comparison pairs.
SPECIFICITY = 0.5  # GO-CC: 1 - ln(genes carrying the term) / ln(all annotated genes)
STRING_EXPERIMENTS = 400  # STRING experimental channel, per mille
COEXPRESSION_Z = 3.4973  # COXPRESdb z: top 1% of the comparison pairs of the experiment
SIGNS = {1: "＋", -1: "−"}
# the arrow carries the sign as well, as in the regulatory structure: a head for activation, a bar for repression
ARROWS = {1: "→", -1: "⊣"}
HUMAN_BIOGRID = "BioGRID human"
COMPUTATIONAL = {
    "IEA",
    "ISS",
    "ISO",
    "ISA",
    "ISM",
    "IGC",
    "IBA",
    "IBD",
    "IKR",
    "IRD",
    "RCA",
}
EXPERIMENTAL = {"EXP", "IDA", "IPI", "IMP", "IGI", "IEP"}


def ortholog_entrez(data_root):
    groups = defaultdict(lambda: defaultdict(set))
    path = data_root / "mapping/mgi/raw/HOM_MouseHumanSequence.rpt"
    for group, _, taxon, symbol, entrez, *_ in rows(path):
        groups[group][taxon].add((symbol, entrez))
    return {
        next(iter(g["9606"]))[1]: next(iter(g["10090"]))[0]
        for g in groups.values()
        if len(g["9606"]) == len(g["10090"]) == 1
    }


def load_paralogs(data_root, current):
    mapping = {
        row[5]: row[1]
        for row in rows(data_root / "mapping/mgi/raw/MRK_ENSEMBL.rpt.txt")
        if len(row) > 5 and row[5].startswith("ENSMUSG")
    }
    path = input_path(data_root, "ensembl_paralog")
    identities = {}
    for row in rows(path):
        if row[7] != "mus_musculus" or row[4] not in {
            "within_species_paralog",
            "other_paralog",
        }:
            continue
        a, b = mapping.get(row[0]), mapping.get(row[5])
        if a and b and a != b:
            key = pair_key(current(a), current(b))
            identities[key] = max(
                identities.get(key, 0), min(float(row[3]), float(row[8]))
            )
    return identities


def load_pathways(data_root, maximum, current, minimum=2):
    entrez = ortholog_entrez(data_root)
    base = data_root / "gene-function/reactome/raw"
    parents = {row[0] for row in rows(base / "ReactomePathwaysRelation.txt")}
    names = {
        row[0]: row[1]
        for row in rows(base / "ReactomePathways.txt")
        if row[0].startswith("R-HSA-") and row[0] not in parents
    }
    human = defaultdict(set)
    for gene, term, *_ in rows(base / "NCBI2Reactome_All_Levels.txt"):
        if term in names:
            human[term].add(gene)
    pathways = {
        term: {current(entrez[g]) for g in members if g in entrez}
        for term, members in human.items()
        if minimum <= len(members) <= maximum
    }
    return names, pathways


def annotation_index(names, groups, limit, minimum=2):
    by_gene = defaultdict(set)
    filtered = {
        term: genes for term, genes in groups.items() if minimum <= len(genes) <= limit
    }
    for term, members in filtered.items():
        for gene in members:
            by_gene[gene].add(term)
    return names, filtered, by_gene


def project_orthologs(data_root, current):
    groups = defaultdict(lambda: defaultdict(set))
    for group, _, taxon, sym, entrez, _, hgnc, *_ in rows(
        data_root / "mapping/mgi/raw/HOM_MouseHumanSequence.rpt"
    ):
        if taxon in {"9606", "10090"}:
            groups[group][taxon].add((sym, entrez, hgnc))
    mapping = {}
    for group in groups.values():
        if len(group["9606"]) == len(group["10090"]) == 1:
            human = next(iter(group["9606"]))
            mapping[human] = current(next(iter(group["10090"]))[0])
    return mapping


def load_coexpression(data_root, keys, current):
    neighbors = defaultdict(set)
    for x, y in keys:
        neighbors[x].add(y)
        neighbors[y].add(x)
    entrez = {
        r[8]: current(r[1])
        for r in rows(data_root / "mapping/mgi/raw/MGI_EntrezGene.rpt.txt")
        if len(r) > 8 and r[2] == "O" and r[8]
    }
    observed = defaultdict(list)
    path = input_path(data_root, "coxpresdb")
    with zipfile.ZipFile(path) as z:
        for accession in z.namelist():
            x = entrez.get(accession)
            if x not in neighbors:
                continue
            targets = neighbors[x]
            with z.open(accession) as member:
                for line in member:
                    other, value = line.split()
                    y = entrez.get(other.decode("ascii"))
                    if y in targets:
                        observed[pair_key(x, y)].append(float(value))
    return {key: np.mean(scores) for key, scores in observed.items()}


def load_regulation(data_root, current):
    """Transcription factor -> target edges of mouse CollecTRI and TRRUST.

    {pair key: {(TF, target): {"signs": {+1, -1}, "sources": {...}, "pmids": {...}}}}; a sign is kept only when
    the source states it (CollecTRI consensus stimulation or inhibition, TRRUST Activation or Repression).
    """
    edges = defaultdict(lambda: defaultdict(lambda: dict(signs=set(), sources=set(), pmids=set())))
    base = data_root / "interaction/regulation"
    for row in records(base / "collectri/raw/collectri_mouse.tsv"):
        a, b = current(row["source_genesymbol"]), current(row["target_genesymbol"])
        if not a or not b or a == b:
            continue
        edge = edges[pair_key(a, b)][a, b]
        edge["sources"].add("CollecTRI")
        edge["pmids"].update(re.findall(r":(\d+)", row["references"] or ""))
        up, down = row["consensus_stimulation"] == "True", row["consensus_inhibition"] == "True"
        if up != down:
            edge["signs"].add(1 if up else -1)
    for a, b, mode, pmids in rows(base / "trrust/raw/trrust_rawdata.mouse.tsv"):
        a, b = current(a), current(b)
        if not a or not b or a == b:
            continue
        edge = edges[pair_key(a, b)][a, b]
        edge["sources"].add("TRRUST")
        edge["pmids"].update(re.findall(r"\d+", pmids))
        if mode in ("Activation", "Repression"):
            edge["signs"].add(1 if mode == "Activation" else -1)
    return edges


def load_string(data_root, keys, current):
    """STRING: experimental channel (own and transferred, combined as STRING does) of at least 400."""
    wanted, symbols = set(keys), defaultdict(set)
    for row in rows(input_path(data_root, "string_aliases")):
        if len(row) > 2 and re.search(r"MarkerSymbol|MGI", row[2]) and re.match(r"[A-Za-z]", row[1]):
            symbols[row[0]].add(current(row[1]))
    genes = {g for key in wanted for g in key}
    symbols = {p: s & genes for p, s in symbols.items() if s & genes}
    best, prior = {}, 0.041
    with gzip.open(input_path(data_root, "string_links"), "rt", encoding="utf-8") as stream:
        header = stream.readline().split()
        own, moved = header.index("experiments"), header.index("experiments_transferred")
        for line in stream:
            field = line.split()
            if field[0] not in symbols or field[1] not in symbols:
                continue
            p = [max(0, int(field[i]) / 1000 - prior) / (1 - prior) for i in (own, moved)]
            score = round(1000 * (1 - (1 - p[0]) * (1 - p[1]) * (1 - prior))) if any(p) else 0
            if score < STRING_EXPERIMENTS:
                continue
            for x in symbols[field[0]]:
                for y in symbols[field[1]]:
                    if x != y and (key := pair_key(x, y)) in wanted:
                        best[key] = max(score, best.get(key, 0))
    return best


def cellular_components(data_root, markers, current):
    """GO cellular component: annotations citing a paper and not made by computer, propagated over is_a and
    part_of within the aspect. Returns term names and {term: genes} of terms with a specificity of at least 0.5."""
    ontology = {
        t: f
        for t, f in obo(data_root / "ontology/go/raw/go-basic.obo").items()
        if f["namespace"] == ["cellular_component"]
    }
    parents = {
        t: {
            p
            for p in f["is_a"] + [v.split()[1] for v in f["relationship"] if v.startswith("part_of ")]
            if p in ontology
        }
        for t, f in ontology.items()
    }
    alternative = {a: t for t, f in ontology.items() for a in f["alt_id"]}
    cache = {}

    def ancestors(term):
        if term not in cache:
            cache[term] = {term}.union(*(ancestors(p) for p in parents[term]))
        return cache[term]

    by_gene = defaultdict(set)
    for row in rows(data_root / "gene-function/go/raw/mgi.gaf.gz"):
        term = alternative.get(row[4], row[4])
        if (
            row[8] == "C"
            and row[6] not in COMPUTATIONAL | {"ND"}
            and "NOT" not in row[3].split("|")
            and "PMID:" in row[5]
            and term in ontology
        ):
            by_gene[markers.get(row[1], current(row[2]))] |= ancestors(term)
    groups = defaultdict(set)
    for gene, terms in by_gene.items():
        for term in terms:
            groups[term].add(gene)
    total = max(len(by_gene), 2)
    limit = int(np.floor(np.exp((1 - SPECIFICITY) * log(total)) + 1e-9))
    names = {t: f["name"][0] for t, f in ontology.items()}
    return names, groups, limit


def correlation(index, x, y):
    a, b = index.get(x, {}), index.get(y, {})
    common = sorted(a.keys() & b.keys())
    values = np.asarray([(a[k], b[k]) for k in common], dtype=float).reshape(-1, 2)
    values = values[np.isfinite(values).all(axis=1)]
    if len(values) < 3 or np.any(np.ptp(values, axis=0) == 0):
        return np.nan
    return np.corrcoef(values.T)[0, 1]


def load_disease(data_root, orth):
    by_symbol = {symbol: mouse for (symbol, _, _), mouse in orth.items()}
    by_hgnc = {hgnc: mouse for (_, _, hgnc), mouse in orth.items() if hgnc}
    by_entrez = {entrez: mouse for (_, entrez, _), mouse in orth.items() if entrez}
    base = data_root / "disease"
    gencc, orphanet, diseases, hpo_terms, hpo = (defaultdict(set) for _ in range(5))
    for row in records(base / "gencc/raw/gencc-submissions.csv", ","):
        gene = by_hgnc.get(row["gene_curie"])
        if gene and row["classification_title"] in {
            "Definitive",
            "Strong",
            "Moderate",
            "Supportive",
            "Limited",
        }:
            disease = row["disease_curie"] or row["disease_original_curie"]
            if disease:
                gencc[gene].add(disease)
            diseases[gene].update(
                v for v in (disease, row["disease_original_curie"]) if v
            )
    for disorder in ET.parse(base / "orphanet/raw/en_product6.xml").findall(
        "./DisorderList/Disorder"
    ):
        disease = "ORPHA:" + disorder.findtext("OrphaCode")
        for row in disorder.findall(
            "./DisorderGeneAssociationList/DisorderGeneAssociation"
        ):
            kind = row.findtext("DisorderGeneAssociationType/Name", "").lower()
            status = row.findtext("DisorderGeneAssociationStatus/Name", "").lower()
            if "disease-causing germline" in kind and status == "assessed":
                gene = by_symbol.get(row.findtext("Gene/Symbol"))
                if gene:
                    orphanet[gene].add(disease)
                    diseases[gene].add(disease)
    for gene, _, kind, disease, *_ in rows(base / "hpo/raw/genes_to_disease.txt"):
        if kind == "MENDELIAN" and (
            mouse := by_entrez.get(gene.removeprefix("NCBIGene:"))
        ):
            diseases[mouse].add(disease)
    for disease, _, qualifier, term, *rest in rows(base / "hpo/raw/phenotype.hpoa"):
        if qualifier != "NOT" and term.startswith("HP:") and rest[-2] == "P":
            hpo_terms[disease].add(term)
    for gene, terms in diseases.items():
        profile = set().union(*(hpo_terms[t] for t in terms))
        if profile:
            hpo[gene] = profile
    return gencc, orphanet, hpo


def find_relations(x, y, ctx, term=None):
    """Return ordered relation rows using the pair alone."""
    x, y = (ctx["canonical"].get(g, g) for g in (x, y))
    key = pair_key(x, y)
    limits = ctx["limits"]
    result = []

    def add(label, text, rank, *, name=None, edges=(), gate=True):
        result.append(
            dict(
                type=label,
                text=text,
                rank=rank,
                name=name or label,
                edges=edges,
                gate=gate,
            )
        )

    def other_genes(members):
        others = sorted(members - {x, y})
        return (
            "。ほかの構成遺伝子：" + "、".join(others)
            if others and len(members) <= limits["list_members_max"]
            else ""
        )

    edges = sorted(ctx["direct"].get(key, ()))
    if edges:
        text = "；".join(
            f"{a}{ARROWS[s]}（{SIGNS[s]}）{b}〔{source}〕" for a, b, s, source in edges
        )
        add(
            "Direct relation",
            text,
            1,
            name=text,
            edges=tuple(sorted({(a, b, s) for a, b, s, _ in edges})),
        )
    if path := ctx["curated"].get(key):
        edges = path["edges"]
        assert all(a["target"] == b["source"] for a, b in zip(edges, edges[1:]))
        assert (
            edges[0]["source"] == path["upstream"]
            and pair_key(path["upstream"], edges[-1]["target"]) == key
        )
        sign = 1
        parts = []
        for edge in edges:
            sign *= edge["sign"]
            basis = {"direct": "直接", "indirect": "間接"}[edge["basis"]]
            parts.append(
                f"{edge['target']}（{SIGNS[edge['sign']]}、{'と'.join(edge['resources'])}、{basis}）"
            )
        assert sign == path["net_sign"]
        add(
            "Curated path",
            "人による注釈。" + "→".join([path["upstream"], *parts]),
            2,
            edges=((path["upstream"], edges[-1]["target"], sign),),
        )

    lig = ctx["ligands"]
    lr = tuple((a, b, 1) for a, b in ((x, y), (y, x)) if b in lig.get(a, set()))
    if lr:
        add(
            "Ligand–receptor",
            "；".join(f"{a}（リガンド）→（＋）{b}（受容体）" for a, b, _ in lr)
            + "〔ConnectomeDB〕",
            2,
            edges=lr,
        )
    if regulation := ctx["regulation"].get(key):
        parts, signed = [], []
        for (a, b), edge in sorted(regulation.items()):
            sign = next(iter(edge["signs"])) if len(edge["signs"]) == 1 else 0
            mark = f"（{SIGNS[sign]}）" if sign else "（符号不明）"
            parts.append(f"{a}{ARROWS.get(sign, '→')}{mark}{b}〔{'、'.join(sorted(edge['sources']))}〕")
            if sign:
                signed.append((a, b, sign))
        add("Transcriptional regulation", "；".join(parts), 2, edges=tuple(signed))

    a8 = ctx.get("a8")
    for label, (names, members, by_gene) in ctx["indexes"].items():
        terms = sorted(
            by_gene.get(x, set()) & by_gene.get(y, set()),
            key=lambda t: (len(members[t]), t),
        )
        display_names = [
            f"{names.get(t, t)}（{t}）" for t in terms[: limits["max_terms_per_row"]]
        ]
        descriptions = [
            name + other_genes(members[t]) for name, t in zip(display_names, terms)
        ]
        identity = ctx["paralogs"].get(key) if label == "Protein family" else None
        if identity is not None:
            paralog = f"Ensemblのパラログ（配列の一致率{identity:.2f}％）"
            descriptions.append(paralog)
            display_names.append("Ensemblのパラログ")
        if descriptions:
            rank = (
                150
                if label == "Shared pathway"
                else len(members[terms[0]])
                if terms
                else 50
            )
            add(
                label,
                "；".join(descriptions),
                rank,
                name=display_names[0],
            )
    if a8 is not None:
        if complexes := a8["complexes"].get(key):
            shown = sorted(complexes)[: limits["max_terms_per_row"]]
            add(
                "Protein complex",
                "；".join(
                    f"{name}; CORUM {number}, found in {species}"
                    + "".join(
                        f"; [PMID {p}](https://pubmed.ncbi.nlm.nih.gov/{p}/)"
                        for p in pmids
                    )
                    for _, number, name, species, pmids in shown
                ),
                a8["settings"]["physical_rank"],
                name=shown[0][2],
            )
        if sources := a8["physical"].get(key):
            parts = []
            for source, refs in sorted(sources.items()):
                pmids = sorted((p for p in refs if p.isdigit()), key=int)
                links = "、".join(
                    f"[PMID {p}](https://pubmed.ncbi.nlm.nih.gov/{p}/)" for p in pmids
                )
                parts.append(f"{source}（{links or 'PMIDの記録なし'}）")
            mice, humans = (
                any((source == HUMAN_BIOGRID) == human for source in sources)
                for human in (False, True)
            )
            found, name = (
                ("mice and humans", "マウスとヒト")
                if mice and humans
                else ("humans", "ヒト")
                if humans
                else ("mice", "マウス")
            )
            add(
                "Physical interaction",
                "；".join([f"Found in {found}", *parts]),
                a8["settings"]["physical_rank"],
                name=name,
            )
        if score := a8["string"].get(key):
            add(
                "Experimental protein links",
                f"STRING {input_version('string_links')} experimental score {score / 1000:.3f}",
                a8["settings"]["physical_rank"],
                name="STRING",
            )
        value = a8["coexpress"].get(key, float("nan"))
        if isfinite(value) and value >= COEXPRESSION_Z:
            add(
                "Co-expression",
                f"COXPRESdb z {value:.2f} (at least {COEXPRESSION_Z:.2f}, the top 1% of comparison pairs)",
                a8["settings"]["coexpression_rank"],
            )
        for index, label in (
            ("impc", "Shared other IMPC abnormalities"),
            ("hpo", "Shared HPO terms"),
        ):
            common = a8[index].get(x, set()) & a8[index].get(y, set())
            if index == "impc":
                common.discard(ctx["aliases"].get(term, term))
            if common:
                shown = sorted(common)[: limits["max_terms_per_row"]]
                names = ctx["mp_names"] if index == "impc" else {}
                add(
                    label,
                    f"共通用語{len(common)}件（"
                    + "、".join(
                        f"{names[t]}（{t}）" if t in names else t for t in shown
                    )
                    + "）",
                    1,
                    gate=False,
                )

    if not a8 and not any(row["gate"] for row in result):
        return []

    def order(row):
        return (not row["gate"], row["rank"], TYPES.index(row["type"]))

    for row in sorted(result, key=order):
        if row["type"] not in DIRECTED_TYPES or len(row["edges"]) != 1:
            continue
        a, b, _ = row["edges"][0]
        if a in ctx["cells"] and b in ctx["cells"]:
            organ_a, cell_a = ctx["cells"][a]
            organ_b, cell_b = ctx["cells"][b]
            if organ_a != organ_b:
                add(
                    "Cell types",
                    f"上流側の{a}は{organ_a}の{cell_a}、下流側の{b}は{organ_b}の{cell_b}",
                    float("inf"),
                    gate=False,
                )
                break
    # Keep the cell types last.
    return sorted(result, key=lambda r: (r["type"] == "Cell types", *order(r)))


def midrank(reference, value):
    return (bisect_left(reference, value) + bisect_right(reference, value)) / (
        2 * len(reference)
    )


def shared(ctx, kind, x, y):
    _, members, by_gene = ctx["indexes"][kind]
    return by_gene.get(x, set()) & by_gene.get(y, set()), members


def physical_refs(ctx, key):
    return {
        p for refs in ctx["a8"]["physical"][key].values() for p in refs if p.isdigit()
    }


def evidence_sources(kind, x, y, ctx, data):
    """Databases behind one relation row of a pair and the PMIDs they cite, for the fold ranking.

    Database names match src/tsugiito/data/evidence_folds.tsv. Sources without PMIDs (GO, Reactome, InterPro,
    Ensembl, STRING, COXPRESdb) return none, so they never share a paper with another type."""
    key = pair_key(x, y)
    a8 = ctx.get("a8") or {}
    if kind == "Direct relation":
        edges = ctx["direct"][key]
        return sorted({edge[3] for edge in edges}), set().union(*(data["direct"].get(edge, set()) for edge in edges))
    if kind == "Ligand–receptor":
        return ["ConnectomeDB"], data["ligand"].get((x, y), set()) | data["ligand"].get((y, x), set())
    if kind == "Transcriptional regulation":
        edges = ctx["regulation"][key].values()
        return sorted(set().union(*(e["sources"] for e in edges))), set().union(*(e["pmids"] for e in edges))
    if kind == "Protein family":
        terms, _ = shared(ctx, kind, x, y)
        return ["InterPro"] * bool(terms) + ["Ensembl paralog"] * (key in ctx["paralogs"]), set()
    if kind in ("Shared GO-MF", "Shared GO-CC"):
        return ["GO"], set()
    if kind == "Shared pathway":
        return ["Reactome"], set()
    if kind == "Protein complex":
        return ["CORUM"], {p for *_, pmids in a8["complexes"][key] for p in pmids}
    if kind == "Physical interaction":
        return sorted(a8["physical"][key]), physical_refs(ctx, key)
    if kind == "Experimental protein links":
        return ["STRING"], set()
    if kind == "Co-expression":
        return ["COXPRESdb"], set()
    return [], set()


def raw_value(kind, x, y, ctx, data, text=None):
    key = pair_key(x, y)
    if kind in ("Protein family", "Shared GO-MF", "Shared GO-CC", "Shared pathway"):
        terms, members = shared(ctx, kind, x, y)
        if kind == "Protein family" and key in ctx["paralogs"]:
            identity = ctx["paralogs"][key]
            return identity, len(terms), f"Paralog sequence identity {identity:g}%"
        if kind == "Shared GO-MF":
            go = data["go"]
            value, term = max(
                (
                    (1 - log(len(members[t])) / log(ctx["limits"]["gomf_max"]))
                    * min(max(go[x, t].values()), max(go[y, t].values())),
                    t,
                )
                for t in terms
            )
            return (
                value,
                len(terms),
                f"{term}: specificity × evidence weight = {value:.6g}",
            )
        size = min(len(members[t]) for t in terms)
        element = {"Protein family": "InterPro entry", "Shared GO-CC": "cellular component"}.get(kind, "pathway")
        return -size, len(terms), f"Smallest shared {element}: {size} genes"
    if kind == "Protein complex":
        complexes = ctx["a8"]["complexes"][key]
        size = min(complexes)[0]
        return -size, len(complexes), f"Smallest shared complex: {size} genes"
    if kind == "Physical interaction":
        count = len(physical_refs(ctx, key))
        return (
            count,
            max(data["intact"].get(key, {}).values(), default=0),
            f"{count} distinct PMIDs",
        )
    if kind == "Direct relation":
        edges = ctx["direct"][key]
        count = len({edge[3] for edge in edges})
        pmids = set().union(*(data["direct"].get(edge, set()) for edge in edges))
        return count, len(pmids), f"{count} source databases"
    if kind == "Ligand–receptor":
        count = len(
            data["ligand"].get((x, y), set()) | data["ligand"].get((y, x), set())
        )
        return count, 0, f"{count} distinct PMIDs"
    if kind == "Transcriptional regulation":
        edges = ctx["regulation"][key].values()
        sources = set().union(*(e["sources"] for e in edges))
        pmids = set().union(*(e["pmids"] for e in edges))
        return len(sources), len(pmids), f"{len(sources)} source databases, {len(pmids)} PMIDs"
    if kind == "Experimental protein links":
        score = ctx["a8"]["string"][key]
        return score, 0, f"STRING experimental score {score / 1000:.3f}"
    if kind == "Co-expression":
        value = float(ctx["a8"]["coexpress"][key])
        return value, 0, f"COXPRESdb z {value:.2f}"
    assert kind == "Curated path", kind
    return 0.5, 0, "Curated path"


def load_signor(data_root, orth):
    human = {key[0]: value for key, value in orth.items()}
    mouse = set(human.values())
    direct, references = defaultdict(set), defaultdict(set)
    for species in ("human", "mouse"):
        for row in rows(
            data_root / f"interaction/signaling/signor/raw/signor_{species}.tsv"
        ):
            if (
                len(row) != 29
                or row[1] != "protein"
                or row[5] != "protein"
                or row[22] != "t"
            ):
                continue
            a, b, effect, taxon = row[0], row[4], row[8], row[12]
            if taxon == "9606" or (not taxon and species == "human"):
                a, b = human.get(a), human.get(b)
            elif taxon != "10090" or a not in mouse or b not in mouse:
                continue
            if (
                not a
                or not b
                or a == b
                or not effect.startswith(("up-regulates", "down-regulates"))
            ):
                continue
            edge = (a, b, 1 if effect.startswith("up-") else -1, "SIGNOR")
            direct[pair_key(a, b)].add(edge)
            if re.fullmatch(r"[1-9]\d*", row[21]):
                references[edge].add(row[21])
    return direct, references


def load_physical(data_root, current, wanted, orth):
    ppi = data_root / "interaction/ppi"
    physical, scores = defaultdict(lambda: defaultdict(set)), defaultdict(dict)
    for row in rows(input_path(data_root, "biogrid_mouse")):
        if row[12] == "physical" and row[15:17] == ["10090", "10090"]:
            key = pair_key(*map(current, row[7:9]))
            if key in wanted:
                physical[key]["BioGRID"].update(
                    row[14].removeprefix("PUBMED:").split("|")
                )
    # Human pairs: low-throughput records of one-to-one orthologs only
    human = {entrez: mouse for (_, entrez, _), mouse in orth.items() if entrez}
    for row in rows(input_path(data_root, "biogrid_human")):
        if (
            row[12] == "physical"
            and row[15:17] == ["9606", "9606"]
            and "Low Throughput" in row[17].split("|")
            and (x := human.get(row[1]))
            and (y := human.get(row[2]))
            and x != y
            and (key := pair_key(x, y)) in wanted
        ):
            physical[key][HUMAN_BIOGRID].update(
                row[14].removeprefix("PUBMED:").split("|")
            )
    uniprot = defaultdict(set)
    for row in rows(data_root / "mapping/mgi/raw/MRK_SwissProt_TrEMBL.rpt.txt"):
        if len(row) > 6 and row[2] == "O":
            for accession in row[6].split():
                uniprot[accession].add(current(row[1]))

    def resolve(*fields):
        for field in fields:
            genes = set()
            for token in field.split("|"):
                if token.startswith("uniprotkb:"):
                    genes.update(uniprot.get(token.split(":")[1].split("-")[0], ()))
            if genes:
                return next(iter(genes)) if len(genes) == 1 else None
        return None

    with (
        zipfile.ZipFile(ppi / "intact/raw/mouse.zip") as archive,
        archive.open("mouse.txt") as member,
    ):
        for line in io.TextIOWrapper(member, encoding="utf-8"):
            row = line.rstrip("\r\n").split("\t")
            if not all("taxid:10090" in field for field in row[9:11]):
                continue
            if not any(code in row[11] for code in ("MI:0915", "MI:0407", "MI:0403")):
                continue
            if not all("MI:0326" in field for field in row[20:22]) or row[35] == "true":
                continue
            x, y = resolve(row[0], row[2]), resolve(row[1], row[3])
            if not x or not y or (key := pair_key(x, y)) not in wanted:
                continue
            pmids = [
                token.split(":", 1)[1]
                for token in row[8].split("|")
                if token.startswith("pubmed:")
            ]
            physical[key]["IntAct"].update(pmids)
            confidence = re.findall(r"(?:^|\|)intact-miscore:([\d.]+)", row[14])
            if confidence:
                score = max(map(float, confidence))
                for pmid in pmids or [""]:
                    scores[key][pmid] = max(score, scores[key].get(pmid, 0))
    return physical, scores


def ligand_data(data_root, markers):
    ligands, receptors, ligand_refs = (
        defaultdict(set),
        defaultdict(set),
        defaultdict(set),
    )
    ligand_ids = set()
    for row in records(
        data_root
        / "interaction/ligand-receptor/connectomedb/raw/ConnectomeDB2025_mouse.csv",
        ",",
    ):
        a, b = row["Ligand MGI ID"], row["Receptor MGI ID"]
        ligand = markers.get(a, row["Ligand Symbols"].split(" (")[0].strip())
        receptor = markers.get(b, row["Receptor Symbols"].split(" (")[0].strip())
        if ligand and receptor:
            ligands[ligand].add(receptor)
            receptors[receptor].add(ligand)
            match = re.search(r"Pubmed-ID-([\d%,\s]+?)-in-mouse", row["AI summary"])
            if match:
                ligand_refs[ligand, receptor].update(
                    re.findall(r"\d+", unquote(match[1]))
                )
        if a.startswith("MGI:") and b.startswith("MGI:") and a != b:
            ligand_ids.add(pair_key(a, b))
    return ligands, receptors, ligand_refs, ligand_ids


def domain_data(data_root, markers, current):
    domains, domain_names = defaultdict(set), {}
    for term, name, marker, gene, *extra in rows(
        data_root / "gene-function/interpro/raw/MGI_InterProDomains.rpt.txt"
    ):
        if term.startswith("IPR") and gene and not ({"NOT", "ND"} & set(extra)):
            domains[term].add(markers.get(marker, current(gene)))
            domain_names[term] = name
    return domains, domain_names


def go_data(data_root, markers, current):
    go_names = {
        term: field["name"][0]
        for term, field in obo(data_root / "ontology/go/raw/go-basic.obo").items()
    }
    go = {"F": defaultdict(set), "P": defaultdict(set)}
    go_evidence = defaultdict(dict)
    for row in rows(data_root / "gene-function/go/raw/mgi.gaf.gz"):
        term, code, aspect = row[4], row[6], row[8]
        if aspect in go and code != "ND" and "NOT" not in row[3].split("|"):
            gene = markers.get(row[1], current(row[2]))
            go[aspect][term].add(gene)
            if aspect == "F":
                weight = (
                    0.6
                    if code in COMPUTATIONAL
                    else 1.0
                    if code in EXPERIMENTAL or code.startswith("HT")
                    else 0.8
                )
                go_evidence[gene, term][0] = max(
                    weight, go_evidence[gene, term].get(0, 0)
                )
    return go_names, go, go_evidence, cellular_components(data_root, markers, current)


def pair_evidence(data_root, current, wanted, orth, canonical, scoring):
    from aggregate_cache import fingerprint, reuse

    pairs = fingerprint(sorted(wanted))
    genes = fingerprint(canonical)
    mapping = fingerprint(sorted(orth.items()))
    physical, scoring["intact"] = reuse(
        "physical", "biogrid_mouse biogrid_human intact_mouse mgi_mrk_swissprot",
        [pairs, genes, mapping], lambda: load_physical(data_root, current, wanted, orth))
    return dict(
        physical=physical,
        complexes=reuse("complexes", "corum", [pairs, genes, mapping],
                        lambda: load_complexes(data_root, orth, current, wanted)),
        string=reuse("string", "string_links string_aliases", [pairs, genes],
                     lambda: load_string(data_root, wanted, current)),
        coexpress=reuse("coexpression", "coxpresdb mgi_entrezgene", [pairs, genes],
                        lambda: load_coexpression(data_root, wanted, current)),
    )


def load_relations(data_root, ctx, markers, current, settings):
    from aggregate_cache import fingerprint, reuse

    genes = fingerprint(ctx["canonical"])
    symbols = fingerprint(markers)
    orth = reuse("orthologs", "mgi_hom_mouse_human", genes, lambda: project_orthologs(data_root, current))
    direct, direct_refs = reuse("signor", "signor_human signor_mouse", fingerprint(sorted(orth.items())),
                                lambda: load_signor(data_root, orth))
    ligands, receptors, ligand_refs, ligand_ids = reuse(
        "ligands", "connectomedb_mouse", symbols, lambda: ligand_data(data_root, markers))
    domains, domain_names = reuse(
        "domains", "mgi_interpro_domains", [symbols, genes], lambda: domain_data(data_root, markers, current))
    go_names, go, go_evidence, (cc_names, components, cc_limit) = reuse(
        "go", "go_mgi_gaf go_basic_obo", [symbols, genes], lambda: go_data(data_root, markers, current))
    path_names, pathways = reuse(
        "pathways", "reactome_relation reactome_pathways reactome_ncbi mgi_hom_mouse_human",
        [genes, settings["pathway_max"]], lambda: load_pathways(data_root, settings["pathway_max"], current))
    ctx.update(
        direct=direct,
        regulation=reuse("regulation", "collectri_mouse trrust_mouse", genes, lambda: load_regulation(data_root, current)),
        ligands=ligands,
        receptors=receptors,
        paralogs=reuse("paralogs", "ensembl_paralog mgi_mrk_ensembl", genes, lambda: load_paralogs(data_root, current)),
        indexes={
            "Protein family": annotation_index(
                domain_names, domains, settings["interpro_max"]
            ),
            "Shared GO-MF": annotation_index(go_names, go["F"], settings["gomf_max"]),
            "Shared GO-CC": annotation_index(cc_names, components, cc_limit),
            "Shared pathway": annotation_index(
                path_names, pathways, settings["pathway_max"]
            ),
        },
    )
    return (
        orth,
        ligand_ids,
        dict(direct=direct_refs, ligand=ligand_refs, go=go_evidence),
    )


def corum_pairs(data_root, orth):
    human = {key[0]: value for key, value in orth.items()}
    pairs = set()
    path = data_root / "gene-function/corum/raw/corum_allComplexes.txt"
    for row in records(path):
        if row["organism"] == "Human":
            genes = {
                human[g] for g in row["subunits_gene_name"].split(";") if g in human
            }
            if 2 <= len(genes) <= 30:
                pairs.update(combinations(sorted(genes), 2))
    return pairs


def load_complexes(data_root, orth, current, wanted):
    """Human and mouse CORUM complexes of each wanted pair: (size, ID, name, species, PMIDs)."""
    human = {key[0]: value for key, value in orth.items()}
    complexes = defaultdict(set)
    path = data_root / "gene-function/corum/raw/corum_allComplexes.txt"
    for row in records(path):
        if row["organism"] not in {"Human", "Mouse"}:
            continue
        subunits = {g.strip() for g in row["subunits_gene_name"].split(";")} - {""}
        genes = (
            {human[g] for g in subunits if g in human}
            if row["organism"] == "Human"
            else {current(g) for g in subunits}
        )
        entry = (
            len(subunits),
            int(row["complex_id"]),
            row["complex_name"].strip().replace(";", ","),
            "humans" if row["organism"] == "Human" else "mice",
            tuple(sorted(set(re.findall(r"\d+", row["pmid"] or "")), key=int)),
        )
        for pair in combinations(sorted(genes), 2):
            if (key := pair_key(*pair)) in wanted:
                complexes[key].add(entry)
    return complexes


def load_cell_profiles(path, genes, current, cell_genes):
    frame = (
        pd.read_parquet(path).set_index("gene").drop(columns="tau").sort_index(axis=1)
    )
    profiles, cells = {}, {}
    organs = {
        "Brain_Myeloid": "Brain",
        "Brain_Non-Myeloid": "Brain",
        **dict.fromkeys(("BAT", "Fat", "GAT", "MAT", "SCAT"), "Adipose"),
    }
    for gene, row in frame.iterrows():
        symbol = current(gene)
        if symbol in genes:
            profiles[symbol] = row.to_dict()
        if gene in cell_genes and row.max() > 0:
            tissue, cell = row.idxmax().split(" | ", 1)
            cells[symbol] = organs.get(tissue, tissue), cell
    return profiles, cells
