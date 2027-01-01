# Release Notes -- v0.16.1

> Released: 2027-01-01

A chunk's character offsets now always cover its own text. Chunk text, search
results and the index format are unchanged.

## What changed

**Correct offsets.** Where a short sentence repeats in a document ("Ok. Ok."), a
chunk could be recorded as ending at the first copy, or as starting at an earlier
one. Every chunk made by the `heading` strategy was also shifted by the blank
lines under its heading. Text packs print these offsets for each passage.

## Upgrading

Upgrade with `uv tool upgrade memory-kg` or `pip install -U memory-kg`. An
existing store keeps working with its old offsets; ingest again to correct them.
The ingest pipeline makes chunk ids from the offsets, so some of its ids
change.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
