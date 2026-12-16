import gzip
import json
import sys
from pathlib import Path

import pytest

from tsugiito import cli
from tsugiito.hypothesis_builder import translate_evidence

FIXTURE = Path(__file__).parent / "fixtures" / "hypothesis_cards.tsv"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "abnormal social investigation。[PMID 22699619](https://pubmed.ncbi.nlm.nih.gov/22699619/)（2012年）、"
            "[PMID 22699620](https://pubmed.ncbi.nlm.nih.gov/22699620/)（2012年）；increased anxiety-related response。",
            "abnormal social investigation. [PMID 22699619](https://pubmed.ncbi.nlm.nih.gov/22699619/) (2012), "
            "[PMID 22699620](https://pubmed.ncbi.nlm.nih.gov/22699620/) (2012); increased anxiety-related response.",
        ),
        ("Dlgap1→（＋）Shank2〔SIGNOR〕", "Dlgap1→ (+) Shank2 [SIGNOR]"),
        ("Lyn⊣（−）Prkdc〔SIGNOR〕", "Lyn⊣ (−) Prkdc [SIGNOR]"),
        (
            "Sox9→（＋）Col2a1〔CollecTRI、TRRUST〕；Col2a1→（符号不明）Sox9〔CollecTRI〕",
            "Sox9→ (+) Col2a1 [CollecTRI, TRRUST]; Col2a1→ (sign unknown) Sox9 [CollecTRI]",
        ),
        (
            "共通用語4件（hyperactivity（MP:0001402）、HP:0001250）",
            "4 shared terms (hyperactivity (MP:0001402), HP:0001250)",
        ),
        (
            "postsynaptic density（GO:0014069）。ほかの構成遺伝子：Dlg4",
            "postsynaptic density (GO:0014069); other member genes: Dlg4",
        ),
        (
            "上流側のNfe2l2はBladderのbladder urothelial cell、下流側のSlc7a11はLungのneutrophil",
            "upstream Nfe2l2 is bladder urothelial cell of Bladder, downstream Slc7a11 is neutrophil of Lung",
        ),
        (
            "Ghrh（リガンド）→（＋）Ghrhr（受容体）〔ConnectomeDB〕",
            "Ghrh (ligand)→ (+) Ghrhr (receptor) [ConnectomeDB]",
        ),
        ("Ensemblのパラログ（配列の一致率39.34％）", "Ensembl paralogs (sequence identity 39.34%)"),
        ("該当する文献注釈なし", "No relevant literature annotations"),
    ],
)
def test_translate_evidence(source, expected):
    assert translate_evidence(source) == expected


def test_cards_cli_and_assets(tmp_path, monkeypatch, capsys):
    tsv = tmp_path / "cards.tsv.gz"
    tsv.write_bytes(gzip.compress(FIXTURE.read_bytes()))
    obo = tmp_path / "mp.obo"
    obo.write_text("format-version: 1.2\n\n[Term]\nid: MP:0000002\nname: abnormal phenotype\n\n")
    monkeypatch.setattr(sys, "argv", ["tsugiito", "cards", "--cards", str(tsv), "--mp-obo", str(obo)])
    cli.main()
    cards = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    # Missing database tags use the smallest weight of that type. Reactome contributes zero.
    assert [(c["card_id"], c["relation_count"], c["evidence_score"], c["rank_within_term"]) for c in cards] == [
        ("A2", 2, 3.207096, 1), ("A3", 1, 2.444492, 2), ("A1", 2, 1.830879, 3),
    ]
    card = cards[0]
    assert card["mp_term_id"] == "MP:0000002"
    assert card["mp_term_name"] == "abnormal phenotype"
    assert (card["unknown_gene"], card["unknown_mgi"]) == ("Ctsl", "MGI:107285")
    assert (card["known_gene"], card["known_mgi"]) == ("Ctsk", "MGI:107823")
    assert card["organ_ids"] == ["MP:0005390", "MP:0005391"]
    assert card["top_relation"] == "Direct relation"
    assert card["structure"] == card["structure_type"] == "Parallel"
    # the card carries no written hypothesis, no verdict on the direction and no regulatory-structure sentence
    assert not {"hypothesis", "hypothesis_context", "consistency", "regulatory_structure"} & set(card)
    assert card["known_evidence"][0]["text"] == (
        "osteopetrosis. [PMID 9811821](https://pubmed.ncbi.nlm.nih.gov/9811821/)"
    )
    assert card["linking_evidence"][0] == {"type": "Direct relation", "text": "SIGNOR", "weight": 2.4445, "counted": True}
    assert card["linking_evidence"][1]["counted"] is False
    # IMPC has no parameter for this made-up phenotype, so the cross names the phenotype and scores it
    assert card["prediction"] == ("Cross Ctsl −/− with Ctsk −/− and score abnormal phenotype in each littermate "
                                  "genotype: wild type, both single mutants and the double mutant.")
    # every card lists the same patterns, whatever the relation between the two genes is
    assert card["designs"][0]["outcomes"][0] == {"sign": "up", "outcome": "Stronger than both single mutants",
                                                 "interpretation": "Additivity or synergy"}
    assert card["research_question"] == "Does the recorded relation between the two genes contribute to the phenotype?"

    jsonl = tmp_path / "cards.jsonl"
    jsonl.write_text("\n".join(map(json.dumps, reversed(cards))) + "\n", encoding="utf-8")
    data = tmp_path / "data"
    monkeypatch.setattr(sys, "argv", [
        "tsugiito", "build-web", "--cards", str(jsonl), "--ontology", str(obo), "--out", str(data),
    ])
    cli.main()
    assert json.loads((data / "cards.json").read_text()) == cards
    levels = json.loads((data / "hypothesis_levels.json").read_text())
    assert set(levels) == {"levels", "names", "parent"}
    assert set(levels["levels"]) == {"MP:0000002"}
    assert set(levels["levels"]["MP:0000002"]) == {"top", "mid"}


