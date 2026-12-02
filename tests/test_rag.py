"""Pruebas de extracción del corpus real, ingesta idempotente y recuperación RAG."""

from __future__ import annotations

import math
import re
from pathlib import Path

from qdrant_client import QdrantClient

from agent.config import Settings
from agent.rag import (
    CORPUS_SPECS,
    DocumentChunk,
    RagEngine,
    extract_corpus_chunks,
    format_context,
)


class FakeBagOfWordsEmbedder:
    """Embedder determinista sin red basado en hashing de tokens para pruebas locales."""

    dimension = 128

    def _encode(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        for token in re.findall(r"[a-zA-ZáéíóúñÁÉÍÓÚÑ0-9]+", text.lower()):
            idx = hash(token) % self.dimension
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._encode(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._encode(text)


def test_extract_all_24_corpus_sources_with_complete_metadata() -> None:
    chunks = extract_corpus_chunks(root=Path.cwd())
    doc_ids = {c.doc_id for c in chunks}
    expected_ids = {s.doc_id for s in CORPUS_SPECS}
    assert doc_ids == expected_ids, f"Faltan documentos: {expected_ids - doc_ids}"
    assert len(chunks) >= 100
    for ch in chunks:
        assert ch.chunk_id
        assert ch.title
        assert ch.section
        assert ch.page not in (None, "")
        assert len(ch.text) >= 80


def test_idempotent_ingestion_and_citation_retrieval() -> None:
    settings = Settings(_env_file=None, QDRANT_COLLECTION="test_infra_corpus")
    client = QdrantClient(":memory:")
    embedder = FakeBagOfWordsEmbedder()
    engine = RagEngine(settings=settings, client=client, embedder=embedder)

    sample_chunks = [
        DocumentChunk(
            chunk_id="11111111-1111-5111-8111-111111111111",
            doc_id="curso-diag-cap",
            title="Infografía Teorema CAP",
            section="Compromiso durante una partición",
            page=1,
            source_type="curso_diagrama",
            language="es",
            text="Durante una partición de red el Teorema CAP exige priorizar Consistencia CP o Disponibilidad AP.",
            text_hash="aaaa",
        ),
        DocumentChunk(
            chunk_id="22222222-2222-5222-8222-222222222222",
            doc_id="rfc-3021-slash31",
            title="RFC 3021 IPv4 /31",
            section="2. Point-to-Point Links",
            page=3,
            source_type="public_standard",
            language="en",
            text="Using 31-bit prefixes on IPv4 point-to-point links saves address space without broadcast.",
            text_hash="bbbb",
        ),
    ]

    # Primera ingesta
    assert engine.ingest_chunks(sample_chunks) == 2
    assert engine.count_points() == 2

    # Segunda ingesta repetida: no debe duplicar puntos
    assert engine.ingest_chunks(sample_chunks) == 2
    assert engine.count_points() == 2

    # Ingesta reanudable (skip_existing=True): omite IDs ya presentes sin re-embedder
    assert engine.ingest_chunks(sample_chunks, skip_existing=True) == 0
    assert engine.count_points() == 2

    # Recuperación de una consulta conocida
    relevant, raw = engine.retrieve("Teorema CAP partición Consistencia CP", k=2, score_threshold=0.2)
    assert len(relevant) >= 1
    assert relevant[0].doc_id == "curso-diag-cap"
    assert relevant[0].citation_label == "[Infografía Teorema CAP, Compromiso durante una partición, p. 1]"

    formatted = format_context(relevant)
    assert "[FRAGMENTOS_CORPUS]" in formatted
    assert relevant[0].citation_label in formatted


def test_threshold_returns_no_evidence_block() -> None:
    settings = Settings(_env_file=None, QDRANT_COLLECTION="test_threshold")
    engine = RagEngine(
        settings=settings,
        client=QdrantClient(":memory:"),
        embedder=FakeBagOfWordsEmbedder(),
    )
    sample = [
        DocumentChunk(
            chunk_id="33333333-3333-5333-8333-333333333333",
            doc_id="rfc-3021-slash31",
            title="RFC 3021 IPv4 /31",
            section="Introduction",
            page=1,
            source_type="public_standard",
            language="en",
            text="Point-to-point IPv4 prefix length 31 links.",
            text_hash="cccc",
        )
    ]
    engine.ingest_chunks(sample)
    relevant, raw = engine.retrieve("receta de lasaña boloñesa", k=1, score_threshold=0.8)
    assert relevant == []
    assert len(raw) == 1
    assert "[SIN_EVIDENCIA_EN_CORPUS]" in format_context(relevant)


def test_format_context_enforces_char_budget_preserving_citations() -> None:
    from agent.schemas import RagChunk

    long_chunks = [
        RagChunk(
            chunk_id=f"c{i}",
            doc_id="rfc-8446-tls13",
            title="RFC 8446 TLS 1.3",
            section=f"Sec {i}",
            page=i,
            text="A" * 2000,
            score=0.8 - i * 0.01,
        )
        for i in range(1, 6)
    ]
    formatted = format_context(long_chunks, max_total_chars=3500)
    assert len(formatted) <= 3600
    assert "[RFC 8446 TLS 1.3, Sec 1, p. 1]" in formatted
    assert "[RFC 8446 TLS 1.3, Sec 5, p. 5]" in formatted
