"""Write the experiments of the cards already in docs/data again, after a change to the rules that write them.

The experiments of a card (`designs`, `prediction`) are computed from the card's own fields by fixed rules
(`tsugiito.hypothesis_builder`), so they can be written again from the files the page fetches, without building
the cards from the sources. Every other field is left exactly as it was.

The strain tables the rules read (`src/tsugiito/data/imsr_*.tsv`) must be the ones the build used; a change there
belongs to a build, not here. The next full build writes the same files as this script.

Inputs and outputs: docs/data/cards*_index.json and docs/data/details/<prefix>/<card>.json, read and written in
place. No randomness.

python pipeline/rewrite_designs.py --web docs/data [--check]
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

from tsugiito.hypothesis_builder import design_relation, with_experiment  # noqa: E402
from tsugiito.web_data import SHARED_OUTCOMES, card_path, detail_of, merge, shared_text  # noqa: E402


def rewritten(index_card, detail, text, shared):
    """The detail of one card with its experiments written again, or None when nothing changes."""
    card = merge(index_card, detail, text)
    experiment = with_experiment(card)
    card["designs"] = experiment["designs"]
    # the sets of groups 3 to 5 keep `prediction` only for a card with no cross (pipeline/build.py); the sets of
    # groups 1 and 2 keep the sentence of the first cross beside it. Whichever this card had, it keeps.
    card["prediction"] = "" if detail.get("prediction", "") == "" else experiment["prediction"]
    fresh = dict(detail, **{key: value for key, value in detail_of(card, shared).items()
                            if key in ("designs", "prediction") and key in detail})
    return None if fresh == detail else fresh


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--web", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="count the cards that would change, write nothing")
    args = parser.parse_args()
    text = shared_text()
    shared = text["outcomes"][SHARED_OUTCOMES]
    changed = read = 0
    for index in sorted(args.web.glob("cards*_index.json")):
        for index_card in json.loads(index.read_text(encoding="utf-8")):
            path = args.web / card_path(index_card["card_id"])
            if not path.exists():
                continue
            detail = json.loads(path.read_text(encoding="utf-8"))
            read += 1
            fresh = rewritten(index_card, detail, text, shared)
            if fresh is None:
                continue
            changed += 1
            if not args.check:
                path.write_bytes((json.dumps(fresh, ensure_ascii=False, separators=(",", ":")) + "\n")
                                 .encode("utf-8"))
    print(f"{changed:,} of {read:,} cards {'would change' if args.check else 'written again'}")


if __name__ == "__main__":
    main()
