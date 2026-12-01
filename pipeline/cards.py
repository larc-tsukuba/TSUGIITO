"""Construct card rows and format the known-side evidence."""

import re
from functools import cache

from relations import SIGNS, TYPES
from tables import obo, pair_key

FIELDS = (
    "共通表現型",
    "未知",
    "既知",
    "既知の根拠",
    "2つを結ぶ根拠",
    "制御構造",
    "仮説想起",
)
KIND = dict(
    zip(
        TYPES[:9],
        ("direct", "path", "lr", "lr", "lr", "family", "process", "process", "process"),
        strict=True,
    )
)
KIND.update({"Functional network": "functional", "Physical interaction": "physical"})
PUNCTUATION = str.maketrans(
    {
        "。": ". ",
        "、": ", ",
        "，": ", ",
        "；": "; ",
        "：": ": ",
        "（": " (",
        "）": ")",
        "〔": " [",
        "〕": "]",
        "％": "%",
        "＋": "+",
        "−": "-",
        "→": " -> ",
        "／": "/",
        "　": " ",
    }
)


def term_level_known_evidence(ctx, path):
    """evoke.known_evidence restricted to annotations for T or a descendant of T, ordered by closeness to T.
    Annotations are listed with T itself first, then by the number of is_a steps up to T, ties broken by the more
    specific term (more steps from the MP root), then by paper count (more first); within an annotation the papers
    are listed newest first. No cap: the card carries every qualifying annotation. The hypothesis sentence names
    the three closest annotations."""
    ontology = obo(path)
    alias = ctx["aliases"]

    @cache
    def parents(term):
        return tuple(
            alias.get(p, p)
            for p in ontology.get(alias.get(term, term), {}).get("is_a", ())
        )

    @cache
    def steps_up(term):
        """Shortest number of is_a steps from term to each of its ancestors (itself: 0)."""
        term = alias.get(term, term)
        dist, frontier = {term: 0}, [term]
        while frontier:
            nxt = []
            for t in frontier:
                for p in parents(t):
                    if p not in dist:
                        dist[p] = dist[t] + 1
                        nxt.append(p)
            frontier = nxt
        return dist

    def known_evidence(x, y, term, ctx):
        x, y = (ctx["canonical"].get(g, g) for g in (x, y))
        annotations = ctx["literature"].get(y, {})
        excluded = ctx["double"].get(pair_key(x, y), set())
        years = ctx["years"]
        term = alias.get(term, term)
        matched = {}
        for annotation, refs in annotations.items():
            distance = steps_up(annotation).get(term)
            if distance is not None and (independent := refs - excluded):
                matched[annotation] = (
                    distance,
                    sorted(independent, key=lambda p: (-years.get(p, 0), -int(p))),
                )

        def depth(t):
            return steps_up(t).get("MP:0000001", 0)

        ordered = sorted(
            matched,
            key=lambda t: (
                matched[t][0],
                -depth(t),
                -len(matched[t][1]),
                ctx["mp_names"].get(t, t),
                t,
            ),
        )
        names, parts = [], []
        for annotation in ordered:
            name = ctx["mp_names"].get(annotation, annotation)
            names.append(name)
            links = "、".join(
                f"[PMID {p}](https://pubmed.ncbi.nlm.nih.gov/{p}/)"
                + (f"（{years[p]}年）" if p in years else "（年の記録なし）")
                for p in matched[annotation][1]
            )
            parts.append(f"{name}。{links}")
        return "；".join(parts) if parts else "該当する文献注釈なし", names[:3]

    return known_evidence


def has_direction(phenotype, limits):
    if re.search(r"[ぁ-ゖァ-ヿ㐀-鿿]", phenotype):
        return any(word in phenotype for word in limits["direction_words_ja"])
    words = "|".join(limits["direction_words_en"])
    prefixes = "|".join(limits["direction_prefixes_en"])
    return bool(
        re.search(rf"\b(?:{words})\b|\b(?:{prefixes})(?=-?[a-z])", phenotype, re.I)
    )


