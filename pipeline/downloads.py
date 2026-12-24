"""Pack the data of the page into the files a reader downloads for an AI chat or for analysis.

Run after the files of the page are in place (monthly_update.py does so). Inputs: docs/data, the data manifest and the texts in
config/file_texts. Outputs, written anew in docs/files:
  tsugiito_<release>_cards.csv  the cards the site lists when it is opened, one row per card, for upload to a chat
  tsugiito_<release>_full.zip   every card shown on the site, with findings, crosses, strains, Cre lines, MGI descriptions and sources
  prompt_en.md, prompt_ja.md    the instructions to paste with the table
  files.json                    the names and sizes, which docs/download.html reads
The cards the re-test could not judge and the fields the page does not show are left out. No randomness: the same input gives the
same files.

python pipeline/downloads.py
"""
import csv
import io
import json
import re
import shutil
import zipfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "docs/data"
OUT = HERE.parent / "docs/files"
TEXTS = HERE / "config/file_texts"
URL = "https://larc-tsukuba.github.io/TSUGIITO/"

# number, short name in the table, meaning in the README. The sets are in the order of the page (docs/index.html: cardSet); family-only cards of every set form list 8
LISTS = {
    "cards": (1, "adult hom; known MGI+IMPC",
        "Adult homozygous phenotype; MGI gene from MGI homozygous knockouts and IMPC (checked against published double mutants)"),
    "cards_het": (2, "adult het; known MGI+IMPC",
        "Adult heterozygous phenotype; MGI gene from MGI homozygous knockouts and IMPC"),
    "cards_wide": (3, "adult hom; known MGI+IMPC other mice",
        "Adult homozygous phenotype; MGI gene from MGI and IMPC, other kinds of mutant mice"),
    "cards_wide_het": (4, "adult het; known MGI+IMPC other mice",
        "Adult heterozygous phenotype; MGI gene from MGI and IMPC, other kinds of mutant mice"),
    "cards_mgi": (5, "adult hom; known MGI only",
        "Adult homozygous phenotype; MGI gene from MGI papers only"),
    "cards_mgi_het": (6, "adult het; known MGI only",
        "Adult heterozygous phenotype; MGI gene from MGI papers only"),
    "cards_any": (7, "embryo, late adult or hemi; known MGI only",
        "Embryo, late adult or hemizygous phenotype; MGI gene from MGI papers (hidden on the site until a box is ticked)"),
}
FAMILY_LIST = (8, "score needs protein family",
               "Cards from any of lists 1 to 7 that reach the score threshold of 1.461706 only with protein-family evidence. These cards appear last in the download.")
# relation types the cards show; the other types in the data are not shown on the site
SHOWN_TYPES = {"Direct relation", "Transcriptional regulation", "Ligand–receptor", "Protein family", "Shared GO-MF",
               "Shared GO-CC", "Shared pathway", "Protein complex", "Physical interaction", "Experimental protein links",
               "Co-expression"}
# relation types that get a cross on the card (docs/index.html: DKO_DESIGN)
CROSS_TYPES = SHOWN_TYPES - {"Shared GO-MF", "Shared GO-CC"}
STATUS = {
    "underexplored_annotated_gene": "No matching report under the original MGI allele criteria",
    "underexplored_unannotated_gene": "No phenotype under the original MGI allele criteria",
    "opposite_direction_only": "Only the opposite change reported in MGI",
    "both_directions": "Both directions reported in MGI",
    "recorded": "Reported in MGI",
}
KINDS = {"null": "Knockout allele", "conditional": "Floxed allele", "point": "Point mutation", "overexpression": "Transgene with extra copies"}
ZYGOSITY = ["Homozygote", "Heterozygote", "Hemizygote"]
STAGES = ["Embryo", "Preweaning", "Early adult", "Middle-aged adult", "Late adult", "Unknown"]
SEXES = ["Both", "Female", "Male", "Sexes combined", "Unknown"]


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def plain(text):
    """Markdown links without their address: [PMID 1](https://...) -> PMID 1."""
    return re.sub(r"\[([^\]]+)\]\(https?://[^)]*\)", r"\1", text)


