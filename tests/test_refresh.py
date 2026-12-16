"""The rules of the scripts that rewrite the side tables, on small made-up inputs."""

import gzip
import sys
from pathlib import Path

REFRESH = Path(__file__).resolve().parents[1] / "pipeline" / "refresh"
sys.path.insert(0, str(REFRESH))

import imsr  # noqa: E402
import pathology_calls  # noqa: E402
import topic_papers  # noqa: E402
from common import rows_of, write_table  # noqa: E402


def strain(kind, name, repository="JAX", states=("live",), allele="A<tm1>"):
    return {"kind": kind, "allele": allele, "allele_type": "Targeted", "source": "mgi", "repository": repository,
            "strain": name, "states": list(states), "orderable": states != ("archived",), "url": "u"}


def test_same_rows_give_the_same_bytes(tmp_path):
    first, second = tmp_path / "a.tsv.gz", tmp_path / "b.tsv.gz"
    for path in (first, second):
        write_table(path, "# note", ["x", "y"], [["1", "a\tb"]])
    assert first.read_bytes() == second.read_bytes()
    assert list(rows_of(first)) == [{"x": "1", "y": "a\tb"}]


def test_a_transgene_counts_only_for_the_gene_it_expresses():
    tg = "Tg(Col2a1-Npr2)2Gar"
    components = {tg: {"expresses": {"Npr2": ""}, "attributes": set()}}
    assert imsr.verdict("Npr2", tg, components, {})[0]
    assert not imsr.verdict("Col2a1", tg, components, {})[0]
    assert not imsr.verdict("Npr2", "Tg(Col2a1-Npr2*B1)2Gar", {}, {})[0]  # recorded nowhere


def test_strain_tables():
    alleles = [strain("null", f"S{i}", repository) for i, repository in enumerate("DCBA")]
    alleles += [strain("null", "old", states=("archived",)), strain("overexpression", "T", allele="Tg(X-B)1")]
    kinds, named, details = imsr.tables({"MGI:1": {"symbol": "A", "alleles": alleles}}, {}, {}, {})
    assert kinds == [["MGI:1", "A", "null", "A,B,C,D"]]
    assert [(row[3], row[4], row[7]) for row in named] == [(1, 4, "A"), (2, 4, "B"), (3, 4, "C")]
    assert len(details) == 5  # the archived strain is listed, the transgene nothing confirms is not


def test_pathology_verdicts():
    call = {"colony_id": "c", "zygosity": "homozygote", "pipeline_stable_id": "p", "parameter_stable_id": "q",
            "phenotyping_center": "z", "marker_symbol": "G", "mp_term_name": "t", "parameter_name": "Spleen"}

    def run(hits, mutants, sexes=("female",), second=0):
        sizes = dict(zip(("female", "male"), (mutants, second)))
        groups = {("c", "homozygote", "p", "q", sex): {i: {"MP:2"} if i < hits else set() for i in range(sizes[sex])}
                  for sex in sexes}
        pools = {("z", "p", "q", sex): {i: set() for i in range(100)} for sex in sexes}
        calls = {("homozygote", "MGI:1", "MP:1"): [{**call, "sex": sex} for sex in sexes]}
        return pathology_calls.verdicts(calls, groups, pools, {"MP:1": {"MP:2"}})[0][5]

    assert run(6, 8) == "significant"  # the narrower term counts for the broader call
    assert run(1, 8) == "not_significant"
    assert run(3, 3) == "undecided"
    assert run(1, 8, ("female", "male"), second=2) == "undecided"  # one sex is too small to judge


def test_paper_cache(tmp_path):
    for name, line in (("1.jsonl.gz", '["7", 2026, []]\n["8", 2020, ["D005123"]]\n'), ("2.jsonl.gz", '["7", 2026, ["D008168"]]\n')):
        (tmp_path / name).write_bytes(gzip.compress(line.encode()))
    mesh, unnamed = topic_papers.read_cache(tmp_path, {"7", "8"})
    assert mesh == {"7": (2026, ["D008168"]), "8": (2020, ["D005123"])} and unnamed == set()  # the later reading wins
    assert topic_papers.mesh_of(tmp_path, {"7", "8", "9"}, offline=True) == mesh


def test_imsr_limit_counts_strains_not_rows(tmp_path, monkeypatch):
    calls = []
    body = b"Nomenclature\tStrain ID\n" + b"one\t42\n" * 1200
    monkeypatch.setattr(imsr, "REPOSITORIES", {"example": 500})
    monkeypatch.setattr(imsr, "ask", lambda url: calls.append(url) or body)
    monkeypatch.setattr(imsr.time, "sleep", lambda _: None)
    imsr.download(tmp_path)
    assert len(calls) == 1


def test_retry_partial_http_response(monkeypatch):
    import common
    import io

    attempts = iter([None, b"complete"])

    def open_url(*args, **kwargs):
        data = next(attempts)
        if data is None:
            raise common.IncompleteRead(b"partial")
        return io.BytesIO(data)

    monkeypatch.setattr(common.urllib.request, "urlopen", open_url)
    monkeypatch.setattr(common.time, "sleep", lambda _: None)
    assert common.ask("https://example.org", tries=2) == b"complete"