def test_phenotype_levels_assigns_top_and_intermediate_ancestors():
    from tsugiito.hypothesis_builder import phenotype_levels

    terms = {
        "MP:0000001": {"id": "MP:0000001", "name": "mammalian phenotype", "is_a": []},
        "MP:0005386": {"id": "MP:0005386", "name": "behavior/neurological phenotype", "is_a": ["MP:0000001"]},
        "MP:0004924": {"id": "MP:0004924", "name": "abnormal behavior", "is_a": ["MP:0005386"]},
        "MP:0001399": {"id": "MP:0001399", "name": "hyperactivity", "is_a": ["MP:0004924"]},
        "MP:0005390": {"id": "MP:0005390", "name": "skeleton phenotype", "is_a": ["MP:0000001"]},
        "MP:0005508": {"id": "MP:0005508", "name": "abnormal skeleton morphology", "is_a": ["MP:0005390", "MP:0005386"]},
    }
    out = phenotype_levels(terms, ["MP:0001399", "MP:0005386", "MP:0005508"])
    assert out["levels"]["MP:0001399"] == {"top": ["MP:0005386"], "mid": ["MP:0004924"]}
    assert out["levels"]["MP:0005386"] == {"top": ["MP:0005386"], "mid": []}
    assert out["levels"]["MP:0005508"] == {"top": ["MP:0005386", "MP:0005390"], "mid": ["MP:0005508"]}
    assert out["names"] == {"MP:0004924": "abnormal behavior", "MP:0005386": "behavior/neurological phenotype",
                            "MP:0005390": "skeleton phenotype", "MP:0005508": "abnormal skeleton morphology"}
    # an intermediate term with two organ systems is listed under the first one only
    assert out["parent"] == {"MP:0004924": "MP:0005386", "MP:0005508": "MP:0005386"}


def _relation(card_id, grade="specific"):
    return {"card_id": card_id, "grade": grade, "shared_element": "TGF-beta", "k_sentence": "K.", "u_sentence": "U.",
            "shared_sentence": "Both.", "k_quote": "q1", "u_quote": "q2", "uniprot_release": "2026_04",
            "protocol": "relation_protocol.md version 0.2", "writer": "w", "written": "2026-12-01"}


def _card(card_id):
    return {"card_id": card_id, "unknown_gene": "Fbn2", "unknown_mgi": "MGI:95490", "known_gene": "Ltbp3", "known_mgi": "MGI:1101355"}


def test_attach_relations_adds_statement_and_sources(tmp_path):
    from tsugiito.hypothesis_builder import attach_relations

    path = tmp_path / "relations.jsonl"
    path.write_text(json.dumps(_relation("A1")) + "\n", encoding="utf-8")
    cards = attach_relations([_card("A1")], path, {("Fbn2", "MGI:95490"): ("Q61555", "mouse")})
    relation = cards[0]["relation"]
    assert relation["grade"] == "specific" and relation["shared_sentence"] == "Both."
    assert relation["sources"] == [{"gene": "Fbn2", "accession": "Q61555", "species": "mouse"}]


