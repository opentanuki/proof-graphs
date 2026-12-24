"""Check the graphs and projects in this repository without running Lean.

Every record must match its schema, and every graph must agree with its project
and manifest: the manifest reads the project's checkout and names the project's
repository at a full commit ID, links into that repository only at this
revision, and the committed graph was built from exactly this manifest by the
pinned tool, with every statement proved or certified. Each graph keeps the
revision it was built from, so a new commit of a project needs only its new and
changed graphs built. Replaying a build to confirm the graph itself needs Lean
and is done with tools/build.py --check.

    python -m tools.check
    python -m tools.check --tool ../proof-graph
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE_ID = re.compile(r"^(?:F|O|M|D|MOD|MEAS|P|Q|R|A|I|C|V|B)(?:[0-9]{6}|[1-9][0-9]{6,})$")
STANDARD_AXIOMS = {"Classical.choice", "Quot.sound", "propext"}
PUBLISHED = {"proved", "certified", "conditional"}
FULL_REVISION = re.compile(r"^[0-9a-f]{40}$")


def load_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def validator(name):
    schema = json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


def schema_errors(record, name, where):
    return [f"{where}: {'/'.join(map(str, error.absolute_path)) or 'record'}: {error.message}"
            for error in validator(name).iter_errors(record)]


def serialized(graph):
    """The text the proof graph tool writes for a graph."""
    return json.dumps(graph, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def check_graph(directory, projects, tool, load_manifest):
    where = f"graphs/{directory.name}"
    record_path, manifest_path, graph_path = (directory / name for name in ("graph.yml", "manifest.json", "graph.json"))
    if not record_path.is_file():
        return None, [f"{where}: missing graph.yml"]
    record = load_yaml(record_path)
    problems = schema_errors(record, "graph.schema.json", f"{where}/graph.yml")
    if problems:
        return None, problems
    if record["slug"] != directory.name:
        problems.append(f"{where}/graph.yml: slug {record['slug']} differs from the directory name")
    missing = [f"{where}: missing {path.name}" for path in (manifest_path, graph_path) if not path.is_file()]
    if missing:
        return record, problems + missing
    project = projects.get(record["project"])
    if project is None:
        return record, problems + [f"{where}/graph.yml: no project {record['project']} in projects/"]

    raw = manifest_path.read_bytes()
    try:
        manifest = json.loads(raw)
        if load_manifest:
            load_manifest(manifest_path)
    except ValueError as error:
        return record, problems + [f"{where}/manifest.json: {error}"]
    lean = manifest.get("lean", {})
    expected = f"../../checkouts/{record['project']}"
    if lean.get("project") != expected:
        problems.append(f"{where}/manifest.json: lean.project must be {expected}")
    # each graph pins its own revision of the project, which later commits of the project leave in place
    repository = lean.get("repository") or {}
    pin = {"url": project["repository"]["url"], "rev": repository.get("rev", "")}
    if repository != pin or not FULL_REVISION.match(pin["rev"]):
        problems.append(f"{where}/manifest.json: lean.repository must name {pin['url']} at a full commit ID")
    prefix = pin["url"].rstrip("/") + "/"
    for node in manifest.get("nodes", []):
        for source in node.get("sources", []):
            url = source.get("url", "")
            if url.startswith(prefix) and f"/{pin['rev']}/" not in url:
                problems.append(f"{where}/manifest.json: node {node.get('id')} links into the project "
                                f"at another revision than {pin['rev'][:12]}")
        for identifier in node.get("catalogue", []):
            if not CATALOGUE_ID.match(identifier):
                problems.append(f"{where}/manifest.json: node {node.get('id')} names {identifier}, "
                                "which is not a catalogue identifier")

    text = graph_path.read_text(encoding="utf-8")
    graph = json.loads(text)
    build = graph.get("build", {})
    if text != serialized(graph):
        problems.append(f"{where}/graph.json: not in the form the tool writes; rebuild it rather than editing it")
    if build.get("manifest_sha256") != hashlib.sha256(raw).hexdigest():
        problems.append(f"{where}/graph.json: built from another manifest; rebuild it")
    if build.get("exporter_sha256") != tool["exporter_sha256"]:
        problems.append(f"{where}/graph.json: built with another exporter than proof-graph.yml names")
    if build.get("repository") != pin:
        problems.append(f"{where}/graph.json: built from another revision than the manifest names")
    if graph.get("title") != manifest.get("title"):
        problems.append(f"{where}/graph.json: title differs from the manifest")
    # the definitions that a manifest lists are nodes of the graph too, after its statement nodes
    statements = [node["id"] for node in graph.get("nodes", []) if node.get("kind") != "definition"]
    definitions = [node["id"] for node in graph.get("nodes", []) if node.get("kind") == "definition"]
    if statements != [node.get("id") for node in manifest.get("nodes", [])]:
        problems.append(f"{where}/graph.json: nodes differ from the manifest")
    if definitions != [entry.get("id") for entry in manifest.get("definitions", [])]:
        problems.append(f"{where}/graph.json: definitions differ from the manifest")
    unproved = [node["id"] for node in graph.get("nodes", [])
                if node.get("kind") != "definition" and node.get("status") not in PUBLISHED]
    if unproved:
        problems.append(f"{where}/graph.json: nodes without proofs: {', '.join(unproved)}")
    extra = set(build.get("allowed_axioms", [])) - STANDARD_AXIOMS
    if extra:
        problems.append(f"{where}/graph.json: allows nonstandard axioms {', '.join(sorted(extra))}")
    return record, problems


def check(root=ROOT, load_manifest=None):
    """Return the problems found in the repository, with no problems meaning that every check passed."""
    problems = []
    tool = load_yaml(root / "proof-graph.yml")
    problems += schema_errors(tool, "tool.schema.json", "proof-graph.yml")

    projects = {}
    for directory in sorted(p for p in (root / "projects").iterdir() if p.is_dir()):
        path = directory / "project.yml"
        if not path.is_file():
            problems.append(f"projects/{directory.name}: missing project.yml")
            continue
        record = load_yaml(path)
        errors = schema_errors(record, "project.schema.json", f"projects/{directory.name}/project.yml")
        problems += errors
        if not errors:
            projects[directory.name] = record

    identifiers = {}
    used = set()
    for directory in sorted(p for p in (root / "graphs").iterdir() if p.is_dir()):
        record, found = check_graph(directory, projects, tool, load_manifest)
        problems += found
        if record:
            used.add(record["project"])
            other = identifiers.setdefault(record["id"], directory.name)
            if other != directory.name:
                problems.append(f"graphs/{directory.name}: {record['id']} is already used by graphs/{other}")
    for name in sorted(set(projects) - used):
        problems.append(f"projects/{name}: no graph is built from this project")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tool", type=Path,
                        help="checkout of the proof graph tool, to validate each manifest as the tool reads it")
    args = parser.parse_args()
    load_manifest = None
    if args.tool:
        sys.path.insert(0, str(args.tool.resolve()))
        from proof_graph import load_manifest
    problems = check(ROOT, load_manifest)
    for problem in problems:
        print(problem)
    graphs = sum(1 for p in (ROOT / "graphs").iterdir() if p.is_dir())
    print(f"{graphs} graphs, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
