"""Signed, shared-annotation, ligand and network evidence."""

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

from tables import records, rows, obo, pair_key

TYPES = (
    "Direct relation",
    "Curated path",
    "Ligand–receptor",
    "Shared ligand",
    "Shared receptor",
    "Protein family",
    "Shared GO-MF",
    "Shared pathway",
    "Shared GO-BP",
    "Cell types",
    "Functional network",
    "Physical interaction",
    "Co-expression",
    "Shared other IMPC abnormalities",
    "Shared HPO terms",
)
SIGNS = {1: "＋", -1: "−"}
SUPPLEMENT = "Shared GO-BP"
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
    path = (
        data_root
        / "gene-function/ensembl-paralog/raw/Compara.116.protein_default.homologies.tsv.gz"
    )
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
    path = (
        data_root
        / "expression/coexpressdb/raw/CoExpressDB-Mmu-u.v22-05.G17008-S239840.combat_pca.subagging.z.d.zip"
    )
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
            f"{a}→（{SIGNS[s]}）{b}〔{source}〕" for a, b, s, source in edges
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

    lig, rec = ctx["ligands"], ctx["receptors"]
    lr = tuple((a, b, 1) for a, b in ((x, y), (y, x)) if b in lig.get(a, set()))
    if lr:
        add(
            "Ligand–receptor",
            "；".join(f"{a}（リガンド）→（＋）{b}（受容体）" for a, b, _ in lr)
            + "〔ConnectomeDB〕",
            2,
            edges=lr,
        )
    for label, common, opposite, anchor, role in (
        ("Shared ligand", rec, lig, "リガンド", "受容体"),
        ("Shared receptor", lig, rec, "受容体", "リガンド"),
    ):
        shared = sorted(common.get(x, set()) & common.get(y, set()))
        if shared:
            shown = shared[: limits["max_terms_per_row"]]
            members = set().union(*(opposite[g] for g in shown))
            add(
                label,
                f"同じ{anchor}（{'、'.join(shown)}）に対応する{role}"
                + other_genes(members),
                5,
            )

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
                gate=label != SUPPLEMENT,
            )
    if a8 is not None:
        if (score := a8["human"].get(key, 0)) >= a8["settings"]["human_threshold"]:
            i = bisect_right(a8["scores"], score) - 1
            percentile = min(100, a8["percentiles"][i]) if i >= 0 else 0
            rank = a8["settings"]["functional_rank_base"] + (100 - percentile) / 100
            add(
                "Functional network",
                f"HumanNet-FN（ヒトのオルソログ、スコア、共引用を含まない）。スコア{score:.4f}、"
                f"対応する陰性対照の第{percentile:.2f}百分位",
                rank,
            )
        if sources := a8["physical"].get(key):
            parts = []
            for source, refs in sorted(sources.items()):
                pmids = sorted((p for p in refs if p.isdigit()), key=int)
                links = "、".join(
                    f"[PMID {p}](https://pubmed.ncbi.nlm.nih.gov/{p}/)" for p in pmids
                )
                parts.append(f"{source}（{links or 'PMIDの記録なし'}）")
            add(
                "Physical interaction",
                "；".join(parts),
                a8["settings"]["physical_rank"],
            )
        expression = []
        for field, label in (
            ("coexpress", "CoExpressDBのz値"),
            ("cells", "細胞種間の発現相関"),
        ):
            value = a8[field].get(key, float("nan"))
            if isfinite(value):
                expression.append(f"{label} {value:.3f}")
        if expression:
            add("Co-expression", "；".join(expression), 0, gate=False)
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
        if row["type"] not in TYPES[:3] or len(row["edges"]) != 1:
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
    # Keep expression last even when functional annotation is supplementary.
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


def raw_value(kind, x, y, ctx, data, network_text=None):
    key = pair_key(x, y)
    if kind == "Functional network":
        score, percentile = map(
            float,
            re.search(r"score ([\d.]+); percentile ([\d.]+)", network_text).groups(),
        )
        return percentile, score, f"HumanNet-FN percentile {percentile:g}"
    if kind in ("Protein family", "Shared GO-MF", "Shared pathway"):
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
        return (
            -size,
            len(terms),
            f"Smallest shared {'InterPro entry' if kind == 'Protein family' else 'pathway'}: {size} genes",
        )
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
    if kind in ("Shared ligand", "Shared receptor"):
        first, second = (
            ("receptors", "ligands")
            if kind == "Shared ligand"
            else ("ligands", "receptors")
        )
        common = ctx[first].get(x, set()) & ctx[first].get(y, set())
        size = min(len(ctx[second][g]) for g in common)
        return -size, len(common), f"Smallest shared partner set: {size} genes"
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


def load_physical(data_root, current, wanted):
    ppi = data_root / "interaction/ppi"
    physical, scores = defaultdict(lambda: defaultdict(set)), defaultdict(dict)
    for row in rows(ppi / "biogrid/raw/BIOGRID-ORGANISM-Mus_musculus-5.0.261.tab3.txt"):
        if row[12] == "physical" and row[15:17] == ["10090", "10090"]:
            key = pair_key(*map(current, row[7:9]))
            if key in wanted:
                physical[key]["BioGRID"].update(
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


def project_network(path, orth, wanted):
    human = {key[1]: value for key, value in orth.items() if key[1]}
    edges = {}
    for a, b, raw_score in rows(path):
        x, y = human.get(a), human.get(b)
        if x and y and (key := pair_key(x, y)) in wanted:
            score = float(raw_score)
            edges[key] = max(score, edges.get(key, 0))
    return edges


def load_relations(data_root, ctx, markers, current, settings):
    orth = project_orthologs(data_root, current)
    direct, direct_refs = load_signor(data_root, orth)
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
    domains, domain_names = defaultdict(set), {}
    for term, name, marker, gene, *extra in rows(
        data_root / "gene-function/interpro/raw/MGI_InterProDomains.rpt.txt"
    ):
        if term.startswith("IPR") and gene and not ({"NOT", "ND"} & set(extra)):
            domains[term].add(markers.get(marker, current(gene)))
            domain_names[term] = name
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
    path_names, pathways = load_pathways(data_root, settings["pathway_max"], current)
    ctx.update(
        direct=direct,
        ligands=ligands,
        receptors=receptors,
        paralogs=load_paralogs(data_root, current),
        indexes={
            "Protein family": annotation_index(
                domain_names, domains, settings["interpro_max"]
            ),
            "Shared GO-MF": annotation_index(go_names, go["F"], settings["gomf_max"]),
            "Shared GO-BP": annotation_index(go_names, go["P"], settings["gobp_max"]),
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
