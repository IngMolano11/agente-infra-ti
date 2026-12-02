"""Pruebas unitarias e integración local del router, ciclo de decisión y trazas JSONL."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from qdrant_client import QdrantClient

from agent.config import Settings
from agent.decision import AgentOrchestrator
from agent.rag import DocumentChunk, RagEngine
from agent.router import QueryRouter, detect_pre_rule, extract_hints
from agent.schemas import QueryClass
from agent.tracing import TraceLogger


class FakeBagOfWordsEmbedder:
    """Embedder determinista sin red para pruebas locales."""

    dimension = 128

    def _encode(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        for token in re.findall(r"[a-zA-ZáéíóúñÁÉÍÓÚÑ0-9]+", text.lower()):
            vec[hash(token) % self.dimension] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._encode(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._encode(text)


class FakeGenerator:
    """Generador determinista para pruebas unitarias sin Ollama."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.last_user_message = ""
        self.last_system_prompt = ""

    @property
    def active_model(self) -> str:
        return "qwen2.5-3b-test"

    def generate(
        self,
        system_prompt: str,
        user_message: str,
        model_override: str | None = None,
    ) -> str:
        if self.fail:
            raise RuntimeError("Ollama offline simulado")
        self.last_system_prompt = system_prompt
        self.last_user_message = user_message
        return f"RESPUESTA_SIMULADA ({model_override or self.active_model})"


def _build_test_orchestrator(
    tmp_path: Path,
    raw_router_caller,
    fail_generator: bool = False,
) -> tuple[AgentOrchestrator, FakeGenerator, Path]:
    settings = Settings(
        _env_file=None,
        QDRANT_COLLECTION="test_decision",
        RAG_SCORE_THRESHOLD=0.25,
        ROUTER_CONFIDENCE_THRESHOLD=0.65,
    )
    rag = RagEngine(
        settings=settings,
        client=QdrantClient(":memory:"),
        embedder=FakeBagOfWordsEmbedder(),
    )
    rag.ingest_chunks(
        [
            DocumentChunk(
                chunk_id="aaaaaaaa-aaaa-5aaa-8aaa-aaaaaaaaaaaa",
                doc_id="curso-diag-cap",
                title="Infografía Teorema CAP",
                section="Compromiso durante una partición",
                page=1,
                source_type="curso_diagrama",
                language="es",
                text="Durante una partición de red el Teorema CAP prioriza Consistencia CP o Disponibilidad AP.",
                text_hash="h1",
            )
        ]
    )
    trace_file = tmp_path / "traces.jsonl"
    gen = FakeGenerator(fail=fail_generator)
    orch = AgentOrchestrator(
        settings=settings,
        router=QueryRouter(settings=settings, raw_caller=raw_router_caller),
        rag=rag,
        generator=gen,
        tracer=TraceLogger(trace_file),
    )
    return orch, gen, trace_file


def test_pre_rules_and_hints() -> None:
    assert detect_pre_rule("Hola!") is not None
    assert detect_pre_rule("¿Qué puedes hacer?") is not None
    assert detect_pre_rule("Hola, ¿en qué me puedes ayudar?") is not None
    assert detect_pre_rule("Hola, calcula el downtime de 99.9%") is None
    assert detect_pre_rule("Calcula la subred 192.168.1.0/24") is None
    assert "cidr_detected" in extract_hints("Analiza 10.0.0.0/24 y dime hosts útiles")
    assert "availability_pct_detected" in extract_hints("¿Cuánto downtime permite 99.95%?")


def test_router_instruction_prevents_premature_out_of_scope_for_it_standards() -> None:
    from agent.router import ROUTER_SYSTEM_INSTRUCTION

    assert "falsos positivos de FUERA_DE_ALCANCE" in ROUTER_SYSTEM_INSTRUCTION
    assert "SIN_EVIDENCIA" in ROUTER_SYSTEM_INSTRUCTION


def test_branch_directa_uses_pre_rule_without_calling_router(tmp_path: Path) -> None:
    called = False

    def fail_if_called(_prompt: str, _retry: bool) -> str:
        nonlocal called
        called = True
        return "{}"

    orch, gen, trace_file = _build_test_orchestrator(tmp_path, fail_if_called)
    resp = orch.handle("Hola")
    assert called is False
    assert resp.route_class == QueryClass.DIRECTA
    assert resp.decision_action == "direct_response"
    assert "[MODO_RESPUESTA: DIRECTA]" in gen.last_user_message
    lines = trace_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["pre_rule"] == "greeting_or_help"


def test_branch_conceptual_with_rag_hits(tmp_path: Path) -> None:
    def router_stub(_prompt: str, _retry: bool) -> str:
        return json.dumps(
            {
                "query_class": "CONCEPTUAL",
                "confidence": 0.94,
                "reason": "Pregunta teórica sobre el Teorema CAP.",
                "tool_name": None,
                "tool_args": {},
                "rag_query": "Teorema CAP partición Consistencia CP Disponibilidad AP",
            }
        )

    orch, gen, _ = _build_test_orchestrator(tmp_path, router_stub)
    resp = orch.handle("¿Qué pasa durante una partición según el Teorema CAP?")
    assert resp.route_class == QueryClass.CONCEPTUAL
    assert resp.decision_action == "rag_with_citations"
    assert len(resp.citations) == 1
    assert "[FRAGMENTOS_CORPUS]" in gen.last_user_message


