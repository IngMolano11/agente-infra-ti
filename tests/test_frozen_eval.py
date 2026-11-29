"""Verifica integridad inmutable (SHA-256) y estructura de los conjuntos de evaluación congelados."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_frozen_eval_manifest_hashes_intact() -> None:
    manifest = Path("eval/MANIFEST.sha256")
    assert manifest.exists(), "Falta eval/MANIFEST.sha256"
    entries = [ln.strip() for ln in manifest.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(entries) == 2
    for entry in entries:
        expected_hash, rel_path = entry.split("  ", maxsplit=1)
        target = Path(rel_path)
        assert target.exists(), f"Archivo congelado ausente: {rel_path}"
        assert _sha256_file(target) == expected_hash, f"Hash alterado en {rel_path}!"


def test_eval_set_and_comparison_10_structure_and_disjointness() -> None:
    eval_rows = [
        json.loads(line)
        for line in Path("eval/frozen/eval_set.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    cmp_rows = [
        json.loads(line)
        for line in Path("eval/frozen/comparison_10.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    assert 15 <= len(eval_rows) <= 20
    assert len(cmp_rows) == 10

    for row in eval_rows:
        assert row["pregunta"].strip()
        assert row["respuesta_esperada"].strip()
        assert row["doc_id"].strip()
        assert row["documento_fuente"].strip()
        assert row["pagina_esperada"] not in (None, "")

    counts = Counter(r["tipo"] for r in cmp_rows)
    assert counts["CONCEPTUAL"] == 4
    assert counts["CALCULO"] == 3
    assert counts["MIXTA"] == 2
    assert counts["SIN_EVIDENCIA"] == 1

    # Ninguna pregunta repetida entre eval_set y comparison_10
    eval_qs = {r["pregunta"].strip().lower() for r in eval_rows}
    cmp_qs = {r["pregunta"].strip().lower() for r in cmp_rows}
    assert eval_qs.isdisjoint(cmp_qs)
