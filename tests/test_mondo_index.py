"""Run with python -m unittest discover -s tests -p test_mondo_index.py -v."""
import importlib.util
import unittest
from collections import Counter
from graphlib import CycleError
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("mondo_index", ROOT / "pipeline/mondo_index.py")
mi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mi)

EXAMPLE = r'''
[Term]
id: MONDO:0700096
name: human disease

[Term]
id: MONDO:0000002
name: first disorder
is_a: MONDO:0700096 ! human disease
synonym: "Example \"A\"" EXACT []
synonym: "EX" EXACT ABBREVIATION []
synonym: "unverified" EXACT [OMIM:1]
synonym: "misc" BROAD []
synonym: "retired alias" EXACT DEPRECATED []
xref: EFO:0123456
property_value: skos:exactMatch Orphanet:23
property_value: skos:exactMatch Orphanet:24
property_value: skos:exactMatch UMLS:C1234567
property_value: skos:exactMatch EFO:0000400
property_value: skos:exactMatch EFO:0000400

[Term]
id: MONDO:0000003
name: another disorder
is_a: MONDO:0700096
is_a: MONDO:0000002 {source="test"}
is_a: MONDO:0000005
property_value: skos:exactMatch UMLS:C1234567
property_value: skos:exactMatch Orphanet:25

[Term]
id: MONDO:0000004
name: obsolete
is_a: MONDO:0700096
is_obsolete: true
property_value: skos:exactMatch Orphanet:25

[Term]
id: MONDO:0000005
name: outside the human disease hierarchy

[Term]
id: HP:0000006
name: a phenotype
'''


class TestMondoIndex(unittest.TestCase):
    def test_only_current_human_terms_and_one_to_one_links(self):
        result = mi.parse_obo(EXAMPLE)
        self.assertEqual(set(result), {mi.HUMAN, "MONDO:0000002", "MONDO:0000003"})
        first = result["MONDO:0000002"]
        self.assertEqual(first["aliases"], ["EX", 'Example "A"'])
        self.assertEqual(first["exact"], ["EFO:0000400"])
        second = result["MONDO:0000003"]
        self.assertEqual(second["exact"], ["ORPHA:25"])
        self.assertEqual(second["parents"], ["MONDO:0000002", mi.HUMAN])
        self.assertEqual(second["other_parents"], ["MONDO:0000005"])

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            mi.verify(b"unreviewed release")
        with self.assertRaises(CycleError):
            mi.parse_obo(EXAMPLE.replace("name: human disease", "name: human disease\nis_a: MONDO:0000003"))
        with self.assertRaises(ValueError):
            mi.parse_obo(EXAMPLE.replace("is_a: MONDO:0000005", "is_a: MONDO:0999999"))


@unittest.skipUnless(mi.DEFAULT_PATH.is_file(), "Fetch the pinned release to run snapshot checks")
class TestMondoRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = mi.load_mondo()

    def test_paths(self):
        def check(*numbers):
            ids = [f"MONDO:{n:07d}" for n in numbers]
            for parent, child in zip(ids, ids[1:]):
                self.assertIn(parent, self.data[child]["parents"])

        check(7770006, 5151, 2356, 1933, 5015, 5147)
        check(7770006, 4335, 2356, 1933, 5015, 5148)
        check(7770007, 5066, 2908, 5015)
        check(7770006, 4995, 5385, 473, 5044, 1134)
        self.assertEqual(len(self.data["MONDO:0005147"]["parents"]), 3)
        self.assertEqual(sum("MONDO:7770006" in v["parents"] for v in self.data.values()), 19)

    def test_mappings(self):
        self.assertEqual(len(self.data), 22959)
        exact = [ref for t in self.data.values() for ref in t["exact"] + t["medgen"]]
        self.assertEqual(len(exact), len(set(exact)))
        self.assertEqual(Counter(ref.split(":")[0] for ref in exact),
                         {"ORPHA": 8295, "UMLS": 21204, "MEDGEN": 21204, "EFO": 2352})
        diabetes = self.data["MONDO:0005015"]
        self.assertIn("DM", diabetes["aliases"])
        self.assertEqual(diabetes["exact"], ["EFO:0000400", "UMLS:C0011849"])
        self.assertEqual(diabetes["medgen"], ["MEDGEN:8350"])
        self.assertIn("ORPHA:209902", self.data["MONDO:0016203"]["exact"])
