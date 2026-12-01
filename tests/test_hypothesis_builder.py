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
        (
            "HumanNet-FN（ヒトのオルソログ、スコア、共引用を含まない）。スコア4.9183、対応する陰性対照の第99.99百分位",
            "HumanNet-FN (human orthologs, score, no co-citation); score 4.9183; percentile 99.99 of matched negatives",
        ),
        (
            "HumanNet-XC（ヒトのオルソログ、スコア4.9183、対応する陰性対照の第99.99百分位、文献の共引用を含む）",
            "HumanNet-XC (human orthologs, score 4.9183; percentile 99.99 of matched negatives, includes literature co-citation)",
        ),
        ("Dlgap1→（＋）Shank2〔SIGNOR〕", "Dlgap1→ (+) Shank2 [SIGNOR]"),
        ("Lyn⊣（−）Prkdc〔SIGNOR〕", "Lyn⊣ (−) Prkdc [SIGNOR]"),
        (
            "CoExpressDBのz値 1.250；細胞種間の発現相関 -0.008",
            "CoExpressDB z 1.250; expression correlation across cell types -0.008",
        ),
        (
            "共通用語4件（hyperactivity（MP:0001402）、HP:0001250）",
            "4 shared terms (hyperactivity (MP:0001402), HP:0001250)",
        ),
        (
            "同じリガンド（Cga）に対応する受容体。ほかの構成遺伝子：Tshr",
            "receptors for the same ligands (Cga); other member genes: Tshr",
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
        ("HS-CC（スコア3.5788）", "HS-CC (score 3.5788)"),
    ],
)
def test_translate_evidence(source, expected):
    assert translate_evidence(source) == expected


def test_hypotheses_cli_and_assets(tmp_path, monkeypatch, capsys):
    tsv = tmp_path / "cards.tsv.gz"
    tsv.write_bytes(gzip.compress(FIXTURE.read_bytes()))
    obo = tmp_path / "mp.obo"
    obo.write_text("format-version: 1.2\n\n[Term]\nid: MP:0000002\nname: abnormal phenotype\n\n")
    monkeypatch.setattr(sys, "argv", ["tsugiito", "hypotheses", "--cards", str(tsv), "--mp-obo", str(obo)])
    cli.main()
    cards = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [(c["card_id"], c["relation_count"], c["rank_within_term"]) for c in cards] == [
        ("A2", 2, 1), ("A1", 2, 2), ("A3", 1, 3),
    ]
    card = cards[0]
    assert card["mp_term_id"] == "MP:0000002"
    assert card["mp_term_name"] == "abnormal phenotype"
    assert (card["unknown_gene"], card["unknown_mgi"]) == ("Ctsl", "MGI:107285")
    assert (card["known_gene"], card["known_mgi"]) == ("Ctsk", "MGI:107823")
    assert card["organ_ids"] == ["MP:0005390", "MP:0005391"]
    assert card["top_relation"] == "Direct relation"
    assert card["structure"] == card["structure_type"] == "Parallel"
    assert card["consistency"] == "Consistent"
    assert "converge on the same output" in card["regulatory_structure"]
    assert card["known_evidence"][0]["text"] == (
        "osteopetrosis. [PMID 9811821](https://pubmed.ncbi.nlm.nih.gov/9811821/)"
    )
    assert card["linking_evidence"][0] == {"type": "Direct relation", "text": "SIGNOR"}
    assert card["hypothesis"].startswith("A regulation between Ctsl and Ctsk is recorded, but its direction or sign")
    assert "consistent with a simple model in which the two genes act in one pathway" in card["prediction"]
    assert card["hypothesis_context"]["unknown"] == "osteopetrosis was recorded in Ctsl knockout mice."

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


def test_rank_puts_directed_relations_before_strength():
    from tsugiito.hypothesis_builder import rank_cards

    def card(card_id, types, strength):
        return {"card_id": card_id, "relation_count": len(types), "evidence_strength": strength, "top_relation": types[0],
                "linking_evidence": [{"type": t, "text": ""} for t in types] + [{"type": "Co-expression", "text": ""}]}

    cards = [
        card("A3", ["Shared GO-MF"], 0.99),
        card("A2", ["Direct relation"], 0.48),
        card("A1", ["Shared GO-MF", "Functional network"], 0.10),
        card("A5", ["Shared pathway"], 0.20),
        card("A4", ["Ligand–receptor"], 0.23),
    ]
    ranked = rank_cards(cards)
    # same number of types: directed first, then strength (a pathway above a GO-MF card when it is stronger)
    assert [c["card_id"] for c in ranked] == ["A1", "A2", "A4", "A3", "A5"]
    assert [c["rank_within_term"] for c in ranked] == [1, 2, 3, 4, 5]


def _directed_card(structure, kind, consistency="Consistent", unknown="Dlgap1", known="Shank2"):
    return {
        "unknown_gene": unknown, "known_gene": known, "mp_term_name": "hyperactivity",
        "structure": structure, "structure_type": kind, "consistency": consistency,
        "known_evidence": [{"type": "Literature annotation", "text":
                            "increased locomotor activity. [PMID 1](https://pubmed.ncbi.nlm.nih.gov/1/) (2012)"}],
    }


