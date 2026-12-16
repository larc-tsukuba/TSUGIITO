"""How many papers of a gene deal with the research field of each phenotype of its cards.

Run after build.py. Input: src/tsugiito/data/research_fields.tsv.gz (the header of the file tells how it was built) and
docs/data/cards*_index.json. Output: docs/data/research_fields.json,
{"fields": [name, ...], "terms": {"<MP term>": [field index, ...]},
 "genes": {"<MGI ID>": [papers with a field, {"<MP term>": papers in the field of the term}]}}.
The phenotypes are those of the cards of the gene, as the unknown or as the linked known gene: the gene view ranks both. A term
without a field is left out, so the page can tell it from a term with no paper. No randomness.

python pipeline/research_fields.py --web docs/data
"""
import argparse
import csv
import gzip
import json
from pathlib import Path

TABLE = Path(__file__).resolve().parent.parent / "src" / "tsugiito" / "data" / "research_fields.tsv.gz"
NAMES = {
    "immune_blood": "immunity and blood", "eye": "eye", "ear": "ear and balance", "nerve_behaviour": "nervous system and behavior",
    "heart_vessel": "heart and vessels", "lung": "lung", "kidney_electrolyte": "kidney and electrolytes",
    "liver_bile": "liver and bile", "glucose_lipid": "glucose and lipid metabolism",
    "bone_face_limb": "bone, teeth, face and limbs", "muscle": "skeletal muscle", "skin_hair": "skin, hair and pigment",
    "reproduction": "reproduction", "placenta_embryo": "placenta and embryo", "digestive": "gut and pancreas",
    "endocrine": "endocrine system",
}


def page_data(rows, wanted):
    """The data of the page from the rows of the table, for the wanted (MGI ID, MP term) pairs."""
    codes = list(NAMES)
    terms, genes = {}, {}
    for row in rows:
        if (row["mgi_id"], row["mp_term_id"]) not in wanted or not row["fields"]:
            continue
        terms[row["mp_term_id"]] = [codes.index(code) for code in row["fields"].split("|")]
        genes.setdefault(row["mgi_id"], [int(row["papers"]), {}])[1][row["mp_term_id"]] = int(row["field_papers"])
    return {"fields": list(NAMES.values()), "terms": terms, "genes": genes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, required=True)
    parser.add_argument("--table", type=Path, default=TABLE)
    args = parser.parse_args()
    wanted = {(card[role], card["mp_term_id"]) for path in sorted(args.web.glob("cards*_index.json"))
              for card in json.loads(path.read_text(encoding="utf-8")) for role in ("unknown_mgi", "known_mgi")}
    with gzip.open(args.table, "rt", encoding="utf-8", newline="") as handle:
        data = page_data(csv.DictReader((line for line in handle if not line.startswith("#")), delimiter="\t"), wanted)
    out = args.web / "research_fields.json"
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    ranked = sum(len(terms) for _, terms in data["genes"].values())
    print(f"{len(data['genes']):,} genes, {ranked:,} of {len(wanted):,} phenotypes of a gene with a card have a field; {out.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
