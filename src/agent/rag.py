"""Sistema RAG verificable: extracción por página/sección, chunking, Qdrant y Gemini Embeddings.

Garantiza:
1. Trazabilidad completa por fragmento (doc_id, título, sección, página, idioma, hash).
2. Ingesta 100 % idempotente mediante UUIDv5 deterministas en Qdrant.
3. Separación limpia del Embedder para poder ejecutar pruebas unitarias sin red.
"""

from __future__ import annotations

import hashlib
import math
import re
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import openpyxl
from google import genai
from google.genai import types
from pypdf import PdfReader
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from agent.config import Settings, get_settings
from agent.schemas import RagChunk

# Espacio de nombres fijo para generar UUIDv5 deterministas (ingesta idempotente).
CHUNK_UUID_NAMESPACE = uuid.UUID("a4b8f12c-3d6e-4c9a-9f11-7052a1b2c3d4")


@dataclass(frozen=True)
class CorpusSourceSpec:
    """Especificación de un documento indexable del corpus."""

    doc_id: str
    title: str
    path: str
    parser: str  # "pdf" | "markdown" | "rfc" | "excel"
    source_type: str  # "curso_pdf" | "curso_diagrama" | "curso_catalogo" | "public_standard"
    language: str = "es"


# Catálogo indexable alineado 1 a 1 con corpus/SOURCES.md.
# Nota: `Seguridad en Infraestructura de IT.pdf` (diapositivas en imagen) se indexa
# desde su transcripción fiel p. 1-21 en `corpus/processed/curso/seguridad_infraestructura_it.md`.
CORPUS_SPECS: tuple[CorpusSourceSpec, ...] = (
    # --- Material oficial del curso (CT07052) ---
    CorpusSourceSpec(
        doc_id="curso-unidad1-sd",
        title="Unidad 1 Sistemas Distribuidos",
        path="corpus/raw/curso/Unidad1-Fundamentos_Sistemas_Distribuidos.pdf",
        parser="pdf",
        source_type="curso_pdf",
        language="es",
    ),
    CorpusSourceSpec(
        doc_id="curso-presentacion-2026",
        title="Presentación Infraestructura TI 2026",
        path="corpus/raw/curso/Presentacion_Infraestructura_TI_2026.pdf",
        parser="pdf",
        source_type="curso_pdf",
        language="es",
    ),
    CorpusSourceSpec(
        doc_id="curso-doc-infra",
        title="Documentación de Infraestructura",
        path="corpus/raw/curso/Dcumentación_infraestructura.pdf",
        parser="pdf",
        source_type="curso_pdf",
        language="es",
    ),
    CorpusSourceSpec(
        doc_id="curso-disp-obs-finops",
        title="Disponibilidad Balanceo Observabilidad FinOps",
        path="corpus/raw/curso/DISPONIBILIDAD BALANCEO DE CARGA OBSERVABILIDAD FINOPS.pdf",
        parser="pdf",
        source_type="curso_pdf",
        language="es",
    ),
    CorpusSourceSpec(
        doc_id="curso-seguridad-it",
        title="Seguridad en Infraestructura de IT",
        path="corpus/processed/curso/seguridad_infraestructura_it.md",
        parser="markdown",
        source_type="curso_pdf",
        language="es",
    ),
    CorpusSourceSpec(
        doc_id="curso-biblioteca-xlsx",
        title="Biblioteca Infraestructura TI",
        path="corpus/raw/curso/Biblioteca de Infraestructura de TI y Sistemas Distribuidos.xlsx",
        parser="excel",
        source_type="curso_catalogo",
        language="es",
    ),
    CorpusSourceSpec(
        doc_id="curso-diag-arq-sd",
        title="Infografía Arquitecturas Distribuidas",
        path="corpus/processed/diagrams/arquitecturas_sistemas_distribuidos.md",
        parser="markdown",
        source_type="curso_diagrama",
        language="es",
    ),
    CorpusSourceSpec(
        doc_id="curso-diag-cap",
        title="Infografía Teorema CAP",
        path="corpus/processed/diagrams/teorema_cap.md",
        parser="markdown",
        source_type="curso_diagrama",
        language="es",
    ),
    CorpusSourceSpec(
        doc_id="curso-diag-cap-dec",
        title="Infografía Decisiones CAP",
        path="corpus/processed/diagrams/decisiones_cap_particion.md",
        parser="markdown",
        source_type="curso_diagrama",
        language="es",
    ),
    CorpusSourceSpec(
        doc_id="curso-diag-topo1",
        title="Topología de Red 1 Fábrica",
        path="corpus/processed/diagrams/topologia_red_1_fabrica.md",
        parser="markdown",
        source_type="curso_diagrama",
        language="es",
    ),
    CorpusSourceSpec(
        doc_id="curso-diag-topo2",
        title="Topología de Red 2 DataCenter HA",
        path="corpus/processed/diagrams/topologia_red_2_datacenter_ha_sdn.md",
        parser="markdown",
        source_type="curso_diagrama",
        language="es",
    ),
    # --- Estándares y publicaciones públicas verificables ---
    CorpusSourceSpec(
        doc_id="nist-sp-800-145",
        title="NIST SP 800-145 Cloud Computing",
        path="corpus/raw/public/nist_sp_800_145_cloud_definition.pdf",
        parser="pdf",
        source_type="public_standard",
        language="en",
    ),
    CorpusSourceSpec(
        doc_id="nist-sp-800-207",
        title="NIST SP 800-207 Zero Trust",
        path="corpus/raw/public/nist_sp_800_207_zero_trust.pdf",
        parser="pdf",
        source_type="public_standard",
        language="en",
    ),
    CorpusSourceSpec(
        doc_id="nist-sp-800-190",
        title="NIST SP 800-190 Container Security",
        path="corpus/raw/public/nist_sp_800_190_container_security.pdf",
        parser="pdf",
        source_type="public_standard",
        language="en",
    ),
    CorpusSourceSpec(
        doc_id="nist-sp-800-34r1",
        title="NIST SP 800-34 Contingency Planning",
        path="corpus/raw/public/nist_sp_800_34r1_contingency_planning.pdf",
        parser="pdf",
        source_type="public_standard",
        language="en",
    ),
    CorpusSourceSpec(
        doc_id="nist-csf-2-0",
        title="NIST CSF 2.0",
        path="corpus/raw/public/nist_csf_2_0.pdf",
        parser="pdf",
        source_type="public_standard",
        language="en",
    ),
    CorpusSourceSpec(
        doc_id="raft-usenix-2014",
        title="Paper Raft USENIX 2014",
        path="corpus/raw/public/raft_usenix_2014.pdf",
        parser="pdf",
        source_type="public_standard",
        language="en",
    ),
    CorpusSourceSpec(
        doc_id="rfc-8446-tls13",
        title="RFC 8446 TLS 1.3",
        path="corpus/raw/public/rfc8446_tls13.txt",
        parser="rfc",
        source_type="public_standard",
        language="en",
    ),
    CorpusSourceSpec(
        doc_id="rfc-9114-http3",
        title="RFC 9114 HTTP/3",
        path="corpus/raw/public/rfc9114_http3.txt",
        parser="rfc",
        source_type="public_standard",
        language="en",
    ),
    CorpusSourceSpec(
        doc_id="rfc-4632-cidr",
        title="RFC 4632 CIDR",
        path="corpus/raw/public/rfc4632_cidr.txt",
        parser="rfc",
        source_type="public_standard",
        language="en",
    ),
    CorpusSourceSpec(
        doc_id="rfc-3021-slash31",
        title="RFC 3021 IPv4 /31",
        path="corpus/raw/public/rfc3021_ipv4_slash31.txt",
        parser="rfc",
        source_type="public_standard",
        language="en",
    ),
    CorpusSourceSpec(
        doc_id="cncf-cloud-native",
        title="CNCF Cloud Native v1.1",
        path="corpus/raw/public/cncf_cloud_native_definition.md",
        parser="markdown",
        source_type="public_standard",
        language="en",
    ),
    CorpusSourceSpec(
        doc_id="opengitops-v1",
        title="OpenGitOps Principles v1.0",
        path="corpus/raw/public/opengitops_principles.md",
        parser="markdown",
        source_type="public_standard",
        language="en",
    ),
    CorpusSourceSpec(
        doc_id="incibe-continuidad",
        title="INCIBE Continuidad de Negocio",
        path="corpus/raw/public/incibe_continuidad_negocio.pdf",
        parser="pdf",
        source_type="public_standard",
        language="es",
    ),
)


