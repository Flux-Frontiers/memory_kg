#!/usr/bin/env python3
"""
kg.py

MemoryKG — top-level orchestrator for the Document Knowledge Graph.

Mirrors the role of CodeKG in the code_kg project.

Owns the full pipeline:
    corpus → DocGraph → GraphStore → SemanticIndex → QueryResult / TextPack

Also defines the structured result types:
    BuildStats, QueryResult, TextPack

Author: Eric G. Suchanek, PhD
"""

from __future__ import annotations

import contextlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kg_utils.contract import snippet_from_offsets
from kg_utils.stats import kg_stats, stats_from_store
from kg_utils.validation import MAX_MAX_NODES, bounded_int
from kg_utils.vector_backend import SqliteVecBackend

from memory_kg.graph import DocGraph
from memory_kg.index import Embedder, SemanticIndex, SentenceTransformerEmbedder
from memory_kg.memorykg import DEFAULT_MODEL
from memory_kg.store import DEFAULT_RELS, GraphStore, ProvMeta

# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass
class BuildStats:
    """Statistics returned by :meth:`MemoryKG.build`.

    :param corpus_root: Corpus root that was analysed.
    :param db_path: Path to the SQLite database.
    :param total_nodes: Total nodes written to SQLite.
    :param total_edges: Total edges written to SQLite.
    :param node_counts: Node counts broken down by kind.
    :param edge_counts: Edge counts broken down by relation.
    :param indexed_rows: Number of nodes embedded into the vector store (None if not built).
    :param index_dim: Embedding dimension (None if not built).
    :param similar_edges_added: Number of SIMILAR_TO edges discovered.
    """

    corpus_root: str
    db_path: str
    total_nodes: int
    total_edges: int
    node_counts: dict[str, int]
    edge_counts: dict[str, int]
    indexed_rows: int | None = None
    index_dim: int | None = None
    similar_edges_added: int | None = None

    def to_dict(self) -> dict:
        """Serialise build stats to a JSON-compatible dictionary."""
        return {
            "corpus_root": self.corpus_root,
            "db_path": self.db_path,
            "total_nodes": self.total_nodes,
            "total_edges": self.total_edges,
            "node_counts": self.node_counts,
            "edge_counts": self.edge_counts,
            "indexed_rows": self.indexed_rows,
            "index_dim": self.index_dim,
            "similar_edges_added": self.similar_edges_added,
        }

    def __str__(self) -> str:
        """Format build stats as a multi-line human-readable summary."""
        lines = [
            f"corpus_root      : {self.corpus_root}",
            f"db_path          : {self.db_path}",
            f"nodes            : {self.total_nodes}  {self.node_counts}",
            f"edges            : {self.total_edges}  {self.edge_counts}",
        ]
        if self.indexed_rows is not None:
            lines.append(f"indexed          : {self.indexed_rows} vectors  dim={self.index_dim}")
        if self.similar_edges_added is not None:
            lines.append(f"SIMILAR_TO edges : {self.similar_edges_added}")
        return "\n".join(lines)


@dataclass
class QueryResult:
    """Result of a hybrid query (:meth:`MemoryKG.query`).

    :param query: Original query string.
    :param seeds: Number of semantic seed nodes.
    :param expanded_nodes: Total nodes after graph expansion.
    :param returned_nodes: Nodes returned after filtering.
    :param hop: Hop count used.
    :param rels: Edge relations used for expansion.
    :param nodes: List of node dicts (sorted by rank).
    :param edges: List of edge dicts within the returned node set.
    """

    query: str
    seeds: int
    expanded_nodes: int
    returned_nodes: int
    hop: int
    rels: list[str]
    nodes: list[dict]
    edges: list[dict]

    def to_dict(self) -> dict:
        """Serialise the query result to a JSON-compatible dictionary."""
        return {
            "query": self.query,
            "seeds": self.seeds,
            "expanded_nodes": self.expanded_nodes,
            "returned_nodes": self.returned_nodes,
            "hop": self.hop,
            "rels": self.rels,
            "nodes": self.nodes,
            "edges": self.edges,
        }

    def to_json(self, *, indent: int = 2) -> str:
        """Serialise the query result to a JSON string."""
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    def print_summary(self) -> None:
        """Print a human-readable summary of the query result to stdout."""
        sep = "=" * 80
        print(sep)
        print(f"QUERY: {self.query}")
        print(
            f"Seeds: {self.seeds} | Expanded: {self.expanded_nodes} "
            f"| Returned: {self.returned_nodes} | hop={self.hop}"
        )
        print(f"Rels: {', '.join(self.rels)}")
        print(sep)
        for n in self.nodes:
            kind_label = f"[{n['kind']}]"
            title = n.get("title") or n.get("name") or n["id"]
            fp = n.get("file_path") or ""
            print(f"{kind_label:12s} {fp:40s} {title}")
            if n.get("text"):
                preview = n["text"].strip().splitlines()[0][:120]
                print(f"    {preview}")
            print()
        print("-" * 80)
        print(f"EDGES (within returned set): {len(self.edges)}")
        print("-" * 80)
        for e in sorted(self.edges, key=lambda x: (x["rel"], x["src"], x["dst"])):
            print(f"  {e['src']} -[{e['rel']}]-> {e['dst']}")
        print(sep)


