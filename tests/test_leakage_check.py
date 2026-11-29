"""Pruebas unitarias del auditor de fuga de datos (`scripts/leakage_check.py`)."""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path("scripts").resolve()))

from leakage_check import audit_examples  # noqa: E402


class TinyEmbedder:
    dimension = 64

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dimension
        for tok in re.findall(r"[a-z0-9]+", text.lower()):
            v[hash(tok) % self.dimension] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


HOLDOUT = {
    "reserved_doc_pages": {"curso-seguridad-it": [19, 20]},
    "reserved_calc_tokens": ["172.24.48.130/26", "99.97%"],
}

EVAL_QS = [
    ("eval-01", "¿Qué cambios críticos de seguridad introduce OAuth 2.1 respecto a OAuth 2.0?"),
    ("cmp-05", "Calcula el downtime permitido por año para un SLA de 99.97%."),
]


def test_leakage_check_catches_all_layers() -> None:
    dirty_examples = [
        # 1. Exacto
        ("train", {"id": "e1", "question": EVAL_QS[0][1], "source_refs": []}),
        # 2. Normalizado (sin tildes ni signos)
        (
            "train",
            {
                "id": "e2",
                "question": "Que cambios criticos de seguridad introduce OAuth 2.1 respecto a OAuth 2.0",
                "source_refs": [],
            },
        ),
        # 3. Reformulado con n-gramas / coseno alto
        (
            "val",
            {
                "id": "e3",
                "question": "Dime que cambios criticos de seguridad introduce OAuth 2.1 respecto a OAuth 2.0 en infraestructura",
                "source_refs": [],
            },
        ),
        # 4. Sección HOLDOUT prohibida
        (
            "train",
            {
                "id": "e4",
                "question": "¿Cómo funciona la microsegmentación en banca?",
                "source_refs": [{"doc_id": "curso-seguridad-it", "page": 19}],
            },
        ),
        # 5. Token numérico reservado
        (
            "train",
            {
                "id": "e5",
                "question": "Inspecciona la red 172.24.48.130/26 por favor",
                "source_refs": [],
            },
        ),
    ]

    result = audit_examples(
        examples=dirty_examples,
        eval_questions=EVAL_QS,
        holdout_rules=HOLDOUT,
        embedder=TinyEmbedder(),
        jaccard_threshold=0.50,
        cosine_threshold=0.82,
    )
    assert result.clean is False
    assert result.counts_by_layer["exact"] >= 1
    assert result.counts_by_layer["normalized"] >= 1
    assert result.counts_by_layer["ngram_jaccard"] >= 1
    assert result.counts_by_layer["holdout_section"] >= 1
    assert result.counts_by_layer["reserved_calc_token"] >= 1


def test_leakage_check_passes_clean_examples() -> None:
    clean_examples = [
        (
            "train",
            {
                "id": "ok-1",
                "question": "¿Qué propiedades definen una arquitectura Peer-to-Peer en sistemas distribuidos?",
                "source_refs": [{"doc_id": "curso-diag-arq-sd", "page": 1}],
            },
        ),
        (
            "val",
            {
                "id": "ok-2",
                "question": "Divide la red 192.168.20.0/24 en 4 subredes iguales.",
                "source_refs": [],
            },
        ),
    ]
    result = audit_examples(
        examples=clean_examples,
        eval_questions=EVAL_QS,
        holdout_rules=HOLDOUT,
        embedder=TinyEmbedder(),
    )
    assert result.clean is True
    assert result.findings == []