@dataclass
class DocumentChunk:
    """Fragmento estructurado listo para generar embeddings e indexar."""

    chunk_id: str
    doc_id: str
    title: str
    section: str
    page: int | str
    source_type: str
    language: str
    text: str
    text_hash: str


class Embedder(Protocol):
    """Interfaz mínima de embeddings para desacoplar Gemini en tests unitarios."""

    dimension: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [v / norm for v in vec]


class GeminiEmbedder:
    """Cliente oficial de embeddings con `google-genai` y `gemini-embedding-001`."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-embedding-001",
        dimension: int = 768,
        batch_size: int = 40,
    ) -> None:
        if not api_key or api_key.startswith("your_"):
            raise ValueError("GEMINI_API_KEY no está configurada para generar embeddings.")
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self.dimension = dimension
        self._batch_size = batch_size

    def _embed_batch(self, texts: list[str], task_type: str) -> list[list[float]]:
        last_exc: Exception | None = None
        for attempt in range(6):
            try:
                response = self._client.models.embed_content(
                    model=self._model,
                    contents=texts,
                    config=types.EmbedContentConfig(
                        task_type=task_type,
                        output_dimensionality=self.dimension,
                    ),
                )
                return [_l2_normalize(list(emb.values)) for emb in response.embeddings]
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                msg = str(exc)
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                    if "PerDay" in msg or "requests per day" in msg.lower():
                        raise RuntimeError(
                            f"Cuota diaria de Gemini Embeddings agotada (429 PerDay): {exc}"
                        ) from exc
                    m = re.search(r"retry in (\d+(?:\.\d+)?)s", msg, re.IGNORECASE)
                    wait_s = (float(m.group(1)) + 3.0) if m else 35.0
                    print(
                        f"[RATE-LIMIT] Gemini Embeddings 429; esperando {wait_s:.1f}s antes de reintentar...",
                        flush=True,
                    )
                    time.sleep(wait_s)
                else:
                    time.sleep(1.5 * (2**attempt))
        raise RuntimeError(f"Error persistente al generar embeddings con Gemini: {last_exc}")

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for i in range(0, len(texts), self._batch_size):
            batch = texts[i : i + self._batch_size]
            vectors.extend(self._embed_batch(batch, task_type="RETRIEVAL_DOCUMENT"))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self._embed_batch([text], task_type="RETRIEVAL_QUERY")[0]


# ---------------------------------------------------------------------------
# Utilidades de limpieza, detección de secciones y chunking con solapamiento
# ---------------------------------------------------------------------------

_WHITESPACE_RE = re.compile(r"[ \t]+")
_MULTI_NL_RE = re.compile(r"\n{3,}")
_RFC_HEADING_RE = re.compile(r"^(\d+(?:\.\d+)*\.?\s+[A-Z][^\n]{2,80})$", re.MULTILINE)
_PAGE_MARKER_RE = re.compile(r"<!--\s*PAGE:\s*(\d+)\s*-->")


def _clean_text(raw: str) -> str:
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = _WHITESPACE_RE.sub(" ", text)
    text = _MULTI_NL_RE.sub("\n\n", text)
    return text.strip()


def _detect_pdf_section(page_text: str, fallback: str) -> str:
    """Detecta un encabezado razonable en las primeras líneas de una página PDF."""
    for line in page_text.splitlines()[:8]:
        cand = line.strip(" \t·•|-")
        if 6 <= len(cand) <= 90 and not cand.isdigit():
            # Evita encabezados puramente repetitivos de pie/cabecera institucional
            low = cand.lower()
            if any(skip in low for skip in ("copyright", "nist special publication", "http://", "https://")):
                continue
            return cand
    return fallback


def _split_with_overlap(text: str, max_chars: int = 1800, overlap: int = 280) -> list[str]:
    """Divide texto largo respetando párrafos/oraciones cuando es posible."""
    cleaned = _clean_text(text)
    if len(cleaned) <= max_chars:
        return [cleaned] if len(cleaned) >= 80 else []

    chunks: list[str] = []
    start = 0
    n = len(cleaned)
    while start < n:
        end = min(start + max_chars, n)
        if end < n:
            # Preferir corte en salto de párrafo o punto final
            split_at = cleaned.rfind("\n\n", start + max_chars // 2, end)
            if split_at == -1:
                split_at = cleaned.rfind(". ", start + max_chars // 2, end)
                if split_at != -1:
                    split_at += 1
            if split_at != -1 and split_at > start + 200:
                end = split_at
        piece = cleaned[start:end].strip()
        if len(piece) >= 80:
            chunks.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


def _make_chunk(
    spec: CorpusSourceSpec,
    section: str,
    page: int | str,
    chunk_index: int,
    text: str,
) -> DocumentChunk:
    text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    key = f"{spec.doc_id}:{page}:{section}:{chunk_index}:{text_hash}"
    chunk_id = str(uuid.uuid5(CHUNK_UUID_NAMESPACE, key))
    return DocumentChunk(
        chunk_id=chunk_id,
        doc_id=spec.doc_id,
        title=spec.title,
        section=section[:100].strip() or "General",
        page=page,
        source_type=spec.source_type,
        language=spec.language,
        text=text,
        text_hash=text_hash,
    )


def _parse_pdf(spec: CorpusSourceSpec, root: Path, max_chars: int, overlap: int) -> list[DocumentChunk]:
    reader = PdfReader(str(root / spec.path))
    chunks: list[DocumentChunk] = []
    current_section = "General"
    for page_num, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        cleaned = _clean_text(raw_text)
        if len(cleaned) < 80:
            continue
        # Ignora páginas puramente de índice de contenidos con puntos suspensivos masivos
        if cleaned.count("....") >= 6:
            continue
        current_section = _detect_pdf_section(cleaned, current_section)
        for idx, piece in enumerate(_split_with_overlap(cleaned, max_chars, overlap)):
            chunks.append(_make_chunk(spec, current_section, page_num, idx, piece))
    return chunks


def _parse_markdown(spec: CorpusSourceSpec, root: Path, max_chars: int, overlap: int) -> list[DocumentChunk]:
    content = (root / spec.path).read_text(encoding="utf-8")
    # Separar por marcadores explícitos <!-- PAGE: N --> si existen
    parts = _PAGE_MARKER_RE.split(content)
    pages: list[tuple[int, str]] = []
    if len(parts) > 1:
        # parts = [prefacio, page_num_1, body_1, page_num_2, body_2, ...]
        for i in range(1, len(parts), 2):
            pnum = int(parts[i])
            body = parts[i + 1] if i + 1 < len(parts) else ""
            pages.append((pnum, body))
    else:
        pages.append((1, content))

    chunks: list[DocumentChunk] = []
    allowed_cncf = {"definition", "benefits of cloud native", "focus of cncf", "español"}
    for pnum, body in pages:
        # Subdividir por encabezados ## dentro de la página
        sections = re.split(r"(?m)^##\s+", body)
        for sec_block in sections:
            sec_block = sec_block.strip()
            if not sec_block or len(sec_block) < 60:
                continue
            lines = sec_block.splitlines()
            heading = lines[0].lstrip("# ").rstrip(":").strip()
            if spec.doc_id == "cncf-cloud-native" and heading.lower() not in allowed_cncf:
                continue
            sec_text = "\n".join(lines).strip()
            for idx, piece in enumerate(_split_with_overlap(sec_text, max_chars, overlap)):
                chunks.append(_make_chunk(spec, heading, pnum, idx, piece))
    return chunks


def _parse_rfc(spec: CorpusSourceSpec, root: Path, max_chars: int, overlap: int) -> list[DocumentChunk]:
    content = (root / spec.path).read_text(encoding="utf-8", errors="replace")
    chunks: list[DocumentChunk] = []

    if "\x0c" not in content:
        # RFC moderno en formato XML2RFC v3 (sin saltos \x0c): dividir por encabezados numerados
        parts = re.split(r"(?m)^(?=\d+(?:\.\d+)*\.\s+[A-Z])", content)
        for part in parts:
            cleaned = _clean_text(part)
            if len(cleaned) < 120 or cleaned.count("....") >= 5:
                continue
            first_line = cleaned.splitlines()[0].strip()
            sec_match = re.match(r"^(\d+(?:\.\d+)*)\.?\s+(.+)", first_line)
            if sec_match:
                sec_num = sec_match.group(1)
                section = first_line[:90]
                page_label: int | str = f"Sec. {sec_num}"
            else:
                section = "Abstract / Introduction"
                page_label = "Sec. 0"
            if any(
                skip in section.lower()
                for skip in ("table of contents", "acknowledgements", "references", "authors")
            ):
                continue
            for idx, piece in enumerate(_split_with_overlap(cleaned, max_chars, overlap)):
                chunks.append(_make_chunk(spec, section, page_label, idx, piece))
        return chunks

    raw_pages = content.split("\x0c")
    current_section = "Abstract / Introduction"
    for page_num, raw_page in enumerate(raw_pages, start=1):
        # Elimina pie/cabecera estándar de RFC ([Page N])
        lines = [
            ln
            for ln in raw_page.splitlines()
            if "[Page " not in ln and not ln.strip().startswith("RFC ")
        ]
        cleaned = _clean_text("\n".join(lines))
        if len(cleaned) < 120 or cleaned.count("....") >= 5:
            continue
        m = _RFC_HEADING_RE.search(cleaned)
        if m:
            current_section = m.group(1).strip()
        if any(
            skip in current_section.lower()
            for skip in ("table of contents", "acknowledgements", "authors' addresses", "author's address")
        ):
            continue
        for idx, piece in enumerate(_split_with_overlap(cleaned, max_chars, overlap)):
            chunks.append(_make_chunk(spec, current_section, page_num, idx, piece))
    return chunks


def _parse_excel_catalog(spec: CorpusSourceSpec, root: Path) -> list[DocumentChunk]:
    wb = openpyxl.load_workbook(root / spec.path, data_only=True)
    ws = wb["Catálogo"]
    by_topic: dict[str, list[str]] = {}
    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        title = row[0]
        if not title:
            continue
        authors = row[1] or "N/D"
        year = row[2] or "N/D"
        org = row[4] or "N/D"
        topic = str(row[5] or "General").strip()
        level = row[7] or "N/D"
        desc = row[10] or ""
        why = row[11] or ""
        entry = (
            f"- {title} ({authors}, {year}, {org}, nivel {level}, fila {row_idx}): "
            f"{desc} Importancia: {why}"
        ).strip()
        by_topic.setdefault(topic, []).append(entry)

    chunks: list[DocumentChunk] = []
    for topic, entries in by_topic.items():
        full = f"Bibliografía recomendada del curso — Tema: {topic}\n" + "\n".join(entries)
        for idx, piece in enumerate(_split_with_overlap(full, max_chars=2200, overlap=250)):
            chunks.append(
                _make_chunk(spec, f"Catálogo: {topic}", f"Hoja Catálogo ({topic})", idx, piece)
            )
    return chunks


def extract_corpus_chunks(
    root: Path | None = None,
    specs: tuple[CorpusSourceSpec, ...] = CORPUS_SPECS,
    max_chars: int = 1800,
    overlap: int = 280,
) -> list[DocumentChunk]:
    """Extrae y fragmenta todos los documentos declarados en `CORPUS_SPECS`."""
    base = root or Path.cwd()
    all_chunks: list[DocumentChunk] = []
    for spec in specs:
        fpath = base / spec.path
        if not fpath.exists():
            raise FileNotFoundError(f"Documento del corpus no encontrado: {fpath}")
        if spec.parser == "pdf":
            all_chunks.extend(_parse_pdf(spec, base, max_chars, overlap))
        elif spec.parser == "markdown":
            all_chunks.extend(_parse_markdown(spec, base, max_chars, overlap))
        elif spec.parser == "rfc":
            all_chunks.extend(_parse_rfc(spec, base, max_chars, overlap))
        elif spec.parser == "excel":
            all_chunks.extend(_parse_excel_catalog(spec, base))
        else:
            raise ValueError(f"Parser no soportado: {spec.parser}")
    return all_chunks


# ---------------------------------------------------------------------------
# Motor RAG sobre Qdrant
# ---------------------------------------------------------------------------


class RagEngine:
    """Gestiona la colección Qdrant, ingesta idempotente y recuperación con citas."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: QdrantClient | None = None,
        embedder: Embedder | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.collection_name = self.settings.qdrant_collection
        self.client = client or QdrantClient(url=self.settings.qdrant_url, timeout=30.0)
        self._embedder = embedder

    @property
    def embedder(self) -> Embedder:
        if self._embedder is None:
            self._embedder = GeminiEmbedder(
                api_key=self.settings.gemini_api_key,
                model=self.settings.gemini_embedding_model,
                dimension=self.settings.gemini_embedding_dim,
            )
        return self._embedder

    def ensure_collection(self) -> None:
        """Crea la colección Qdrant con distancia coseno si todavía no existe."""
        if not self.client.collection_exists(self.collection_name):
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=self.embedder.dimension,
                    distance=Distance.COSINE,
                ),
            )

    def ingest_chunks(
        self,
        chunks: list[DocumentChunk],
        batch_size: int = 50,
        skip_existing: bool = False,
    ) -> int:
        """Inserta o actualiza fragmentos de forma idempotente (sin duplicados)."""
        if not chunks:
            return 0
        self.ensure_collection()
        total_upserted = 0
        total_skipped = 0
        total = len(chunks)
        for i in range(0, total, batch_size):
            batch = chunks[i : i + batch_size]
            if skip_existing:
                existing = self.client.retrieve(
                    collection_name=self.collection_name,
                    ids=[c.chunk_id for c in batch],
                    with_payload=False,
                    with_vectors=False,
                )
                existing_ids = {str(pt.id) for pt in existing}
                pending = [c for c in batch if c.chunk_id not in existing_ids]
                total_skipped += len(batch) - len(pending)
                if not pending:
                    continue
                batch = pending
            # Prefijar título y sección mejora notablemente el recall semántico
            texts_to_embed = [f"{c.title} | {c.section}\n{c.text}" for c in batch]
            vectors = self.embedder.embed_documents(texts_to_embed)
            points = [
                PointStruct(
                    id=chunk.chunk_id,
                    vector=vector,
                    payload={
                        "doc_id": chunk.doc_id,
                        "title": chunk.title,
                        "section": chunk.section,
                        "page": chunk.page,
                        "source_type": chunk.source_type,
                        "language": chunk.language,
                        "text": chunk.text,
                        "text_hash": chunk.text_hash,
                    },
                )
                for chunk, vector in zip(batch, vectors, strict=True)
            ]
            self.client.upsert(collection_name=self.collection_name, points=points, wait=True)
            total_upserted += len(points)
            if total > batch_size:
                print(
                    f"  [INGEST] {total_skipped + total_upserted}/{total} fragmentos procesados "
                    f"(nuevos={total_upserted}, omitidos={total_skipped})...",
                    flush=True,
                )
        return total_upserted

    def count_points(self) -> int:
        if not self.client.collection_exists(self.collection_name):
            return 0
        return int(self.client.count(collection_name=self.collection_name, exact=True).count)

    def retrieve(
        self,
        query: str,
        k: int | None = None,
        score_threshold: float | None = None,
    ) -> tuple[list[RagChunk], list[RagChunk]]:
        """Recupera los top-k fragmentos más similares y los filtra por umbral.

        Retorna `(relevantes, brutos)` para que `decision.py` pueda registrar en
        trazas los scores originales incluso cuando ningún fragmento supera el umbral.
        """
        top_k = k if k is not None else self.settings.rag_top_k
        threshold = (
            score_threshold if score_threshold is not None else self.settings.rag_score_threshold
        )
        query_vector = self.embedder.embed_query(query)
        response = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            limit=top_k,
            with_payload=True,
        )
        raw_chunks: list[RagChunk] = []
        for pt in response.points:
            payload = pt.payload or {}
            raw_chunks.append(
                RagChunk(
                    chunk_id=str(pt.id),
                    doc_id=str(payload.get("doc_id", "desconocido")),
                    title=str(payload.get("title", "Sin título")),
                    section=str(payload.get("section", "General")),
                    page=payload.get("page", "N/D"),
                    source_type=str(payload.get("source_type", "desconocido")),
                    language=str(payload.get("language", "es")),
                    text=str(payload.get("text", "")),
                    score=round(float(pt.score), 4),
                )
            )
        relevant = [c for c in raw_chunks if c.score >= threshold]
        return relevant, raw_chunks


