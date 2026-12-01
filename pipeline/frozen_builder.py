"""Convert precomputed hypothesis cards to ranked JSONL records."""

import csv
import gzip
import json
import re
from collections import defaultdict

from tsugiito import io_handler

RELATION_ORDER = (
    "Direct relation", "Curated path", "Ligand–receptor", "Shared ligand",
    "Shared receptor", "Protein family", "Shared GO-MF", "Shared pathway",
    "Functional network", "Physical interaction",
)
LABELS = {
    "不明": "Unknown", "想定できない": "Cannot infer", "並列": "Parallel",
    "活性化": "Activation", "抑制": "Inhibition", "整合": "Consistent",
    "不整合": "Inconsistent", "判定しない": "Not assessed",
}
SEGMENTS = {"既知": "known", "関係": "relation", "未知": "unknown",
            "仮説": "hypothesis", "予測": "prediction"}

# Match complete phrases emitted by the card generator, preserving captured names.
PHRASES = (
    (r"(.+?)には(.+)の文献注釈がある", r"Literature annotations for \1 include \2"),
    (r"(.+?)の対象領域に該当する文献注釈が見つからなかった",
     r"No relevant literature annotations were found for \1"),
    (r"(.+?)のKOで(.+)が記録されている", r"\2 was recorded in \1 knockout mice"),
    (r"(.+?)と(.+)にはヒトのオルソログを介した機能的な関連が記録されている",
     r"A functional association between \1 and \2 is recorded through their human orthologs"),
    (r"(.+?)と(.+)のタンパク質の物理的相互作用がマウスで記録されている",
     r"A physical interaction between the \1 and \2 proteins is recorded in mice"),
    (r"(.+?)は(.+)と同じ族に属する（(.+)）", r"\1 and \2 belong to the same family (\3)"),
    (r"(.+?)は(.+)と同じ特異的な過程に関わる（(.+)）",
     r"\1 and \2 participate in the same specific process (\3)"),
    (r"(.+?)は(.+)を直接制御する（(.+)）", r"\1 directly regulates \2 (\3)"),
    (r"(.+?)（リガンド）は(.+)（受容体）に作用する（(.+)）",
     r"The ligand \1 acts on the receptor \2 (\3)"),
    (r"(.+?)と(.+)の間に向きまたは符号が異なる関係が記録されている",
     r"Relationships with differing directions or signs are recorded between \1 and \2"),
    (r"(.+?)は(.+)から始まる経路の下流にある", r"\1 is downstream in a pathway starting at \2"),
    (r"(.+?)と(.+)は同じリガンドと受容体の系にある",
     r"\1 and \2 are in the same ligand–receptor system"),
    (r"(.+?)の(.+)と(.+)の(.+)に共通する機構があり、(.+)と(.+)の両方がその機構に関わる可能性がある",
     r"\2 in \1 and \4 in \3 may share a mechanism involving both \5 and \6"),
    (r"(.+?)と(.+)のタンパク質の相互作用が、(.+)の(.+)と(.+)の(.+)に関わる可能性がある",
     r"The interaction between the \1 and \2 proteins may contribute to \4 in \3 and \6 in \5"),
    (r"(.+?)の(.+)と、(.+)の(.+)は、同じ仕組みで生じているのではないか",
     r"\2 in \1 and \4 in \3 may arise through the same mechanism"),
    (r"(.+?)の(.+)は、(.+)による制御を介しているのではないか",
     r"\2 in \1 may be mediated by regulation from \3"),
    (r"(.+?)の(.+)は、(.+)による制御の下流で生じ、(.+)の(.+)の一部を担っているのではないか",
     r"\2 in \1 may arise downstream of regulation by \3 and account for part of \5 in \4"),
    (r"(.+?)と(.+)の関係が、(.+)の(.+)と(.+)の(.+)に関わる可能性がある",
     r"The relationship between \1 and \2 may contribute to \4 in \3 and \6 in \5"),
    (r"(.+?)の欠失による(.+)の一部を、(.+)の枝が担っているのではないか",
     r"The branch involving \3 may mediate part of \2 caused by loss of \1"),
    (r"(.+?)の効果の一部を(.+)が仲介し、仲介していなければ別の受容体が代わるのではないか",
     r"\2 may mediate part of the effect of \1, with another receptor as a possible alternative"),
    (r"(.+?)が担う(.+)の働きを(.+)も分担し、(.+)を欠いたときに(.+)が代わりを務めているのではないか",
     r"\3 may share the role of \1 in \2 and compensate for the loss of \4"),
    (r"現時点では組にする根拠がない", "The available evidence does not support pairing these genes"),
    (r"二重KOを両方の単独KOと比較し、同じ表現型について各単独KOの効果の和からのずれを調べる",
     "Compare the double knockout with both single knockouts for departures from additive effects on the same phenotype"),
    (r"相互作用を選択的に損なう変異と単独KOを比較し、(.+)への影響を調べる",
     r"Compare a mutation that selectively disrupts the interaction with single knockouts for effects on \1"),
    (r"二重KOで(.+)単独KOより強まれば同じ仕組みへの寄与を支持し、同等なら2つは独立に(.+)に関わる",
     r"A stronger phenotype in the double knockout than in the \1 single knockout would support a shared mechanism. A similar phenotype would suggest independent contributions to \2"),
    (r"二重KOが下流側（(.+)）の単独KOと同じなら同じ経路を支持し、両方の単独KOから離れれば別の経路で(.+)に関わる",
     r"If the double knockout resembles the downstream \1 single knockout, that would support a shared pathway. A difference from both single knockouts would suggest separate pathways affecting \2"),
    (r"単独KOの結果と二重KOの結果を比較すると、両遺伝子が(.+)に及ぼす影響を検討できる",
     r"Compare the single and double knockouts to assess the effects of both genes on \1"),
    (r"二重KOで(.+)単独KOの表現型が弱まればこの枝の寄与を支持し、同等なら(.+)は必須ではなく、別の枝が代わる",
     r"A weaker phenotype in the double knockout than in the \1 single knockout would support this branch's contribution. A similar phenotype would suggest that another branch can compensate for \2"),
    (r"二重KOで(.+)単独KOの表現型が変わらなければ(.+)は必須ではなく別の受容体が代わり、弱まれば(.+)が仲介している",
     r"An unchanged phenotype relative to the \1 single knockout would suggest that another receptor can compensate for \2. A weaker phenotype would support mediation by \3"),
    (r"二重KOが(.+)単独KOより重ければ分担を支持し、同等なら(.+)は代わりを務めておらず、(.+)の(.+)は別の仕組みによる。その場合、同じ族の残りの遺伝子が次の候補になる",
     r"A more severe double knockout than the \1 single knockout would support a shared role. A similar phenotype would suggest that \2 does not compensate and that \4 in \3 arises through a separate mechanism. Other family members would then be candidates"),
    (r"不明。共有する注釈から制御の向きと符号は決まらない",
     "Unknown. Shared annotations do not establish the direction or sign of regulation"),
    (r"不明。記録された向きまたは符号が一つに定まらない",
     "Unknown. The recorded direction or sign is ambiguous"),
    (r"想定できない。向きと符号の記録がない", "Cannot infer. No direction or sign is recorded"),
    (r"(.+)。共通表現型（(.+)）の向きに基づく整合性は判定しない",
     r"\1. Consistency with the direction of the shared phenotype (\2) was not assessed"),
    (r"(.+)。単独KOが同じ向き（(.+)）に動く観察と整合する",
     r"\1. This is consistent with both single knockouts changing in the same direction (\2)"),
    (r"(.+)。単独KOは逆向きと予想され、どちらも(.+)である観察と整合しない。共通表現型はこの辺を介さない別の経路によるか、関係が単調でない可能性がある",
     r"\1. Opposite changes are expected in the single knockouts, which conflicts with observing \2 in both. The phenotype may arise through another pathway or the relationship may be non-monotonic"),
)
LINES = re.compile(r"<br\s*/?>", re.IGNORECASE)

