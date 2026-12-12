"""Construct card rows and format the known-side evidence."""

from functools import cache

from relations import DIRECTED_TYPES, PARALLEL_TYPES, SIGNS
from tables import obo, pair_key

FIELDS = (
    "共通表現型",
    "未知",
    "既知",
    "既知の根拠",
    "2つを結ぶ根拠",
)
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
        "→": " → ",
        "⊣": " ⊣ ",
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


def structure(top):
    """The single signed edge of a card's top relation and its category, both as recorded.

    No reading of the edge against the shared phenotype is produced: the card reports the relation and leaves
    its interpretation to the reader.
    """
    if not top:
        return "想定できない", "想定できない"
    label, edges = top["type"], top["edges"]
    if label in DIRECTED_TYPES:
        if len(edges) != 1:
            return "不明", "不明"
        a, b, sign = edges[0]
        return f"{a}{'→' if sign == 1 else '⊣'}（{SIGNS[sign]}）{b}", "活性化" if sign == 1 else "抑制"
    if label in PARALLEL_TYPES:
        return "並列", "並列"
    return "不明", "不明"


def evoke(X, Y, T, ctx, known_evidence, relations):
    """Build a card for ordered mouse gene symbols and (MP ID, display name)."""
    term, phenotype = T
    evidence, _ = known_evidence(X, Y, term, ctx)
    top = next((r for r in relations if r["gate"]), None)
    structure_value, structure_type = structure(top)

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
        "relations": relations,
        "top_relation": top["type"] if top else "None",
        "structure": structure_value,
        "structure_type": structure_type,
    }
