"""Write the report of a monthly update for the author (Japanese) and the release notes (English).

Inputs (in the directory of the run): comparison.json, monitor.json, state.json, old_manifest.tsv, and, when present, fetch.json and
page_counts.json; the current data manifest; config/report_ja.yaml. Outputs: report.md, release_notes.md.

python pipeline/update_report.py RUN --version 2027.01
"""
import argparse
import csv
import json
from pathlib import Path

import yaml

from inputs import MANIFEST, input_path
from tables import HERE, ONTOLOGY, rows

SITE = "https://larc-tsukuba.github.io/TSUGIITO/"


def read(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def versions(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return {row["key"]: row for row in csv.DictReader(stream, delimiter="\t")}


def terms_outside(data_root):
    """MP terms MGI uses that the fixed ontology does not hold; their annotations are not read."""
    known = set()
    with open(ONTOLOGY, encoding="utf-8") as stream:
        for line in stream:
            if line.startswith(("id: MP:", "alt_id: MP:")):
                known.add(line.split(": ")[1].strip())
    return sorted({row[3] for row in rows(input_path(data_root, "mgi_phenogenomp")) if len(row) > 3} - known)


def table(head, lines):
    return ["| " + " | ".join(head) + " |", "|---" + "|---:" * (len(head) - 1) + "|",
            *("| " + " | ".join(str(cell) for cell in line) + " |" for line in lines), ""]


def number(value):
    return f"{value:,}" if isinstance(value, int) else value


def changes(found, names=None):
    return [((names or {}).get(name, name), number(old), number(new), f"{change:+}%") for name, (old, new, change) in found.items()]


def author_report(version, result, monitor, state, fetched, page, moved, outside):
    words = yaml.safe_load((HERE / "config" / "report_ja.yaml").read_text(encoding="utf-8"))
    old, new = result["cards"]
    lines = [f"# TSUGIITO {version}の変更点", ""]
    if result["stops"]:
        lines += ["**止める条件に当たったため、公開していない。**", "", *(f"- 条件{n}：{text}" for n, text in result["stops"]), ""]
    else:
        lines += ["データ品質の停止条件には該当しなかった。", ""]
    if state.get("new_impc"):
        lines += [f"IMPCが新しいリリース（{state['impc']}）になった。公開の前に、著者の確認が要る。Notesの「Gross pathology records we reanalysed」にある"
                  "カード数は計算し直せないので、文章の見直しも要る。", ""]
    lines += ["## カード", "", f"{old:,}枚から{new:,}枚になった。新しいカードは{result['new_cards']:,}枚、消えたカードは{result['vanished']:,}枚"
              f"（{result['vanished_pct']}%）、スコアが変わったカードは{result['changed_scores']:,}枚。共通のカードのスコアの順位相関は"
              f"{result['score_correlation']}。", "", *table(("カード群", "前回", "今回", "変化"), changes(result["sets"], words["sets"]))]
    if result["reasons"]:
        lines += ["## 消えた理由", "", *table(("理由", "枚数"), [(words["reasons"][name], f"{n:,}") for name, n in result["reasons"].items()])]
    lines += ["## 根拠の種類ごとの遺伝子の組", "", *table(("根拠", "前回", "今回", "変化"), changes(result["evidence_pairs"])),
              "## 監視", "", f"閾値を超える割合は、比較用の組で{monitor['comparison']}%、二重変異の報告がある組で{monitor['reported']}%。", "",
              "## Webから読んだ表", "", *table(("表", "前回の行数", "今回の行数", "変化"), changes(result["side_tables"])),
              "読めなかった遺伝子の割合：" + "、".join(f"{name} {share}%" for name, share in result["unread_pct"].items()) + "。", "",
              "## 入力", "", *table(("入力", "前回の版", "今回の版"), moved)]
    if fetched.get("warnings"):
        lines += ["入力についての注意（取得できず前回のファイルを使った入力など）：", "", *(f"- {text}" for text in fetched["warnings"]), ""]
    lines += [f"固定しているMPオントロジーにない用語は{len(outside)}個" + (f"（{'、'.join(outside[:10])}）。" if outside else "。"), ""]
    if page.get("gone"):
        lines += ["READMEで説明しているのに、なくなったカード：", "", *(f"- {text}" for text in page["gone"]), ""]
    lines += ["## 所要時間（分）", "", "、".join(f"{name} {minutes}" for name, minutes in state["done"].items()) + "。", ""]
    return "\n".join(lines)


def release_notes(version, result, monitor, state, moved):
    old, new = result["cards"]
    lines = [f"Monthly data update. The rules, the evidence weights and the display threshold (1.461706) are unchanged. Site: {SITE}", "",
             f"{old:,} cards became {new:,}: {result['new_cards']:,} new, {result['vanished']:,} gone.", "",
             *table(("Card set", "Previous", "This version", "Change"), changes(result["sets"]))]
    if result["reasons"]:
        lines += ["Why cards are gone:", "", *table(("Reason", "Cards"), [(name, f"{n:,}") for name, n in result["reasons"].items()])]
    lines += ["Inputs that changed:", "", *table(("Input", "Previous", "This version"), moved),
              f"{monitor['comparison']}% of the fixed comparison pairs and {monitor['reported']}% of the pairs with a published double "
              "mutant reach the threshold with the evidence of this version.", "",
              f"IMPC release {state['impc']}. Versions, access dates, checksums and licences of all inputs: `pipeline/data_manifest.tsv`. "
              "`vanished_cards.tsv` and `new_cards.tsv` list the cards. The checks in the paper were made on the version the paper "
              "cites and were not repeated for this one.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", type=Path)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    result, monitor, state, fetched, page = (read(args.run / f"{name}.json") for name in (
        "comparison", "monitor", "state", "fetch", "page_counts"))
    old, new = versions(args.run / "old_manifest.tsv"), versions(MANIFEST)
    moved = [(f"{row['source']} ({key})", old[key]["version_or_access_date"] if key in old else "-", row["version_or_access_date"])
             for key, row in new.items() if key not in old or old[key]["sha256"] != row["sha256"]]
    outside = terms_outside(Path(state["data_root"]))
    (args.run / "report.md").write_text(author_report(args.version, result, monitor, state, fetched, page, moved, outside),
                                        encoding="utf-8")
    (args.run / "release_notes.md").write_text(release_notes(args.version, result, monitor, state, moved), encoding="utf-8")
    print(f"{args.run / 'report.md'} and release_notes.md written")


if __name__ == "__main__":
    main()
