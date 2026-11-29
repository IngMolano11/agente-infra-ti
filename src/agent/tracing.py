"""Registro persistente de trazas JSONL por cada decisión del agente.

Cada consulta genera exactamente una línea JSON en `traces/conversations.jsonl`,
incluso si ocurre un error, permitiendo auditar clasificación, fragmentos RAG,
ejecución de herramientas, modelo generador y latencias.
"""

from __future__ import annotations

import hashlib
import threading
from pathlib import Path

from agent.schemas import TraceEvent


def hash_user_id(raw_user_id: str | int) -> str:
    """Anonimiza el identificador del usuario (p. ej. chat_id de Telegram) en las trazas."""
    return hashlib.sha256(str(raw_user_id).encode("utf-8")).hexdigest()[:12]


class TraceLogger:
    """Escritor thread-safe de eventos `TraceEvent` en formato JSON Lines."""

    def __init__(self, path: Path | str = Path("traces/conversations.jsonl")) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()

    def write(self, event: TraceEvent) -> None:
        """Agrega una traza completa al final del archivo JSONL."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = event.model_dump_json()
        with self._lock:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
