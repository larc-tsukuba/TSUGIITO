"""Convert precomputed hypothesis cards to ranked JSONL records."""

import csv
import gzip
import json
import re
from collections import defaultdict
from pathlib import Path

from . import io_handler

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


DIRECTED_EDGE = re.compile(r"(\S+?)\s*([→⊣])\s*\(([+−])\)\s*(\S+)")
KNOWN_TERMS_SHOWN = 3


def known_terms(card):
    """Literature-annotated phenotypes of the literature gene, as listed in its known evidence."""
    names = [segment.split(". [PMID")[0] for item in card.get("known_evidence", [])
             for segment in item["text"].split("; ") if ". [PMID" in segment]
    names = list(dict.fromkeys(names))[:KNOWN_TERMS_SHOWN]
    if len(names) <= 1:
        return names[0] if names else ""
    return ", ".join(names[:-1]) + " and " + names[-1]


def directed_hypothesis(card):
    """Hypothesis for a card whose relation has a single direction and sign, written to explain the finding in the
    underexplored gene: the loss of that gene is followed through the signed relation to the literature gene,
    whose knockout phenotype is known. Returns None when the card has no single directed, signed relation."""
    match = DIRECTED_EDGE.fullmatch(card.get("structure", "").strip())
    if card.get("structure_type") not in ("Activation", "Inhibition") or not match:
        return None
    source, arrow, _, target = match.groups()
    u, k, phenotype = card["unknown_gene"], card["known_gene"], card["mp_term_name"]
    if {source, target} != {u, k}:
        return None
    seen = known_terms(card) or phenotype
    finding = "the same finding" if seen == phenotype else phenotype
    # the audited mechanism (directed-card audit) replaces "activates"/"inhibits" where the papers show something
    # more specific, such as transcription, stabilisation, relocalisation or degradation
    mechanism = card.get("mechanism")
    if arrow == "→" and source == u:
        opening = (f"{mechanism}. Loss of {u} may weaken this effect on {k}." if mechanism
                   else f"Loss of {u} may reduce its activation of {k}.")
        return f"{opening} Because {k} knockout mice show {seen}, this could explain {finding} in {u} knockout mice."
    if arrow == "→":
        opening = mechanism or f"{k} activates {u}"
        return (f"{opening}, and {k} knockout mice show {seen}. Loss of {u} may remove the part of the "
                f"action of {k} that passes through {u}, which could explain {finding} in {u} knockout mice.")
    if mechanism:
        lead = (f"{mechanism}. Loss of {u} may lift this effect and so increase {k}" if source == u
                else f"{mechanism}, so loss of {k} would increase {u}, whereas loss of {u} removes it")
    else:
        lead = (f"Loss of {u} may release its inhibition of {k} and so increase the activity of {k}" if source == u
                else f"{k} inhibits {u}, so loss of {k} would increase the activity of {u}, whereas loss of {u} removes it")
    if card.get("consistency") == "Inconsistent":
        return (f"{lead}, which would be expected to give the opposite of the {k} knockout phenotype ({seen}). "
                f"Because {u} knockout mice show {phenotype} as well, the finding may arise through another pathway.")
    active = k if source == u else u
    return (f"{lead}. Because {k} knockout mice also show {seen}, too much as well as too little activity of "
            f"{active} may disturb this trait, which could explain {finding} in {u} knockout mice.")


def _shared_partners(card, kind):
    """Receptors (for shared-receptor ligands) or ligands (for shared-ligand receptors) named in the evidence."""
    for item in card.get("linking_evidence", []):
        if item["type"] == kind and (match := re.search(r"same (?:receptors|ligands) \(([^)]+)\)", item["text"])):
            return match[1]
    return None


