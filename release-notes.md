# Release Notes -- v0.17.0

> Released: 2027-01-01

Searches now list every direct match before the neighbors the graph adds, so a
result limit no longer drops matches the search had found.

## What changed

**Matches come first.** `query` and `pack` used to put a match's neighbors,
mostly section headings, ahead of the next match. On MemBench, recall in the
top 10 goes from 66.0% to 82.5%, and recall@20 from 87.4% to 89.5%. ConvoMem
tiers 3 and 4 and LoCoMo gain up to 1.8 points, and LongMemEval is unchanged.
The benchmark pages carry the new figures.

**Faster searches on a large graph.** Finding the links between the results no
longer reads every link in the graph.

**`close()` closes everything.** `MemoryKG.close()` left the vector database
open, so a program that opened many stores could run out of open files.

## Upgrading

Upgrade with `uv tool upgrade memory-kg` or `pip install -U memory-kg`. Existing
stores need no rebuild. Results come back in a different order, and with a small
`max_nodes` you will see more matches and fewer section headings. Requires
kgmodule-utils 0.42.0.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
