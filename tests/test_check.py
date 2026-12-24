import copy
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

from tools import build, check

ROOT = Path(__file__).resolve().parents[1]
REVISION = "0123456789abcdef0123456789abcdef01234567"
URL = "https://github.com/example/demo"
EXPORTER = "ab" * 32

MANIFEST = {
    "schema_version": 1,
    "title": "Demo",
    "lean": {
        "project": "../../checkouts/demo",
        "modules": ["Demo"],
        "repository": {"url": URL, "rev": REVISION},
    },
    "nodes": [{
        "id": "main",
        "title": "Main theorem",
        "statement": "Demo.main",
        "sources": [{"label": "Proof", "url": f"{URL}/blob/{REVISION}/PROOF.md"}],
        "catalogue": ["P000001"],
    }],
}


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.write("proof-graph.yml", {"repository": "https://github.com/opentanuki/proof-graph",
                                       "revision": "f" * 40, "exporter_sha256": EXPORTER})
        self.write("projects/demo/project.yml", {"name": "Demo", "reference": "P000001",
                                                 "repository": {"url": URL}, "license": "MIT"})
        self.write("graphs/demo-graph/graph.yml", {"id": "G000001", "slug": "demo-graph", "project": "demo",
                                                   "summary": "A demonstration.",
                                                   "contributors": [{"handle": "someone"}]})
        self.manifest = copy.deepcopy(MANIFEST)
        self.graph = {"title": "Demo", "nodes": [{"id": "main", "status": "proved"}],
                      "build": {"exporter_sha256": EXPORTER, "repository": {"url": URL, "rev": REVISION},
                                "allowed_axioms": ["Classical.choice", "Quot.sound", "propext"]}}
        self.save()

    def write(self, name, record):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(record, sort_keys=False), encoding="utf-8")

    def save(self, rehash=True):
        directory = self.root / "graphs/demo-graph"
        raw = (json.dumps(self.manifest, indent=2) + "\n").encode("utf-8")
        (directory / "manifest.json").write_bytes(raw)
        if rehash:
            self.graph["build"]["manifest_sha256"] = hashlib.sha256(raw).hexdigest()
        (directory / "graph.json").write_text(check.serialized(self.graph), encoding="utf-8")

    def problems(self):
        return check.check(self.root)

    def assertProblem(self, text):
        problems = self.problems()
        self.assertTrue(any(text in problem for problem in problems), problems)

    def test_clean(self):
        self.assertEqual(self.problems(), [])

    def test_repository_records(self):
        """The committed records match their schemas, whatever the state of their graphs."""
        for path, schema in [(ROOT / "proof-graph.yml", "tool.schema.json"),
                             *[(p, "project.schema.json") for p in ROOT.glob("projects/*/project.yml")],
                             *[(p, "graph.schema.json") for p in ROOT.glob("graphs/*/graph.yml")]]:
            self.assertEqual(check.schema_errors(check.load_yaml(path), schema, str(path)), [])

    def test_manifest_changed_after_build(self):
        self.manifest["nodes"][0]["title"] = "Renamed"
        self.save(rehash=False)
        self.assertProblem("built from another manifest")

    def test_hand_edited_graph(self):
        path = self.root / "graphs/demo-graph/graph.json"
        path.write_text(json.dumps(self.graph), encoding="utf-8")
        self.assertProblem("not in the form the tool writes")

    def test_graphs_keep_their_own_revisions(self):
        """A graph built from another commit of the project than its neighbours needs no rebuild."""
        shutil.copytree(self.root / "graphs/demo-graph", self.root / "graphs/older")
        self.write("graphs/older/graph.yml", {"id": "G000002", "slug": "older", "project": "demo",
                                              "summary": "An older graph.", "contributors": [{"handle": "someone"}]})
        manifest, graph = copy.deepcopy(self.manifest), copy.deepcopy(self.graph)
        manifest["lean"]["repository"]["rev"] = "1" * 40
        manifest["nodes"][0]["sources"][0]["url"] = f"{URL}/blob/{'1' * 40}/PROOF.md"
        raw = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
        graph["build"] |= {"repository": {"url": URL, "rev": "1" * 40}, "manifest_sha256": hashlib.sha256(raw).hexdigest()}
        (self.root / "graphs/older/manifest.json").write_bytes(raw)
        (self.root / "graphs/older/graph.json").write_text(check.serialized(graph), encoding="utf-8")
        self.assertEqual(self.problems(), [])

    def test_revision_pins(self):
        self.manifest["lean"]["repository"]["rev"] = "main"
        self.save()
        self.assertProblem("lean.repository must name https://github.com/example/demo at a full commit ID")
        self.assertProblem("built from another revision than the manifest names")
        self.manifest["lean"]["repository"] = {"url": "https://github.com/example/other", "rev": REVISION}
        self.save()
        self.assertProblem("lean.repository must name https://github.com/example/demo")

    def test_stale(self):
        """Only graphs whose graph.json is missing or older than their manifest need a build."""
        original = build.ROOT
        build.ROOT = self.root
        self.addCleanup(setattr, build, "ROOT", original)
        self.assertEqual(build.stale(), [])
        self.manifest["lean"]["repository"]["rev"] = "1" * 40
        self.save(rehash=False)
        self.assertEqual(build.stale(), ["demo-graph"])
        (self.root / "graphs/demo-graph/graph.json").unlink()
        self.assertEqual(build.stale(), ["demo-graph"])
        del self.manifest["lean"]["repository"]
        self.save()
        self.assertEqual(build.stale(), ["demo-graph"])

    def test_source_link_at_other_revision(self):
        self.manifest["nodes"][0]["sources"][0]["url"] = f"{URL}/blob/main/PROOF.md"
        self.save()
        self.assertProblem("links into the project at another revision")

    def test_project_path(self):
        self.manifest["lean"]["project"] = "/home/someone/demo"
        self.save()
        self.assertProblem("lean.project must be ../../checkouts/demo")

    def test_open_node_and_axioms(self):
        self.graph["nodes"][0]["status"] = "open"
        self.graph["build"]["allowed_axioms"].append("Demo.axiom")
        self.save()
        self.assertProblem("nodes without proofs: main")
        self.assertProblem("nonstandard axioms Demo.axiom")

    def test_exporter(self):
        self.graph["build"]["exporter_sha256"] = "cd" * 32
        self.save()
        self.assertProblem("another exporter")

    def test_catalogue_identifier(self):
        self.manifest["nodes"][0]["catalogue"] = ["X000001"]
        self.save()
        self.assertProblem("not a catalogue identifier")

    def test_identifiers_and_slugs(self):
        shutil.copytree(self.root / "graphs/demo-graph", self.root / "graphs/copy")
        self.assertProblem("G000001 is already used by graphs/copy")
        self.assertProblem("slug demo-graph differs from the directory name")

    def test_missing_files(self):
        (self.root / "graphs/demo-graph/graph.json").unlink()
        self.assertEqual(self.problems(), ["graphs/demo-graph: missing graph.json"])
        self.write("projects/unused/project.yml", {"name": "Unused", "reference": "P000002",
                                                   "repository": {"url": URL}, "license": "MIT"})
        self.assertProblem("projects/unused: no graph is built from this project")

    def test_schema(self):
        self.write("graphs/demo-graph/graph.yml", {"id": "G1", "slug": "demo-graph", "project": "demo",
                                                   "summary": "A demonstration.",
                                                   "contributors": [{"handle": "someone"}]})
        self.assertProblem("graph.yml: id")


if __name__ == "__main__":
    unittest.main()
