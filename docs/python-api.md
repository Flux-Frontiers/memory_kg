# MemoryKG Python API

The `MemoryKG` class is the primary programmatic entry point. It wraps the
build pipeline, hybrid query engine, and passage packer in a single object.

```python
from memory_kg import MemoryKG

kg = MemoryKG(corpus_root="docs/", chunk_strategy="heading")
kg.build(wipe=True)
```

## Hybrid query

```python
result = kg.query("deployment configuration", k=8, hop=1)
for node in result.nodes:
    print(node["id"], node["name"])
```

`k` is the seed count (top-K vector matches); `hop` is the graph-expansion
depth applied to each seed.

## Relevance and `min_score`

Each node from `query()` and `pack()` carries a `relevance` dict:

| Key | Value |
|---|---|
| `semantic` | The cosine of the seed the node was reached from |
| `score` | `semantic` divided by the best seed's, so the top hit reads 1.0 |
| `hop` | Graph hops from that seed (0 for a seed) |

Each node also carries `module_path` (its `file_path`) and `docstring` (the
first 200 characters of its text, else its title). These are the keys the
kg_utils contract names, so kg-rag can serve MemoryKG through its generic
adapter.

To drop weak matches, pass `min_score`. A node whose `relevance.semantic`
is below it is dropped:

```python
result = kg.query("deployment configuration", k=8, min_score=0.5)
for node in result.nodes:
    rel = node["relevance"]
    print(f"{rel['semantic']:.3f}  {node['id']}")
```

## Haystack-scoped query (benchmark mode)

When the benchmark or application defines a per-question candidate pool,
restrict vector seeding to that pool with `haystack_files`:

```python
result = kg.query(
    "Dr. Chen's recommendation",
    k=50,
    hop=1,
    haystack_files=["session_2024_01_12.md", "session_2024_01_19.md"],
)
```

This is the +11 pp fix that closed the gap to the inference-based
LongMemEval leaderboard.

## Passage pack for LLM context

```python
pack = kg.pack("authentication flow")
pack.save("context.md")
```

The pack is source-grounded Markdown — headings preserved, ready to paste
into an LLM prompt.

`pack()` takes `min_score` as `query()` does. Each node in `pack.nodes` that
has text carries it as `snippet`: `path`, `text` (the excerpt), and `start`
and `end`, which are `None` because a chunk has no line span. `pack()` also
takes `context`, which the kg_utils contract passes and which changes nothing
here.

## Size report

```python
print(kg.analyze())
```

`analyze()` returns a short Markdown report: node and edge totals, and nodes
by kind. For the full corpus health report, run `memorykg analyze`.

## See also

- [docs/cli-reference.md](cli-reference.md) — equivalent CLI flags
- [docs/ingestion.md](ingestion.md) — pipeline architecture and schema
- [docs/MCP.md](MCP.md) — MCP server for AI agents
