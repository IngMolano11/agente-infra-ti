"""Auditoría estricta de fuga de datos entre dataset de entrenamiento y evaluación congelada.

Verifica cada ejemplo de `train.jsonl` y `val.jsonl` contra `eval_set.jsonl` y
`comparison_10.jsonl` mediante 4 capas textuales/semánticas más 2 reglas HOLDOUT:
  (a) Igualdad exacta.
  (b) Igualdad tras normalización (minúsculas, sin tildes ni puntuación).
  (c) Similitud Jaccard sobre 3-gramas de palabras (umbral conservador >= 0.50).
  (d) Similitud coseno con `gemini-embedding-001` (umbral conservador >= 0.82).
  (e) Ausencia de páginas/secciones reservadas en `corpus/holdout_rules.json`.
  (f) Ausencia de escenarios numéricos reservados de cálculo.
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agent.config import get_settings
from agent.rag import Embedder, GeminiEmbedder

_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
_USER_Q_RE = re.compile(r"\[PREGUNTA_USUARIO\]\s*\n(.+)$", re.DOTALL)


def normalize_text(text: str) -> str:
    """Normaliza a minúsculas sin tildes, signos ni espacios redundantes."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = _NON_ALNUM_RE.sub(" ", without_accents)
    return " ".join(cleaned.split())


def word_ngrams(text: str, n: int = 3) -> set[tuple[str, ...]]:
    tokens = normalize_text(text).split()
    if len(tokens) < n:
        return {tuple(tokens)} if tokens else set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def jaccard_ngrams(a: str, b: str, n: int = 3) -> float:
    sa, sb = word_ngrams(a, n), word_ngrams(b, n)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def cosine_similarity(va: list[float], vb: list[float]) -> float:
    return sum(x * y for x, y in zip(va, vb, strict=True))


def extract_question_from_example(example: dict[str, Any]) -> str:
    """Extrae la pregunta limpia desde un ejemplo chat o diccionario con campo `question`."""
    if "question" in example and example["question"]:
        return str(example["question"]).strip()
    for msg in example.get("messages", []):
        if msg.get("role") == "user":
            content = str(msg.get("content", ""))
            m = _USER_Q_RE.search(content)
            return m.group(1).strip() if m else content.strip()
    return ""


@dataclass
class LeakageFinding:
    example_id: str
    split: str
    layer: str
    matched_ref: str
    score: float
    question_preview: str


@dataclass
class LeakageAuditResult:
    total_checked: int
    findings: list[LeakageFinding] = field(default_factory=list)
    counts_by_layer: dict[str, int] = field(default_factory=dict)

    @property
    def clean(self) -> bool:
        return len(self.findings) == 0


