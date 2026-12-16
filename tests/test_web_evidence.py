"""Human interactions, complexes, regulation, cellular components, STRING, co-expression and counting."""

import gzip
import sys
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "src")]

import relations  # noqa: E402
from inputs import input_path, input_version  # noqa: E402
from tsugiito.hypothesis_builder import count_types, strength_sum  # noqa: E402

ORTH = {(g.upper(), str(i), f"HGNC:{i}"): g for i, g in enumerate(("Aa", "Bb", "Cc"), 1)}


def biogrid_row(a, b, throughput, taxon="9606", kind="physical"):
    row = [""] * 24
    row[1], row[2], row[7], row[8] = a, b, {"1": "Aa"}.get(a, a), {"2": "Bb"}.get(b, b)
    row[12], row[14], row[15], row[16], row[17] = kind, "PUBMED:11", taxon, taxon, throughput
    return "\t".join(row) + "\n"


@pytest.fixture
def physical(tmp_path):
    def load(human, mouse=""):
        base = tmp_path / "interaction/ppi"
        (base / "biogrid/raw").mkdir(parents=True, exist_ok=True)
        (base / "intact/raw").mkdir(parents=True, exist_ok=True)
        for key, text in (("biogrid_human", human), ("biogrid_mouse", mouse)):
            input_path(tmp_path, key).write_text(text)
        with ZipFile(base / "intact/raw/mouse.zip", "w") as z:
            z.writestr("mouse.txt", "")
        mapping = tmp_path / "mapping/mgi/raw"
        mapping.mkdir(parents=True, exist_ok=True)
        (mapping / "MRK_SwissProt_TrEMBL.rpt.txt").write_text("")
        wanted = {("Aa", "Bb"), ("Aa", "Aa")}
        return relations.load_physical(tmp_path, lambda g: g, wanted, ORTH)[0]
    return load


@pytest.mark.parametrize("row, kept", [
    (("1", "2", "Low Throughput"), True),
    (("2", "1", "High Throughput|Low Throughput"), True),
    (("1", "2", "High Throughput"), False),
    (("1", "99", "Low Throughput"), False),  # no one-to-one ortholog
    (("1", "1", "Low Throughput"), False),
    (("1", "2", "Low Throughput", "9606", "genetic"), False),
])
def test_human_records(physical, row, kept):
    assert (dict(physical(biogrid_row(*row))) == {("Aa", "Bb"): {"BioGRID human": {"11"}}}) is kept


def context(physical=None, complexes=None, string=None, coexpress=None, regulation=None):
    return dict(
        canonical={}, limits=dict(max_terms_per_row=3, list_members_max=10), direct={}, curated={},
        ligands={}, receptors={}, regulation=regulation or {}, indexes={}, paralogs={}, cells={}, aliases={},
        mp_names={},
        a8=dict(settings=dict(physical_rank=3, coexpression_rank=1000), physical=physical or {},
                complexes=complexes or {}, string=string or {}, coexpress=coexpress or {},
                impc=defaultdict(set), hpo=defaultdict(set)),
    )


@pytest.mark.parametrize("sources, found", [
    (["BioGRID"], "mice"), (["IntAct"], "mice"), (["BioGRID human"], "humans"),
    (["BioGRID", "BioGRID human"], "mice and humans"),
])
def test_species_label(sources, found):
    ctx = context(physical={("Aa", "Bb"): {s: {"11"} for s in sources}})
    (row,) = relations.find_relations("Aa", "Bb", ctx)
    assert row["text"].startswith(f"Found in {found}；")


def test_complex_row():
    entry = (2, 7, "AB complex", "humans", ("12",))
    (row,) = relations.find_relations("Aa", "Bb", context(complexes={("Aa", "Bb"): {entry}}))
    assert row["type"] == "Protein complex" and row["gate"]
    assert row["text"].startswith("AB complex; CORUM 7, found in humans")


def test_complex_and_interaction_count_once():
    assert count_types({"Protein complex", "Physical interaction", "Shared pathway"}) == 2
    assert count_types({"Protein complex"}) == 1
    assert strength_sum({"Protein complex": 0.9, "Physical interaction": 0.4, "Shared pathway": 0.5}) == pytest.approx(1.4)


def test_string_counts_with_physical_interaction():
    ctx = context(physical={("Aa", "Bb"): {"BioGRID": {"11"}}}, string={("Aa", "Bb"): 712})
    rows = relations.find_relations("Aa", "Bb", ctx)
    assert [r["type"] for r in rows] == ["Physical interaction", "Experimental protein links"]
    assert rows[1]["gate"] and rows[1]["text"] == f"STRING {input_version('string_links')} experimental score 0.712"
    assert count_types(r["type"] for r in rows) == 1
    assert strength_sum({"Physical interaction": 0.4, "Experimental protein links": 0.8, "Protein complex": 0.6}) == 0.8