@pytest.mark.parametrize(
    ("records", "message"),
    [
        ([], "without a relation"),
        ([_relation("A1"), _relation("A1")], "Duplicate"),
        ([_relation("A1", grade="strong")], "Invalid relation grade"),
        ([_relation("A1"), _relation("B2")], "unknown cards"),
    ],
)
def test_attach_relations_rejects_incomplete_input(tmp_path, records, message):
    from tsugiito.hypothesis_builder import attach_relations

    path = tmp_path / "relations.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        attach_relations([_card("A1")], path)


FOLDS = {
    ("Direct relation", "SIGNOR"): ("Direct relation", 3.0),
    ("Transcriptional regulation", "CollecTRI"): ("Transcriptional regulation", 1.5),
    ("Physical interaction", "BioGRID"): ("Physical", 2.8),
    ("Physical interaction", "IntAct"): ("Physical", 3.2),
    ("Protein complex", "CORUM"): ("Physical", 3.8),
    ("Protein family", "InterPro"): ("Protein family", 4.0),
    ("Protein family", "Ensembl paralog"): ("Protein family", 6.8),
    ("Shared GO-MF", "GO"): ("Shared GO-MF", 1.6),
    ("Shared pathway", "Reactome"): ("Shared pathway", 2.4),
}


def _scored(card_id, *items, top=None):
    linking = [{"type": kind, "text": "", "databases": list(databases), "pmids": list(pmids)}
               for kind, databases, pmids in items] + [{"type": "Shared HPO terms", "text": ""}]
    return {"card_id": card_id, "top_relation": top or items[0][0], "linking_evidence": linking}


def test_score_takes_the_largest_weight_within_a_group():
    from tsugiito.hypothesis_builder import score_evidence

    # BioGRID, IntAct and CORUM record the same experiments: only CORUM (3.8) counts; the pathway is added as the
    # second weight, in full
    card = score_evidence(_scored("A1", ("Physical interaction", ["BioGRID", "IntAct"], []),
                                  ("Protein complex", ["CORUM"], []), ("Shared pathway", ["Reactome"], [])), FOLDS)
    assert card["evidence_score"] == pytest.approx(3.8 + 2.4)
    assert [(e["type"], e.get("weight"), e.get("counted")) for e in card["linking_evidence"]] == [
        ("Physical interaction", 3.2, False), ("Protein complex", 3.8, True), ("Shared pathway", 2.4, True),
        ("Shared HPO terms", None, None)]
    # a family found by InterPro and Ensembl counts once, with the paralog weight
    assert score_evidence(_scored("A2", ("Protein family", ["InterPro", "Ensembl paralog"], [])), FOLDS)[
        "evidence_score"] == pytest.approx(6.8)


def test_score_sums_groups_and_counts_a_shared_paper_once():
    from tsugiito.hypothesis_builder import evidence_sum, score_evidence

    assert evidence_sum([1.6, 3.0, 2.8]) == pytest.approx(3.0 + 2.8 + 1.6)
    separate = _scored("A1", ("Direct relation", ["SIGNOR"], ["1"]), ("Physical interaction", ["BioGRID"], ["2"]),
                       ("Shared GO-MF", ["GO"], []))
    assert score_evidence(separate, FOLDS)["evidence_score"] == pytest.approx(3.0 + 2.8 + 1.6)
    # the direct relation and the interaction rest on PMID 2: counted once, with the larger weight (3.0)
    shared = _scored("A2", ("Direct relation", ["SIGNOR"], ["2"]), ("Physical interaction", ["BioGRID"], ["2", "3"]),
                     ("Shared GO-MF", ["GO"], []))
    card = score_evidence(shared, FOLDS)
    assert card["evidence_score"] == pytest.approx(3.0 + 1.6)
    assert [e.get("counted") for e in card["linking_evidence"]] == [True, False, True, None]
    # papers join groups transitively: regulation shares PMID 3 with the interaction, which shares 2 with the
    # direct relation, so the three count once
    chain = _scored("A3", ("Direct relation", ["SIGNOR"], ["2"]), ("Physical interaction", ["BioGRID"], ["2", "3"]),
                    ("Transcriptional regulation", ["CollecTRI"], ["3"]))
    assert score_evidence(chain, FOLDS)["evidence_score"] == pytest.approx(3.0)


