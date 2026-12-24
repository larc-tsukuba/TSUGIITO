"""Unit and reference checks for Orphanet navigation."""
import importlib.util
import json
import unittest
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("disease_classes", ROOT / "pipeline/disease_classes.py")
dc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dc)
WEB = ROOT / "docs/data"
CACHE = ROOT / ".cache/classes"


def branch(number, *children):
    item = ET.fromstring(f"""
        <Children>
          <DisorderClassificationNodeAssociation>
            <Disorder><OrphaCode>{number}</OrphaCode><Name>Label {number}</Name></Disorder>
          </DisorderClassificationNodeAssociation>
          <ChildrenList/>
        </Children>""")
    item.find("ChildrenList").extend(children)
    return item


class TestDiseaseClasses(unittest.TestCase):
    def test_distinct_contexts_and_shared_children(self):
        roots = [
            branch(1, branch(3, branch(10), branch(10)), branch(4, branch(12))),
            branch(2, branch(3, branch(11)), branch(4, branch(12))),
            branch(5, branch(13)),
        ]
        result = dc.navigation(roots, {"ORPHA:3", "ORPHA:10", "ORPHA:11", "ORPHA:12"})
        nodes = result["nodes"]
        self.assertEqual(result["categories"], ["ORPHA:1", "ORPHA:2"])
        first, shared = nodes["ORPHA:1"]["children"]
        second, also_shared = nodes["ORPHA:2"]["children"]
        self.assertEqual(shared, also_shared)
        self.assertNotEqual(first, second)
        self.assertEqual(nodes[first]["orpha"], nodes[second]["orpha"])
        self.assertEqual(nodes[first]["ids"], ["ORPHA:10", "ORPHA:3"])
        self.assertEqual(nodes[second]["ids"], ["ORPHA:11", "ORPHA:3"])
        self.assertNotIn("ORPHA:12", nodes)

    def test_complete_paths(self):
        data = json.loads((WEB / "disease_classes.json").read_bytes())
        index = json.loads((WEB / "disease.json").read_bytes())
        self.assertEqual(data["version"], index["version"])
        nodes = data["nodes"]
        self.assertEqual(len(data["categories"]), 30)
        self.assertIn("ORPHA:101952", nodes["ORPHA:97978"]["children"])
        diabetes = nodes["ORPHA:101952"]
        self.assertEqual(len(diabetes["ids"]), 32)
        self.assertEqual(sorted(len(nodes[k]["ids"]) for k in diabetes["children"]), [3, 5, 5, 6, 13])
        seen = set()
        pending = [(key, ()) for key in data["categories"]]
        while pending:
            key, path = pending.pop()
            self.assertNotIn(key, path)
            node = nodes[key]
            ids = set(node["ids"])
            self.assertTrue(ids and ids <= index["diseases"].keys())
            self.assertEqual(len(ids), len(node["ids"]))
            if node["orpha"] in index["diseases"]:
                self.assertIn(node["orpha"], ids)
            for child in node["children"]:
                self.assertTrue(set(nodes[child]["ids"]) <= ids)
                pending.append((child, path + (key,)))
            seen.add(key)
        self.assertEqual(seen, nodes.keys())
        union = {k for key in data["categories"] for k in nodes[key]["ids"]}
        self.assertEqual(len(union), 3342)

    @unittest.skipUnless(CACHE.exists(), "Run disease_classes.py --fetch for independent XML path checks")
    def test_every_xml_path(self):
        # Start from the matching disease IDs and walk upwards independently of the builder.
        index = json.loads((WEB / "disease.json").read_bytes())["diseases"]
        expected = defaultdict(set)
        for line in (ROOT / "pipeline/disease_classes.sha256").read_text().splitlines():
            tree = ET.parse(CACHE / line.split()[1])
            parents = {child: parent for parent in tree.iter() for child in parent}
            codes = {parents[parents[d]]: "ORPHA:" + d.findtext("OrphaCode") for d in tree.iter("Disorder")}
            for item, disease in codes.items():
                if disease not in index:
                    continue
                path = [item]
                while path[-1].tag != "RootNode":
                    path.append(parents[parents[path[-1]]])
                names = tuple(codes[n] for n in reversed(path))
                for i, part in enumerate(reversed(path), start=1):
                    if len(part.find("ChildrenList")):
                        expected[names[:i]].add(disease)

        actual = defaultdict(set)
        data = json.loads((WEB / "disease_classes.json").read_bytes())
        todo = [((), key) for key in data["categories"]]
        while todo:
            path, key = todo.pop()
            node = data["nodes"][key]
            path += (node["orpha"],)
            actual[path].update(node["ids"])
            todo.extend((path, child) for child in node["children"])
        self.assertEqual(actual.keys(), expected.keys())
        for path, members in expected.items():
            self.assertEqual(actual[path], members, path)
