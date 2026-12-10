# Release Notes -- v0.14.0

> Released: 2026-12-10

MemoryKG 0.14.0 keeps the kg_utils contract, so kg-rag can serve a memory
corpus through its generic adapter. It also fixes a lock that installed two
versions of a CUDA library on Linux, and it has a new logo.

## What changed

**Relevance on every node, and `min_score`.** Each node from `query()` and
`pack()` carries `relevance`: `semantic` is the cosine of the seed the node
was reached from, and `score` is that cosine divided by the best seed's.
Each node also carries `module_path` and `docstring`. Both methods take
`min_score`, which drops nodes whose `relevance.semantic` is below it. Each
`pack()` node that has text carries it as `snippet`, with no line span.

**`MemoryKG.analyze()`.** It returns a short Markdown report: node and edge
totals, and nodes by kind.

**The lock installs one cuBLAS on Linux x86_64.** The previous lock was
written by Poetry 2.5.1, which marked the second `nvidia-cublas` and
`nvidia-cuda-nvrtc` entries for every Linux machine, so an x86_64 install
from the lock got two versions of each. The lock is rewritten with Poetry
2.4.3, and a test now fails when the lock would install two versions of a
package on one platform.

**A new logo.** The memory array, in Art Techno, with the tagline RECALL
WITHOUT INFERENCE. The README's images now use absolute URLs, so they show
on PyPI.

**Dependencies.** MemoryKG requires kgmodule-utils 0.35.0 and caps
sentence-transformers below 6, as kgmodule-utils does. The lock carries
filelock 4.4.2, which closes 30 security alerts.

## Upgrading

No rebuild is needed. `docs/python-api.md` describes the new keys and
parameters.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