def test_score_rejects_an_unknown_database_and_skips_unweighted_types():
    from tsugiito.hypothesis_builder import score_evidence

    with pytest.raises(ValueError, match="No weight for Physical interaction from STRING"):
        score_evidence(_scored("A1", ("Physical interaction", ["STRING"], [])), FOLDS)
    assert score_evidence(_scored("A2", ("Curated path", [], [])), FOLDS)["evidence_score"] == pytest.approx(0.0)


def test_rank_orders_by_score_then_top_relation_then_id():
    from tsugiito.hypothesis_builder import rank_cards

    cards = [
        _scored("A5", ("Shared GO-MF", ["GO"], [])),
        _scored("A4", ("Protein family", ["InterPro"], [])),
        # Two groups with scores 3.0 and 1.6 together outrank InterPro (4.0).
        _scored("A3", ("Direct relation", ["SIGNOR"], []), ("Shared GO-MF", ["GO"], [])),
        _scored("A2", ("Protein family", ["Ensembl paralog"], [])),
        # same score and top relation as A3: the card id decides
        _scored("A1", ("Direct relation", ["SIGNOR"], []), ("Shared GO-MF", ["GO"], [])),
        # same score as A4 (4.0): the top relation decides (Protein family before Shared pathway)
        _scored("A6", ("Protein family", ["InterPro"], []), top="Shared pathway"),
    ]
    ranked = rank_cards(cards, FOLDS)
    assert [c["card_id"] for c in ranked] == ["A2", "A1", "A3", "A4", "A6", "A5"]
    assert [c["rank_within_term"] for c in ranked] == [1, 2, 3, 4, 5, 6]


def test_display_group_tests_the_nonfamily_score_and_sends_family_cards_to_their_tab():
    from tsugiito.hypothesis_builder import DISPLAY_THRESHOLD, display_group

    assert DISPLAY_THRESHOLD == pytest.approx(1.461706)
    for prefix in "AHKLMNP":
        assert display_group(_scored(prefix+"1", ("Physical interaction", ["BioGRID"], []))) == "cards"
        assert display_group(_scored(prefix+"2", ("Shared GO-MF", ["GO"], []))) is None
        assert display_group(_scored(prefix+"3", ("Shared pathway", ["Reactome"], []),
                                     ("Shared GO-MF", ["GO"], []))) is None
        assert display_group(_scored(prefix+"4", ("Protein family", ["InterPro"], []))) == "family"
    assert display_group(_scored("A5", ("Co-expression", ["COXPRESdb"], []))) is None
    # GO-MF plus transcriptional regulation is on the observed six-decimal boundary.
    boundary = _scored("A6", ("Shared GO-MF", ["GO"], []),
                       ("Transcriptional regulation", ["CollecTRI"], []))
    assert display_group(boundary) == "cards"
    for points, expected in [(1.461705, None), (1.461706, "cards")]:
        assert display_group(_scored("N1", ("Direct relation", ["SIGNOR"], [])),
                             {("Direct relation", "SIGNOR"): ("Direct relation", points)}) == expected


def test_release_weights_come_from_the_fold_table():
    from math import log

    from tsugiito.hypothesis_builder import FOLD_TABLE, read_folds

    folds = read_folds(FOLD_TABLE)
    assert folds[("Protein family", "Ensembl paralog")] == ("Protein family", pytest.approx(3.793721))
    assert {group for (kind, _), (group, _) in folds.items() if kind in (
        "Physical interaction", "Protein complex", "Experimental protein links")} == {"Physical"}
    assert abs(folds[("Direct relation", "SIGNOR")][1] - log(11.5246935)) < 1e-4


def _directed_card(structure, kind, unknown="Dlgap1", known="Shank2"):
    return {
        "unknown_gene": unknown, "known_gene": known, "mp_term_name": "hyperactivity",
        "structure": structure, "structure_type": kind,
        "known_evidence": [{"type": "Literature annotation", "text":
                            "increased locomotor activity. [PMID 1](https://pubmed.ncbi.nlm.nih.gov/1/) (2012)"}],
    }