EVIDENCE_PHRASES = (
    (r"ヒトのオルソログ、スコア、共引用を含まない", "human orthologs, score, no co-citation"),
    (r"ヒトのオルソログ", "human orthologs"),
    (r"スコア([+-]?[0-9]+(?:\.[0-9]+)?)、対応する陰性対照の第([0-9]+(?:\.[0-9]+)?)百分位",
     r"score \1; percentile \2 of matched negatives"),
    (r"スコア(?=[+-]?[0-9])", "score "),
    (r"CoExpressDBのz値", "CoExpressDB z"),
    (r"細胞種間の発現相関", "expression correlation across cell types"),
    (r"共通用語(1)件", r"\1 shared term"),
    (r"共通用語([0-9]+)件", r"\1 shared terms"),
    (r"ほかの構成遺伝子：\s*", "other member genes: "),
    (r"(上流|下流)側の([^は]+)は([^の]+)の([^、。；]+)", r"\1 \2 is \4 of \3"),
    (r"上流(?= )", "upstream"),
    (r"下流(?= )", "downstream"),
    (r"同じリガンド（([^）]+)）に対応する受容体", r"receptors for the same ligands (\1)"),
    (r"同じ受容体（([^）]+)）に対応するリガンド", r"ligands for the same receptors (\1)"),
    (r"リガンド", "ligand"),
    (r"受容体", "receptor"),
    (r"文献の共引用を含む", "includes literature co-citation"),
    (r"Ensemblのパラログ", "Ensembl paralogs"),
    (r"配列の一致率", "sequence identity "),
    (r"該当する文献注釈なし", "No relevant literature annotations"),
    (r"PMIDの記録なし", "no PMID recorded"),
    (r"年の記録なし", "year not recorded"),
    (r"（([0-9]{4})年）", r" (\1)"),
    (r"([→⊣])（([＋−])）", r"\1 (\2) "),
    (r"〔([^〕]+)〕", r" [\1]"),
    (r"(?<=[\w)])（", " ("),
    (r"。(?=\[PMID )", ". "),
    (r"。(?=\s*$)", "."),
    (r"。\s*", "; "),
    (r"、\s*", ", "),
    (r"；\s*", "; "),
)
EVIDENCE_CHARACTERS = str.maketrans("（）＋％", "()+%")