def undirected_hypothesis(card):
    """Hypothesis for a card whose relation has no single direction, rewritten from the translated symmetric template
    so that it explains the finding in the underexplored gene: the two genes share an element, the literature gene's
    knockout phenotype is known, and the finding follows if loss of the underexplored gene disturbs the same element.
    For a protein family with parallel structure, the finding is read as the literature gene, still present, not
    fully taking over the role of the underexplored gene. Returns None when no template applies."""
    u, k, phenotype = card["unknown_gene"], card["known_gene"], card["mp_term_name"]
    text = card.get("hypothesis", "")
    seen = known_terms(card) or phenotype
    known = f"{k} knockout mice show {seen}"
    end = f"this could explain {phenotype} in {u} knockout mice."
    names = rf"(?:{re.escape(u)} and {re.escape(k)}|{re.escape(k)} and {re.escape(u)})"
    if match := re.fullmatch(rf"{names} both take part in (.+), so they may act together in .+\.", text):
        return f"{u} and {k} both take part in {match[1]}, and {known}. If loss of {u} also disturbs this pathway, {end}"
    if match := re.fullmatch(rf"{names} share (.+), so they may act together in .+\.", text):
        return f"{u} and {k} share {match[1]}, and {known}. If loss of {u} removes the same activity, {end}"
    if match := re.fullmatch(rf"{names} are both (.+), so they may act together in .+\.", text):
        return f"{u} and {k} are both {match[1]}, and {known}. If {u} acts as {k} does in this trait, {end}"
    if match := re.fullmatch(rf"{names} (belong to the same family \(.+\)|are paralogs), so they may have overlapping roles in .+\.",
                             text):
        return f"{u} and {k} {match[1]}, and {known}. If {u} has a role like that of {k} in this trait, {end}"
    if match := re.fullmatch(rf"{names} are receptors for the same ligands \((.+)\), so they may act through the same signal in .+\.",
                             text):
        return (f"{u} and {k} are receptors for the same ligands ({match[1]}), and {known}. If loss of {u} reduces the "
                f"response to these ligands, {end}")
    if re.fullmatch(rf"{re.escape(u)} may share the role of {re.escape(k)} in .+ and compensate for the loss of "
                    rf"{re.escape(k)}\.", text):
        family = next((item["text"].split(";")[0].strip() for item in card.get("linking_evidence", [])
                       if item["type"] == "Protein family"), "")
        relation = ("are paralogs" if not family or family.startswith("Ensembl paralogs")
                    else f"belong to the same family ({family})")
        return (f"{u} and {k} {relation}, and {known}. {u} knockout mice show {phenotype} although {k} is still "
                f"present, so {k} does not fully take over this role. If the two genes share the role, the double "
                f"knockout should be more severe than either single knockout.")
    if re.fullmatch(rf"The interaction between the {names} proteins may contribute to .+\.", text):
        return f"The {u} and {k} proteins interact, and {known}. If loss of {u} disrupts this interaction, {end}"
    if re.fullmatch(rf"{re.escape(u)} may mediate part of the effect of {re.escape(k)}, with another receptor as a "
                    r"possible alternative\.", text):
        if card.get("top_relation") == "Shared receptor" and (receptors := _shared_partners(card, "Shared receptor")):
            return (f"{u} and {k} are ligands of the same receptors ({receptors}), and {known}. If loss of {u} reduces "
                    f"signalling through these receptors, {end}")
        if card.get("top_relation") == "Shared ligand" and (ligands := _shared_partners(card, "Shared ligand")):
            return (f"{u} and {k} are receptors for the same ligands ({ligands}), and {known}. If loss of {u} reduces "
                    f"the response to these ligands, {end}")
    return None


COMPARE = "Compare wild type, both single knockouts and the double knockout for {p}, at the same age and sex."
NOT_INFORMATIVE = "If a single knockout already reaches the limit of the measurement, the comparison cannot decide."