@dataclass
class TextPack:
    """Result of :meth:`MemoryKG.pack` — nodes with attached text excerpts.

    Mirrors CodeKG's SnippetPack for document text.

    :param query: Original query string.
    :param seeds: Number of semantic seed nodes.
    :param expanded_nodes: Total nodes after graph expansion.
    :param returned_nodes: Nodes returned after deduplication.
    :param hop: Hop count used.
    :param rels: Edge relations used for expansion.
    :param model: Embedding model name.
    :param nodes: Node dicts, each optionally containing an ``excerpt`` key.
    :param edges: Edge dicts within the returned node set.
    """

    query: str
    seeds: int
    expanded_nodes: int
    returned_nodes: int
    hop: int
    rels: list[str]
    model: str
    nodes: list[dict]
    edges: list[dict]

    def to_dict(self) -> dict:
        """Serialise the pack result to a JSON-compatible dictionary."""
        return {
            "query": self.query,
            "seeds": self.seeds,
            "expanded_nodes": self.expanded_nodes,
            "returned_nodes": self.returned_nodes,
            "hop": self.hop,
            "rels": self.rels,
            "model": self.model,
            "nodes": self.nodes,
            "edges": self.edges,
        }

    def to_json(self, *, indent: int = 2) -> str:
        """Serialise the pack result to a JSON string."""
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    def to_markdown(self) -> str:
        """Render the text pack as a Markdown context document."""
        out: list[str] = []
        out.append("# MemoryKG Text Pack\n")
        out.append(f"**Query:** `{self.query}`  ")
        out.append(f"**Seeds:** {self.seeds}  ")
        out.append(f"**Expanded nodes:** {self.expanded_nodes} (returned: {self.returned_nodes})  ")
        out.append(f"**hop:** {self.hop}  ")
        out.append(f"**rels:** {', '.join(self.rels)}  ")
        out.append(f"**model:** {self.model}  ")
        out.append("\n---\n")
        out.append("## Nodes\n")

        for n in self.nodes:
            title = n.get("title") or n.get("name") or n["id"]
            out.append(f"### {n['kind']} — `{title}`")
            out.append(f"- id: `{n['id']}`")
            if n.get("file_path"):
                out.append(f"- file: `{n['file_path']}`")
            if n.get("char_start") is not None:
                out.append(f"- offset: {n['char_start']}–{n['char_end']}")
            excerpt = n.get("excerpt") or n.get("text")
            if excerpt:
                out.append("")
                out.append(f"```\n{excerpt.strip()}\n```")
            out.append("")

        out.append("\n---\n")
        out.append("## Edges\n")
        out.extend(f"- `{e['src']}` -[{e['rel']}]-> `{e['dst']}`" for e in self.edges)
        out.append("")
        return "\n".join(out)

    def save(self, path: str | Path, *, fmt: str = "md") -> None:
        """Write the pack to a file.

        :param path: Output file path.
        :param fmt: ``"md"`` for Markdown or ``"json"`` for JSON.
        """
        text = self.to_markdown() if fmt == "md" else self.to_json()
        Path(path).write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------------
# Priority for node ranking (lower = higher priority)
# ---------------------------------------------------------------------------

_KIND_PRIORITY = {"chunk": 0, "section": 1, "document": 2}

# Weighted relation priorities for semantic ranking.
# Intentionally favors topical/entity grounding over weak lexical co-occurrence.
_REL_RANK_WEIGHTS: dict[str, float] = {
    "HAS_TOPIC": 3.0,
    "MENTIONS_ENTITY": 2.5,
    "HAS_KEYWORD": 1.0,
    "SIMILAR_TO": 0.8,
    "REFERENCES": 0.5,
    "CONTAINS": 0.2,
    "NEXT": 0.1,
    "CO_OCCURS_WITH": 0.05,
}


