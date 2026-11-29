"""Evalúa la recuperación RAG (`recall@k`) sobre las 20 preguntas congeladas.

Declara explícitamente `k` (por defecto k=5 y análisis adicional con k=3),
verifica coincidencia por documento fuente y por página/sección exacta, y
genera la tabla reproducible en `eval/results/recall_at_k.md`.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from agent.config import get_settings
from agent.rag import RagEngine


def _page_matches(actual: int | str, expected: int | str) -> bool:
    return str(actual).strip().lower() == str(expected).strip().lower()


def main() -> int:
    parser = argparse.ArgumentParser(description="Calcula recall@k sobre eval/frozen/eval_set.jsonl.")
    parser.add_argument("--k", type=int, default=5, help="Valor principal de k declarado.")
    parser.add_argument(
        "--extra-k", type=int, default=3, help="Valor secundario de k para análisis comparativo."
    )
    parser.add_argument(
        "--eval-file",
        type=Path,
        default=Path("eval/frozen/eval_set.jsonl"),
        help="Archivo JSONL congelado de evaluación.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("eval/results/recall_at_k.md"),
        help="Ruta del reporte Markdown de recall@k.",
    )
    args = parser.parse_args()

    rows = [
        json.loads(line)
        for line in args.eval_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    max_k = max(args.k, args.extra_k)
    settings = get_settings()
    engine = RagEngine(settings=settings)

    hits_doc_k = 0
    hits_exact_k = 0
    hits_doc_extra = 0
    hits_exact_extra = 0

    table_lines = [
        f"| ID | Pregunta (resumen) | Fuente esperada | Top-1 recuperado (score) | Doc en top-{args.k} | Frag. exacto en top-{args.k} | Frag. exacto en top-{args.extra_k} |",
        "|---|---|---|---|---|---|---|",
    ]

    for row in rows:
        _, raw_chunks = engine.retrieve(row["pregunta"], k=max_k, score_threshold=0.0)
        top_k = raw_chunks[: args.k]
        top_extra = raw_chunks[: args.extra_k]

        doc_in_k = any(c.doc_id == row["doc_id"] for c in top_k)
        exact_in_k = any(
            c.doc_id == row["doc_id"] and _page_matches(c.page, row["pagina_esperada"])
            for c in top_k
        )
        doc_in_extra = any(c.doc_id == row["doc_id"] for c in top_extra)
        exact_in_extra = any(
            c.doc_id == row["doc_id"] and _page_matches(c.page, row["pagina_esperada"])
            for c in top_extra
        )

        hits_doc_k += int(doc_in_k)
        hits_exact_k += int(exact_in_k)
        hits_doc_extra += int(doc_in_extra)
        hits_exact_extra += int(exact_in_extra)

        top1 = f"{raw_chunks[0].citation_label} ({raw_chunks[0].score:.3f})" if raw_chunks else "—"
        q_short = row["pregunta"][:55] + ("…" if len(row["pregunta"]) > 55 else "")
        expected_src = f"`{row['doc_id']}` (p. {row['pagina_esperada']})"
        table_lines.append(
            f"| `{row['id']}` | {q_short} | {expected_src} | {top1} | "
            f"{'Sí' if doc_in_k else 'No'} | {'Sí' if exact_in_k else 'No'} | {'Sí' if exact_in_extra else 'No'} |"
        )

    total = len(rows)
    report = [
        "# Evaluación de Recuperación RAG (`recall@k`)",
        "",
        f"- **Conjunto evaluado:** `{args.eval_file}` ({total} preguntas congeladas, 100 % sobre secciones HOLDOUT).",
        f"- **Parámetro `k` declarado en producción:** `k = {args.k}` (umbral configurado: `{settings.rag_score_threshold}`).",
        f"- **Modelo de embeddings:** `{settings.gemini_embedding_model}` (`{settings.gemini_embedding_dim}` dims) sobre Qdrant.",
        "",
        "## Resumen de métricas medidas",
        "",
        "| Métrica | Resultado | Porcentaje |",
        "|---|---|---|",
        f"| Documento correcto en top-{args.k} | **{hits_doc_k} de {total}** | {hits_doc_k / total * 100:.1f} % |",
        f"| Fragmento exacto (documento + página/sección) en top-{args.k} | **{hits_exact_k} de {total}** | {hits_exact_k / total * 100:.1f} % |",
        f"| Documento correcto en top-{args.extra_k} | **{hits_doc_extra} de {total}** | {hits_doc_extra / total * 100:.1f} % |",
        f"| Fragmento exacto (documento + página/sección) en top-{args.extra_k} | **{hits_exact_extra} de {total}** | {hits_exact_extra / total * 100:.1f} % |",
        "",
        "## Detalle por pregunta",
        "",
        *table_lines,
        "",
    ]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(report), encoding="utf-8")
    print(
        f"Recall@{args.k}: doc={hits_doc_k}/{total} | exact={hits_exact_k}/{total} "
        f"| Recall@{args.extra_k}: exact={hits_exact_extra}/{total}"
    )
    print(f"Reporte guardado en {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
