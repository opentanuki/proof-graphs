# Open TANUKI Proof Graphs

[Open TANUKI](https://opentanuki.com/) is a catalogue of what is known about
the theoretical complexity and practical efficiency of computing multilinear
and polynomial maps, and many of its results are proved in
[Lean](https://lean-lang.org/), a proof assistant. A proof graph makes such a
proof reviewable by people by showing the formal statements behind a set of
results, every definition that their meaning depends on, and the statements of
the lemmas that their proofs pass through, drawing an arrow from each
statement to the statements whose proofs or hypotheses use it. This repository
holds the published graphs, each with the manifest that it was built from, and
records the Lean projects that they were built from.
The graphs are built by the [proof graph tool](https://github.com/opentanuki/proof-graph),
whose guides explain how to write a manifest and what a build checks.

## Repository layout

Each graph and each Lean project has its own directory, while the remaining
files define and check them:

- `graphs/<slug>/` holds one graph: `graph.yml` gives its permanent identifier,
  such as G000001, its project, a summary, and its contributors,
  `manifest.json` is the manifest that the tool builds it from, including the
  commit of the project that the graph shows, and
  `graph.json` is the graph that the tool built, from which the tool's viewer
  draws the graph's pages.
- `projects/<name>/project.yml` names a public Git repository holding a Lean
  project, the catalogue reference that cites the project, and its license.
- `proof-graph.yml` pins the revision of the proof graph tool and the digest of
  its Lean exporter, which every graph must have been built with.
- `schemas/` holds a JSON schema for each of the three kinds of record.
- `tools/check.py` checks the repository without running Lean, and
  `tools/build.py` fetches projects and builds or replays graphs.
- `tests/` holds the test suite.

Each node of a manifest names the records in the Open TANUKI
[database](https://github.com/opentanuki/database) that it supports.

## Adding a graph

A graph is built from one commit of a public Lean project that a catalogue
reference cites. A first graph from a project starts with
its record in `projects/`, after which the project is fetched into
`checkouts/`, which Git ignores:

```sh
python -m tools.build fetch char2-octonion-rank
```

Lake then needs the project's dependencies, for a project that uses Mathlib
through `lake exe cache get` run inside the checkout. The graph's directory
in `graphs/` holds `graph.yml` and a manifest whose `lean.project` is
`../../checkouts/<name>` and whose `lean.repository` gives the project's URL
and the full commit ID, so that every source link in the graph shows the code
that was read. With a checkout of the tool at the pinned revision, the following command
then builds the graph and writes `graph.json`:

```sh
python -m tools.build graph split-octonion-rank-char2 --tool ../proof-graph --jobs 1 --memory 12
```

Compiling a large project takes hours and much memory, so `--jobs` and
`--memory` bound the Lean processes, and `--prebuilt` names modules that an
earlier build of the same sources compiled, as the tool's guide to [checking
proof graphs](https://github.com/opentanuki/proof-graph/blob/main/docs/checking.md)
explains. The full pages of the graph are written to `build/<slug>/` for
viewing before the graph is committed.

## Updating graphs after a new commit

Each graph keeps the commit that it was built from, so a new commit of a project
leaves every existing graph valid and needs only its new and changed graphs
built. Rebuilding every graph for each commit would also be unnecessary work,
because a graph whose statements are unchanged still shows code that the
project's history keeps. A graph needs a build when its manifest names no
commit, as a preview's does, or when its `graph.json` is missing or was built
from an earlier version of its manifest, and the first command
below lists these graphs. The second moves each of them to the given commit and
builds it:

```sh
python -m tools.build stale
python -m tools.build graph --stale --revision <commit> --tool ../proof-graph --jobs 1 --memory 12
```

## Checking graphs

The following command checks every record against its schema and every graph
against its project and manifest, and it runs on every push and pull request
together with the tests:

```sh
python -m tools.check
python -m unittest discover -s tests -v
```

The check requires each manifest to read its project's checkout and name a
full commit ID of the project, each link into the project's repository to use
that commit,
and each graph to be built from exactly its committed manifest by the pinned
exporter, to be written exactly as the tool writes it, to allow only the
standard axioms `Classical.choice`, `Quot.sound`, and `propext`, and to have a
proof or certificate for every node. With `--tool` naming a checkout of the
proof graph tool, it also reads each manifest as the tool does. These checks
do not run Lean, so they cannot confirm that a graph is what the project
proves. Replaying the build with `python -m tools.build graph <slug> --tool
../proof-graph --check` confirms that by building the graph again and requiring
the result to be identical to `graph.json`.

## Licensing

Open TANUKI uses two licenses.

- **[Creative Commons Attribution 4.0 International (CC BY 4.0)](LICENSE-CONTENT)** covers original prose, artwork, and mathematical content, including the guides, the graph records, the titles and source citations of statements in the manifests, and the generated graphs, to the extent protected by copyright or database rights.
- **[MIT](LICENSE)** covers the technical implementation, including the schemas, tools, tests, and configuration.

In files that combine both, the prose, artwork, and mathematical content remain under CC BY 4.0 and the code remains under MIT. For example, the titles of statements in a manifest use CC BY 4.0, while the manifest's structure and its configuration of the build use MIT.

When reusing CC BY 4.0 material, credit Open TANUKI and the identified creators, retain supplied notices, link to the [source](https://opentanuki.com/) and [license](https://creativecommons.org/licenses/by/4.0/), and indicate any changes. Third-party materials, including the Lean statements and declarations that a graph quotes from a project, retain their own licenses and attribution requirements, which each project's record names.
