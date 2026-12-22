"""Fetch a graph's Lean project at its pinned revision and build or replay the graph.

The project is cloned into checkouts/ at the revision that its project.yml pins,
and the proof graph tool, at the revision that proof-graph.yml pins, builds the
graph into build/<slug>/. A build then copies the graph to graphs/<slug>/graph.json,
and a replay with --check instead requires the rebuilt graph to be identical to
the committed one. Building compiles the project with Lake unless --prebuilt
names modules that an earlier build of the same sources compiled, and a large
project needs --jobs and --memory to keep Lean within the machine's memory.

    python -m tools.build fetch char2-octonion-rank
    python -m tools.build graph split-octonion-rank-char2 --tool ../proof-graph --jobs 1 --memory 12
"""

import argparse
import hashlib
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


def fetch(name, source=None):
    """Clone or update checkouts/<name> at the pinned revision, from source if given, such as a local clone."""
    pin = load_yaml(ROOT / "projects" / name / "project.yml")["repository"]
    checkout = ROOT / "checkouts" / name
    if not checkout.is_dir():
        checkout.parent.mkdir(exist_ok=True)
        git("clone", "--quiet", "--no-checkout", source or pin["url"], str(checkout))
        git("remote", "set-url", "origin", pin["url"], cwd=checkout)
    elif source:
        git("fetch", "--quiet", source, cwd=checkout)
    try:
        git("cat-file", "-e", f"{pin['revision']}^{{commit}}", cwd=checkout)
    except subprocess.CalledProcessError:
        git("fetch", "--quiet", "origin", cwd=checkout)
    git("checkout", "--quiet", "--detach", pin["revision"], cwd=checkout)
    if git("status", "--porcelain", "--untracked-files=no", cwd=checkout):
        raise ValueError(f"checkouts/{name} has local changes to tracked files")
    return checkout


def check_tool(tool):
    """Require the tool checkout to be at the revision and exporter that proof-graph.yml names."""
    pin = load_yaml(ROOT / "proof-graph.yml")
    revision = git("rev-parse", "HEAD", cwd=tool)
    if revision != pin["revision"]:
        raise ValueError(f"{tool} is at {revision[:12]}, but proof-graph.yml pins {pin['revision'][:12]}")
    exporter = hashlib.sha256((tool / "lean" / "Export.lean").read_bytes()).hexdigest()
    if exporter != pin["exporter_sha256"]:
        raise ValueError(f"{tool}/lean/Export.lean differs from the exporter that proof-graph.yml names")


def graph(slug, tool, check=False, prebuilt=None, jobs=None, memory=None):
    directory = ROOT / "graphs" / slug
    record = load_yaml(directory / "graph.yml")
    check_tool(tool)
    fetch(record["project"])
    output = ROOT / "build" / slug
    command = [sys.executable, str(tool / "proof_graph.py"), str(directory / "manifest.json"), "--output", str(output)]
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
    get = commands.add_parser("fetch", help="clone a project at its pinned revision into checkouts/")
    get.add_argument("project", help="directory name in projects/")
    get.add_argument("--source", help="clone or fetch from this location, such as a local clone, instead of the pinned URL")
    make = commands.add_parser("graph", help="build a graph, or replay it with --check")
    make.add_argument("slug", help="directory name in graphs/")
    make.add_argument("--tool", type=Path, required=True, help="checkout of the proof graph tool")
    make.add_argument("--check", action="store_true", help="replay the build and compare it with the committed graph")
    make.add_argument("--prebuilt", type=Path, help="compiled project modules to read instead of building with Lake")
    make.add_argument("--jobs", type=int, help="most Lean processes and threads to run at once")
    make.add_argument("--memory", type=float, metavar="GIB", help="address-space limit for each Lake and Lean process")
    args = parser.parse_args()
    try:
        if args.command == "fetch":
            print(f"checkouts/{args.project} is at the pinned revision ({fetch(args.project, args.source)})")
        else:
            graph(args.slug, args.tool.resolve(), args.check, args.prebuilt and args.prebuilt.resolve(),
                  args.jobs, args.memory)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"build: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
