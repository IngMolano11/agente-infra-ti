"""Cliente del generador de respuestas finales (modelo 3B ajustado en Ollama o Plan B).

Centraliza:
1. La carga única del prompt de sistema desde `docs/prompt_sistema.md`.
2. La construcción determinista del mensaje de usuario (idéntica en entrenamiento,
   comparación controlada y producción).
3. La llamada HTTP a Ollama (`/api/chat`) o a un endpoint OpenAI-compatible (Plan B).
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import httpx

from agent.config import Settings, get_settings
from agent.rag import format_context
from agent.schemas import QueryClass, RagChunk, ToolResult

_PROMPT_BLOCK_RE = re.compile(r"```text\s*\n(.*?)\n```", re.DOTALL)


@lru_cache(maxsize=4)
def load_system_prompt(path: str = "docs/prompt_sistema.md") -> str:
    """Carga el prompt de sistema único definido en `docs/prompt_sistema.md`."""
    content = Path(path).read_text(encoding="utf-8")
    match = _PROMPT_BLOCK_RE.search(content)
    if not match:
        raise ValueError(f"No se encontró el bloque ```text``` en {path}.")
    return match.group(1).strip()


def build_generator_user_message(
    question: str,
    route_class: QueryClass,
    rag_chunks: list[RagChunk] | None = None,
    rag_no_evidence: bool = False,
    tool_result: ToolResult | None = None,
    history: list[dict[str, str]] | None = None,
) -> str:
    """Construye la entrada exacta que recibe el modelo generador (base o ajustado).

    Esta misma función se reutiliza en `decision.py`, `scripts/build_dataset.py`
    y `scripts/compare_models.py` para eliminar cualquier divergencia entre el
    formato visto durante el fine-tuning y el formato servido en producción.
    """
    sections: list[str] = [f"[CLASE_CONSULTA: {route_class.value}]"]

    if history:
        recent = history[-4:]
        hist_lines = [f"- {m.get('role', 'user')}: {m.get('content', '').strip()[:240]}" for m in recent]
        sections.append("[HISTORIAL_RECIENTE]\n" + "\n".join(hist_lines))

    if route_class in {QueryClass.CONCEPTUAL, QueryClass.MIXTA}:
        if rag_no_evidence or not rag_chunks:
            sections.append(
                "[SIN_EVIDENCIA_EN_CORPUS]\n"
                "No se recuperaron fragmentos sobre el umbral de relevancia."
            )
        else:
            sections.append(format_context(rag_chunks))

    if route_class in {QueryClass.CALCULO, QueryClass.MIXTA} and tool_result is not None:
        tool_json = json.dumps(tool_result.model_dump(), ensure_ascii=False, indent=2)
        sections.append(f"[RESULTADO_HERRAMIENTA]\n```json\n{tool_json}\n```")

    if route_class in {QueryClass.DIRECTA, QueryClass.FUERA_DE_ALCANCE}:
        sections.append(f"[MODO_RESPUESTA: {route_class.value}]")

    sections.append(f"[PREGUNTA_USUARIO]\n{question.strip()}")
    return "\n\n".join(sections)


class TextGenerator(Protocol):
    """Interfaz mínima para poder intercambiar Ollama, Plan B o un doble en tests."""

    @property
    def active_model(self) -> str: ...

    def generate(
        self,
        system_prompt: str,
        user_message: str,
        model_override: str | None = None,
    ) -> str: ...


class GeneratorClient:
    """Invoca el modelo ajustado (o el modelo base) detrás de Ollama o Plan B OpenAI-compat."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def active_model(self) -> str:
        return self.settings.ollama_model

    def generate(
        self,
        system_prompt: str,
        user_message: str,
        model_override: str | None = None,
    ) -> str:
        model_name = model_override or self.settings.ollama_model
        if self.settings.generator_provider == "openai_compat":
            return self._call_openai_compat(system_prompt, user_message, model_name)
        return self._call_ollama(system_prompt, user_message, model_name)

    def _call_ollama(self, system_prompt: str, user_message: str, model_name: str) -> str:
        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/chat"
        payload = {
            "model": model_name,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            "options": {
                "temperature": self.settings.generator_temperature,
                "seed": self.settings.generator_seed,
                "num_ctx": self.settings.generator_num_ctx,
            },
        }
        resp = httpx.post(url, json=payload, timeout=self.settings.generator_timeout_seconds)
        resp.raise_for_status()
        data = resp.json()
        return str(data["message"]["content"]).strip()

    def _call_openai_compat(self, system_prompt: str, user_message: str, model_name: str) -> str:
        if not self.settings.openai_compat_base_url:
            raise ValueError("OPENAI_COMPAT_BASE_URL es obligatorio cuando GENERATOR_PROVIDER=openai_compat.")
        url = f"{self.settings.openai_compat_base_url.rstrip('/')}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.settings.openai_compat_api_key:
            headers["Authorization"] = f"Bearer {self.settings.openai_compat_api_key}"
        payload = {
            "model": model_name,
            "temperature": self.settings.generator_temperature,
            "seed": self.settings.generator_seed,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
        }
        resp = httpx.post(
            url,
            json=payload,
            headers=headers,
            timeout=self.settings.generator_timeout_seconds,
        )
        resp.raise_for_status()
        data = resp.json()
        return str(data["choices"][0]["message"]["content"]).strip()
