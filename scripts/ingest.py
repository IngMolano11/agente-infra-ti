"""Script CLI de ingesta idempotente del corpus verificado hacia Qdrant.

Uso:
    uv run python scripts/ingest.py --dry-run          # Solo extrae y audita fragmentos (sin red)
    uv run python scripts/ingest.py                    # Ingesta completa a Qdrant
    uv run python scripts/ingest.py --query "Teorema CAP"  # Prueba rápida de recuperación
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from agent.config import get_settings
from agent.rag import RagEngine, extract_corpus_chunks, format_context


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingesta idempotente del corpus RAG en Qdrant.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Extrae y valida fragmentos sin llamar a Gemini ni escribir en Qdrant.",
    )
    parser.add_argument(
        "--query",
        type=str,
        default="",
        help="Ejecuta una consulta de verificación tras la ingesta.",
    )
    parser.add_argument("--k", type=int, default=5, help="Top-k para consulta de prueba.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-calcula embeddings de todos los fragmentos incluso si ya existen en Qdrant.",
    )
    args = parser.parse_args()

    chunks = extract_corpus_chunks(root=Path.cwd())
    counts = Counter(c.doc_id for c in chunks)
    print(f"Total documentos procesados: {len(counts)} | Total fragmentos: {len(chunks)}")
    for doc_id, qty in sorted(counts.items()):
        print(f"  - {doc_id:26s}: {qty:4d} fragmentos")

    if args.dry_run:
        print("\n[DRY-RUN] Extracción verificada sin conexión externa.")
        return 0

    settings = get_settings()
    engine = RagEngine(settings=settings)
    upserted = engine.ingest_chunks(chunks, skip_existing=not args.force)
    total_in_db = engine.count_points()
    print(f"\nIngesta completada: {upserted} fragmentos enviados | Total en Qdrant: {total_in_db}")

    if args.query:
        relevant, raw = engine.retrieve(args.query, k=args.k)
        print(f"\n=== Prueba de recuperación: {args.query!r} ===")
        print(f"Relevantes (>= umbral {settings.rag_score_threshold}): {len(relevant)} / {len(raw)}")
        print(format_context(relevant or raw[:3]))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