def format_context(chunks: list[RagChunk], max_total_chars: int = 8500) -> str:
    """Formatea los fragmentos recuperados con su etiqueta exacta de citación.

    Aplica un presupuesto máximo de caracteres (`max_total_chars`) para evitar que
    múltiples fragmentos largos superen la ventana de contexto (`num_ctx`) del
    modelo generador en CPU, conservando siempre las etiquetas exactas de citación.
    """
    if not chunks:
        return "[SIN_EVIDENCIA_EN_CORPUS]\nNo se encontraron fragmentos relevantes sobre el umbral configurado."
    blocks = ["[FRAGMENTOS_CORPUS]"]
    used = len(blocks[0])
    per_chunk_cap = max(600, max_total_chars // max(len(chunks), 1))
    for idx, ch in enumerate(chunks, start=1):
        header = f"--- Fragmento {idx} | Cita exacta: {ch.citation_label} | Score: {ch.score:.3f} ---"
        remaining = max_total_chars - used - len(header) - 4
        if remaining < 120:
            break
        body = ch.text
        cap = min(per_chunk_cap, remaining)
        if len(body) > cap:
            body = body[: max(cap - 1, 80)].rstrip() + "…"
        block = f"{header}\n{body}"
        blocks.append(block)
        used += len(block) + 2
    return "\n\n".join(blocks)