@pytest.mark.parametrize(("record", "grade"), [
    ({"grade": "class", "class_type": "process"}, "process"),
    ({"grade": "class", "class_type": "molecule"}, "molecule"),
    ({"grade": "molecule"}, "molecule"),
    ({"grade": "none", "class_type": ""}, "none"),
])
def test_attach_relations_takes_the_class_sub_grade_as_grade(tmp_path, record, grade):
    from tsugiito.hypothesis_builder import attach_relations

    path = tmp_path / "relations.jsonl"
    path.write_text(json.dumps({"card_id": "A1", **record}) + "\n")
    card = attach_relations([{"card_id": "A1", "unknown_gene": "U", "known_gene": "K"}], path)[0]
    assert card["relation"]["grade"] == grade and "class_type" not in card["relation"]


@pytest.mark.parametrize("record", [
    {"grade": "class"},
    {"grade": "class", "class_type": "pathway"},
    {"grade": "none", "class_type": "process"},
])
def test_attach_relations_rejects_bad_class_type(tmp_path, record):
    from tsugiito.hypothesis_builder import attach_relations

    path = tmp_path / "relations.jsonl"
    path.write_text(json.dumps({"card_id": "A1", **record}) + "\n")
    with pytest.raises(ValueError, match="class type"):
        attach_relations([{"card_id": "A1", "unknown_gene": "U", "known_gene": "K"}], path)




def test_directed_audit_drops_an_unsupported_direction(tmp_path):
    from tsugiito.hypothesis_builder import apply_directed_audit, with_experiment

    base = dict(_directed_card("Dlgap1→ (+) Shank2", "Activation"), card_id="A1", relation_count=2,
                evidence_strength=1.2, top_relation="Direct relation", prediction="old",
                linking_evidence=[{"type": "Direct relation", "text": "Dlgap1 ->  (+) Shank2 [SIGNOR]"},
                                  {"type": "Physical interaction", "text": "BioGRID"}])
    audit = tmp_path / "audit.json"
    audit.write_text(json.dumps([{"pair": ["DLGAP1", "SHANK2"], "cards": ["A1"], "verdict": "drop_direction",
                                  "directed_reading": False, "mechanism": "", "label": "", "note": "review only",
                                  "pmids": ["1"]}]))
    card = with_experiment(apply_directed_audit([base], audit)[0])
    assert [e["type"] for e in card["linking_evidence"]] == ["Physical interaction"]
    assert (card["relation_count"], card["evidence_strength"], card["top_relation"]) == (1, 0.7, "Physical interaction")
    assert card["structure_type"] == "Unknown" and card["audit"]["directed_reading"] is False
    assert "consistency" not in card and "regulatory_structure" not in card

    audit.write_text(json.dumps([{"pair": ["DLGAP1", "SHANK2"], "cards": ["A1"], "verdict": "reword",
                                  "directed_reading": True, "mechanism": "Dlgap1 recruits Shank2 to the synapse",
                                  "label": "", "note": "recruitment", "pmids": ["1"]}]))
    card = with_experiment(apply_directed_audit([base], audit)[0])
    # a reworded audit keeps the directed relation, so the card keeps both relation types
    assert card["mechanism"] == "Dlgap1 recruits Shank2 to the synapse"
    assert card["relation_count"] == 2




def test_each_gene_carries_the_zygosity_its_own_evidence_was_reported_in():
    """The zygosity IMPC recorded decides the underexplored gene alone. A card of groups 1 and 2 carries no
    `known_reports`, because those sets are built from the homozygous literature alone, so the known gene is
    homozygous: a heterozygous card crosses +/− with −/− and no longer claims a double heterozygote."""
    from tsugiito.hypothesis_builder import with_experiment
    card = {"unknown_gene": "Aa1", "known_gene": "Bb1", "mp_term_name": "obesity", "structure": "Unknown",
            "structure_type": "Parallel", "top_relation": "Protein family",
            "known_evidence": [], "linking_evidence": [{"type": "Protein family", "text": "Kinase"}],
            "unknown_zygosity": "heterozygote"}
    result = with_experiment(card)
    assert result["prediction"] == ("Cross Aa1 +/− with Bb1 −/− and score obesity in each littermate genotype: "
                                    "wild type, both single mutants and the double mutant.")
    assert len(result["designs"]) == 1
    # every cross lists the same four patterns, so that a reader meets one table and not one per relation type
    assert [(outcome["sign"], outcome["outcome"]) for outcome in result["designs"][0]["outcomes"]] == [
        ("up", "Stronger than both single mutants"),
        ("same", "Similar to one or both single mutants"),
        ("back", "Closer to wild type than both single mutants"),
        ("only", "Abnormal only in the double mutant"),
    ]
    assert result["research_question"] == "Is there functional redundancy between the two genes?"
    assert "hypothesis" not in result


