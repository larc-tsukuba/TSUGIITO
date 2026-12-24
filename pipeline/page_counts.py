"""Write the numbers and versions of the current data into the sentences of the Notes page and the card reference.

Run after the files of the page are in place. Inputs: docs/data, the tables in src/tsugiito/data, frozen/pathology_calls.tsv, the data
manifest, and config/page_counts.yaml, which lists the sentences. Outputs: docs/notes.html and notes/CARD_REFERENCE.md, changed in place.
A sentence that is missing or stands there twice stops the script. Examples that name a gene are left alone; the cards they name
and that are gone are listed. No randomness.

python pipeline/page_counts.py [--root REPO] [--month "January 2027"] [--check]
"""
import argparse
import calendar
import csv
import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
GROUPS = {"cards": "hom", "cards_het": "het", "cards_wide": "wide", "cards_wide_het": "wide", "cards_mgi": "mgi",
          "cards_mgi_het": "mgi", "cards_any": "any"}
FAMILY = "Protein family"
GO = {"Shared GO-MF", "Shared GO-CC"}
# pairs used as examples in the documentation: (unknown gene, known gene, MP term)
NUMBER, MONTH, DAY = r"\d[\d,]*", r"(?:[A-Z][a-z]+ )?\d{4}", r"\d{4}-\d{2}-\d{2}"
FORMS = {"exact_day": r"\d{1,2} [A-Z][a-z]+ \d{4}", "strain_day": r"\d{1,2} [A-Z][a-z]+ \d{4}", "mp_version": DAY, "corum_read": DAY, "string_version": r"v[\d.]+", "coxpresdb_version": r"v\d+-\d+", "strain_month": MONTH, "data_month": MONTH, "pathology_read": DAY, "mousemine_read": DAY, "impc_release": r"\d+\.\d+",
         "mousemine_release": r"[\d.]+-\d{4}-\d{2}"}  # every other placeholder is a number
EXAMPLES = [("Mylip", "Vldlr", "MP:0001399"), ("Mylip", "Frmd5", "MP:0001399"), ("Cyp7a1", "Cyp4v3", "MP:0001325")]


RETINA, RETINAL_DISEASES = "MP:0001325", "D012164"


