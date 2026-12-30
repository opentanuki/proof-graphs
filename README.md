# Open TANUKI Proof Graphs

This repository holds the published proof graphs of Open TANUKI, an open
database for algebraic complexity theory and arithmetic algorithms. A proof
graph shows the formal statements behind a set of results, the definitions that
their meaning depends on, and the lemmas that their Lean proofs pass through, so
that people can review what the proofs establish. The graphs are built by the
[proof graph tool](https://github.com/opentanuki/proof-graph), and each node
names the records of the [Open TANUKI
database](https://github.com/opentanuki/database) that it supports.

For the full picture of Open TANUKI, see the [main
repository](https://github.com/opentanuki/opentanuki), the
[database](https://github.com/opentanuki/database), and the
[API](https://github.com/opentanuki/api).

## Overview

Each graph is built from one commit of a public Lean project and keeps that
commit, so a new commit of the project leaves every existing graph valid and
only new or changed graphs need a build. A check that runs without Lean compares
every graph with its project and manifest on each push and pull request, and
replaying a build confirms that a graph is exactly what its project proves.
These commands fetch a project, build a graph, list the graphs that need a
build, and check the repository:

```sh
python -m tools.build fetch <project>
python -m tools.build graph <slug> --tool ../proof-graph --jobs 1 --memory 12
python -m tools.build stale
python -m tools.check
```

[BUILDING.md](BUILDING.md) explains how to add a graph, how to update graphs
after a new commit, and what the checks require.

## Repository layout

- `graphs/<slug>/` holds one graph: `graph.yml` gives its permanent identifier,
  such as G000001, its project, a summary, and its contributors, `manifest.json`
  is the manifest that the tool builds it from, and `graph.json` is the graph
  that the tool built.
- `projects/<name>/project.yml` names a public Git repository holding a Lean
  project, the reference in the database that cites the project, and its
  license.
- `proof-graph.yml` pins the revision of the proof graph tool and the digest of
  its Lean exporter, which every graph must have been built with.
- `schemas/` holds a JSON schema for each of the three kinds of record.
- `tools/check.py` checks the repository without running Lean, and
  `tools/build.py` fetches projects and builds or replays graphs.
- `tests/` holds the test suite.

## Licensing

Open TANUKI uses two licenses.

- **[Creative Commons Attribution 4.0 International (CC BY 4.0)](LICENSE-CONTENT)** covers original prose, artwork, and mathematical content, including the guides, the graph records, the titles and source citations of statements in the manifests, and the generated graphs, to the extent protected by copyright or database rights.
- **[MIT](LICENSE)** covers the technical implementation, including the schemas, tools, tests, and configuration.

In files that combine both, the prose, artwork, and mathematical content remain under CC BY 4.0 and the code remains under MIT. For example, the titles of statements in a manifest use CC BY 4.0, while the manifest's structure and its configuration of the build use MIT.

When reusing CC BY 4.0 material, credit Open TANUKI and the identified creators, retain supplied notices, link to the [source](https://opentanuki.com/) and [license](https://creativecommons.org/licenses/by/4.0/), and indicate any changes. Third-party materials, including the Lean statements and declarations that a graph quotes from a project, retain their own licenses and attribution requirements, which each project's record names.