def audit_examples(
    examples: list[tuple[str, dict[str, Any]]],
    eval_questions: list[tuple[str, str]],
    holdout_rules: dict[str, Any],
    embedder: Embedder | None = None,
    jaccard_threshold: float = 0.50,
    cosine_threshold: float = 0.82,
) -> LeakageAuditResult:
    """Ejecuta las 6 comprobaciones de fuga y retorna los hallazgos detallados."""
    reserved_doc_pages: dict[str, set[str]] = {
        doc_id: {str(p).strip().lower() for p in pages}
        for doc_id, pages in holdout_rules.get("reserved_doc_pages", {}).items()
    }
    reserved_calc_tokens: list[str] = [
        tok.lower() for tok in holdout_rules.get("reserved_calc_tokens", [])
    ]

    eval_norms = [(eid, eq, normalize_text(eq)) for eid, eq in eval_questions]

    # Embeddings opcionales (obligatorios en auditoría real antes de entrenar)
    eval_vecs: list[list[float]] = []
    ex_vecs: list[list[float]] = []
    ex_questions = [extract_question_from_example(ex) for _, ex in examples]
    if embedder is not None and eval_questions and examples:
        eval_vecs = embedder.embed_documents([eq for _, eq in eval_questions])
        ex_vecs = embedder.embed_documents(ex_questions)

    findings: list[LeakageFinding] = []
    layer_counts: dict[str, int] = {
        "exact": 0,
        "normalized": 0,
        "ngram_jaccard": 0,
        "embedding_cosine": 0,
        "holdout_section": 0,
        "reserved_calc_token": 0,
    }

    for idx, (split_name, ex) in enumerate(examples):
        ex_id = str(ex.get("id", f"{split_name}-{idx:04d}"))
        q = ex_questions[idx]
        q_norm = normalize_text(q)
        preview = q[:90]

        # Capas (a), (b), (c): textual y n-gramas contra eval_set y comparison_10
        for eid, eq, eq_norm in eval_norms:
            if q.strip() == eq.strip():
                layer_counts["exact"] += 1
                findings.append(LeakageFinding(ex_id, split_name, "exact", eid, 1.0, preview))
                break
            if q_norm == eq_norm and q_norm:
                layer_counts["normalized"] += 1
                findings.append(LeakageFinding(ex_id, split_name, "normalized", eid, 1.0, preview))
                break
            jac = jaccard_ngrams(q, eq, n=3)
            if jac >= jaccard_threshold:
                layer_counts["ngram_jaccard"] += 1
                findings.append(
                    LeakageFinding(ex_id, split_name, "ngram_jaccard", eid, round(jac, 4), preview)
                )
                break

        # Capa (d): similitud coseno con embeddings
        if ex_vecs and eval_vecs:
            best_sim = -1.0
            best_eid = ""
            for (eid, _), evec in zip(eval_questions, eval_vecs, strict=True):
                sim = cosine_similarity(ex_vecs[idx], evec)
                if sim > best_sim:
                    best_sim = sim
                    best_eid = eid
            if best_sim >= cosine_threshold:
                layer_counts["embedding_cosine"] += 1
                findings.append(
                    LeakageFinding(
                        ex_id,
                        split_name,
                        "embedding_cosine",
                        best_eid,
                        round(best_sim, 4),
                        preview,
                    )
                )

        # Capa (e): verificación de secciones HOLDOUT en metadatos `source_refs`
        for ref in ex.get("source_refs", []):
            doc_id = str(ref.get("doc_id", ""))
            page_str = str(ref.get("page", "")).strip().lower()
            if doc_id in reserved_doc_pages and page_str in reserved_doc_pages[doc_id]:
                layer_counts["holdout_section"] += 1
                findings.append(
                    LeakageFinding(
                        ex_id,
                        split_name,
                        "holdout_section",
                        f"{doc_id}:p.{page_str}",
                        1.0,
                        preview,
                    )
                )
                break

        # Capa (f): escenarios numéricos reservados de cálculo
        full_blob = json.dumps(ex, ensure_ascii=False).lower()
        for tok in reserved_calc_tokens:
            if tok in full_blob:
                layer_counts["reserved_calc_token"] += 1
                findings.append(
                    LeakageFinding(
                        ex_id, split_name, "reserved_calc_token", tok, 1.0, preview
                    )
                )
                break

    return LeakageAuditResult(
        total_checked=len(examples),
        findings=findings,
        counts_by_layer=layer_counts,
    )