def test_every_relation_type_lists_the_same_patterns_and_its_own_question():
    """The relation decides the question a cross asks, not how likely each outcome is, so the patterns are the
    same on every card and only the question changes."""
    from tsugiito.hypothesis_builder import RESEARCH_QUESTIONS, outcome_patterns

    card = {"unknown_gene": "Aa1", "known_gene": "Bb1", "mp_term_name": "obesity", "consistency": "Consistent",
            "structure": "Aa1→ (+) Bb1", "top_relation": "Transcriptional regulation"}
    directed = outcome_patterns(card)
    family = outcome_patterns(dict(card, top_relation="Protein family"))
    complexed = outcome_patterns(dict(card, top_relation="Protein complex"))
    assert directed == family == complexed
    # one measurement does not separate the two readings of a pattern, so each one names both
    assert directed[0] == ("up", "Stronger than both single mutants", "Additivity or synergy")
    assert directed[1] == ("same", "Similar to one or both single mutants",
                           "Masking epistasis or a shared functional mechanism")
    assert directed[2] == ("back", "Closer to wild type than both single mutants",
                           "Suppression or opposing effects")
    # a phenotype carried only by the combined genotype is named as what was seen, with redundancy as one
    # mechanism that could explain it
    assert directed[3] == ("only", "Abnormal only in the double mutant",
                           "Synthetic phenotype, possibly due to functional redundancy")
    # a shared GO term alone raises no question a cross could answer, so those cards get no experiment
    assert outcome_patterns(dict(card, top_relation="Shared GO-MF")) is None
    assert outcome_patterns(dict(card, top_relation="Shared GO-CC")) is None
    assert outcome_patterns(dict(card, top_relation="Co-expression")) == directed
    assert RESEARCH_QUESTIONS["Protein complex"] == "Do the two genes act together as members of one complex?"


def test_design_names_the_measurement_impc_used_for_the_phenotype():
    from tsugiito.hypothesis_builder import measured
    # the parameter behind this gene's own call of the term, with the verb its data type asks for
    assert measured({"unknown_mgi": "MGI:107285", "mp_term_id": "MP:0000062",
                     "mp_term_name": "increased bone mineral density"}) == (
        "measure", "Bone Mineral Density (excluding skull)")
    # IMPC scores this one rather than measuring it, and the card asks for no number IMPC did not record
    assert measured({"unknown_mgi": "MGI:96909", "mp_term_id": "MP:0000689",
                     "mp_term_name": "abnormal spleen morphology"}) == ("score", "Spleen")
    # a gene IMPC has no row for falls back to the term-level table of continuous parameters
    assert measured({"mp_term_id": "MP:0000691", "mp_term_name": "enlarged spleen"}) == ("measure", "Spleen weight")
    # a phenotype neither table covers keeps the name of the phenotype
    assert measured({"mp_term_id": "MP:0000001", "mp_term_name": "male infertility"}) == ("score", "male infertility")


def test_design_follows_the_kinds_of_mouse_imsr_lists():
    from tsugiito.hypothesis_builder import extra_copies, genotypes, sentence
    card = {"unknown_gene": "Aa1", "known_gene": "Bb1", "mp_term_id": "MP:0000691",
            "mp_term_name": "enlarged spleen", "structure": "Aa1→ (+) Bb1",
            "top_relation": "Transcriptional regulation"}
    parts, double = genotypes(card, frozenset({"null", "conditional"}))
    # the sentence names the genotypes to compare and not how many generations they take: only a cross of two
    # heterozygotes puts all of them in one litter at equal frequencies
    assert sentence(parts) == ("Cross Aa1 −/− with Bb1 −/− and measure Spleen weight in each littermate "
                               "genotype: wild type, both single mutants and the double mutant.")
    # each mouse is a part of its own, so that the page can link its genotype to IMSR
    assert [part["label"] for part in parts if not isinstance(part, str)] == ["Aa1 −/−", "Bb1 −/−"]
    assert double == "double mutant"
    parts, double = genotypes(card, frozenset({"conditional"}))
    assert sentence(parts) == ("IMSR lists no global knockout line for Bb1. Make tissue-limited knockout mice "
                               "from Bb1 fl/fl and a tissue Cre line, cross them with Aa1 −/−, then compare "
                               "Spleen weight across all four groups: control, each single mutant and the "
                               "double mutant.")
    assert double == "double mutant"
    assert genotypes(card, frozenset()) is None
    # the zygosity of the underexplored gene decides its own genotype alone
    assert genotypes(dict(card, unknown_zygosity="heterozygote"), frozenset({"null"}))[0][1]["label"] == "Aa1 +/−"

    parts, outcomes = extra_copies(card, frozenset({"overexpression"}))
    assert sentence(parts) == "Compare Tg(Aa1) with wild type and measure Spleen weight."
    assert outcomes[0] == ("back", "Opposite to the Aa1 knockout", "Dosage dependence on Aa1")
    assert extra_copies(card, frozenset({"null"})) is None
    # without a direction there is nothing to predict from raising the gene
    assert extra_copies(dict(card, top_relation="Protein family"), frozenset({"overexpression"})) is None