def test_branch_conceptual_no_evidence(tmp_path: Path) -> None:
    def router_stub(_prompt: str, _retry: bool) -> str:
        return json.dumps(
            {
                "query_class": "CONCEPTUAL",
                "confidence": 0.88,
                "reason": "Consulta conceptual.",
                "tool_name": None,
                "tool_args": {},
                "rag_query": "protocolo cuántico intergaláctico",
            }
        )

    orch, gen, _ = _build_test_orchestrator(tmp_path, router_stub)
    resp = orch.handle("Explica el protocolo cuántico intergaláctico")
    assert resp.decision_action == "rag_no_evidence"
    assert resp.citations == []
    assert "[SIN_EVIDENCIA_EN_CORPUS]" in gen.last_user_message


def test_branch_calculo_valid_and_invalid_tool_input(tmp_path: Path) -> None:
    def router_ok(_prompt: str, _retry: bool) -> str:
        return json.dumps(
            {
                "query_class": "CALCULO",
                "confidence": 0.96,
                "reason": "Cálculo de subred IPv4.",
                "tool_name": "subnets",
                "tool_args": {"operation": "inspect", "network": "192.168.1.0/24"},
                "rag_query": None,
            }
        )

    orch, gen, _ = _build_test_orchestrator(tmp_path, router_ok)
    resp = orch.handle("Inspecciona 192.168.1.0/24")
    assert resp.decision_action == "tool_ok"
    assert resp.tool_result is not None and resp.tool_result.ok is True
    assert resp.tool_result.data["usable_hosts"] == 254
    assert "[RESULTADO_HERRAMIENTA]" in gen.last_user_message

    def router_bad_args(_prompt: str, _retry: bool) -> str:
        return json.dumps(
            {
                "query_class": "CALCULO",
                "confidence": 0.91,
                "reason": "Cálculo SLA con valor fuera de rango.",
                "tool_name": "availability",
                "tool_args": {"operation": "sla_downtime", "availability_pct": 105.0},
                "rag_query": None,
            }
        )

    orch2, _, _ = _build_test_orchestrator(tmp_path, router_bad_args)
    resp2 = orch2.handle("Calcula downtime para 105%")
    assert resp2.decision_action == "tool_validation_error"
    assert resp2.tool_result is not None and resp2.tool_result.ok is False


def test_branch_mixta_combines_rag_and_tool(tmp_path: Path) -> None:
    def router_mixed(_prompt: str, _retry: bool) -> str:
        return json.dumps(
            {
                "query_class": "MIXTA",
                "confidence": 0.93,
                "reason": "Pide concepto CAP y cálculo de réplicas.",
                "tool_name": "availability",
                "tool_args": {"operation": "replicas", "availability_pct": 99.0, "replicas": 2},
                "rag_query": "Teorema CAP disponibilidad partición",
            }
        )

    orch, gen, _ = _build_test_orchestrator(tmp_path, router_mixed)
    resp = orch.handle("Explica disponibilidad en CAP y calcula 2 réplicas al 99%")
    assert resp.route_class == QueryClass.MIXTA
    assert resp.decision_action == "mixed_rag_ok_tool_ok"
    assert "[FRAGMENTOS_CORPUS]" in gen.last_user_message
    assert "[RESULTADO_HERRAMIENTA]" in gen.last_user_message


def test_router_invalid_json_retries_once_and_recovers(tmp_path: Path) -> None:
    attempts = 0

    def flaky_router(_prompt: str, is_retry: bool) -> str:
        nonlocal attempts
        attempts += 1
        if not is_retry:
            return "NO ES JSON VALIDO {"
        return json.dumps(
            {
                "query_class": "FUERA_DE_ALCANCE",
                "confidence": 0.95,
                "reason": "Receta de cocina.",
                "tool_name": None,
                "tool_args": {},
                "rag_query": None,
            }
        )

    orch, _, _ = _build_test_orchestrator(tmp_path, flaky_router)
    resp = orch.handle("Dame una receta de arepas")
    assert attempts == 2
    assert resp.trace.router_retried is True
    assert resp.route_class == QueryClass.FUERA_DE_ALCANCE
    assert resp.decision_action == "out_of_scope_refusal"


def test_router_low_confidence_double_fail_triggers_fallback_and_trace_on_error(
    tmp_path: Path,
) -> None:
    def always_low(_prompt: str, _retry: bool) -> str:
        return json.dumps(
            {
                "query_class": "CALCULO",
                "confidence": 0.30,
                "reason": "Dudoso.",
                "tool_name": "availability",
                "tool_args": {},
                "rag_query": None,
            }
        )

    orch, _, trace_file = _build_test_orchestrator(tmp_path, always_low, fail_generator=True)
    resp = orch.handle("Consulta ambigua de prueba")
    assert resp.trace.router_retried is True
    assert resp.trace.error_flag is True
    assert resp.route_class == QueryClass.CONCEPTUAL
    assert resp.decision_action.startswith("error_handled:fallback_rag")
    logged = json.loads(trace_file.read_text(encoding="utf-8").strip().splitlines()[-1])
    assert logged["error_flag"] is True
    assert "Ollama offline simulado" in logged["error_detail"]
