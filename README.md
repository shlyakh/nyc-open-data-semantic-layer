# NYC Open Data semantic layer

What AI agents need to know to combine NYC Open Data: a semantic layer and spatial joins, tested on flooding.

Most datasets on the NYC Open Data portal are wide, flattened tables. The keys that once linked them survive in inconsistent forms, and the most useful joins between flood datasets have no key at all: they are spatial. This repository measures how well those joins work, publishes them as an [Apache Ossie](https://github.com/apache/ossie) semantic model, and tests whether the model makes an AI agent's answers more accurate.

Flooding is the first domain. The method is meant to carry over to others.

## Status

Building. Stages 0 to 4 and 3b are done and their checks pass. The semantic layer (Ossie model) and the spatial layer (bridge tables) are kept separate. Stage 5 references await review in `flood/reference/references.yaml`. Start with:

- [docs/requirements.md](docs/requirements.md): what the first prototype must produce
- [docs/implementation-plan.md](docs/implementation-plan.md): the build stages and the check for each
- [docs/findings.md](docs/findings.md): measurements taken on Dec 6, 2026 while planning

This work supports a session proposal for NYC Open Data Week 2027.