def test_the_known_gene_carries_the_zygosity_its_phenotype_was_reported_in():
    """The known gene's zygosity follows the MGI reports the card cites, so the cross compares the genotype the
    evidence was recorded in. The same null strain is ordered either way, because IMSR records the kind of
    mouse and not the zygosity."""
    from tsugiito.hypothesis_builder import known_het
    het = {"unknown_zygosity": "heterozygote"}
    # a report in homozygotes is compared in homozygotes, whatever the underexplored gene carries
    assert known_het({"known_reports": {"Homozygote": [["MP:1", "a", ["1"]]]}}) is False
    assert known_het({**het, "known_reports": {"Homozygote": [["MP:1", "a", ["1"]]]}}) is False
    # a phenotype reported only in heterozygotes is compared in heterozygotes: asking for −/− would ask the
    # reader to breed to a genotype the cited evidence never recorded, and which may not be viable
    assert known_het({"known_reports": {"Heterozygote": [["MP:1", "a", ["1"]]]}}) is True
    # where both are reported the homozygote leads: its litters carry the heterozygous combinations as well
    assert known_het({"known_reports": {"Homozygote": [], "Heterozygote": []}}) is False
    # a hemizygote or a conditional knockout names no zygosity this cross can set, so the card keeps the
    # zygosity of the underexplored gene
    assert known_het({"known_reports": {"Hemizygote": [["MP:1", "a", ["1"]]]}}) is False
    assert known_het({**het, "known_reports": {"Hemizygote": [["MP:1", "a", ["1"]]]}}) is True
    assert known_het({**het, "known_reports": {"Conditional knockout": [["MP:1", "a", ["1"]]]}}) is True
    # the sets of groups 1 and 2 carry no reports at all: they rest on the homozygous literature alone
    assert known_het({}) is False and known_het(het) is False


def test_the_tissue_limited_experiment_leads_when_no_whole_animal_zygosity_is_reported():
    from tsugiito.hypothesis_builder import tissue_first
    assert tissue_first({"known_reports": {"Conditional knockout": [["MP:1", "a", ["1"]]]}}) is True
    # a hemizygous report names no zygosity a cross of two whole-animal mutants can set either
    assert tissue_first({"known_reports": {"Hemizygote": [["MP:1", "a", ["1"]]]}}) is True
    # a whole-animal report puts the whole-animal cross first again
    assert tissue_first({"known_reports": {"Homozygote": [], "Conditional knockout": []}}) is False
    assert tissue_first({"known_reports": {"Heterozygote": [], "Hemizygote": []}}) is False
    assert tissue_first({"known_reports": {}}) is False
    assert tissue_first({}) is False


def test_no_mouse_says_only_that_the_cross_is_not_possible():
    from tsugiito.hypothesis_builder import NO_MOUSE
    text = NO_MOUSE.format(k="Bb1")
    assert text == ("IMSR lists no Bb1 mouse, so this relation cannot be tested by a cross with the strains "
                    "IMSR lists.")
    # every card that shows this sentence is linked by an undirected relation, so it names no direction of effect
    assert "{u}" not in NO_MOUSE


def test_design_adds_a_rescue_only_when_the_relation_points_at_the_known_gene():
    from tsugiito.hypothesis_builder import rescue, sentence
    card = {"unknown_gene": "Aa1", "known_gene": "Bb1", "mp_term_id": "MP:0000691",
            "mp_term_name": "enlarged spleen", "structure": "Aa1→ (+) Bb1",
            "top_relation": "Transcriptional regulation"}
    parts, outcomes = rescue(card, frozenset({"overexpression"}))
    assert sentence(parts) == "Cross Aa1 −/− with Tg(Bb1) and measure Spleen weight."
    assert outcomes[0] == ("back", "Back towards wild type", "Dosage dependence on Bb1")
    # the relation points at the underexplored gene, so raising the known gene predicts nothing
    assert rescue(dict(card, structure="Bb1→ (+) Aa1"), frozenset({"overexpression"})) is None
    assert rescue(card, frozenset({"null", "conditional"})) is None