def _semantic_rank_boost(node_id: str, edges: list[dict]) -> float:
    """Compute weighted semantic connectivity score for a node.

    Lower-confidence structural relations receive small weights while
    semantic grounding relations (topic/entity) dominate rank impact.

    :param node_id: Node id to score.
    :param edges: Edge dicts with ``src``, ``dst``, and ``rel`` keys.
    :return: Non-negative rank boost score.
    """
    score = 0.0
    for e in edges:
        if e.get("src") != node_id and e.get("dst") != node_id:
            continue
        rel = e.get("rel", "")
        score += _REL_RANK_WEIGHTS.get(rel, 0.0)
    return round(score, 4)


# ---------------------------------------------------------------------------
# MemoryKG — orchestrator
# ---------------------------------------------------------------------------


def _with_contract_keys(ranked: list[dict], min_score: float) -> list[dict]:
    """Add the kg_utils contract keys to ranked nodes and apply ``min_score``.

    :param ranked: Nodes in rank order, each with ``_rank_key`` whose first
        element is the cosine distance of the seed it was reached from.
    :param min_score: Drop nodes whose seed cosine is below this.
    :return: The nodes kept, in the same order.
    """
    sims = [max(0.0, 1.0 - n["_rank_key"][0]) for n in ranked]
    best = max(sims, default=0.0)
    kept = []
    for n, sim in zip(ranked, sims, strict=True):
        if sim < min_score:
            continue
        n["relevance"] = {
            "semantic": sim,
            "score": sim / best if best > 0 else 0.0,
            "hop": n["_rank_key"][1],
        }
        n["module_path"] = n.get("file_path")
        n["docstring"] = (n.get("text") or n.get("title") or "")[:200]
        kept.append(n)
    return kept