def double_knockout_reading(card):
    """How a double knockout would be read, for the relation types that imply a specific reading (DKO_DESIGN in the
    web page). Outcomes are stated as consistent or not with one simple model, never as proof of a pathway layout,
    and the case the comparison cannot decide is named. Returns None for other relation types."""
    u, k, p = card["unknown_gene"], card["known_gene"], card["mp_term_name"]
    top = card.get("top_relation")
    compare = COMPARE.format(p=p)
    if top in DIRECTED:
        match = DIRECTED_EDGE.fullmatch(card.get("structure", "").strip())
        down = match[4] if match and {match[1], match[4]} == {u, k} else None
        model = (f"a simple model in which {match[1]} acts through {down}" if down
                 else "a simple model in which the two genes act in one pathway")
        like = f"the {down} single knockout" if down else "one of the single knockouts"
        conflict = (f" The shared phenotype already conflicts with this model, so a double knockout unlike {like} "
                    f"would favour another pathway." if card.get("consistency") == "Inconsistent" else "")
        return (f"{compare} A double knockout like {like} is consistent with {model}. A more severe phenotype suggests "
                f"additional routes, and a milder one (suppression) is not explained by this model.{conflict} "
                f"{NOT_INFORMATIVE}")
    if top == "Protein family":
        return (f"{compare} A double knockout more severe than expected from adding the two single-knockout effects is "
                f"consistent with a shared role; a roughly additive change suggests separate contributions. A milder "
                f"double knockout (suppression), or single knockouts that change the trait in opposite directions, "
                f"is not covered by this reading. {NOT_INFORMATIVE}")
    if top in ("Shared receptor", "Shared ligand"):
        partner = "receptors" if top == "Shared receptor" else "ligands"
        return (f"{compare} A double knockout more severe than either single knockout is consistent with both genes "
                f"acting in parallel through the shared {partner}; a phenotype like one single knockout is also consistent "
                f"with only that gene acting through them, or with a trait already at its limit. A milder double knockout (suppression) is not covered by "
                f"this reading. {NOT_INFORMATIVE}")
    if top == "Physical interaction":
        return (f"Compare a mutation that selectively disrupts the {u}–{k} interaction with wild type and the {u} "
                f"single knockout for {p}. A similar phenotype is consistent with the interaction mediating the finding, "
                f"provided the mutation disrupts the interaction and spares other functions of {u}; a weaker one "
                f"suggests that {u} also acts through other functions.")
    return None


def with_directed_hypothesis(card):
    """The card with its hypothesis written to explain the finding in the underexplored gene, when a rule applies
    (through the signed relation for directed cards, through the shared element otherwise), and with the
    double-knockout reading of its relation type."""
    # both fields are recomputed from the structured fields for every card, so any pipeline gives the same text
    text = directed_hypothesis(card) or structured_hypothesis(card)
    reading = double_knockout_reading(card) or GENERIC_PREDICTION
    return dict(card, hypothesis=text, prediction=reading)


DIRECTED_MIDDLE_STRENGTH = 0.5  # directed relations carry the middle within-type strength (S1 Text, section 9)
GENERIC_PREDICTION = ("Compare the double knockout with both single knockouts for departures from additive effects "
                      "on the same phenotype.")


def _first_item(card, kind):
    """The first named element of one relation type in the linking evidence (text before ';')."""
    for item in card.get("linking_evidence", []):
        if item["type"] == kind:
            return item["text"].split(";")[0].strip()
    return ""


# relation types that name an element a hypothesis can reason from, in the order used to choose the basis
HYPOTHESIS_BASIS = ("Direct relation", "Ligand–receptor", "Shared ligand", "Shared receptor", "Protein family",
                    "Shared GO-MF", "Shared pathway", "Physical interaction")