@pytest.mark.parametrize("z, linked", [(3.4973, True), (3.49, False)])
def test_coexpression_threshold(z, linked):
    rows = relations.find_relations("Aa", "Bb", context(coexpress={("Aa", "Bb"): z}))
    assert [(r["type"], r["gate"]) for r in rows] == ([("Co-expression", True)] if linked else [])


def test_coexpression_value_is_the_mean_of_both_directions(tmp_path):
    mapping = tmp_path / "mapping/mgi/raw"
    mapping.mkdir(parents=True)
    (mapping / "MGI_EntrezGene.rpt.txt").write_text(
        "".join(f"MGI:{i}\t{g}\tO\t\t\t\t\t\t{i}\n" for i, g in enumerate(("Aa", "Bb", "Cc"), 1)))
    path = tmp_path / "expression/coexpressdb/raw"
    path.mkdir(parents=True)
    with ZipFile(input_path(tmp_path, "coxpresdb"), "w") as z:
        z.writestr("1", "2\t4.0\n3\t5.0\n")
        z.writestr("2", "1\t3.0\n")
    values = relations.load_coexpression(tmp_path, {("Aa", "Bb"), ("Aa", "Cc")}, lambda g: g)
    assert values == {("Aa", "Bb"): 3.5, ("Aa", "Cc"): 5.0}


def test_regulation_keeps_direction_sign_and_papers(tmp_path):
    base = tmp_path / "interaction/regulation"
    (base / "collectri/raw").mkdir(parents=True)
    (base / "trrust/raw").mkdir(parents=True)
    header = ("source\ttarget\tsource_genesymbol\ttarget_genesymbol\tis_directed\tis_stimulation\tis_inhibition\t"
              "consensus_direction\tconsensus_stimulation\tconsensus_inhibition\tsources\treferences\n")
    (base / "collectri/raw/collectri_mouse.tsv").write_text(
        header + "P1\tP2\tAa\tBb\tTrue\tTrue\tFalse\tTrue\tTrue\tFalse\tx\tCollecTRI2:11;TRRUST:12\n"
        + "P1\tP3\tAa\tCc\tTrue\tFalse\tFalse\tTrue\tFalse\tFalse\tx\tCollecTRI2:13\n")
    (base / "trrust/raw/trrust_rawdata.mouse.tsv").write_text("Aa\tBb\tActivation\t12;14\nCc\tAa\tUnknown\t15\n")
    regulation = relations.load_regulation(tmp_path, lambda g: g)
    edge = regulation[("Aa", "Bb")][("Aa", "Bb")]
    assert edge == dict(signs={1}, sources={"CollecTRI", "TRRUST"}, pmids={"11", "12", "14"})
    ctx = context(regulation=regulation)
    (row,) = relations.find_relations("Aa", "Bb", ctx)
    assert (row["type"], row["text"], row["edges"]) == (
        "Transcriptional regulation", "Aa→（＋）Bb〔CollecTRI、TRRUST〕", (("Aa", "Bb", 1),))
    (row,) = relations.find_relations("Cc", "Aa", ctx)
    assert row["text"] == "Aa→（符号不明）Cc〔CollecTRI〕；Cc→（符号不明）Aa〔TRRUST〕" and row["edges"] == ()
    assert relations.raw_value("Transcriptional regulation", "Aa", "Bb", ctx, {})[:2] == (2, 3)


def test_cellular_components_use_papers_parents_and_specificity(tmp_path):
    (tmp_path / "ontology/go/raw").mkdir(parents=True)
    (tmp_path / "gene-function/go/raw").mkdir(parents=True)
    (tmp_path / "ontology/go/raw/go-basic.obo").write_text(
        "[Term]\nid: GO:1\nname: cell\nnamespace: cellular_component\n\n"
        "[Term]\nid: GO:2\nname: synapse\nnamespace: cellular_component\nrelationship: part_of GO:1\n\n"
        "[Term]\nid: GO:3\nname: binding\nnamespace: molecular_function\n")
    lines = [("MGI:1", "Aa", "GO:2", "PMID:1", "IDA"), ("MGI:2", "Bb", "GO:2", "PMID:2", "IMP"),
             ("MGI:3", "Cc", "GO:2", "GO_REF:1", "IEA"), ("MGI:4", "Dd", "GO:1", "PMID:3", "IDA")]
    with gzip.open(tmp_path / "gene-function/go/raw/mgi.gaf.gz", "wt") as stream:
        for marker, gene, term, ref, code in lines:
            stream.write(f"MGI\t{marker}\t{gene}\t\t{term}\t{ref}\t{code}\t\tC\n")
    names, groups, limit = relations.cellular_components(tmp_path, {}, lambda g: g)
    assert groups == {"GO:2": {"Aa", "Bb"}, "GO:1": {"Aa", "Bb", "Dd"}}
    assert names["GO:2"] == "synapse" and limit == 1
