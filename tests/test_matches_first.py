"""Direct matches come before the neighbors they bring, on a real build."""

from __future__ import annotations

import pytest
from kg_utils.embedder import Embedder

from memory_kg import MemoryKG


class _WhaleEmbedder(Embedder):
    """The more often a text says whale, the nearer it is to the question."""

    dim = 2

    def embed_texts(self, texts, encode_batch_size: int = 32):
        return [[t.lower().count("whale") + 0.01, 3.0] for t in texts]

    def embed_query(self, query: str):
        return [1.0, 0.0]


@pytest.fixture
def kg(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for n in range(1, 5):
        (corpus / f"s{n}.md").write_text(
            f"# Session {n}\n\n## First\n\nNothing here.\n\n## Second\n\n"
            + "The whale sang. " * n
            + "\n\n## Third\n\nNothing there.\n"
        )
    with MemoryKG(
        corpus_root=corpus,
        db_path=tmp_path / "graph.sqlite",
        vectors_path=tmp_path / "vectors.sqlite",
        chunk_strategy="heading",
        enable_topics=False,
        enable_entities=False,
        enable_keywords=False,
        embedder=_WhaleEmbedder(),
    ) as built:
        built.build(wipe=True, discover_similar=False, n_workers=1)
        yield built


def test_query_lists_every_match_before_any_neighbor(kg):
    matches = {n["id"] for n in kg.query("whale", k=4, hop=0).nodes}
    nodes = [n["id"] for n in kg.query("whale", k=4, hop=1).nodes]
    assert len(matches) == 4 < len(nodes)
    assert set(nodes[:4]) == matches


def test_pack_lists_every_match_before_any_neighbor(kg):
    matches = [n["id"] for n in kg.pack("whale", k=6, hop=0).nodes]
    nodes = [n["id"] for n in kg.pack("whale", k=6, hop=1).nodes]
    assert len(nodes) > len(matches)
    assert set(nodes[: len(matches)]) == set(matches)
