"""The strains of a card carry the papers of their allele, the alleles the cited papers used are kept, and the Cre
lines of a phenotype are those in published MGI genotypes."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import cre_lines  # noqa: E402
import imsr_strains  # noqa: E402
import phenotypes  # noqa: E402


def test_the_papers_of_an_allele_are_counted_once_and_only_with_a_pubmed_id(tmp_path, monkeypatch):
    def line(length, **values):
        return [values.get(f"c{i}", "0").encode() for i in range(length)]

    tables = {
        "acc_logicaldb": [line(3, c0="1", c1="MGI"), line(3, c0="29", c1="PubMed")],
        "acc_accession": [line(9, c1="111", c4="29", c5="1", c6="1", c8="1"), line(9, c1="222", c4="29", c5="2", c6="1", c8="1"),
                          line(9, c1="J:3", c4="1", c5="3", c6="1", c8="1"),  # a data submission
                          line(9, c1="MGI:9", c4="1", c5="7", c6="11", c8="1"), line(9, c1="MGI:8", c4="1", c5="7", c6="11", c8="0"),
                          line(9, c1="MGI:10", c4="1", c5="8", c6="11", c8="1")],
        "mgi_reference_assoc": [line(5, c1=ref, c2="7", c3="11", c4=kind) for ref, kind in
                                (("1", "1011"), ("1", "1013"), ("2", "1013"), ("3", "1012"))] + [line(5, c1="1", c2="8", c3="2")],
        "all_allele": [line(11, c0="7", c8="A<tm1>"), line(11, c0="8", c8="A<tm2>")],
    }
    monkeypatch.setattr(phenotypes, "dump_rows", lambda _, table: iter(tables[table]))
    (tmp_path / "dump").write_bytes(b"x")
    assert phenotypes.allele_papers(tmp_path / "dump") == {"A<tm1>": ("MGI:9", 2), "A<tm2>": ("MGI:10", 0)}


def test_the_allele_of_the_paper_is_named_before_the_others(tmp_path):
    base = tmp_path / "phenotype/mgi/raw"
    base.mkdir(parents=True)
    for name in ("ALL_IMPC_EM", "KOMP_Allele", "EUCOMM_Allele", "NorCOMM_Allele"):
        (base / f"{name}.rpt").write_text("")

    def write(name, rows):
        (base / name).write_text("".join("\t".join(row) + "\n" for row in rows))

    write("MGI_PhenotypicAllele.rpt", [("MGI:1", "A<tm1>", "", "Targeted", "Null/knockout", "", "MGI:100"),
                                       ("MGI:2", "A<tm2>", "", "Targeted", "Conditional ready", "", "MGI:100"),
                                       ("MGI:3", "B<tm1>", "", "Targeted", "Null/knockout", "", "MGI:200")])
    write("MGI_GenePheno.rpt", [("A<tm1>/A<+>", "A<tm1>|A<+>", "MGI:1", "", "MP:1", "11", "MGI:100", "MGI:50")])
    write("MGI_PhenoGenoMP.rpt", [("A<tm2>/A<tm2>,B<tm1>/B<+>", "", "", "MP:1", "11", "MGI:100"),
                                  ("A<tm2>/A<tm2>,B<tm1>/B<+>", "", "", "MP:old", "12", "MGI:100")])
    found = phenotypes.annotated_alleles(tmp_path, {"MP:old": "MP:2"})
    assert found["MGI:100", "MP:1", "11"] == {"A<tm1>"}  # the filtered allele stands before the floxed one
    assert found["MGI:100", "MP:2", "12"] == {"A<tm2>"}  # no other allele in this paper
    assert found["MGI:200", "MP:2", "12"] == {"B<tm1>"}


def test_a_strain_of_a_cited_allele_is_kept_beyond_the_third():
    def detail(stock, allele):
        return {"mgi_id": "MGI:1", "kind": "null", "repository": "R", "strain": stock, "url": "", "states": "sperm",
                "strain_name": "", "background": "", "allele_symbol": allele, "allele_type": ""}

    details = [detail(f"S{i}", allele) for i, allele in enumerate(("a", "b", "", "c", "d", "d", "a"))]
    remaining = {}
    entry = imsr_strains.table([{"mgi_id": "MGI:1"}], details, {"d": ("MGI:9", 4), "a": ("MGI:7", 0)},
                               {"MGI:1": {"a", "d"}}, remaining=remaining)["MGI:1"]["null"]
    assert [r[1] for r in remaining["MGI:1"]["null"]] == ["S2", "S3", "S5", "S6"]
    assert entry["total"] == 7
    # the alleles of the papers first, the one of most papers before the other, then the rest in the order of the data
    assert [row[1] for row in entry["strains"]] == ["S4", "S0", "S1"]
    assert [row[8:] for row in entry["strains"]] == [[4, "MGI:9"], [0, "MGI:7"], [None, ""]]


def test_a_strain_of_every_cited_allele_is_kept_beyond_the_third():
    def detail(stock, allele):
        return {"mgi_id": "MGI:1", "kind": "null", "repository": "R", "strain": stock, "url": "", "states": "sperm",
                "strain_name": "", "background": "", "allele_symbol": allele, "allele_type": ""}

    details = [detail(f"S{i}", allele) for i, allele in enumerate("abcde")]
    entry = imsr_strains.table([{"mgi_id": "MGI:1"}], details, {}, {"MGI:1": {"e"}})["MGI:1"]["null"]
    assert [row[1] for row in entry["strains"]] == ["S4", "S0", "S1"]


def test_cre_order_counts_distinct_papers_before_stock_and_display_limits():
    genotypes = [("MP:2", {str(p)}, {"General"}) for p in range(1, 196)]
    genotypes += [("MP:1", {str(p)}, {"General"}) for p in range(201, 210)]
    genotypes += [("MP:1", {"301", "302"}, {"Special"}),
                  ("MP:3", {"201", "202"}, {"General"}),
                  ("MP:3", {"301"}, {"Special", "Z"}),
                  ("MP:1", {"401"}, {"A"})]
    alleles = {name: (set(), "", name) for name in ("General", "Special", "Z", "A")}
    held = {name: {"total": 1, "strains": []} for name in ("Special", "Z")}
    records = [(*row, ("A",), "MGI:123") for row in genotypes]
    by_term = cre_lines.lines_by_term(records, lambda t: {"MP:1"} if t == "MP:3" else set(),
                                      alleles, {}, held=held)
    lines = by_term["MP:1"]
    assert [(line["cre"], line["of_this_phenotype"]) for line in lines] == [
        ("General", 9), ("Special", 2), ("Z", 1), ("A", 1)]
    assert lines[0]["papers"] == [str(p) for p in range(201, 210)]
    assert all(line["total_phenotype_papers"] == 12 for line in lines)
    assert by_term["MP:3"][0]["total_phenotype_papers"] == 3


def test_cre_evidence_includes_reporters_and_nonconditional_alleles(tmp_path):
    base = tmp_path / "phenotype/mgi/raw"
    base.mkdir(parents=True)
    alleles = [
        ("Kdr<tm2>", "Reporter|Null/knockout", "Kdr"),
        ("Ctnna1<tm1>", "Conditional ready", "Ctnna1"),
        ("Rosa<red>", "Conditional ready|Reporter", "Rosa"),
        ("Tg(Pax6-cre,GFP)2Pgr", "Recombinase", ""),
        ("Tg(Pdgfb-icre/ERT2,-EGFP)1Frut", "Recombinase", ""),
        ("Tg(A-flp)1", "Recombinase", ""),
        ("Tg(A-Creb1)2", "Inserted expressed sequence", ""),
    ]
    (base / "MGI_PhenotypicAllele.rpt").write_text("".join(
        f"MGI:{i}\t{s}\t\t\t{tags}\t\t\t{gene}\t\n" for i, (s, tags, gene) in enumerate(alleles)))
    rows = [
        ("Kdr<tm2>/Kdr<tm2>,Tg(Pax6-cre,GFP)2Pgr/0", "11"),
        ("Ctnna1<tm1>/Ctnna1<tm1>,Rosa<red>/Rosa<+>,Tg(Pdgfb-icre/ERT2,-EGFP)1Frut/0", "12"),
        ("Kdr<tm2>/0,Ctnna1<tm1>/0,Tg(Pax6-cre,GFP)2Pgr/0", "11"),
        ("Tg(Pax6-cre,GFP)2Pgr/0", "13"),
        ("Kdr<tm2>/0", "14"),
        ("Tg(A-flp)1/0,Tg(A-Creb1)2/0", "15"),
        ("Tg(Pax6-cre,GFP)2Pgr/0", "J:16"),
    ]
    (base / "MGI_PhenoGenoMP.rpt").write_text("".join(
        f"{s}\t\t\tMP:1\t{ref}\t\tMGI:{i}\n" for i, (s, ref) in enumerate(rows)))
    found, records = cre_lines.cre_genotypes(tmp_path, {})
    pax, pdg = cre_lines.lines_by_term(found, lambda _: set(), records, {})["MP:1"]
    assert pax["total_phenotype_papers"] == 3 and pax["papers"] == ["11", "13"]
    assert pax["evidence"]["11"] == [("MGI:0", ("Kdr",)), ("MGI:2", ("Ctnna1", "Kdr"))]
    assert pax["evidence"]["13"] == [("MGI:3", ())]
    assert pdg["evidence"] == {"12": [("MGI:1", ("Ctnna1",))]}


def test_transgene_synonyms_require_unique_consistent_mgi_ids(tmp_path):
    report = tmp_path / "MGI_PhenotypicAllele.rpt"
    old = "Tg(MC1neopA-hCD2p-c-Maf-LCR)21Card"
    primary = "Tg(CD2-Maf)21Arak"
    rows = [("MGI:7345820", primary, "other|" + old + "|Tg(shared)|Tg(primary)"),
            ("MGI:2", "Tg(second)", "Tg(shared)"), ("MGI:3", "Tg(third)", "Tg(mismatch)")]
    report.write_text("".join("\t".join([aid, symbol] + [""] * 9 + [aliases]) + "\n"
                              for aid, symbol, aliases in rows))
    papers = {primary: ("MGI:7345820", 0), "Tg(primary)": ("MGI:4", 2), "Tg(third)": ("MGI:5", 1)}
    names = [old, "Tg(shared)", "Tg(primary)", "Tg(mismatch)", old + " / Tg(other)", old.lower()]
    details = [dict(allele_symbol=x, strain_name="B6-" + x) for x in names]
    fixed = imsr_strains.resolve_transgenes(details, report, papers)
    assert [r["allele_symbol"] for r in fixed] == [primary, *names[1:4], primary + " / Tg(other)", names[5]]
    assert fixed[0]["strain_name"] == "B6-" + old
    assert imsr_strains.papers_of(fixed[0]["allele_symbol"], papers) == [0, "MGI:7345820"]


def test_transgene_links_follow_stock_components_without_adding_papers():
    papers = {"Ada<tm1Mw>": ("MGI:1857117", 44), "Tg(PLADA)4118Rkmb": ("MGI:2683027", 10),
              "Tg(A/B)1": ("MGI:9", 0)}
    assert imsr_strains.papers_of("Ada<tm1Mw> / Tg(PLADA)4118Rkmb", papers) == [
        None, "", ["MGI:1857117", "MGI:2683027"]]
    assert imsr_strains.papers_of("Tg(A/B)1 / unknown", papers) == [None, "", ["MGI:9", ""]]
    assert imsr_strains.papers_of("Tg(A/B)1", papers) == [0, "MGI:9"]
    assert imsr_strains.papers_of("Tg(Itgax-Aire)ESytwu", papers) == [None, ""]
    assert imsr_strains.papers_of("Ada<tm1Mw> / Other<tm1>", papers) == [None, ""]


def test_jax_comparison_keeps_exact_nonexact_and_missing_separate(tmp_path, monkeypatch):
    tables = {
        "acc_logicaldb": [[b"1", b"MGI"], [b"22", b"JAX Registry"]],
        "prb_strain_genotype": [[b"", b"5", b"8", b"a"], [b"", b"6", b"8", b"b"]],
        "voc_term": [[b"a", b"32", b"Exact"], [b"b", b"32", b"Not Exact"]],
        "acc_accession": [
            [b"", stock, b"", b"", b"22", key, b"10", b"", b"1"]
            for stock, key in [(b"100", b"5"), (b"101", b"6"), (b"102", b"7")]
        ] + [[b"", b"MGI:8", b"", b"", b"1", b"8", b"12", b"", b"1"]],
    }
    monkeypatch.setattr(imsr_strains, "dump_rows", lambda _, table: iter(tables[table]))
    (tmp_path / "dump").write_bytes(b"x")
    assert imsr_strains.genotype_matches(tmp_path / "dump") == {
        "JAX:000100": {"MGI:8": "Exact"}, "JAX:000101": {"MGI:8": "Not Exact"}
    }