def header_of(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as stream:
        return stream.readline()


def rows_of(path):
    with open(path, encoding="utf-8", newline="") as stream:
        yield from csv.DictReader((line for line in stream if not line.startswith("#")), delimiter="\t")


def month_of(day):
    year, month, _ = day.split("-")
    return f"{calendar.month_name[int(month)]} {year}"


def day_in(text):
    return re.search(r"\d{4}-\d{2}-\d{2}", text)[0]


def card_values(web):
    """The counts of the cards, the index of every set, and the genes of the cards that are shown."""
    manifest = json.loads((web / "manifest.json").read_text(encoding="utf-8"))
    count, sets, genes = Counter(), {}, set()
    for entry in manifest["sets"]:
        name, group = entry["name"], GROUPS[entry["name"]]
        sets[name] = cards = json.loads((web / entry["index"]).read_text(encoding="utf-8"))
        for card in cards:
            shown = card.get("impc_recheck") != "undecided"
            count.update({"cards": 1, f"cards_{group}": 1, "shown": shown, f"shown_{group}": shown, "undecided": not shown})
            if shown:
                genes.update((card["unknown_mgi"], card["known_mgi"]))
            detail = json.loads((web / "details" / card["card_id"][:3] / f"{card['card_id']}.json").read_text(encoding="utf-8"))
            if card.get("variant_types"):
                count["additional_models"] += 1
            elif detail["designs"]:
                count["with_cross"] += 1
            else:
                weighted = {item["type"] for item in card["linking_evidence"] if "weight" in item}
                count["go_only" if weighted <= GO else "no_mouse"] += 1
            if group not in ("mgi", "any"):
                continue
            count["threshold_cards"] += 1
            counted = [item["type"] for item in card["linking_evidence"] if item.get("counted")]
            if counted == ["Physical interaction"] and not card.get("family_tab"):
                item = next(i for i in detail["linking_evidence"] if i["type"] == "Physical interaction")
                count["biogrid_only"] += not any(database == "IntAct" for database in item["databases"])
            if card.get("family_tab"):
                count.update(["family_cards", f"family_{group}"])
                if {item["type"] for item in card["linking_evidence"] if "weight" in item} == {FAMILY}:
                    item = next(i for i in detail["linking_evidence"] if i["type"] == FAMILY)
                    count.update(["family_only", "family_only_paralog" if "Ensembl paralog" in item["databases"]
                                  else "family_only_domain"])
                else:
                    count["family_other"] += 1
    for part, whole in (("with_cross", "cards"), ("biogrid_only", "threshold_cards")):
        count[f"{part}_pct"] = round(100 * count[part] / count[whole])
    count["terms_hom"] = len({card["mp_term_id"] for card in sets["cards"]})
    count["hom_findings_with_card"] = len({(card["unknown_mgi"], card["mp_term_id"]) for card in sets["cards"]
                                           if card.get("impc_recheck") != "undecided"})
    return count, sets, genes


def strain_values(table, genes):
    """How many of the genes have each kind of mouse."""
    kinds = defaultdict(set)
    for row in rows_of(table):
        if row["mgi_id"] in genes:
            kinds[row["kind"]].add(row["mgi_id"])
            if "live" in row["states"].split("|"):
                kinds[f"{row['kind']}_live"].add(row["mgi_id"])
    return {f"{kind}_genes": len(found) for kind, found in kinds.items()}


def values(root, month=None):
    """(every value a sentence can name, the examples whose card is gone)."""
    tables = root / "src" / "tsugiito" / "data"
    web = root / "docs/data"
    counts, sets, genes = card_values(web)
    counts.update(strain_values(tables / "imsr_strains.tsv", genes))
    frozen = root / "pipeline" / "frozen" / "pathology_calls.tsv"
    verdicts = Counter(row["status"] for row in rows_of(frozen))
    counts.update(retest_passed=verdicts["significant"], retest_failed=verdicts["not_significant"],
                  retest_undecided=verdicts["undecided"], retest_findings=sum(verdicts.values()))
    strains, notes = header_of(tables / "imsr_strains.tsv"), header_of(tables / "mgi_notes.tsv.gz")
    versions = {row["key"]: row["version_or_access_date"] for row in rows_of(root / "pipeline" / "data_manifest.tsv")}
    # the example of the research topics: the papers of Cyp7a1 and Cyp4v3 with Retinal Diseases (D012164), a topic of
    # abnormal retina morphology (MP:0001325)
    topics = json.loads((root / "docs/data/research_topics.json").read_text(encoding="utf-8"))
    place = topics["terms"].get(RETINA, []).index(RETINAL_DISEASES) if RETINAL_DISEASES in topics["terms"].get(RETINA, []) else None
    for name, gene in (("cyp7a1", "MGI:106091"), ("cyp4v3", "MGI:2142763")):
        papers, terms = topics["genes"].get(gene, (None, {}))
        if place is not None and RETINA in terms:
            counts.update({f"{name}_papers": papers, f"{name}_retina": terms[RETINA][1][place]})
    strain_day = str(int(day_in(strains)[-2:])) + " " + month_of(day_in(strains))
    shard = next((web / "imsr_exact").glob("*.json"), None)
    exact_date = json.loads(shard.read_text(encoding="utf-8"))["date"] if shard else None
    exact_day = str(int(exact_date[-2:])) + " " + month_of(exact_date) if exact_date else None
    text = {"exact_day": exact_day, "strain_day": strain_day, "strain_month": month_of(day_in(strains)), "data_month": month,
            "impc_release": versions["impc_assertions"],
            "mp_version": day_in(versions["mp_obo"]), "corum_read": day_in(versions["corum"]),
            "string_version": versions["string_links"], "coxpresdb_version": versions["coxpresdb"].split()[-1],
            "pathology_read": day_in(header_of(frozen)),
            "mousemine_release": re.search(r"release ([\w.-]+)", notes)[1], "mousemine_read": day_in(notes)}
    listed = {(card["unknown_gene"], card["known_gene"], card["mp_term_id"]) for cards in sets.values() for card in cards}
    gone = [" - ".join(example) for example in EXAMPLES if example not in listed]
    return {key: f"{number:,}" for key, number in counts.items()} | text, gone


def fill(text, sentences, found):
    """The text with the values of every sentence replaced; a placeholder matches any value of its form."""
    for sentence in sentences:
        parts = re.split(r"\{(\w+)\}", sentence)
        pattern = "".join(re.escape(part) if i % 2 == 0 else f"({FORMS.get(part, NUMBER)})" for i, part in enumerate(parts))
        matches = list(re.finditer(pattern, text))
        if len(matches) != 1:
            raise SystemExit(f"{len(matches)} places hold the sentence: {sentence}")
        parts[1::2] = [found.get(key) or old for key, old in zip(parts[1::2], matches[0].groups())]  # no value: as it was
        new = "".join(parts)
        text = text[:matches[0].start()] + new + text[matches[0].end():]
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--month", help="The month the databases were read, for example 'January 2027'")
    parser.add_argument("--check", action="store_true", help="Change nothing; exit with status 1 when a value is out of date")
    parser.add_argument("--report", type=Path, help="Write the changed lines and the examples that are gone to this JSON file")
    args = parser.parse_args()
    found, gone = values(args.root, args.month)
    changed = []
    for name, sentences in yaml.safe_load((ROOT / "pipeline/config/page_counts.yaml").read_text(encoding="utf-8")).items():
        path = args.root / name
        before = path.read_text(encoding="utf-8")
        after = fill(before, sentences, found)
        if after != before:
            old, new = before.split("\n"), after.split("\n")
            changed += [f"{name}:{i}" for i, (a, b) in enumerate(zip(old, new), 1) if a != b]
            if not args.check:
                path.write_text(after, encoding="utf-8", newline="\n")
    print(f"{len(changed)} lines {'out of date' if args.check else 'changed'}: {', '.join(changed)}")
    for example in gone:
        print(f"warning: the documentation mentions a card that is gone: {example}")
    if args.report:
        args.report.write_text(json.dumps({"changed": changed, "gone": gone}, indent=1) + "\n", encoding="utf-8")
    if args.check and changed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