def structured_hypothesis(card):
    """Hypothesis of a card without a single directed, signed relation, computed from the card's structured fields
    only (relation types present, their first named element, the literature gene's known phenotypes), so that the
    same card always receives the same text whatever pipeline produced it. The basis is the first relation type of
    HYPOTHESIS_BASIS present on the card; a card linked only by the functional network gets no hypothesis ("")."""
    u, k, phenotype = card["unknown_gene"], card["known_gene"], card["mp_term_name"]
    present = {item["type"] for item in card.get("linking_evidence", [])}
    # the top relation is the basis when it names an element, so the hypothesis and the experimental reading rest
    # on the same relation; otherwise the first type of HYPOTHESIS_BASIS present on the card
    top = card.get("top_relation")
    basis = top if top in HYPOTHESIS_BASIS and top in present else next(
        (kind for kind in HYPOTHESIS_BASIS if kind in present), None)
    if basis is None:
        return ""
    known = f"{k} knockout mice show {known_terms(card) or phenotype}"
    end = f"this could explain {phenotype} in {u} knockout mice."
    element = _first_item(card, basis)
    if basis in DIRECTED:
        return (f"A regulation between {u} and {k} is recorded, but its direction or sign is not resolved, and "
                f"{known}. If loss of {u} disturbs this regulation, {end}")
    if basis in ("Shared ligand", "Shared receptor"):
        partners = _shared_partners(card, basis) or element
        if basis == "Shared receptor":
            return (f"{u} and {k} are ligands of the same receptors ({partners}), and {known}. If loss of {u} "
                    f"reduces signalling through these receptors, {end}")
        return (f"{u} and {k} are receptors for the same ligands ({partners}), and {known}. If loss of {u} reduces "
                f"the response to these ligands, {end}")
    if basis == "Protein family":
        relation = ("are paralogs" if not element or element.startswith("Ensembl paralogs")
                    else f"belong to the same family ({element})")
        if card.get("structure_type") == "Parallel":
            return (f"{u} and {k} {relation}, and {known}. {u} knockout mice show {phenotype} although {k} is still "
                    f"present, so {k} does not fully take over this role. If the two genes share the role, the double "
                    f"knockout should be more severe than either single knockout.")
        return f"{u} and {k} {relation}, and {known}. If {u} has a role like that of {k} in this trait, {end}"
    if basis == "Shared GO-MF":
        return f"{u} and {k} share {element}, and {known}. If loss of {u} removes the same activity, {end}"
    if basis == "Shared pathway":
        return (f"{u} and {k} both take part in {element}, and {known}. If loss of {u} also disturbs this pathway, "
                f"{end}")
    return f"The {u} and {k} proteins interact, and {known}. If loss of {u} disrupts this interaction, {end}"


def shared_element_hypothesis(card):
    """Hypothesis from the top relation of a card without a directed relation, in the same form as
    undirected_hypothesis; empty for a card whose top relation is the functional network."""
    u, k, phenotype = card["unknown_gene"], card["known_gene"], card["mp_term_name"]
    known = f"{k} knockout mice show {known_terms(card) or phenotype}"
    end = f"this could explain {phenotype} in {u} knockout mice."
    top = card.get("top_relation")
    if top == "Shared GO-MF":
        return f"{u} and {k} share {_first_item(card, top)}, and {known}. If loss of {u} removes the same activity, {end}"
    if top == "Shared pathway":
        return (f"{u} and {k} both take part in {_first_item(card, top)}, and {known}. If loss of {u} also disturbs "
                f"this pathway, {end}")
    if top == "Protein family":
        return (f"{u} and {k} belong to the same family ({_first_item(card, top)}), and {known}. If {u} has a role "
                f"like that of {k} in this trait, {end}")
    if top == "Physical interaction":
        return f"The {u} and {k} proteins interact, and {known}. If loss of {u} disrupts this interaction, {end}"
    return ""


