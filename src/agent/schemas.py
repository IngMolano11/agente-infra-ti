"""Contratos de datos Pydantic compartidos entre router, RAG, herramientas y trazas.

Usar esquemas explícitos en todas las fronteras garantiza validación estricta,
trazas consistentes y facilidad para explicar el flujo de datos línea por línea.
"""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class QueryClass(StrEnum):
    """Clases de intención manejadas por la lógica de decisión del agente."""

    CONCEPTUAL = "CONCEPTUAL"
    CALCULO = "CALCULO"
    MIXTA = "MIXTA"
    DIRECTA = "DIRECTA"
    FUERA_DE_ALCANCE = "FUERA_DE_ALCANCE"


class ToolName(StrEnum):
    """Herramientas deterministas registradas en el agente."""

    AVAILABILITY = "availability"
    SUBNETS = "subnets"


class RouteDecision(BaseModel):
    """Salida estructurada del router (pre-regla o clasificación Gemini JSON)."""

    query_class: QueryClass = Field(
        description="Tipo principal de la consulta del usuario."
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Nivel de confianza estimado entre 0.0 y 1.0.",
    )
    reason: str = Field(
        description="Explicación breve en español del motivo de clasificación."
    )
    tool_name: ToolName | None = Field(
        default=None,
        description="Herramienta a ejecutar si la clase es CALCULO o MIXTA.",
    )
    tool_args: dict[str, Any] = Field(
        default_factory=dict,
        description="Argumentos extraídos para la herramienta seleccionada.",
    )
    rag_query: str | None = Field(
        default=None,
        description="Consulta optimizada para búsqueda vectorial cuando se usa RAG.",
    )


class RagChunk(BaseModel):
    """Fragmento recuperado del corpus con metadatos obligatorios de citación."""

    chunk_id: str
    doc_id: str
    title: str
    section: str
    page: int | str
    source_type: str = "curso_pdf"
    language: str = "es"
    text: str
    score: float

    @property
    def citation_label(self) -> str:
        """Etiqueta canónica de citación exigida en las respuestas: [Documento, sec./p.]."""
        page_str = f"p. {self.page}" if isinstance(self.page, int) and self.page > 0 else str(self.page)
        if self.section and self.section.lower() not in {"general", "sin sección"}:
            return f"[{self.title}, {self.section}, {page_str}]"
        return f"[{self.title}, {page_str}]"


class ToolError(BaseModel):
    """Error estructurado devuelto por una herramienta ante entradas inválidas."""

    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ToolResult(BaseModel):
    """Contrato único de respuesta de todas las herramientas de cálculo."""

    ok: bool
    tool_name: str
    operation: str = ""
    inputs: dict[str, Any] = Field(default_factory=dict)
    data: dict[str, Any] | None = None
    error: ToolError | None = None


class LatencyBreakdown(BaseModel):
    """Desglose de latencia en milisegundos por etapa del ciclo de decisión."""

    router_ms: float = 0.0
    rag_ms: float = 0.0
    tool_ms: float = 0.0
    generator_ms: float = 0.0
    total_ms: float = 0.0


class TraceEvent(BaseModel):
    """Registro completo persistido en JSONL para cada decisión del agente."""

    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    conversation_id: str
    user_id_hash: str = "local"
    question: str
    pre_rule: str | None = None
    hints: list[str] = Field(default_factory=list)
    route_class: QueryClass
    confidence: float
    router_retried: bool = False
    decision_action: str
    rag_chunks: list[dict[str, Any]] = Field(default_factory=list)
    rag_no_evidence: bool = False
    tool_call: dict[str, Any] | None = None
    generator_model: str
    latency_ms: LatencyBreakdown
    response: str
    error_flag: bool = False
    error_detail: str | None = None


class AgentResponse(BaseModel):
    """Objeto devuelto por `decision.handle()` a cualquier canal (CLI, Telegram, eval)."""

    answer: str
    route_class: QueryClass
    decision_action: str
    citations: list[str] = Field(default_factory=list)
    tool_result: ToolResult | None = None
    rag_chunks: list[RagChunk] = Field(default_factory=list)
    trace: TraceEvent