@pytest.mark.parametrize("structure, kind, consistency, expected", [
    ("Dlgap1→ (+) Shank2", "Activation", "Consistent",
     "Loss of Dlgap1 may reduce its activation of Shank2. Because Shank2 knockout mice show increased locomotor "
     "activity, this could explain hyperactivity in Dlgap1 knockout mice."),
    ("Shank2→ (+) Dlgap1", "Activation", "Consistent", "Shank2 activates Dlgap1"),
    ("Dlgap1⊣ (−) Shank2", "Inhibition", "Inconsistent", "may arise through another pathway"),
    ("Dlgap1⊣ (−) Shank2", "Inhibition", "Not assessed", "too much as well as too little activity of Shank2"),
])
def test_directed_hypothesis_explains_the_underexplored_gene(structure, kind, consistency, expected):
    from tsugiito.hypothesis_builder import directed_hypothesis

    text = directed_hypothesis(_directed_card(structure, kind, consistency))
    assert expected in text
    assert text.endswith("in Dlgap1 knockout mice.") or text.endswith("through another pathway.")


def test_directed_hypothesis_skips_undirected_cards():
    from tsugiito.hypothesis_builder import directed_hypothesis

    assert directed_hypothesis(_directed_card("Parallel", "Parallel")) is None
    assert directed_hypothesis(_directed_card("Lyn⊣ (−) Prkdc", "Inhibition")) is None


def test_attach_relations_checks_class_type(tmp_path):
    from tsugiito.hypothesis_builder import attach_relations

    path = tmp_path / "relations.jsonl"
    path.write_text(json.dumps({"card_id": "A1", "grade": "class", "class_type": "process"}) + "\n")
    card = attach_relations([{"card_id": "A1", "unknown_gene": "U", "known_gene": "K"}], path)[0]
    assert card["relation"]["class_type"] == "process"
    path.write_text(json.dumps({"card_id": "A1", "grade": "none", "class_type": "process"}) + "\n")
    with pytest.raises(ValueError, match="class type"):
        attach_relations([{"card_id": "A1", "unknown_gene": "U", "known_gene": "K"}], path)


@pytest.mark.parametrize("evidence, structure_type, expected", [
    ([{"type": "Shared pathway", "text": "Neurexins and neuroligins (R-HSA-6794361); other member genes: Nlgn1"}],
     "Unknown",
     "Dlgap1 and Shank2 both take part in Neurexins and neuroligins (R-HSA-6794361), and Shank2 knockout mice show "
     "increased locomotor activity. If loss of Dlgap1 also disturbs this pathway, this could explain hyperactivity in "
     "Dlgap1 knockout mice."),
    ([{"type": "Physical interaction", "text": "BioGRID"}, {"type": "Functional network", "text": "HumanNet-FN"}],
     "Unknown", "The Dlgap1 and Shank2 proteins interact"),
    ([{"type": "Protein family", "text": "Ensembl paralogs (sequence identity 52.00%)"}], "Parallel",
     "Dlgap1 and Shank2 are paralogs, and Shank2 knockout mice show increased locomotor activity. Dlgap1 knockout "
     "mice show hyperactivity although Shank2 is still present"),
    ([{"type": "Functional network", "text": "HumanNet-FN"}], "Unknown", ""),
])
def test_structured_hypothesis_explains_the_underexplored_gene(evidence, structure_type, expected):
    from tsugiito.hypothesis_builder import structured_hypothesis, with_directed_hypothesis

    card = dict(_directed_card("Unknown", structure_type), linking_evidence=evidence, hypothesis="old")
    text = structured_hypothesis(card)
    assert text.startswith(expected)
    assert with_directed_hypothesis(card)["hypothesis"] == text
    if expected:
        assert text.endswith("in Dlgap1 knockout mice.") or text.endswith("than either single knockout.")


def test_directed_audit_drops_unsupported_direction_and_rewords(tmp_path):
    from tsugiito.hypothesis_builder import apply_directed_audit, with_directed_hypothesis

    base = dict(_directed_card("Dlgap1→ (+) Shank2", "Activation"), card_id="A1", relation_count=2,
                evidence_strength=1.2, top_relation="Direct relation", hypothesis="old", prediction="old",
                regulatory_structure="old",
                linking_evidence=[{"type": "Direct relation", "text": "Dlgap1 ->  (+) Shank2 [SIGNOR]"},
                                  {"type": "Physical interaction", "text": "BioGRID"}])
    audit = tmp_path / "audit.json"
    audit.write_text(json.dumps([{"pair": ["DLGAP1", "SHANK2"], "cards": ["A1"], "verdict": "drop_direction",
                                  "directed_reading": False, "mechanism": "", "label": "", "note": "review only",
                                  "pmids": ["1"]}]))
    card = with_directed_hypothesis(apply_directed_audit([base], audit)[0])
    assert [e["type"] for e in card["linking_evidence"]] == ["Physical interaction"]
    assert (card["relation_count"], card["evidence_strength"], card["top_relation"]) == (1, 0.7, "Physical interaction")
    assert card["structure_type"] == "Unknown" and card["audit"]["directed_reading"] is False
    assert card["hypothesis"].startswith("The Dlgap1 and Shank2 proteins interact")

    audit.write_text(json.dumps([{"pair": ["DLGAP1", "SHANK2"], "cards": ["A1"], "verdict": "reword",
                                  "directed_reading": True, "mechanism": "Dlgap1 recruits Shank2 to the synapse",
                                  "label": "", "note": "recruitment", "pmids": ["1"]}]))
    card = with_directed_hypothesis(apply_directed_audit([base], audit)[0])
    assert card["hypothesis"].startswith("Dlgap1 recruits Shank2 to the synapse. Loss of Dlgap1 may weaken this effect")
    assert card["relation_count"] == 2