def translate_evidence(text):
    """Translate fixed evidence templates while preserving their captured values."""
    for pattern, replacement in EVIDENCE_PHRASES:
        text = re.sub(pattern, replacement, text)
    return text.translate(EVIDENCE_CHARACTERS)


def translate(text):
    text = text.replace("表現型に関する働き", "phenotype-related functions")
    text = text.replace("Ensemblのパラログ", "Ensembl paralogs")
    text = text.replace("並列。同じ出力に向かうと想定する。", "Parallel regulation is assumed to converge on the same output。")
    prefix = ""
    if text.startswith("制御構造とは整合しない点に注意。"):
        prefix = "This is inconsistent with the regulatory structure. "
        text = text.removeprefix("制御構造とは整合しない点に注意。")
    for pattern, replacement in PHRASES:
        if match := re.fullmatch(pattern, text.removesuffix("。")):
            return prefix + translate_evidence(match.expand(replacement)) + "."
    return prefix + translate_evidence(text)


def evidence(text, default_type=None):
    rows = []
    for line in LINES.split(text):
        if not line.strip():
            continue
        if default_type:
            kind, details = default_type, line
        else:
            kind, separator, details = line.partition(": ")
            if not separator:
                kind, details = "Other", line
            kind = {"文献で共に引用される": "Literature co-citation"}.get(kind, kind)
        rows.append({"type": kind, "text": translate_evidence(details)})
    return rows


def mgi_id(text):
    match = re.search(r"MGI:\d+", text)
    return match[0] if match else None


def build_cards(cards_path, mp_obo):
    terms = io_handler.parse_obo_file(mp_obo)
    groups = defaultdict(list)
    with gzip.open(cards_path, "rt", encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source, delimiter="\t")
        has_strengths = "relation_strengths" in (reader.fieldnames or ())
        for row in reader:
            term = row["mp_term_id"]
            linking = evidence(row["2つを結ぶ根拠"])
            relation_types = {item["type"] for item in linking}
            segments = {}
            for segment in LINES.split(row["仮説想起"]):
                label, _, content = segment.partition("：")
                if label in SEGMENTS:
                    segments[SEGMENTS[label]] = translate(content)
            hypothesis = segments.pop("hypothesis", "")
            prediction = segments.pop("prediction", "")
            if not hypothesis and not segments and not prediction:
                hypothesis = translate(row["仮説想起"])
            card = {
                "card_id": row["card_id"],
                "mp_term_id": term,
                "mp_term_name": terms.get(term, {}).get("name") or row["共通表現型"] or term,
                "unknown_gene": row["gap"],
                "unknown_mgi": mgi_id(row["未知"]),
                "known_gene": row["known"],
                "known_mgi": mgi_id(row["既知"]),
                "organ_ids": [value for value in row["organ_ids"].split("|") if value],
                "top_relation": row["top_relation"],
                "relation_count": len(relation_types.intersection(RELATION_ORDER)),
                "structure": translate_evidence(LABELS.get(row["structure"], row["structure"])),
                "structure_type": LABELS.get(row["structure_type"], row["structure_type"]),
                "consistency": LABELS.get(row["consistency"], row["consistency"]),
                "known_evidence": evidence(row["既知の根拠"], "Literature annotation"),
                "linking_evidence": linking,
                "regulatory_structure": translate(row["制御構造"]),
                "hypothesis": hypothesis,
                "prediction": prediction,
                "hypothesis_context": segments,
            }
            if has_strengths:
                strengths = json.loads(row["relation_strengths"])
                for item in linking:
                    if item["type"] in strengths:
                        values = strengths[item["type"]]
                        item.update(strength=values["strength"], raw=values["raw"])
                card["evidence_strength"] = round(sum(
                    strengths[kind]["strength"] for kind in RELATION_ORDER
                    if kind in relation_types and kind in strengths
                ), 4)
            groups[term].append(card)
    priority = {relation: index for index, relation in enumerate(RELATION_ORDER)}
    for cards in groups.values():
        if has_strengths:
            cards.sort(key=lambda card: (
                -card["relation_count"], -card["evidence_strength"],
                priority.get(card["top_relation"], len(priority)), card["card_id"],
            ))
        else:
            cards.sort(key=lambda card: (-card["relation_count"], priority.get(card["top_relation"], len(priority))))
        for rank, card in enumerate(cards, 1):
            yield dict(card, rank_within_term=rank)