def numbers(pmids):
    return "; ".join(sorted({str(p) for p in pmids}, key=int))


def conditions_of(conditions, gene, term):
    """Zygosity · sex · life stage of the IMPC calls, merged as the page merges them (conditionsOf)."""
    groups = defaultdict(set)
    for i in conditions["genes"].get(gene, {}).get(term, []):
        zygosity, sex, stage = conditions["conditions"][i]
        groups[zygosity, stage].add("Sexes combined" if sex == "Combined analysis" else sex)
    rows = []
    for (zygosity, stage), sexes in groups.items():
        if {"Female", "Male"} <= sexes:
            sexes = (sexes - {"Female", "Male", "Sexes combined"}) | {"Both"}
        rows += [(zygosity, sex, stage) for sex in sexes]
    place = lambda row: (ZYGOSITY.index(row[0]), STAGES.index(row[2]), SEXES.index(row[1]))
    return "; ".join(" · ".join(row) for row in sorted(rows, key=place))


def reports_text(reports):
    """{kind: [[term ID, name, PMIDs]]} -> 'name [kind] (PMID 1, PMID 2)'."""
    return "; ".join(f"{name} [{kind}] ({', '.join(f'PMID {p}' for p in pmids) or 'no PMID'})"
                     for kind, entries in reports.items() for _, name, pmids in entries)


def known_phenotypes(card, detail):
    """What MGI papers report for the linked MGI gene, and the PubMed IDs, as the card shows them."""
    if card.get("known_rule"):
        reports = detail["known_reports"]
        return reports_text(reports), [p for entries in reports.values() for *_, pmids in entries for p in pmids]
    text = "; ".join(plain(e["text"]) for e in detail["known_evidence"])
    return text, re.findall(r"PMID (\d+)", text)


def linking(detail):
    parts, pmids = [], []
    for e in detail["linking_evidence"]:
        if e["type"] not in SHOWN_TYPES:
            continue
        text = plain(e["text"])
        papers = e.get("pmids") or []
        if papers and "PMID" not in text:
            text += f" ({', '.join(f'PMID {p}' for p in papers)})"
        pmids += list(papers) + re.findall(r"PMID (\d+)", text)
        parts.append(f"{e['type']} (weight {e['weight']:.2f}, {'added' if e['counted'] else 'not added'}): {text}")
    audit = detail.get("audit")
    if audit:
        verdict = ("Direction checked against the cited papers" if audit["directed_reading"]
                   else "Direction not used: the cited papers do not support it")
        notes = [audit.get("note"), ", ".join(f"PMID {p}" for p in audit["pmids"])]
        parts.append(f"{verdict} ({'; '.join(filter(None, notes))})")
        pmids += audit["pmids"]
    return " | ".join(parts), pmids


def display_order(card):
    """Keep card groups separate. Measured zero precedes unavailable counts."""
    papers = card["known_topic_papers"]
    return (card["list"][0], card["set"], papers is None, -(papers or 0),
            -card["evidence_score"], card["rank_within_term"])


def shown_cards(research=None):
    """Every card the site shows, with its list and its rank there."""
    if research is None:
        research = load("research_topics.json")
    by_term = defaultdict(list)
    for name, (number, label, _) in LISTS.items():
        for card in load(f"{name}_index.json"):
            if card.get("impc_recheck") == "undecided":
                continue
            listed = FAMILY_LIST[:2] if card.get("family_tab") else (number, label)
            term = card["mp_term_id"]
            _, topics = research["genes"].get(card["known_mgi"], (0, {}))
            papers = topics[term][2] if term in topics else None
            by_term[term].append({**card, "set": number, "list": listed, "known_topic_papers": papers})
    cards = []
    for term in by_term.values():
        counts = defaultdict(int)
        for card in sorted(term, key=display_order):
            counts[card["list"][0]] += 1
            cards.append({**card, "rank": counts[card["list"][0]]})
    return sorted(cards, key=lambda c: (c["mp_term_name"], c["list"][0], c["rank"]))


