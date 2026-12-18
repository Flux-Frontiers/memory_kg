# Release Notes -- v0.14.1

> Released: 2026-12-18

MemoryKG 0.14.1 fixes how graph expansion credits a node that two search
matches share. Such a node is now credited to the better match and ranked by
it, so results with `hop` > 0 rank neighbors by the best evidence that
reached them. Results at `hop=0` are unchanged.

## What changed

**A node next to two matches is credited to the better one.** `expand`
walked its frontier in sorted node-ID order, so a node reached from two
seeds at the same hop took the lowest-ID seed as its `via_seed`, and `query`
and `pack` ranked it by that match even when another seed matched better.
`expand` now takes the seeds best match first and keeps that order at every
hop, and `query` and `pack` pass them in search order. Results stay the same
in every process. On memory_kg's own index, ten questions as `query` and
`pack` at `hop=1`: 10 of the 20 result lists changed their top 5. For
example, a CHANGELOG chunk that matched both `keyword:temporal` (0.795) and
`entity:temporal` (0.789) was credited to the weaker one before and is now
credited to the stronger. This matches kgmodule-utils 0.37.0.

**Current dependencies.** The lock tracks kgmodule-utils 0.37.0 and current
releases of the other dependencies. No dependency floor changed.

**The `memorykg` skill moved.** The Claude Code skill now lives at
`plugin/skills/memorykg/`; `.claude/skills/memorykg` is a symlink to it.

## Upgrading

No rebuild is needed: the index format is unchanged. Results with `hop` > 0
can change in order and, under `max_nodes`, in membership. The retrieval
benchmarks in `benchmarks/` use `hop` > 0 and have not been rerun against
this release.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
