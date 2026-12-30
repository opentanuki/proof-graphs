# Building Open TANUKI proof graphs

This repository holds the published proof graphs of Open TANUKI, each built by
the [proof graph tool](https://github.com/opentanuki/proof-graph) from one
commit of a public Lean project. This page explains how to add a graph, how to
bring graphs up to a new commit of their project, and what the checks of the
repository establish. The tool's guides define the manifest and what a build of
the tool checks ([Writing proof
graphs](https://github.com/opentanuki/proof-graph/blob/main/docs/graphs.md) and
[Checking proof
graphs](https://github.com/opentanuki/proof-graph/blob/main/docs/checking.md)).

The page has three parts after the requirements:

1. **Adding a graph.** A graph needs a record of its project, a record of its
   own, and a manifest pinned to a commit of the project, and one command builds
   it.
2. **Updating graphs after a new commit.** A new commit of a project leaves
   every existing graph valid, so only new graphs and graphs whose manifests
   changed need a build.
3. **Checking graphs.** The check of the repository confirms without Lean that
   every graph matches its project and manifest, and replaying a build confirms
   the graph itself.

## What a build needs

Building a graph compiles its Lean project, so the machine needs Lean and Lake,
which [elan](https://github.com/leanprover/elan) installs in the version that
each project names, together with the other requirements of the proof graph
tool. The scripts of this repository need Python 3 and the packages in
`requirements.txt`. A build also needs a checkout of the tool at the revision
that `proof-graph.yml` pins, because every graph records the digest of the Lean
exporter that built it and the check rejects a graph built with any other. From
the repository root, these commands install the packages and check out the tool
beside the repository:

```sh
python -m pip install -r requirements.txt
git clone https://github.com/opentanuki/proof-graph.git ../proof-graph
git -C ../proof-graph checkout --detach "$(sed -n 's/^revision: //p' proof-graph.yml)"
```

The build command compares the tool checkout with the pin before it starts and
stops at a checkout of another revision or with a changed exporter, so a
forgotten update of the tool fails before Lean runs.

## Adding a graph

A graph rests on three records. The project's record
`projects/<name>/project.yml` names the public Git repository that holds the
Lean project, the reference in the Open TANUKI database that cites the project,
and the project's license, and a project with graphs already has one. The
graph's record `graphs/<slug>/graph.yml` gives its permanent identifier, such as
G000185, its project, a summary, and its contributors. Beside it,
`graphs/<slug>/manifest.json` names the statements to show, as [Statement nodes
and the
manifest](https://github.com/opentanuki/proof-graph/blob/main/docs/graphs.md#statement-nodes-and-the-manifest)
explains.

A first graph from a project starts by fetching the project into `checkouts/`,
which Git ignores:

```sh
python -m tools.build fetch char2-octonion-rank
```

The command clones the project's repository, or with `--source` a local clone of
it, and checks out the commit that `--revision` names or, without it, the newest
commit of the default branch. It stops when the checkout has local changes to
tracked files, since a graph must show exactly the code of its commit. A project
that uses Mathlib then needs its compiled dependencies, which `lake exe cache
get` downloads when it runs inside the checkout.

The manifest connects the graph to that checkout. Its `lean.project` is
`../../checkouts/<name>`, and its `lean.repository` gives the project's URL and
the full commit ID, so that every source link in the graph points at the code
that was read. With the tool checked out beside this repository, the following
command builds the graph:

```sh
python -m tools.build graph split-octonion-rank-char2 --tool ../proof-graph --jobs 1 --memory 12
```

The tool compiles the project with Lake and writes the full pages of the graph
to `build/<slug>/` for viewing, and the command copies the graph itself to
`graphs/<slug>/graph.json`, the file that is committed. Compiling a large
project takes hours and a lot of memory, so `--jobs` bounds the Lean processes
and threads that run at once and `--memory` bounds the address space of each
process in GiB. `--prebuilt` names the compiled modules of an earlier build of
the same sources instead, as [Running a
build](https://github.com/opentanuki/proof-graph/blob/main/docs/checking.md#running-a-build)
explains.

## Updating graphs after a new commit

Each graph keeps the commit that it was built from, so a new commit of its
project leaves the graph valid. The graph still shows code that the project's
history keeps, and rebuilding it would only repeat work whose result is already
committed, so only new graphs and graphs whose manifests changed need a build.

A graph is *stale*, and needs a build, when its manifest names no commit, as the
manifest of a preview does, when it has no `graph.json`, or when its
`graph.json` was built from another version of its manifest or by another
exporter than `proof-graph.yml` names. Moving the manifest to another commit
therefore makes its graph stale, and moving the pin to a new exporter makes
every graph stale, while a new commit of a project alone makes none stale. The
first command below lists the stale graphs, and the second moves each of them to
the given commit of its project and builds it:

```sh
python -m tools.build stale
python -m tools.build graph --stale --revision <commit> --tool ../proof-graph --jobs 1 --memory 12
```

`--revision` gives the same commit to every graph that the run builds, so a run
with it suits the graphs of one project, named one by one when graphs of other
projects are stale as well. Without `--revision`, the command builds each graph
at the commit that its manifest already names, and it stops at a manifest that
names none.

## Checking graphs

Every push and pull request runs the check of the repository and its tests,
which need neither Lean nor a checkout of any project:

```sh
python -m tools.check
python -m unittest discover -s tests -v
```

The check validates `proof-graph.yml`, every project record, and every graph
record against the schemas in `schemas/`, and it requires every project to have
at least one graph and every graph a distinct identifier. For each graph it then
requires:

- the manifest to read the project's checkout and to name the project's
  repository at a full commit ID, with every link into that repository at the
  same commit;
- every entry of a node's `catalogue` list to have the form of an identifier of
  the Open TANUKI database;
- `graph.json` to be built from exactly the committed manifest, at the commit
  that the manifest names and by the exporter that `proof-graph.yml` names, and
  to be written exactly as the tool writes it;
- the graph's title, statement nodes, and definitions to match the manifest in
  content and order;
- every statement to be proved, certified by a SAT solver, or conditional, that
  is, proved from premises that the graph shows without proof (see
  [Status](https://github.com/opentanuki/proof-graph/blob/main/docs/graphs.md#status));
- the graph to allow only the standard axioms `propext`, `Classical.choice`, and
  `Quot.sound`.

With `--tool ../proof-graph`, the check also reads each manifest with the tool's
own reader, which applies the tool's full rules for manifests.

These checks do not run Lean, so they confirm that each graph is consistent with
the manifest and the commit that it names, not that the project proves what the
graph shows. Replaying the build confirms that. The following command builds the
graph again from its committed manifest and requires the result to be byte for
byte identical to `graph.json`:

```sh
python -m tools.build graph split-octonion-rank-char2 --tool ../proof-graph --check
```