def table(rows):
    """CSV text of a list of dicts."""
    out = io.StringIO()
    writer = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def card_tables(release, conditions, other, research):
    organs = {}
    for name in LISTS:
        organs.update(load(f"hypothesis_levels{name.removeprefix('cards')}.json")["names"])
    shared = load("card_text.json")["outcomes"]
    rows, crosses = [], []
    for card in shown_cards(research):
        detail = load(f"details/{card['card_id'][:3]}/{card['card_id']}.json")
        gene, term = card["unknown_mgi"], card["mp_term_id"]
        known_text, known_pmids = known_phenotypes(card, detail)
        link_text, link_pmids = linking(detail)
        papers, similarity, topics = topic_cells(research, gene, term)
        rows.append({
            "release": release,
            "card_id": card["card_id"],
            "list_number": card["list"][0],
            "list_name": card["list"][1],
            "rank_in_list": card["rank"],
            "shown_by_default": "no" if card["set"] == 7 else "yes",
            "phenotype": card["mp_term_name"],
            "mp_id": term,
            "organ_systems": "; ".join(organs.get(o, o) for o in card["organ_ids"]),
            "unknown_gene": card["unknown_gene"],
            "unknown_gene_mgi_id": gene,
            "impc_conditions": conditions_of(conditions, gene, term),
            "linked_known_gene": card["known_gene"],
            "linked_known_gene_mgi_id": card["known_mgi"],
            "known_topic_papers": card["known_topic_papers"],
            "evidence_score": f"{card['evidence_score']:.4f}",
            "link_types": "; ".join(e["type"] for e in detail["linking_evidence"] if e["type"] in SHOWN_TYPES),
            "linking_evidence": link_text,
            "supportive_evidence": "; ".join(
                e["type"] + ": " + plain(e["text"]) +
                (" (" + ", ".join("PMID " + str(p) for p in e["pmids"]) + ")" if e.get("pmids") else "")
                for e in detail.get("supportive_evidence", [])
            ),
            "linking_pmids": numbers(link_pmids),
            "known_gene_phenotypes_in_mgi": known_text,
            "known_gene_pmids": numbers(known_pmids),
            "known_gene_models": "; ".join(detail.get("known_reports", {"Homozygote": []})),
            "additional_allele_records": json.dumps(detail["source_alleles"], ensure_ascii=False,
                                                     separators=(",", ":")) if detail.get("source_alleles") else "",
            "unknown_gene_papers": papers,
            "phenotype_similarity_to_unknown_gene_papers": similarity,
            "phenotype_research_topics": topics,
            "other_mgi_reports_of_unknown_gene": " | ".join(
                f"{kind}: {reports_text(reports)}" for kind, reports in other.get(gene, {}).get(term, {}).items()),
        })
        if not CROSS_TYPES & {e["type"] for e in detail["linking_evidence"]}:
            continue
        for i, design in enumerate(detail["designs"], 1):
            outcomes = shared[design["outcomes"]] if isinstance(design["outcomes"], str) else design["outcomes"]
            crosses.append({
                "card_id": card["card_id"], "unknown_gene": card["unknown_gene"], "linked_known_gene": card["known_gene"],
                "phenotype": card["mp_term_name"], "cross_number": i,
                "cross": "".join(p if isinstance(p, str) else p["label"] for p in design["parts"]),
                "possible_outcomes": " | ".join(f"{o['outcome']}: {o['interpretation']}" for o in outcomes),
            })
    return rows, crosses


def topic_cells(topics, gene, term):
    """(papers of the gene with MeSH terms, similarity, "topic (papers of the gene with it / papers); ...") of a phenotype,
    blank when the gene view has no similarity for it."""
    papers, terms = topics["genes"].get(gene, [0, {}])
    if term not in terms:
        return "", "", ""
    similarity, counts = terms[term][:2]
    shown = "; ".join(f"{topics['topics'][ui]} ({count} / {papers})" for ui, count in zip(topics["terms"][term], counts))
    return papers, f"{similarity:.4f}", shown