def apply_directed_audit(cards, audit_path):
    """Apply the directed-card audit (notes/directed_audit.json): each audited card gets an `audit` record shown on
    the page; a corrected relation label replaces the database label; an audited mechanism sentence is used in the
    hypothesis; and where the cited papers do not support a directed reading, the directed relation is removed, so
    the card is ranked, worded and read as an undirected card."""
    records = json.loads(Path(audit_path).read_text(encoding="utf-8"))
    by_card = {card_id: record for record in records for card_id in record["cards"]}
    known_ids = {card["card_id"] for card in cards}
    if missing := sorted(set(by_card) - known_ids):
        raise ValueError(f"Audited cards not in the release: {', '.join(missing[:5])}")
    audited = []
    for card in cards:
        record = by_card.get(card["card_id"])
        if record is None:
            audited.append(card)
            continue
        card = dict(card, audit={key: record[key] for key in ("verdict", "directed_reading", "note", "pmids")},
                    linking_evidence=[dict(item) for item in card["linking_evidence"]])
        if record["label"]:
            for item in card["linking_evidence"]:
                if item["type"] in DIRECTED:
                    item["text"] = record["label"]
        if record["directed_reading"]:
            if record["mechanism"]:
                card["mechanism"] = record["mechanism"]
        else:
            removed = [item for item in card["linking_evidence"] if item["type"] in DIRECTED]
            linking = [item for item in card["linking_evidence"] if item["type"] not in DIRECTED]
            present = {item["type"] for item in linking}
            card.update(
                linking_evidence=linking,
                relation_count=card["relation_count"] - len({item["type"] for item in removed}),
                evidence_strength=round(card.get("evidence_strength", 0.0)
                                        - DIRECTED_MIDDLE_STRENGTH * len({item["type"] for item in removed}), 4),
                top_relation=next((kind for kind in RELATION_ORDER if kind in present), card["top_relation"]),
                structure="Unknown", structure_type="Unknown", consistency="Not assessed",
                regulatory_structure=("Unknown. The direction recorded in the database is not supported by the "
                                      "cited papers (directed-card audit)."),
                prediction=GENERIC_PREDICTION,
            )
            card["hypothesis"] = structured_hypothesis(card)
        audited.append(card)
    return audited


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
            groups[term].append(with_directed_hypothesis(card))
    for cards in groups.values():
        for card in rank_cards(cards):
            yield card


DIRECTED = ("Direct relation", "Ligand–receptor")


def rank_key(card):
    """Release ranking: more relation types first; with the same number, cards that carry a directed relation
    (a signed direct relation or a ligand–receptor relation) first; then evidence strength, the sum over types of
    the pair's percentile among all cards carrying the type; then the top relation's place in RELATION_ORDER and
    the card id. Directed relations have no graded value, so they would otherwise all share the middle percentile
    and fall below stronger but less specific relations."""
    priority = {relation: index for index, relation in enumerate(RELATION_ORDER)}
    types = {e["type"] for e in card.get("linking_evidence", [])}
    directed = 0 if types.intersection(DIRECTED) else 1
    return (-card["relation_count"], directed, -card.get("evidence_strength", 0.0),
            priority.get(card.get("top_relation"), len(priority)), card["card_id"])


def rank_cards(cards):
    """Cards of one MP term in release order, each with its rank_within_term."""
    return [dict(card, rank_within_term=rank) for rank, card in enumerate(sorted(cards, key=rank_key), 1)]


def write_hypotheses_to_stdout(cards_path, mp_obo):
    for card in build_cards(cards_path, mp_obo):
        print(json.dumps(card, ensure_ascii=False))


MP_ROOT = "MP:0000001"


def phenotype_levels(terms, term_ids):
    """For each MP term, the top-level (children of the root) and intermediate (children of a top-level term)
    ancestors, so the web page can offer three resolutions of phenotype selection; "parent" maps each
    intermediate term to the top-level term it is listed under."""
    top = {t for t, f in terms.items() if MP_ROOT in f.get("is_a", [])}
    middle = {t for t, f in terms.items() if any(parent in top for parent in f.get("is_a", []))}
    cache = {}

    def ancestors(term):
        if term not in cache:
            lineage = {term}
            for parent in terms.get(term, {}).get("is_a", []):
                if parent in terms:
                    lineage |= ancestors(parent)
            cache[term] = lineage
        return cache[term]

    levels = {}
    for term in sorted(term_ids):
        lineage = ancestors(term)
        levels[term] = {"top": sorted(top & lineage), "mid": sorted(middle & lineage)}
    used = {x for entry in levels.values() for key in ("top", "mid") for x in entry[key]}
    names = {t: terms[t].get("name", t) for t in sorted(used)}
    # The organ system an intermediate term is listed under: its first (lowest MP id) top-level ancestor,
    # the same rule the cards use for their phenotype pictogram (organ_ids[0]).
    parent = {m: sorted(top & ancestors(m))[0] for m in sorted(used) if m in middle and top & ancestors(m)}
    return {"levels": levels, "names": names, "parent": parent}