def structure(top, phenotype, limits):
    if not top:
        return "想定できない", "想定できない", "判定しない", "向きと符号の記録がない。"
    label, edges = top["type"], top["edges"]
    if label in TYPES[:3]:
        if len(edges) != 1:
            return (
                "不明",
                "不明",
                "判定しない",
                "記録された向きまたは符号が一つに定まらない。",
            )
        a, b, sign = edges[0]
        value = f"{a}{'→' if sign == 1 else '⊣'}（{SIGNS[sign]}）{b}"
        category = "活性化" if sign == 1 else "抑制"
    elif label in TYPES[3:6]:
        sign, value, category = 1, "並列", "並列"
    else:
        return (
            "不明",
            "不明",
            "判定しない",
            "共有する注釈から制御の向きと符号は決まらない。",
        )
    prefix = "同じ出力に向かうと想定する。" if category == "並列" else ""
    if not has_direction(phenotype, limits):
        state = "判定しない"
        note = f"共通表現型（{phenotype}）の向きに基づく整合性は判定しない。"
    elif sign == 1:
        state = "整合"
        note = f"単独KOが同じ向き（{phenotype}）に動く観察と整合する。"
    else:
        state = "不整合"
        note = (
            f"単独KOは逆向きと予想され、どちらも{phenotype}である観察と整合しない。"
            "共通表現型はこの辺を介さない別の経路によるか、関係が単調でない可能性がある。"
        )
    return value, category, state, prefix + note


def hypothesis(x, y, phenotype, known_terms, top, consistency, ctx):
    templates = ctx["templates"]
    if not top:
        return templates["none"]["hypothesis"]
    known = "、".join(known_terms)
    values = {
        "X": x,
        "Y": y,
        "T": phenotype,
        "K": known or "表現型に関する働き",
        "関係の記述": top["name"],
        "族の名前": top["name"],
        "過程の名前": top["name"],
    }
    template = templates[KIND[top["type"]]]
    label = top["type"]
    if label in {"Direct relation", "Ligand–receptor"}:
        directed = templates["directed"]
        if len(top["edges"]) == 1:
            u, d, sign = top["edges"][0]
            x_is_upstream = ctx["canonical"].get(x, x) == u
            template = {
                "relation": templates[
                    "direct" if label == "Direct relation" else "ligand_receptor"
                ]["relation"],
                "hypothesis": directed[
                    "hypothesis_x_upstream"
                    if x_is_upstream
                    else "hypothesis_y_upstream"
                ],
                "prediction": directed["prediction"],
            }
            values.update(U=u, D=d, 符号=SIGNS[sign])
        else:
            template = directed["unresolved"]
    pattern = r"関係の記述|族の名前|過程の名前|(?<=（)符号(?=）)|[XYTUD]|K(?!O)"

    def fill(field):
        return re.sub(pattern, lambda match: values[match[0]], template[field]) + "。"

    first = (
        f"{y}には{known}の文献注釈がある。"
        if known
        else f"{y}の対象領域に該当する文献注釈が見つからなかった。"
    )
    warning = "制御構造とは整合しない点に注意。" if consistency == "不整合" else ""
    return "<br>".join(
        (
            f"既知：{first}",
            f"関係：{fill('relation')}",
            f"未知：{x}のKOで{phenotype}が記録されている。",
            f"仮説：{warning}{fill('hypothesis')}",
            f"予測：{fill('prediction')}",
        )
    )


def evoke(X, Y, T, ctx, known_evidence, relations):
    """Build a card for ordered mouse gene symbols and (MP ID, display name)."""
    term, phenotype = T
    evidence, known_terms = known_evidence(X, Y, term, ctx)
    top = next((r for r in relations if r["gate"]), None)
    structure_value, structure_type, consistency, note = structure(
        top, phenotype, ctx["limits"]
    )
    regulatory = f"{structure_value}。{note}"

    def gene_link(gene):
        return (
            f"[{gene}](https://www.mousephenotype.org/data/genes/{ctx['genes'][gene]})"
        )

    return {
        "共通表現型": phenotype,
        "未知": gene_link(X),
        "既知": gene_link(Y),
        "既知の根拠": evidence,
        "2つを結ぶ根拠": "<br>".join(f"{r['type']}: {r['text']}" for r in relations)
        or "なし",
        "制御構造": regulatory,
        "仮説想起": hypothesis(X, Y, phenotype, known_terms, top, consistency, ctx),
        "relations": relations,
        "top_relation": top["type"] if top else "None",
        "structure": structure_value,
        "structure_type": structure_type,
        "consistency": consistency,
    }