def test_strain_table_keeps_the_order_and_the_number_not_named(tmp_path):
    from tsugiito.hypothesis_builder import read_strains
    path = tmp_path / "strains.tsv"
    rows = ["# provenance",
            "mgi_id\tsymbol\tkind\trank\ttotal\tstrain\tstates\trepository\turl",
            "MGI:1\tBb1\tnull\t1\t4\tJAX:1\tlive|sperm\tJAX\thttps://example.org/1",
            "MGI:1\tBb1\tnull\t2\t4\tEM:2\tembryo\tEMMA\thttps://example.org/2"]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    table = read_strains(path)
    entry = table[("MGI:1", "null")]
    # the table names only the first few strains, so a card can say how many it does not name
    assert entry["total"] == 4
    assert [strain["strain"] for strain in entry["strains"]] == ["JAX:1", "EM:2"]
    assert entry["strains"][0]["states"] == ["live", "sperm"]
    assert ("MGI:1", "conditional") not in table


def test_design_names_the_strains_to_order_for_each_experiment():
    from tsugiito.hypothesis_builder import design
    card = {"unknown_gene": "Maf", "known_gene": "Irf4", "unknown_mgi": "MGI:96909", "known_mgi": "MGI:1096873",
            "mp_term_id": "MP:0000691", "mp_term_name": "enlarged spleen", "structure": "Maf→ (+) Irf4",
            "top_relation": "Transcriptional regulation"}
    _, designs = design(card)
    mice = [[part for part in entry["parts"] if not isinstance(part, str)] for entry in designs]
    # the cross names the knockout of the known gene, while the last experiment raises the underexplored one
    assert [mouse["label"] for mouse in mice[0]] == ["Maf −/−", "Irf4 −/−"]
    # where the known gene carries the phenotype in a conditional knockout alone, that experiment leads and the
    # whole-animal cross follows it: the flox line IMSR lists is used either way, and neither is lost
    prediction, reordered = design(dict(card, known_reports={"Conditional knockout": [["MP:0000691", "x", ["1"]]]}))
    labels = [[part["label"] for part in entry["parts"] if not isinstance(part, str)] for entry in reordered]
    assert labels[0] == ["Maf −/−", "Irf4 fl/fl"] and labels[1] == ["Maf −/−", "Irf4 −/−"]
    # the sentence the card leads with is the first experiment
    assert prediction == reordered[0]["cross"]
    assert mice[-1][0]["label"] == "Tg(Maf)" and mice[-1][0]["mgi"] == "MGI:96909"
    for entry in mice:
        for mouse in entry:
            # every genotype names the strains that stand behind it, and links to the page of each one
            assert 1 <= len(mouse["strains"]) <= mouse["total"]
            assert all(strain["url"].startswith("https://") for strain in mouse["strains"])




def test_every_card_linked_by_more_than_a_shared_go_term_gets_an_experiment():
    from tsugiito.hypothesis_builder import design_relation
    link = lambda *types: [{"type": kind} for kind in types]  # noqa: E731
    # the top relation is a shared GO term, but a shared pathway is on the card as well
    assert design_relation({"top_relation": "Shared GO-MF",
                            "linking_evidence": link("Shared GO-MF", "Shared pathway")}) == "Shared pathway"
    # the first type of RELATION_ORDER that gets an experiment is chosen
    assert design_relation({"top_relation": "Shared GO-CC", "linking_evidence": link(
        "Shared GO-CC", "Co-expression", "Protein family")}) == "Protein family"
    # a top relation that gets an experiment is kept
    assert design_relation({"top_relation": "Protein complex", "linking_evidence": link(
        "Protein complex", "Protein family")}) == "Protein complex"
    # shared GO terms alone, and evidence that is not counted, get none
    assert design_relation({"top_relation": "Shared GO-MF",
                            "linking_evidence": link("Shared GO-MF", "Shared GO-CC", "Cell types")}) is None
    # a top relation the audit removed from the evidence does not count
    assert design_relation({"top_relation": "Direct relation", "linking_evidence": link("Cell types")}) is None
