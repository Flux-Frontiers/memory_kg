# Release Notes -- v0.16.0

> Released: 2026-12-29

`memorykg snapshot save` now says when nothing was saved, and the `memorykg`
plugin installs in Codex as well as Claude Code. Search results and the index
format are unchanged.

## What changed

**Unchanged snapshots.** With kgmodule-utils 0.41 or later, saving a snapshot
of an unchanged graph writes nothing. MemoryKG 0.15.0 still reported a saved
snapshot in that case. The command now says that nothing changed and nothing
was saved.

**Codex plugin.** It comes from the same marketplace as the Claude Code
plugin and runs the globally installed `memorykg`:

```
uv tool install memory-kg
codex plugin marketplace add Flux-Frontiers/KGRAG
codex plugin add memorykg@flux-frontiers
```

**Newer SDK.** MemoryKG requires `kgmodule-utils` 0.40.0 or later, which
generates the Codex files.

## Upgrading

```
uv tool upgrade memory-kg
```

No rebuild is needed.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
