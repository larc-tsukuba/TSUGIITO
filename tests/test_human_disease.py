"""Run with python -m unittest discover -s tests -p test_human_disease.py."""
import importlib.util
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("human_disease", ROOT / "pipeline/human_disease.py")
hd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hd)


def pair(key, mouse, human, symbol):
    return [
        {"DB Class Key": key, "NCBI Taxon ID": "10090", "Mouse MGI ID": mouse},
        {"DB Class Key": key, "NCBI Taxon ID": "9606", "HGNC ID": human, "Symbol": symbol},
    ]


class TestHumanDisease(unittest.TestCase):
    def test_stable_ids_not_symbols_or_transitive_closure(self):
        rows = (pair("1", "MGI:1", "HGNC:2", "B") + pair("2", "MGI:1", "HGNC:3", "C")
                + pair("3", "MGI:2", "HGNC:2", "B"))
        genes = hd.orthologs(rows, {"A": "MGI:1", "C": "MGI:2", "B": "MGI:3"})
        self.assertEqual([x["id"] for x in genes["A"]], ["HGNC:2", "HGNC:3"])
        self.assertEqual(genes["C"], [{"id": "HGNC:2", "symbol": "B"}])
        self.assertEqual(genes["B"], [])
        with self.assertRaises(ValueError):
            hd.orthologs(rows + pair("1", "MGI:2", "HGNC:3", "C"), {})

    def test_source_evidence_and_deduplication(self):
        term = ET.fromstring("""
            <Disorder><OrphaCode>1</OrphaCode><Name>Example</Name><Active>true</Active>
            <SynonymList><Synonym>Short</Synonym><Synonym>Short</Synonym></SynonymList></Disorder>""")
        record = ET.fromstring("""
            <Disorder><OrphaCode>1</OrphaCode><Name>Previous</Name>
            <DisorderGroup><Name>Subtype of disorder</Name></DisorderGroup>
            <DisorderType><Name>Clinical subtype</Name></DisorderType>
            <DisorderGeneAssociationList/></Disorder>""")
        cause = "Disease-causing somatic mutation(s) in"
        for gene, kind, ref in [(1, cause, 20), (1, cause, 3), (2, "Candidate gene tested in", 4), (3, cause, 5)]:
            record.find("DisorderGeneAssociationList").append(ET.fromstring(f"""
                <DisorderGeneAssociation><Type><Name>{kind}</Name></Type>
                <Gene><GeneExternalReferenceSourceAssociationList><GeneExternalReferenceSourceAssociation>
                <Reference>{gene}</Reference><ExternalReferenceSource><Source>HGNC</Source></ExternalReferenceSource>
                </GeneExternalReferenceSourceAssociation></GeneExternalReferenceSourceAssociationList></Gene>
                <SourceOfValidation>{ref}[PMID]_999999999[PMID]_24763{{PMID]</SourceOfValidation></DisorderGeneAssociation>"""))

        def select():
            return hd.select_diseases([term], [record], {"HGNC:1", "HGNC:2"})

        result = select()["ORPHA:1"]
        self.assertEqual(result["name"], "Example")
        self.assertEqual(result["aliases"], ["Previous", "Short"])
        self.assertEqual(len(result["links"]), 1)
        link = result["links"][0]
        self.assertEqual((link["id"], link["assessment"], link["pmids"]), ("HGNC:1", cause, ["3", "20"]))
        for node, excluded in [(term.find("Active"), "false"), (record.find("DisorderGroup/Name"), "Group of disorders"),
                               (record.find("DisorderType/Name"), "Biological anomaly")]:
            saved = node.text
            node.text = excluded
            self.assertEqual(select(), {})
            node.text = saved

    def test_wrong_release_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            cache = Path(folder)
            first = cache / next(iter(hd.INPUTS))
            first.write_bytes(b"not the pinned input")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                hd.check_inputs(cache, fetch=False)

    def test_shipped_index(self):
        web = ROOT / "docs/data"
        data = json.loads((web / "disease.json").read_bytes())
        self.assertEqual(data["version"], hd.VERSION)
        self.assertEqual(data["genes"].keys(), hd.web_genes(web).keys())
        mapped = {g["id"] for v in data["genes"].values() for g in v}
        for code, record in data["diseases"].items():
            self.assertRegex(code, r"^ORPHA:\d+$")
            self.assertTrue(record["links"])
            self.assertTrue(record["url"].endswith("/" + code.split(":")[1]))
            self.assertEqual(len(record["aliases"]), len(set(record["aliases"])))
            for link in record["links"]:
                self.assertIn(link["id"], mapped)
                self.assertIn(link["assessment"], hd.CAUSAL)
        self.assertEqual(data["genes"]["Cyp7a1"], [{"id": "HGNC:2651", "symbol": "CYP7A1"}])
        self.assertEqual([(code, link["pmids"]) for code, d in data["diseases"].items()
                          for link in d["links"] if link["id"] == "HGNC:2651"], [("ORPHA:209902", ["12093894"])])
