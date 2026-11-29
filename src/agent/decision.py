"""Ciclo de decisión principal del agente (escrito a mano, explicable línea por línea).

No utiliza runtimes ni funciones de agente prefabricadas (`AgentExecutor`,
`create_react_agent`, OpenClaw, etc.). Cada rama de decisión es explícita,
comentada con su justificación y registrada en trazas JSONL.
"""

from __future__ import annotations

import time
import uuid
from typing import Any

from agent.config import Settings, get_settings
from agent.generator import (
    GeneratorClient,
    TextGenerator,
    build_generator_user_message,
    load_system_prompt,
)
from agent.rag import RagEngine
from agent.router import QueryRouter
from agent.schemas import (
    AgentResponse,
    LatencyBreakdown,
    QueryClass,
    RagChunk,
    ToolError,
    ToolResult,
    TraceEvent,
)
from agent.tools import TOOLS
from agent.tracing import TraceLogger, hash_user_id


class AgentOrchestrator:
    """Coordina router, RAG, herramientas propias, modelo ajustado y trazas."""

    def __init__(
        self,
        settings: Settings | None = None,
        router: QueryRouter | None = None,
        rag: RagEngine | None = None,
        generator: TextGenerator | None = None,
        tracer: TraceLogger | None = None,
        system_prompt: str | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.router = router or QueryRouter(settings=self.settings)
        self.rag = rag or RagEngine(settings=self.settings)
        self.generator = generator or GeneratorClient(settings=self.settings)
        self.tracer = tracer or TraceLogger(path=self.settings.traces_path)
        self.system_prompt = system_prompt or load_system_prompt()

    def handle(
        self,
        question: str,
        history: list[dict[str, str]] | None = None,
        conversation_id: str | None = None,
        user_id: str | int = "local",
        model_override: str | None = None,
    ) -> AgentResponse:
        """Ejecuta el ciclo completo de decisión para una consulta y registra su traza."""
        t_total_start = time.perf_counter()
        conv_id = conversation_id or str(uuid.uuid4())[:12]
        user_hash = hash_user_id(user_id)
        latency = LatencyBreakdown()

        # Variables de estado inicializadas para garantizar trazas completas incluso ante error.
        pre_rule: str | None = None
        hints: list[str] = []
        route_class = QueryClass.DIRECTA
        confidence = 0.0
        router_retried = False
        decision_action = "init"
        rag_chunks: list[RagChunk] = []
        raw_rag_chunks: list[RagChunk] = []
        rag_no_evidence = False
        tool_result: ToolResult | None = None
        answer = ""
        error_flag = False
        error_detail: str | None = None
        active_model = model_override or self.generator.active_model

        try:
            clean_question = (question or "").strip()
            # 1. Guardia de entrada vacía: evita llamadas innecesarias a APIs o al modelo local.
            if not clean_question:
                decision_action = "empty_input_guard"
                answer = (
                    "Por favor escribe una pregunta sobre Infraestructura de TI, un cálculo "
                    "de disponibilidad/SLA o una consulta de subredes IPv4/CIDR."
                )
            else:
                # 2. Clasificación: pre-reglas deterministas + router JSON estructurado (Gemini).
                t0 = time.perf_counter()
                outcome = self.router.classify(clean_question, history=history)
                latency.router_ms = round((time.perf_counter() - t0) * 1000, 2)

                pre_rule = outcome.pre_rule
                hints = outcome.hints or []
                route_class = outcome.decision.query_class
                confidence = outcome.decision.confidence
                router_retried = outcome.retried
                if outcome.error_detail:
                    error_detail = outcome.error_detail

                # 3. Rama RAG (CONCEPTUAL o MIXTA): recupera fragmentos verificables con citas.
                if route_class in {QueryClass.CONCEPTUAL, QueryClass.MIXTA}:
                    t_rag = time.perf_counter()
                    rag_query = outcome.decision.rag_query or clean_question
                    rag_chunks, raw_rag_chunks = self.rag.retrieve(rag_query)
                    latency.rag_ms = round((time.perf_counter() - t_rag) * 1000, 2)
                    rag_no_evidence = len(rag_chunks) == 0

                # 4. Rama HERRAMIENTA (CALCULO o MIXTA): ejecuta cálculo determinista validado.
                if route_class in {QueryClass.CALCULO, QueryClass.MIXTA}:
                    t_tool = time.perf_counter()
                    tool_result = self._execute_tool(
                        outcome.decision.tool_name,
                        outcome.decision.tool_args,
                    )
                    latency.tool_ms = round((time.perf_counter() - t_tool) * 1000, 2)

                # 5. Determinar etiqueta legible de la acción tomada para auditoría en trazas.
                decision_action = self._resolve_action_label(
                    route_class=route_class,
                    fallback_applied=outcome.fallback_applied,
                    rag_no_evidence=rag_no_evidence,
                    tool_result=tool_result,
                )

                # 6. Generación final con el MODELO AJUSTADO (mismo formato que en entrenamiento).
                user_message = build_generator_user_message(
                    question=clean_question,
                    route_class=route_class,
                    rag_chunks=rag_chunks,
                    rag_no_evidence=rag_no_evidence,
                    tool_result=tool_result,
                    history=history,
                )
                t_gen = time.perf_counter()
                answer = self.generator.generate(
                    system_prompt=self.system_prompt,
                    user_message=user_message,
                    model_override=model_override,
                )
                latency.generator_ms = round((time.perf_counter() - t_gen) * 1000, 2)

        except Exception as exc:  # noqa: BLE001
            # 7. Contención de fallos inesperados: responde con cortesía y marca error en la traza.
            error_flag = True
            error_detail = f"{exc.__class__.__name__}: {exc}"
            decision_action = f"error_handled:{decision_action}"
            answer = (
                "Ocurrió un inconveniente temporal al procesar tu consulta. "
                "El evento quedó registrado en trazas; intenta nuevamente en unos segundos."
            )

        finally:
            # 8. Registro obligatorio de la traza JSONL en CADA ejecución (éxito o error).
            latency.total_ms = round((time.perf_counter() - t_total_start) * 1000, 2)
            trace = TraceEvent(
                conversation_id=conv_id,
                user_id_hash=user_hash,
                question=question or "",
                pre_rule=pre_rule,
                hints=hints,
                route_class=route_class,
                confidence=confidence,
                router_retried=router_retried,
                decision_action=decision_action,
                rag_chunks=[
                    {
                        "doc_id": c.doc_id,
                        "title": c.title,
                        "section": c.section,
                        "page": c.page,
                        "score": c.score,
                        "citation": c.citation_label,
                    }
                    for c in (rag_chunks if rag_chunks else raw_rag_chunks)
                ],
                rag_no_evidence=rag_no_evidence,
                tool_call=tool_result.model_dump() if tool_result is not None else None,
                generator_model=active_model,
                latency_ms=latency,
                response=answer,
                error_flag=error_flag,
                error_detail=error_detail,
            )
            self.tracer.write(trace)

        return AgentResponse(
            answer=answer,
            route_class=route_class,
            decision_action=decision_action,
            citations=[c.citation_label for c in rag_chunks],
            tool_result=tool_result,
            rag_chunks=rag_chunks,
            trace=trace,
        )

    def _execute_tool(self, tool_name: str | None, tool_args: dict[str, Any]) -> ToolResult:
        """Invoca de forma segura la herramienta solicitada sin propagar excepciones."""
        key = str(tool_name) if tool_name else ""
        tool = TOOLS.get(key)
        if tool is None:
            return ToolResult(
                ok=False,
                tool_name=key or "desconocida",
                inputs=tool_args,
                error=ToolError(
                    code="UNKNOWN_TOOL",
                    message=(
                        "No se identificó una herramienta válida. Herramientas soportadas: "
                        "`availability` (disponibilidad/SLA) y `subnets` (subredes IPv4/CIDR/VLSM)."
                    ),
                ),
            )
        return tool.run(tool_args)

    @staticmethod
    def _resolve_action_label(
        route_class: QueryClass,
        fallback_applied: bool,
        rag_no_evidence: bool,
        tool_result: ToolResult | None,
    ) -> str:
        """Etiqueta explícita del camino ejecutado para auditoría en `traces/*.jsonl`."""
        if fallback_applied:
            return "fallback_rag_no_evidence" if rag_no_evidence else "fallback_rag_ok"
        if route_class == QueryClass.CONCEPTUAL:
            return "rag_no_evidence" if rag_no_evidence else "rag_with_citations"
        if route_class == QueryClass.CALCULO:
            return "tool_ok" if (tool_result and tool_result.ok) else "tool_validation_error"
        if route_class == QueryClass.MIXTA:
            rag_tag = "rag_empty" if rag_no_evidence else "rag_ok"
            tool_tag = "tool_ok" if (tool_result and tool_result.ok) else "tool_err"
            return f"mixed_{rag_tag}_{tool_tag}"
        if route_class == QueryClass.DIRECTA:
            return "direct_response"
        return "out_of_scope_refusal"
