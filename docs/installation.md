# MemoryKG — Installation Guide

**Requirements:** Python ≥ 3.12, < 3.14

---

## Quick install

```bash
# Core install (SQLite + sqlite-vec + MCP server)
uv tool install memory-kg         # or: pipx install memory-kg

# With Streamlit web visualizer (adds Streamlit, pyvis, plotly)
uv tool install 'memory-kg[viz]'
```

`memorykg` is a command you run against a corpus, so install it once,
globally. The Claude Code plugin runs this copy. After a new release, upgrade
with `uv tool upgrade memory-kg`.

To import MemoryKG as a library in your own project, use
`pip install memory-kg` or `pip install 'memory-kg[viz]'`.

## Claude Code plugin

In Claude Code, the `memorykg` plugin replaces the `.mcp.json` entry that
[MCP.md](MCP.md) describes. It starts the server for the open project and
adds the `memorykg` skill.

1. Install the tool globally. The plugin runs it and never installs Python:

   ```bash
   uv tool install memory-kg
   ```

2. Add the fleet marketplace and install the plugin:

   ```
   /plugin marketplace add Flux-Frontiers/KGRAG
   /plugin install memorykg@flux-frontiers
   ```

3. In `/plugin`, turn on auto-update for the `flux-frontiers` marketplace.

Under the plugin, tools are named `mcp__plugin_memorykg_memorykg__<tool>`
and the skill `memorykg:memorykg`. Remove any `memorykg` entry from the
project's `.mcp.json`, or Claude Code starts the server twice. In a
project with no graph, the server starts and each tool call returns an error
until you run `memorykg build` from the project root, which writes the graph
to `<project>/.memorykg/`.

## Codex plugin

The same plugin installs in Codex. Install the tool globally as above, then:

```bash
codex plugin marketplace add Flux-Frontiers/KGRAG
codex plugin add memorykg@flux-frontiers
```

Remove any `[mcp_servers.memorykg]` entry from `.codex/config.toml`: it takes
precedence over the plugin's server. The plugin forwards `MEMORYKG_REPO`,
`KG_EMBED_DEVICE` and `KGRAG_MODEL_DIR` from your environment.

## Regenerating the plugin

To regenerate the plugin's files after changing a tool, run
`memorykg mcp --write-plugin plugin` from the repo root;
`tests/test_plugin.py` fails until you do.

## Poetry

```bash
# Core
poetry add 'memory-kg @ git+https://github.com/Flux-Frontiers/memory_kg.git'

# With Streamlit visualizer
poetry add 'memory-kg[viz] @ git+https://github.com/Flux-Frontiers/memory_kg.git'
```

Or declare in `pyproject.toml`:

```toml
[tool.poetry.dependencies]
memory-kg = {git = "https://github.com/Flux-Frontiers/memory_kg.git", extras = ["viz"]}
```

## Developer Install

Clone the repo and install with dev dependencies:

```bash
git clone https://github.com/Flux-Frontiers/memory_kg.git
cd memory_kg

# Core only
poetry install

# With Streamlit visualizer
poetry install -E viz

# Run tests
pytest

# Lint and format
ruff check src/ tests/
ruff format src/ tests/
```

## Entry Points

All CLI entry points are available immediately after installation:

```bash
memorykg build --repo docs/
memorykg query "search term"
memorykg mcp --repo docs/
```

Every subcommand also ships as a dedicated `memorykg-<name>` script — useful for shell scripts,
`Makefile` targets, and CI pipelines:

| Script alias | Equivalent subcommand |
|---|---|
| `memorykg-build` | `memorykg build` |
| `memorykg-build-graph` | `memorykg build-graph` |
| `memorykg-build-index` | `memorykg build-index` |
| `memorykg-query` | `memorykg query` |
| `memorykg-pack` | `memorykg pack` |
| `memorykg-analyze` | `memorykg analyze` |
| `memorykg-snapshot` | `memorykg snapshot` |
| `memorykg-viz` | `memorykg viz` |
| `memorykg-mcp` | `memorykg mcp` |

## Embedding Model

The default embedding model is `BAAI/bge-small-en-v1.5` (384-d). Override via `--model` or the
`DOCKG_MODEL` environment variable:

```bash
export DOCKG_MODEL=all-mpnet-base-v2
memorykg build --repo docs/
```

## Configuration

Add to your project's `pyproject.toml` to persist common settings:

```toml
[tool.memorykg]
exclude = ["archive", "vendor", "generated"]
```

Exclusions are additive across three levels:
1. **Built-in** — hardcoded defaults: `.git`, `.venv`, `__pycache__`, `.memorykg`, etc.
2. **Config** — `[tool.memorykg].exclude` from `pyproject.toml` (auto-loaded from corpus root)
3. **CLI** — `--exclude-dir` flags (merged at call time)