def finding_table(release, cards, conditions, other, research):
    """Every IMPC finding the gene view lists, with or without a card."""
    count = defaultdict(int)
    for card in cards:
        kind = {"7": "other", "2": "het", "4": "het", "6": "het"}.get(str(card["set"]), "hom")
        count[kind, card["unknown_mgi"], card["mp_term_id"]] += 1
    rows = []
    for kind, name, label in (("hom", "findings", "Adult homozygote"), ("het", "findings_het", "Adult heterozygote"),
                              ("other", "findings_any", "Embryo, late adult or hemizygote")):
        found = load(f"{name}.json")
        undecided = {tuple(pair) for pair in found["undecided"]}
        for g, t, state, _, *reports in found["rows"]:
            (symbol, gene), (term, phenotype, organs) = found["genes"][g], found["terms"][t]
            if (gene, term) in undecided:
                continue
            papers, similarity, topics = topic_cells(research, gene, term)
            rows.append({
                "release": release, "gene": symbol, "gene_mgi_id": gene, "phenotype": phenotype, "mp_id": term,
                "organ_systems": "; ".join(found["organ_names"].get(o, o) for o in organs),
                "finding_in": label, "impc_conditions": conditions_of(conditions, gene, term),
                "status_in_mgi": STATUS[state], "cards": count[kind, gene, term],
                "gene_papers": papers, "phenotype_similarity_to_gene_papers": similarity, "phenotype_research_topics": topics,
                "mgi_reports": " | ".join(f"{side}: {reports_text({'MGI': entries})}" for side, entries in (reports[0] if reports else {}).items()),
                "other_mgi_reports": " | ".join(f"{k}: {reports_text(r)}" for k, r in other.get(gene, {}).get(term, {}).items()),
            })
    return rows


def strain_table(symbols):
    rows = []
    for path in sorted((DATA / "imsr").glob("*.json"), key=lambda p: int(p.stem)):
        gene = f"MGI:{path.stem}"
        for kind, entry in load(f"imsr/{path.name}").items():
            for repository, stock, url, states, strain, background, allele, allele_type, papers, *_ in entry["strains"]:
                rows.append({"gene": symbols.get(gene, ""), "gene_mgi_id": gene, "kind_of_allele": KINDS[kind],
                             "strains_of_this_kind_at_imsr": entry["total"], "allele": allele, "allele_type": allele_type,
                             "papers_linked_to_allele_in_mgi": "" if papers is None else papers,
                             "background": background, "held_as": "; ".join(states), "repository": repository,
                             "stock": stock, "strain": strain, "url": url})
    return [row for row in rows if row["gene"]]


def cre_tables(terms):
    """Summary by line plus the PMID and genotype links behind each count."""
    evidence = []
    rows = []
    for path in sorted((DATA / "cre").glob("*.json")):
        term = f"MP:{path.stem}"
        if term not in terms:
            continue
        file = load(f"cre/{path.name}")
        for place, line in enumerate(file["lines"], start=1):
            for pmid, genotypes in line["evidence"].items():
                for genotype, genes in genotypes:
                    evidence.append({"phenotype": terms[term], "mp_id": term, "cre_line": line["cre"],
                                     "pmid": pmid, "mgi_genotype_id": genotype, "candidate_genes": "; ".join(genes)})
            rows.append({"phenotype": terms[term], "mp_id": term, "place_on_the_card": place,
                         "cre_lines_for_this_phenotype": file["total"], "cre_line": line["cre"],
                         "mgi_allele_id": line["mgi_id"], "driver_gene": line["driver"],
                         "papers_using_this_line_for_phenotype": line["of_this_phenotype"],
                         "total_phenotype_papers": line["total_phenotype_papers"],
                         "pmids": "; ".join(line["papers"]),
                         "reported_phenotypes": "; ".join(f"{name} ({count})" for name, count in line["terms"]),
                         "expressed_in": "; ".join(line["detected"]), "not_expressed_in": "; ".join(line["absent"]),
                         "strains_at_imsr": line["imsr"],
                         "example_stocks": "; ".join(f"{repository} {stock}" for repository, stock, _, _ in line["strains"])})
    return rows, evidence


