"""Fetch a graph's Lean project at the graph's revision and build or replay the graph.

Each graph's manifest names the revision of its project that the graph is built
from, and later commits of the project leave that revision in place, so a new
commit needs only its new and changed graphs built. The project is cloned into
checkouts/ at the graph's revision, and the proof graph tool, at the revision
that proof-graph.yml pins, builds the graph into build/<slug>/. A build then
copies the graph to graphs/<slug>/graph.json, and a replay with --check instead
requires the rebuilt graph to be identical to the committed one. With
--revision, a build first moves the manifest to that commit of the project.
Building compiles the project with Lake unless --prebuilt names modules that an
earlier build of the same sources compiled, and a large project needs --jobs and
--memory to keep Lean within the machine's memory.

    python -m tools.build fetch char2-octonion-rank
    python -m tools.build stale
    python -m tools.build graph split-octonion-rank-char2 --tool ../proof-graph --jobs 1 --memory 12
    python -m tools.build graph --stale --revision <commit> --tool ../proof-graph --jobs 1 --memory 12
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def fetch(name, revision=None, source=None):
    """Clone or update checkouts/<name>, from source if given, such as a local clone, and check out revision,
    or the newest commit of the repository's default branch when no revision is given. Return the full commit ID."""
    url = load_yaml(ROOT / "projects" / name / "project.yml")["repository"]["url"]
    checkout = ROOT / "checkouts" / name
    if not checkout.is_dir():
        checkout.parent.mkdir(exist_ok=True)
        git("clone", "--quiet", "--no-checkout", source or url, str(checkout))
        git("remote", "set-url", "origin", url, cwd=checkout)
    elif source:
        git("fetch", "--quiet", source, cwd=checkout)
    if revision is None:
        revision = git("ls-remote", source or url, "HEAD").split()[0]
    try:
        git("cat-file", "-e", f"{revision}^{{commit}}", cwd=checkout)
    except subprocess.CalledProcessError:
        git("fetch", "--quiet", "origin", cwd=checkout)
    git("checkout", "--quiet", "--detach", revision, cwd=checkout)
    if git("status", "--porcelain", "--untracked-files=no", cwd=checkout):
        raise ValueError(f"checkouts/{name} has local changes to tracked files")
    return git("rev-parse", "HEAD", cwd=checkout)


def check_tool(tool):
    """Require the tool checkout to be at the revision and exporter that proof-graph.yml names."""
    pin = load_yaml(ROOT / "proof-graph.yml")
    revision = git("rev-parse", "HEAD", cwd=tool)
    if revision != pin["revision"]:
        raise ValueError(f"{tool} is at {revision[:12]}, but proof-graph.yml pins {pin['revision'][:12]}")
    exporter = hashlib.sha256((tool / "lean" / "Export.lean").read_bytes()).hexdigest()
    if exporter != pin["exporter_sha256"]:
        raise ValueError(f"{tool}/lean/Export.lean differs from the exporter that proof-graph.yml names")


def stale():
    """The graphs that need a build: those whose manifest names no revision, as a preview's does, those
    without graph.json, and those whose graph.json was built from another manifest or by another exporter
    than proof-graph.yml names. Changing a manifest, including its revision, makes its graph stale,
    while a new commit of the project alone makes no graph stale."""
    exporter = load_yaml(ROOT / "proof-graph.yml")["exporter_sha256"]
    found = []
    for directory in sorted(p for p in (ROOT / "graphs").iterdir() if (p / "manifest.json").is_file()):
        built = directory / "graph.json"
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        if built.is_file() and manifest.get("lean", {}).get("repository", {}).get("rev"):
            build = json.loads(built.read_text(encoding="utf-8")).get("build", {})
            digest = hashlib.sha256((directory / "manifest.json").read_bytes()).hexdigest()
            if build.get("manifest_sha256") == digest and build.get("exporter_sha256") == exporter:
                continue
        found.append(directory.name)
    return found