def write_leakage_report(
    result: LeakageAuditResult,
    out_path: Path,
    jaccard_threshold: float,
    cosine_threshold: float,
    used_embeddings: bool,
) -> None:
    lines = [
        "# Reporte de Control de Fuga de Datos (`LEAKAGE_REPORT`)",
        "",
        f"- **Ejemplos auditados (`train.jsonl` + `val.jsonl`):** `{result.total_checked}`",
        "- **Conjuntos protegidos:** `eval/frozen/eval_set.jsonl` (20) + `eval/frozen/comparison_10.jsonl` (10) + `corpus/holdout_rules.json`.",
        f"- **Umbral Jaccard 3-gramas:** `>= {jaccard_threshold}`",
        f"- **Umbral similitud coseno (`gemini-embedding-001`):** `>= {cosine_threshold}` ({'activo' if used_embeddings else 'omitido por --skip-embeddings'})",
        f"- **Resultado global:** **{'APROBADO — 0 coincidencias' if result.clean else f'FALLO — {len(result.findings)} coincidencias'}**",
        "",
        "## Conteo por capa de verificación",
        "",
        "| Capa de control | Coincidencias detectadas |",
        "|---|---|",
    ]
    for layer, cnt in result.counts_by_layer.items():
        lines.append(f"| `{layer}` | {cnt} |")

    if result.findings:
        lines.extend(
            [
                "",
                "## Hallazgos detectados",
                "",
                "| ID ejemplo | Split | Capa | Referencia | Score | Pregunta |",
                "|---|---|---|---|---|---|",
            ]
        )
        for f in result.findings:
            lines.append(
                f"| `{f.example_id}` | `{f.split}` | `{f.layer}` | `{f.matched_ref}` | {f.score} | {f.question_preview} |"
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Audita fuga de datos entre entrenamiento y evaluación.")
    parser.add_argument("--train", type=Path, default=Path("training/dataset/train.jsonl"))
    parser.add_argument("--val", type=Path, default=Path("training/dataset/val.jsonl"))
    parser.add_argument("--eval-set", type=Path, default=Path("eval/frozen/eval_set.jsonl"))
    parser.add_argument("--comparison", type=Path, default=Path("eval/frozen/comparison_10.jsonl"))
    parser.add_argument("--holdout", type=Path, default=Path("corpus/holdout_rules.json"))
    parser.add_argument("--report", type=Path, default=Path("training/dataset/LEAKAGE_REPORT.md"))
    parser.add_argument("--jaccard-threshold", type=float, default=0.50)
    parser.add_argument("--cosine-threshold", type=float, default=0.82)
    parser.add_argument("--skip-embeddings", action="store_true")
    parser.add_argument(
        "--prune",
        action="store_true",
        help="Elimina automáticamente los ejemplos con coincidencia y re-ejecuta el reporte.",
    )
    parser.add_argument(
        "--fail-on-match",
        action="store_true",
        help="Devuelve código de salida 1 si existe al menos una coincidencia.",
    )
    args = parser.parse_args()

    train_rows = _load_jsonl(args.train)
    val_rows = _load_jsonl(args.val)
    eval_rows = _load_jsonl(args.eval_set) + _load_jsonl(args.comparison)
    holdout_rules = json.loads(args.holdout.read_text(encoding="utf-8"))

    eval_questions = [(r["id"], r["pregunta"]) for r in eval_rows]
    examples = [("train", r) for r in train_rows] + [("val", r) for r in val_rows]

    embedder: Embedder | None = None
    if not args.skip_embeddings:
        settings = get_settings()
        embedder = GeminiEmbedder(
            api_key=settings.gemini_api_key,
            model=settings.gemini_embedding_model,
            dimension=settings.gemini_embedding_dim,
        )

    result = audit_examples(
        examples=examples,
        eval_questions=eval_questions,
        holdout_rules=holdout_rules,
        embedder=embedder,
        jaccard_threshold=args.jaccard_threshold,
        cosine_threshold=args.cosine_threshold,
    )

    if args.prune and result.findings:
        bad_ids = {f.example_id for f in result.findings}
        train_clean = [r for i, r in enumerate(train_rows) if str(r.get("id", f"train-{i:04d}")) not in bad_ids]
        val_clean = [r for i, r in enumerate(val_rows) if str(r.get("id", f"val-{i:04d}")) not in bad_ids]
        args.train.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in train_clean) + "\n",
            encoding="utf-8",
        )
        args.val.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in val_clean) + "\n",
            encoding="utf-8",
        )
        print(f"Podados {len(bad_ids)} ejemplos con posible fuga. Re-auditando...")
        examples = [("train", r) for r in train_clean] + [("val", r) for r in val_clean]
        result = audit_examples(
            examples=examples,
            eval_questions=eval_questions,
            holdout_rules=holdout_rules,
            embedder=embedder,
            jaccard_threshold=args.jaccard_threshold,
            cosine_threshold=args.cosine_threshold,
        )

    write_leakage_report(
        result=result,
        out_path=args.report,
        jaccard_threshold=args.jaccard_threshold,
        cosine_threshold=args.cosine_threshold,
        used_embeddings=embedder is not None,
    )
    print(
        f"Leakage check completado: {result.total_checked} ejemplos | "
        f"{len(result.findings)} coincidencias | reporte: {args.report}"
    )
    if args.fail_on_match and not result.clean:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
