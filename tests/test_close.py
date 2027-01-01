"""``MemoryKG.close`` releases both databases, on a real build with a keyword embedder."""

from __future__ import annotations

from kg_utils.embedder import Embedder

from memory_kg import MemoryKG


class _KeywordEmbedder(Embedder):
    """One dimension per keyword, plus a constant so no vector is zero."""

    _words = ("whale", "rocket", "song")
    dim = len(_words) + 1

    def embed_texts(self, texts, encode_batch_size: int = 32):
        return [[float(w in t.lower()) for w in self._words] + [0.01] for t in texts]

    def embed_query(self, query: str):
        return self.embed_texts([query])[0]


def test_close_releases_the_vector_store(tmp_path):
    """SQLite keeps the ``-wal`` file while any connection to the store is open."""
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "whales.md").write_text("# Whales\n\nThe whale sang its song all night.\n")
    (corpus / "rockets.md").write_text("# Rockets\n\nThe rocket left the pad at dawn.\n")
    kg = MemoryKG(
        corpus_root=corpus,
        db_path=tmp_path / "graph.sqlite",
        vectors_path=tmp_path / "vectors.sqlite",
        enable_topics=False,
        enable_entities=False,
        enable_keywords=False,
        embedder=_KeywordEmbedder(),
    )
    kg.build(wipe=True, discover_similar=False, n_workers=1)
    wal = tmp_path / "vectors.sqlite-wal"
    before = [n["id"] for n in kg.query("whale song", k=3).nodes]
    assert before
    assert wal.exists()
    kg.close()
    assert not wal.exists()
    kg.close()
    assert [n["id"] for n in kg.query("whale song", k=3).nodes] == before
    kg.close()