def set_revision(path, project, revision):
    """Point a manifest at the checkout of its project and at the given full commit ID, keeping its layout."""
    text = path.read_text(encoding="utf-8")
    manifest = json.loads(text)
    url = load_yaml(ROOT / "projects" / project / "project.yml")["repository"]["url"]
    manifest["lean"]["project"] = f"../../checkouts/{project}"
    manifest["lean"]["repository"] = {"url": url, "rev": revision}
    indent = re.match(r"\{\n( +)", text)
    path.write_text(json.dumps(manifest, indent=len(indent[1]) if indent else 2, ensure_ascii=False) + "\n",
                    encoding="utf-8")


def graph(slug, tool, check=False, prebuilt=None, jobs=None, memory=None, revision=None, source=None):
    directory = ROOT / "graphs" / slug
    record = load_yaml(directory / "graph.yml")
    check_tool(tool)
    path = directory / "manifest.json"
    if revision:
        set_revision(path, record["project"], fetch(record["project"], revision, source))
    else:
        pinned = json.loads(path.read_text(encoding="utf-8"))["lean"].get("repository", {}).get("rev")
        if not pinned:
            raise ValueError(f"graphs/{slug}/manifest.json names no revision; build it with --revision")
        fetch(record["project"], pinned, source)
    output = ROOT / "build" / slug
    command = [sys.executable, str(tool / "proof_graph.py"), str(path), "--output", str(output)]
    if prebuilt:
        command += ["--prebuilt", str(prebuilt)]
    if jobs:
        command += ["--jobs", str(jobs)]
    if memory:
        command += ["--memory", str(memory)]
    subprocess.run(command, check=True)
    built = output / "dependency_graph.json"
    if check:
        if built.read_bytes() != (directory / "graph.json").read_bytes():
            raise ValueError(f"The rebuilt graph differs from graphs/{slug}/graph.json")
        print(f"graphs/{slug}/graph.json is identical to the rebuilt graph")
    else:
        shutil.copyfile(built, directory / "graph.json")
        print(f"Wrote graphs/{slug}/graph.json; the pages are in build/{slug}/")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    get = commands.add_parser("fetch", help="clone a project into checkouts/")
    get.add_argument("project", help="directory name in projects/")
    get.add_argument("--revision", help="commit to check out, by default the newest commit of the default branch")
    get.add_argument("--source", help="clone or fetch from this location, such as a local clone, instead of the project's URL")
    commands.add_parser("stale", help="list the graphs whose graph.json is missing or older than their manifest")
    make = commands.add_parser("graph", help="build graphs, or replay them with --check")
    make.add_argument("slugs", nargs="*", metavar="slug", help="directory name in graphs/")
    make.add_argument("--stale", action="store_true", help="also build every graph that the stale command lists")
    make.add_argument("--tool", type=Path, required=True, help="checkout of the proof graph tool")
    make.add_argument("--check", action="store_true", help="replay the build and compare it with the committed graph")
    make.add_argument("--revision", help="move each manifest to this commit of its project before building")
    make.add_argument("--source", help="fetch the project from this location, such as a local clone")
    make.add_argument("--prebuilt", type=Path, help="compiled project modules to read instead of building with Lake")
    make.add_argument("--jobs", type=int, help="most Lean processes and threads to run at once")
    make.add_argument("--memory", type=float, metavar="GIB", help="address-space limit for each Lake and Lean process")
    args = parser.parse_args()
    try:
        if args.command == "fetch":
            print(f"checkouts/{args.project} is at {fetch(args.project, args.revision, args.source)}")
        elif args.command == "stale":
            for slug in stale():
                print(slug)
        else:
            slugs = list(dict.fromkeys(args.slugs + (stale() if args.stale else [])))
            if not slugs:
                print("No graphs to build")
            for slug in slugs:
                graph(slug, args.tool.resolve(), args.check, args.prebuilt and args.prebuilt.resolve(),
                      args.jobs, args.memory, args.revision, args.source)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"build: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
