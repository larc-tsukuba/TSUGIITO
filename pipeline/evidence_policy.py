"""Apply one display rule after all manual evidence corrections and before splitting the page."""
from collections import defaultdict
import json

from tsugiito.hypothesis_builder import RELATION_ORDER, display_group, rank_cards, release_folds
from supportive import pair, annotations


def eligible(card):
    """Keep unscored context out of the ranking, including its tie breaker."""
    scored_types = {key[0] for key in release_folds()}
    links, extra = [], []
    for row in card["linking_evidence"]:
        item = {k: v for k, v in row.items() if k not in ("weight", "counted")}
        if item["type"] == "Shared pathway":
            extra.append(item)
        else:
            links.append(item)
    updated = dict(card, linking_evidence=links)
    group = display_group(updated)
    if group is None:
        return None
    updated.pop("family_tab", None)
    if group == "family":
        updated["family_tab"] = True
    kinds = {item["type"] for item in links} & scored_types
    if updated.get("top_relation") not in kinds:
        updated["top_relation"] = next(kind for kind in RELATION_ORDER if kind in kinds)
    updated["relation_count"] = len(kinds)
    if extra:
        updated["supportive_evidence"] = extra
    return updated


def prepare_sets(sets, data, supplemental=None):
    result = {}
    for name, cards in sets.items():
        by_term = defaultdict(list)
        for card in cards:
            revised = eligible(card)
            if revised is not None:
                by_term[revised["mp_term_id"]].append(revised)
        result[name] = [c for term in sorted(by_term) for c in rank_cards(by_term[term])]
    wanted = {pair(c) for rows in result.values() for c in rows}
    if supplemental is None:
        supplemental = annotations(data, wanted)
    for cards in result.values():
        for card in cards:
            items = supplemental.get(pair(card), [])
            if items:
                card.setdefault("supportive_evidence", []).extend(items)
    return result


def write_sets(sets, web):
    for name, cards in sets.items():
        body = json.dumps(cards, ensure_ascii=False, separators=(",", ":"))
        (web / f"{name}.json").write_bytes((body + "\n").encode("utf8"))