class MemoryKG:
    """Top-level orchestrator for the Document Knowledge Graph.

    Owns and coordinates all four layers:

    * :class:`~memory_kg.graph.DocGraph` — corpus parsing and chunking
    * :class:`~memory_kg.store.GraphStore` — SQLite persistence
    * :class:`~memory_kg.index.SemanticIndex` — sqlite-vec vector index
    * Query / text-packing logic

    Typical usage::

        kg = MemoryKG(corpus_root="/path/to/docs")
        stats = kg.build(wipe=True)
        print(stats)

        result = kg.query("how does authentication work?", k=8, hop=1)
        result.print_summary()

        pack = kg.pack("configuration options", k=8, hop=1)
        pack.save("context.md")

    :param corpus_root: Corpus root directory.
    :param db_path: SQLite database path.
    :param vectors_path: Path to the ``vectors.sqlite`` store.
    :param model: Sentence-transformer model name.
    :param chunk_size: Approximate max characters per chunk.
    :param chunk_overlap: Character overlap between chunks.
    :param similarity_threshold: Semantic split threshold for chunker.
    :param enable_topics: Emit topic nodes and HAS_TOPIC edges.
    :param enable_entities: Emit entity nodes and MENTIONS_ENTITY edges.
    :param enable_keywords: Emit keyword nodes and HAS_KEYWORD edges.
    :param emit_cooccur: Emit CO_OCCURS_WITH edges among semantic nodes.
    :param cooccur_window: Co-occurrence window metadata.
    :param topic_threshold: Topic confidence threshold.
    :param topics_file: Optional topic catalog file (JSON/YAML).
    :param n_workers: Parallel threads for Phase 1 file parsing (default: 8).
    :param embedder: Optional embedding backend.  When provided, pre-sets ``_embedder``
                     so the lazy-init never fires ``SentenceTransformerEmbedder``.
                     Defaults to ``None`` (preserves existing behaviour).
    """

    def __init__(
        self,
        corpus_root: str | Path,
        db_path: str | Path | None = None,
        vectors_path: str | Path | None = None,
        *,
        model: str = DEFAULT_MODEL,
        chunk_strategy: str = "semantic",
        chunk_size: int = 512,
        chunk_overlap: int = 64,
        similarity_threshold: float = 0.75,
        enable_topics: bool = True,
        enable_entities: bool = True,
        enable_keywords: bool = True,
        emit_cooccur: bool = False,
        cooccur_window: int = 1,
        topic_threshold: float = 0.2,
        topics_file: str | None = None,
        exclude: set[str] | None = None,
        n_workers: int = 8,
        embedder: Embedder | None = None,
    ) -> None:
        """Initialise configuration; expensive layers are created lazily on first access."""
        self.corpus_root = Path(corpus_root).resolve()
        self.exclude: set[str] = exclude or set()
        self.db_path = (
            Path(db_path)
            if db_path is not None
            else self.corpus_root / ".memorykg" / "graph.sqlite"
        )
        self.vectors_path = (
            Path(vectors_path)
            if vectors_path is not None
            else self.corpus_root / ".memorykg" / "vectors.sqlite"
        )
        self.model_name = model
        self.chunk_strategy = chunk_strategy
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.similarity_threshold = similarity_threshold
        self.enable_topics = enable_topics
        self.enable_entities = enable_entities
        self.enable_keywords = enable_keywords
        self.emit_cooccur = emit_cooccur
        self.cooccur_window = cooccur_window
        self.topic_threshold = topic_threshold
        self.topics_file = topics_file
        self.n_workers = n_workers

        # Lazy-initialised layers
        self._graph: DocGraph | None = None
        self._store: GraphStore | None = None
        self._index: SemanticIndex | None = None
        self._embedder: Embedder | None = embedder

    # ------------------------------------------------------------------
    # Layer accessors (lazy init)
    # ------------------------------------------------------------------

    @property
    def graph(self) -> DocGraph:
        """Corpus parsing layer (lazy).

        For the ``semantic`` chunking strategy the embedder is passed so that
        topic-boundary detection works during phase 1.  Other strategies
        (``heading``, ``fixed``, ``sentence_group``) ignore the embedder.
        """
        if self._graph is None:
            embedder = self.embedder if self.chunk_strategy == "semantic" else None
            self._graph = DocGraph(
                self.corpus_root,
                exclude=self.exclude or None,
                chunk_strategy=self.chunk_strategy,
                chunk_size=self.chunk_size,
                chunk_overlap=self.chunk_overlap,
                similarity_threshold=self.similarity_threshold,
                embedder=embedder,
                enable_topics=self.enable_topics,
                enable_entities=self.enable_entities,
                enable_keywords=self.enable_keywords,
                emit_cooccur=self.emit_cooccur,
                cooccur_window=self.cooccur_window,
                topic_threshold=self.topic_threshold,
                topics_file=self.topics_file,
                n_workers=self.n_workers,
            )
        return self._graph

    @property
    def store(self) -> GraphStore:
        """SQLite persistence layer (lazy)."""
        if self._store is None:
            self._store = GraphStore(self.db_path)
        return self._store

    @property
    def embedder(self) -> Embedder:
        """Embedding backend (lazy)."""
        if self._embedder is None:
            self._embedder = SentenceTransformerEmbedder(self.model_name)
        return self._embedder

    @property
    def index(self) -> SemanticIndex:
        """sqlite-vec semantic index (lazy)."""
        if self._index is None:
            self._index = SemanticIndex(
                self.vectors_path,
                embedder=self.embedder,
            )
        return self._index

    # ------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------

    def build(
        self,
        *,
        wipe: bool = False,
        batch_size: int = 1024,
        discover_similar: bool = True,
        n_workers: int = 8,
    ) -> BuildStats:
        """Full pipeline: corpus parsing → SQLite → vectors + SIMILAR_TO edges.

        :param wipe: Clear existing data before writing.
        :param batch_size: Number of nodes to embed per batch.
        :param discover_similar: Run SIMILAR_TO edge discovery after indexing.
        :param n_workers: Parallel embedding workers (>1 uses multi-process embedding, default: 8).
        :return: :class:`BuildStats`.
        """
        import time  # pylint: disable=import-outside-toplevel

        t0 = time.time()
        print("  Phase 1: parsing corpus → SQLite...", flush=True)
        graph_stats = self.build_graph(wipe=wipe)
        print(
            f"  Phase 1 done: {graph_stats.total_nodes} nodes, "
            f"{graph_stats.total_edges} edges ({time.time() - t0:.1f}s)",
            flush=True,
        )
        print("  Phase 2: embedding → vectors...", flush=True)
        index_stats = self.build_index(
            wipe=wipe, batch_size=batch_size, discover_similar=discover_similar, n_workers=n_workers
        )
        graph_stats.indexed_rows = index_stats.indexed_rows
        graph_stats.index_dim = index_stats.index_dim
        graph_stats.similar_edges_added = index_stats.similar_edges_added
        return graph_stats

    def build_graph(self, *, wipe: bool = False) -> BuildStats:
        """Corpus parsing → SQLite only.

        Streams parsed nodes/edges into the store as each file finishes parsing,
        rather than holding the full corpus in memory before writing — the parse
        and write phases together never need more than one batch's worth of nodes
        resident at once, regardless of corpus size.

        :param wipe: Clear existing graph before writing.
        :return: :class:`BuildStats` (``indexed_rows`` will be ``None``).
        """
        if wipe:
            self.store.clear()
        self.graph.extract_streaming(
            on_batch=lambda nodes, edges: self.store.write(nodes, edges, wipe=False)
        )
        s = self.store.stats()
        return BuildStats(
            corpus_root=str(self.corpus_root),
            db_path=str(self.db_path),
            total_nodes=s["total_nodes"],
            total_edges=s["total_edges"],
            node_counts=s["node_counts"],
            edge_counts=s["edge_counts"],
        )

    def build_index(
        self,
        *,
        wipe: bool = False,
        batch_size: int = 1024,
        discover_similar: bool = True,
        n_workers: int = 8,
    ) -> BuildStats:
        """SQLite → vector index only (graph must already exist).

        :param wipe: Delete existing vectors before indexing.
        :param batch_size: Number of nodes to embed per batch.
        :param discover_similar: Run SIMILAR_TO edge discovery after indexing.
        :param n_workers: Parallel embedding workers (>1 uses multi-process embedding, default: 8).
        :return: :class:`BuildStats` with ``indexed_rows``, ``index_dim``, and
                 ``similar_edges_added`` set.
        """
        idx_stats = self.index.build(
            self.store,
            wipe=wipe,
            batch_size=batch_size,
            discover_similar=discover_similar,
            quiet=False,
            n_workers=n_workers,
        )
        s = self.store.stats()
        return BuildStats(
            corpus_root=str(self.corpus_root),
            db_path=str(self.db_path),
            total_nodes=s["total_nodes"],
            total_edges=s["total_edges"],
            node_counts=s["node_counts"],
            edge_counts=s["edge_counts"],
            indexed_rows=idx_stats["indexed_rows"],
            index_dim=idx_stats["dim"],
            similar_edges_added=idx_stats.get("similar_edges_added"),
        )

    def build_embeddings(
        self,
        out: Path | str | None = None,
        *,
        n_workers: int | None = None,
        batch_size: int = 128,
        device: str | None = None,
        quiet: bool = False,
    ) -> Path:
        """Embed all nodes into a JSONL cache, writing nothing to the vector store.

        Phase 1 of the two-phase build.  The graph must already exist — run
        :meth:`build_graph` first.  Pair with :meth:`build_index_from_cache`, which
        turns the cache into a vector index without re-running the model, so an
        interrupted or repeated index build no longer re-pays the embedding cost.

        :param out: Output path for the cache. Defaults to
            ``<db_path parent>/embeddings.jsonl``. Must be ``.jsonl``/``.jsonl.gz``.
        :param n_workers: Worker processes for CPU embedding (default: CPU count / 2).
        :param batch_size: Per-batch embedding size.
        :param device: Embedding device (``"cpu"``/``"mps"``/``"cuda"``); ``None``
            resolves via ``KG_EMBED_DEVICE`` then auto-detect.
        :param quiet: Suppress progress output.
        :return: Path to the written cache file.
        """
        if out is None:
            out = self.db_path.parent / "embeddings.jsonl"
        return self.index.precompute_embeddings(
            self.store,
            Path(out),
            n_workers=n_workers,
            batch_size=batch_size,
            device=device,
            quiet=quiet,
        )

    def build_index_from_cache(
        self,
        cache_path: Path | str,
        *,
        wipe: bool = False,
        batch_size: int = 4096,
        discover_similar: bool = True,
        similar_k: int = 5,
        similarity_edge_threshold: float = 0.85,
        similar_max_degree: int = 0,
        quiet: bool = False,
    ) -> BuildStats:
        """Build the vector index from a pre-computed embedding cache.

        Phase 2 of the two-phase build: no model inference at all — vectors are
        read from *cache_path* and upserted directly.  Use :meth:`build_embeddings`
        to produce the cache.

        :param cache_path: Path to the JSONL embedding cache.
        :param wipe: Delete existing vectors before indexing.
        :param batch_size: Vector-store write batch size.
        :param discover_similar: Run SIMILAR_TO edge discovery after indexing.
        :param similar_k: Max SIMILAR_TO out-edges per chunk (top-k by score).
        :param similarity_edge_threshold: Minimum cosine similarity for a SIMILAR_TO edge.
        :param similar_max_degree: Hard per-node degree cap for SIMILAR_TO edges (0 = no cap).
        :param quiet: Suppress progress output.
        :return: :class:`BuildStats`.
        """
        idx_stats = self.index.build_from_cache(
            self.store,
            Path(cache_path),
            wipe=wipe,
            batch_size=batch_size,
            discover_similar=discover_similar,
            similar_k=similar_k,
            similarity_edge_threshold=similarity_edge_threshold,
            similar_max_degree=similar_max_degree,
            quiet=quiet,
        )
        s = self.store.stats()
        return BuildStats(
            corpus_root=str(self.corpus_root),
            db_path=str(self.db_path),
            total_nodes=s["total_nodes"],
            total_edges=s["total_edges"],
            node_counts=s["node_counts"],
            edge_counts=s["edge_counts"],
            indexed_rows=idx_stats["indexed_rows"],
            index_dim=idx_stats["dim"],
            similar_edges_added=idx_stats.get("similar_edges_added"),
        )

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    def query(
        self,
        q: str,
        *,
        k: int = 8,
        min_score: float = 0.0,
        hop: int = 1,
        rels: tuple[str, ...] = DEFAULT_RELS,
        max_nodes: int = 25,
        seed_kinds: tuple[str, ...] | None = None,
        haystack_files: frozenset[str] | None = None,
    ) -> QueryResult:
        """Hybrid query: semantic seeding + structural expansion.

        Each node carries the kg_utils contract keys beside its own:
        ``relevance`` (``semantic`` is the cosine of the seed it was reached
        from, ``score`` that over the best seed's), ``module_path`` (its
        ``file_path``) and ``docstring`` (the first 200 characters of its
        text, else its title).

        :param q: Natural-language query.
        :param k: Top-K semantic hits.
        :param min_score: Drop nodes whose ``relevance.semantic`` is below this.
        :param hop: Graph expansion hops.
        :param rels: Edge types to expand.
        :param max_nodes: Maximum nodes to return.
        :param seed_kinds: If set, restrict semantic seeding to these node kinds.
            ``("document",)`` seeds from session-root nodes only — one per session,
            full text embedded. Useful for reducing chunk-level noise when doing
            session-granularity retrieval. Default: all kinds.
        :param haystack_files: If set, restrict seeding to nodes from these files only.
            Pass the per-question haystack as ``frozenset(f"{sid}.md" for sid in haystack_ids)``
            to make retrieval apples-to-apples with flat per-question search (same 50-session
            search pool as MemPalace).
        :return: :class:`QueryResult`.

        Example — haystack-filtered seeding::

            result = kg.query(
                "What degree did I graduate with?",
                k=50,
                hop=1,
                haystack_files=frozenset(f"{sid}.md" for sid in haystack_session_ids),
            )
        """
        hits = self.index.search(q, k=k, seed_kinds=seed_kinds, haystack_files=haystack_files)
        seed_ids: set[str] = {h.id for h in hits}
        seed_rank: dict[str, dict] = {h.id: {"rank": h.rank, "dist": h.distance} for h in hits}

        meta = self.store.expand(seed_ids, hop=hop, rels=rels)
        all_ids = set(meta.keys())
        all_edges = self.store.edges_within(all_ids)

        ranked_nodes: list[dict] = []
        for nid in sorted(all_ids):
            n = self.store.node(nid)
            if not n:
                continue
            prov: ProvMeta = meta[nid]
            base_dist = seed_rank.get(prov.via_seed, {"dist": 1e9})["dist"]
            kind_pri = _KIND_PRIORITY.get(n["kind"], 99)
            semantic_boost = _semantic_rank_boost(nid, all_edges)
            n["_rank_key"] = (
                base_dist,
                prov.best_hop,
                -semantic_boost,
                kind_pri,
                n["id"],
            )
            ranked_nodes.append(n)

        ranked_nodes.sort(key=lambda x: x["_rank_key"])
        ranked_nodes = _with_contract_keys(ranked_nodes, min_score)

        nodes: list[dict] = []
        kept_ids: set[str] = set()
        for n in ranked_nodes:
            if len(nodes) >= max_nodes:
                break
            kept_ids.add(n["id"])
            nodes.append(n)

        edges = self.store.edges_within(kept_ids)

        # Strip internal ranking keys from public output.
        for n in nodes:
            n.pop("_rank_key", None)

        return QueryResult(
            query=q,
            seeds=len(seed_ids),
            expanded_nodes=len(all_ids),
            returned_nodes=len(nodes),
            hop=hop,
            rels=list(rels),
            nodes=nodes,
            edges=edges,
        )

    # ------------------------------------------------------------------
    # Text pack
    # ------------------------------------------------------------------

    def pack(
        self,
        q: str,
        *,
        k: int = 8,
        context: int = 5,
        min_score: float = 0.0,
        hop: int = 1,
        rels: tuple[str, ...] = DEFAULT_RELS,
        max_chars: int = 2000,
        max_nodes: int | None = 15,
    ) -> TextPack:
        """Hybrid query + text excerpt extraction.

        Each node with text also carries it as ``snippet`` (the kg_utils
        contract). When the node's stored character span still matches its
        source file and the text is not truncated, the snippet has 1-based
        line numbers and takes in ``context`` lines either side; otherwise it
        is the excerpt, with ``start`` and ``end`` None.

        :param q: Natural-language query.
        :param k: Top-K semantic hits.
        :param context: Extra lines around each snippet that has a line span.
        :param min_score: Drop nodes whose ``relevance.semantic`` is below this.
        :param hop: Graph expansion hops.
        :param rels: Edge types to expand.
        :param max_chars: Maximum characters per text excerpt.
        :param max_nodes: Maximum nodes to return (``None`` for no limit).
        :return: :class:`TextPack`.
        """
        hits = self.index.search(q, k=k)
        seed_rank: dict[str, dict] = {h.id: {"rank": h.rank, "dist": h.distance} for h in hits}
        seed_ids: set[str] = set(seed_rank.keys())

        meta = self.store.expand(seed_ids, hop=hop, rels=rels)
        all_ids = set(meta.keys())
        all_edges = self.store.edges_within(all_ids)

        # Materialise + rank nodes
        raw_nodes: list[dict] = []
        for nid in sorted(all_ids):
            n = self.store.node(nid)
            if not n:
                continue
            prov: ProvMeta = meta[nid]
            base_dist = seed_rank.get(prov.via_seed, {"dist": 1e9})["dist"]
            kind_pri = _KIND_PRIORITY.get(n["kind"], 99)
            semantic_boost = _semantic_rank_boost(nid, all_edges)
            n["_rank_key"] = (
                base_dist,
                prov.best_hop,
                -semantic_boost,
                kind_pri,
                n["id"],
            )
            n["_best_hop"] = prov.best_hop
            raw_nodes.append(n)

        raw_nodes.sort(key=lambda x: x["_rank_key"])
        raw_nodes = _with_contract_keys(raw_nodes, min_score)

        # Deduplicate: skip document/section nodes whose chunks are already included
        kept: list[dict] = []
        seen_files_with_chunks: set[str] = set()

        for n in raw_nodes:
            if max_nodes is not None and len(kept) >= max_nodes:
                break
            if n["kind"] == "chunk" and n.get("file_path"):
                seen_files_with_chunks.add(n["file_path"])
            kept.append(n)

        kept_ids: set[str] = {n["id"] for n in kept}
        edges = self.store.edges_within(kept_ids)

        # Attach text excerpts
        for n in kept:
            raw_text = n.get("text") or ""
            if raw_text and len(raw_text) > max_chars:
                n["excerpt"] = raw_text[:max_chars] + "…"
            elif raw_text:
                n["excerpt"] = raw_text
            if raw_text:
                n["snippet"] = self._snippet(n, context)

        # Strip internal keys
        for n in kept:
            for key in [k for k in n if k.startswith("_")]:
                del n[key]

        return TextPack(
            query=q,
            seeds=len(seed_ids),
            expanded_nodes=len(all_ids),
            returned_nodes=len(kept),
            hop=hop,
            rels=list(rels),
            model=self.model_name,
            nodes=kept,
            edges=edges,
        )

    def _snippet(self, n: dict, context: int) -> dict[str, Any]:
        """Build a node's contract snippet; see :meth:`pack`.

        :param n: A node with ``text`` and, by now, ``excerpt``.
        :param context: Extra lines either side of a line span.
        :return: ``{"path", "text", "start", "end"}``.
        """
        path = n.get("file_path") or ""
        plain = {"path": path, "text": n["excerpt"], "start": None, "end": None}
        start, end = n.get("char_start"), n.get("char_end")
        if not path or start is None or end is None or n["excerpt"] != n["text"]:
            return plain
        try:
            source = (self.corpus_root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return plain
        # Chunk text is stored with its whitespace collapsed, so compare that way.
        if source[start:end].split() != n["text"].split():
            return plain  # the file changed since the build; its lines would be wrong
        return dict(snippet_from_offsets(path, source, start, end, context))

    def analyze(self) -> str:
        """Report the graph's size as Markdown.

        :return: A short Markdown report: node and edge totals, and nodes by kind.
        """
        s = self.stats()
        lines = [
            "# MemoryKG Analysis Report",
            "",
            f"**corpus:** `{self.corpus_root}`",
            "",
            f"- Total nodes: **{s['nodes']['total']}**",
            f"- Total edges: **{s['edges']['total']}**",
            "",
            "## Nodes by kind",
            "",
        ]
        lines += [f"- {kind}: {count}" for kind, count in sorted(s["nodes"]["by_kind"].items())]
        return "\n".join(lines) + "\n"

    # ------------------------------------------------------------------
    # Convenience
    # ------------------------------------------------------------------

    def stats(self) -> dict[str, Any]:
        """Return live statistics in the fleet shape (:mod:`kg_utils.stats`).

        ``{"kind": "memory", "nodes": {"total", "by_kind"}, "edges": {"total",
        "by_rel"}}`` plus ``vector_backend``, ``vector_count`` and the store's
        other keys. Never raises: on error the counts are empty and ``error``
        says why. Reads the graph only; never loads the embedding model.

        Changed in 0.13.0: the flat ``total_nodes`` / ``node_counts`` keys are
        gone; the same numbers are in ``nodes.total`` and ``nodes.by_kind``.
        :meth:`GraphStore.stats` still reports them flat.

        :return: The statistics dict.
        """
        try:
            vector_count = 0
            with contextlib.suppress(Exception):
                # A read-only count needs neither the model nor the true dim.
                backend = SqliteVecBackend(self.vectors_path, dim=384)
                try:
                    vector_count = backend.count()
                finally:
                    backend.close()
            return stats_from_store(
                "memory",
                self.store.stats(),
                vector_backend="sqlite-vec",
                vector_count=vector_count,
            )
        except Exception as exc:  # pylint: disable=broad-exception-caught
            return kg_stats("memory", {}, {}, error=str(exc))

    def node(self, node_id: str) -> dict | None:
        """Fetch a single node by ID from the store."""
        return self.store.node(node_id)

    def neighbors(
        self,
        node_id: str,
        *,
        rels: tuple[str, ...] | list[str] | None = None,
        direction: str = "both",
        limit: int = 50,
    ) -> dict[str, Any] | None:
        """Return a node's one-hop neighbourhood: its edges and the nodes at their far ends.

        The same contract as :meth:`kg_utils.pipeline.KGModule.neighbors`, so
        the fleet's canonical ``neighbors`` tool means the same here: a
        section's chunks, a chunk's NEXT and SIMILAR_TO neighbours, an
        assertion's subject and supporting chunks. Reads the graph only; never
        loads the embedding model.

        :param node_id: The node whose neighbours to return.
        :param rels: Relation types to follow, or ``None`` for all of them.
        :param direction: ``"out"``, ``"in"`` or ``"both"``.
        :param limit: Maximum number of edges, between 1 and 500.
        :return: ``{"node": ..., "edges": [...], "nodes": [...]}``, ``nodes``
            holding each distinct far-end node that exists, in edge order;
            ``None`` if *node_id* is not in the graph, matching :meth:`node`.
        :raises ValueError: On an empty *node_id*, an unknown *direction* or an
            out-of-range *limit*.
        """
        if not isinstance(node_id, str) or not node_id.strip():
            raise ValueError("node_id must be a non-empty string")
        bounded_int("limit", limit, 1, MAX_MAX_NODES)
        if direction not in ("out", "in", "both"):
            raise ValueError(f"direction must be 'out', 'in' or 'both', got {direction!r}")
        node = self.store.node(node_id)
        if node is None:
            return None
        edges = self.store.edges_touching(
            node_id, direction=direction, rels=list(rels) if rels else None, limit=limit
        )
        seen: set[str] = set()
        nodes: list[dict] = []
        for e in edges:
            other = e["dst"] if e["src"] == node_id else e["src"]
            if other in seen:
                continue
            seen.add(other)
            far = self.store.node(other)
            if far is not None:
                nodes.append(far)
        return {"node": node, "edges": edges, "nodes": nodes}

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        if self._store is not None:
            self._store.close()

    def __enter__(self) -> MemoryKG:
        """Support context manager use."""
        return self

    def __exit__(self, *_: object) -> None:
        """Close the underlying store on context manager exit."""
        self.close()

    def __repr__(self) -> str:
        """Return string representation."""
        return (
            f"MemoryKG(corpus_root={self.corpus_root!r}, "
            f"db_path={self.db_path!r}, "
            f"vectors_path={self.vectors_path!r}, "
            f"model={self.model_name!r})"
        )