RELATION_GRADES = ("specific", "class", "none")
RELATION_FIELDS = ("grade", "shared_element", "k_sentence", "u_sentence", "shared_sentence", "k_quote", "u_quote",
                   "uniprot_release", "protocol", "writer", "written", "class_type")
# sub-grades of `class`: the shared element is a kind of molecule or a broad process (empty for other grades)
CLASS_TYPES = ("molecule", "process")


def read_accessions(path):
    """UniProt accession and source species per (gene symbol, MGI id) from a TSV with the columns
    gene, mgi, accession and source_species (the function-text table of the relation-writing step)."""
    opener = gzip.open if str(path).endswith(".gz") else open
    csv.field_size_limit(1 << 30)
    with opener(path, "rt", encoding="utf-8", newline="") as handle:
        return {(row["gene"], row["mgi"]): (row["accession"], row["source_species"])
                for row in csv.DictReader(handle, delimiter="\t") if row["accession"]}


def attach_relations(cards, relations_path, accessions=None):
    """Attach the stored relation statement of each card (one JSONL record per card_id, written under the
    relation-writing protocol) as card["relation"]; every card must have exactly one statement."""
    relations = {}
    for record in io_handler.read_jsonl(relations_path):
        if record["card_id"] in relations:
            raise ValueError(f"Duplicate relation statement: {record['card_id']}")
        if record.get("grade") not in RELATION_GRADES:
            raise ValueError(f"Invalid relation grade for {record['card_id']}: {record.get('grade')}")
        if "class_type" in record and record["class_type"] not in (
                CLASS_TYPES if record["grade"] == "class" else ("",)):
            raise ValueError(f"Invalid class type for {record['card_id']}: {record['class_type']}")
        relations[record["card_id"]] = record
    ids = {card["card_id"] for card in cards}
    if missing := sorted(ids - relations.keys()):
        raise ValueError(f"Cards without a relation statement: {', '.join(missing[:5])}")
    if extra := sorted(relations.keys() - ids):
        raise ValueError(f"Relation statements for unknown cards: {', '.join(extra[:5])}")
    for card in cards:
        record = relations[card["card_id"]]
        relation = {key: record.get(key, "") for key in RELATION_FIELDS}
        sources = []
        for role in ("unknown", "known"):
            accession = (accessions or {}).get((card[f"{role}_gene"], card.get(f"{role}_mgi", "")))
            if accession:
                sources.append({"gene": card[f"{role}_gene"], "accession": accession[0], "species": accession[1]})
        relation["sources"] = sources
        card["relation"] = relation
    return cards


def write_hypothesis_assets(cards_path, output_dir, mp_obo, relations_path=None, accessions_path=None,
                            audit_path=None):
    groups = defaultdict(list)
    cards = list(io_handler.read_jsonl(cards_path))
    if audit_path is not None:
        cards = apply_directed_audit(cards, audit_path)
    cards = [with_directed_hypothesis(card) for card in cards]
    if relations_path is not None:
        accessions = read_accessions(accessions_path) if accessions_path is not None else None
        attach_relations(cards, relations_path, accessions)
    for card in cards:
        term = card["mp_term_id"]
        if not re.fullmatch(r"MP:\d{7}", term):
            raise ValueError(f"Invalid hypothesis MP term ID: {term}")
        groups[term].append(card)

    data_dir = Path(output_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    release = []
    for term, cards in sorted(groups.items()):
        # ranks are recomputed with the release rule, so stored ranks from older builds cannot disagree with it
        release.extend(rank_cards(cards))
    # the web page loads every card at once and builds its phenotype index from them
    (data_dir / "cards.json").write_text(json.dumps(release, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    terms = io_handler.parse_obo_file(mp_obo)
    (data_dir / "hypothesis_levels.json").write_text(
        json.dumps(phenotype_levels(terms, groups.keys()), ensure_ascii=False) + "\n", encoding="utf-8"
    )