def description_table(symbols):
    rows = []
    for path in sorted((DATA / "notes").glob("*.json"), key=lambda p: int(p.stem)):
        gene, notes = f"MGI:{path.stem}", load(f"notes/{path.name}")
        for key, lines in notes["lines"].items():
            term, pmid = key.rsplit("|", 1)
            for place, text in lines:
                symbol, zygosity, background, genotype = notes["genotypes"][place]
                rows.append({"gene": symbols.get(gene, ""), "gene_mgi_id": gene, "phenotype": term, "pmid": pmid,
                             "curator_description": plain(text), "genotype": symbol, "zygosity": zygosity,
                             "background": background, "mgi_genotype_id": genotype})
    return [row for row in rows if row["gene"]]


def sources():
    """Source, version and licence of every input, with IMSR, whose strains are read from its web pages."""
    with (HERE / "data_manifest.tsv").open(encoding="utf-8", newline="") as stream:
        rows = {(r["source"], r["version_or_access_date"], r["licence"]) for r in csv.DictReader(stream, delimiter="\t")}
    rows.add(("IMSR", f"read on {load('card_text.json')['imsr_read']}",
              "Research and educational use only (https://www.findmice.org/copyright)"))
    return [dict(zip(("source", "version_or_access_date", "licence"), row)) for row in sorted(rows)]


def main():
    manifest = load("manifest.json")
    release = manifest.get("release") or manifest["built"]
    conditions, other, research = load("impc_conditions.json"), load("other_reports.json"), load("research_topics.json")
    cards = shown_cards(research)
    symbols = {c[f"{role}_mgi"]: c[f"{role}_gene"] for c in cards for role in ("unknown", "known")}
    card_rows, crosses = card_tables(release, conditions, other, research)
    cre, evidence = cre_tables({card["mp_term_id"]: card["mp_term_name"] for card in cards})
    tables = {
        "cards.csv": table(card_rows),
        "findings.csv": table(finding_table(release, cards, conditions, other, research)),
        "crosses.csv": table(crosses),
        "strains.csv": table(strain_table(symbols)),
        "cre_lines.csv": table(cre),
        "cre_evidence.csv": table(evidence),
        "mgi_descriptions.csv": table(description_table(symbols)),
        "sources.csv": table(sources()),
    }
    # the table for a chat holds what the site lists when it is opened; the hidden, unchecked cards are in the archive only
    light = [{k: v for k, v in row.items() if k != "shown_by_default"} for row in card_rows if row["shown_by_default"] == "yes"]
    words = {"release": release, "impc": manifest.get("impc", ""), "url": URL, "cards": f"{len(card_rows):,}",
             "light": f"{len(light):,}", "hidden": f"{len(card_rows) - len(light):,}",
             "lists": "\n".join(f"| {n} | {label} | {meaning} |" for n, label, meaning in [*LISTS.values(), FAMILY_LIST])}

    def text(name):
        return re.sub(r"\{(\w+)\}", lambda found: words[found[1]], (TEXTS / name).read_text(encoding="utf-8"))

    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    chat, archive = OUT / f"tsugiito_{release}_cards.csv", OUT / f"tsugiito_{release}_full.zip"
    chat.write_text(table(light), encoding="utf-8", newline="")
    with zipfile.ZipFile(archive, "w") as bundle:
        for name, content in {"README.md": text("README.md"), **tables}.items():
            # a fixed time keeps the archive identical when the data are
            info = zipfile.ZipInfo(f"tsugiito_{release}/{name}", (2026, 1, 1, 0, 0, 0))
            bundle.writestr(info, content.encode("utf-8"), zipfile.ZIP_DEFLATED, 9)
    for language in ("en", "ja"):
        (OUT / f"prompt_{language}.md").write_text(text(f"prompt_{language}.md"), encoding="utf-8", newline="")
    entry = lambda path, count: {"name": path.name, "bytes": path.stat().st_size, "cards": count}
    files = {"release": release, "chat": entry(chat, len(light)), "full": entry(archive, len(card_rows))}
    (OUT / "files.json").write_text(json.dumps(files, indent=1) + "\n", encoding="utf-8", newline="")
    print(json.dumps(files))


if __name__ == "__main__":
    main()
