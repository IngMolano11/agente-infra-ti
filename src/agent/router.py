"""Router de consultas: pre-reglas deterministas + clasificación JSON estructurada con Gemini.

Separa explícitamente:
1. Pre-reglas deterministas de cortesía/ayuda (sin costo de API).
2. Extractores regex de señales técnicas (pistas CIDR/IPv4 y SLA/disponibilidad).
3. Clasificación semántica y extracción de argumentos vía `google-genai`
   (`client.interactions.create` con `response_format` JSON Schema).
4. Política de reintento único y fallback documentado ante JSON inválido o baja confianza.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from google import genai
from pydantic import ValidationError

from agent.config import Settings, get_settings
from agent.schemas import QueryClass, RouteDecision
from agent.tools import describe_tools_for_router

# Pre-regla determinista para saludos puros o solicitudes breves de ayuda (incluye saludos compuestos).
_GREETING_RE = re.compile(
    r"^\s*[¿¡]*(?:(?:hola+|buen[oa]s(?:\s+(?:d[ií]as|tardes|noches))?|hey|hi|saludos)"
    r"(?:[\s,!?.¿¡]+(?:en\s+qu[eé]\s+me\s+puedes\s+ayudar|c[oó]mo\s+me\s+puedes\s+ayudar|"
    r"qu[eé]\s+puedes\s+hacer|qu[eé]\s+funciones\s+tienes|ayuda|help))?|"
    r"gracias|muchas\s+gracias|qu[eé]\s+puedes\s+hacer|en\s+qu[eé]\s+me\s+puedes\s+ayudar|"
    r"c[oó]mo\s+me\s+puedes\s+ayudar|ayuda|help)\s*[!?.¿¡]*\s*$",
    re.IGNORECASE,
)

# Detectores de señales técnicas (solo pistas informativas; nunca fuerzan ciegamente una rama).
_CIDR_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}/\d{1,2}\b")
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_SUBNET_WORDS_RE = re.compile(
    r"\b(subred(?:es)?|vlsm|cidr|m[aá]scara|wildcard|broadcast|hosts?\s+[uú]tiles)\b",
    re.IGNORECASE,
)
_SLA_PCT_RE = re.compile(r"\b(?:100|9\d(?:\.\d+)?)\s*%")
_SLA_WORDS_RE = re.compile(
    r"\b(downtime|inactividad|nueves|r[eé]plicas?|en\s+serie|en\s+paralelo|sla|disponibilidad)\b",
    re.IGNORECASE,
)

ROUTER_SYSTEM_INSTRUCTION = f"""Eres el clasificador de consultas de un agente académico de Infraestructura de TI y Sistemas Distribuidos.
Debes analizar la pregunta del usuario y devolver EXCLUSIVAMENTE un JSON válido que cumpla el esquema solicitado.

Clases válidas (`query_class`):
- CONCEPTUAL: pregunta teórica, comparativa o normativa sobre el corpus de la asignatura (sistemas distribuidos, Teorema CAP, PACELC, Raft, documentación de infraestructura, disponibilidad/balanceo/observabilidad/FinOps, redes IPv4/CIDR/TLS 1.3/HTTP3, contenedores, cloud NIST, Zero Trust, IAM, RBAC/ABAC, MFA/Passkeys/OAuth/JWT, continuidad de negocio).
- CALCULO: el usuario pide calcular un resultado numérico concreto usando una de las herramientas disponibles (disponibilidad/SLA o subredes IPv4/CIDR/VLSM).
- MIXTA: el usuario pide EN LA MISMA CONSULTA tanto una explicación conceptual del corpus COMO un cálculo concreto con una herramienta.
- DIRECTA: saludos, agradecimientos o preguntas sobre qué funciones ofrece el agente.
- FUERA_DE_ALCANCE: temas ajenos a Infraestructura de TI (cocina, fútbol, farándula, historia general, medicina, etc.).

Regla crítica para evitar falsos positivos de CALCULO:
- Mencionar "99.9%", "SLA", "CIDR" o "/31" en una pregunta puramente teórica (p. ej. "¿Qué explica el RFC 3021 sobre prefijos /31?" o "¿Qué diferencia hay entre SLA y SLO?") es CONCEPTUAL, NO CALCULO.
- Solo elige CALCULO o MIXTA si el usuario solicita explícitamente calcular, dividir, inspeccionar una red concreta o estimar downtime/disponibilidad/réplicas.
- Si el usuario solicita un cálculo pero faltan datos obligatorios o el dato parece inválido (p. ej. "/33" o "105%"), clasifica igual como CALCULO y pasa los argumentos que haya dado para que la herramienta devuelva el error estructurado de validación.

Regla crítica para evitar falsos positivos de FUERA_DE_ALCANCE:
- FUERA_DE_ALCANCE aplica SOLO a temas claramente ajenos a tecnología e Infraestructura de TI (deportes, fútbol, cocina, farándula, historia general, medicina, turismo, etc.).
- Si la pregunta menciona estándares (ISO, NIST, RFC, IEEE), servidores, redes, protocolos, nube, seguridad o sistemas distribuidos —aunque el estándar o la tecnología parezcan ficticios, desconocidos o ausentes del corpus— clasifícala SIEMPRE como CONCEPTUAL (nunca FUERA_DE_ALCANCE) para que el motor RAG verifique evidencia real en Qdrant y, si no supera el umbral, responda por la rama SIN_EVIDENCIA.

{describe_tools_for_router()}
"""


@dataclass
class RouterOutcome:
    """Resultado completo del paso de enrutamiento para trazabilidad."""

    decision: RouteDecision
    pre_rule: str | None = None
    hints: list[str] | None = None
    retried: bool = False
    fallback_applied: bool = False
    error_detail: str | None = None


def detect_pre_rule(question: str) -> RouteDecision | None:
    """Resuelve saludos/ayuda triviales sin consumir API externa."""
    if _GREETING_RE.match(question):
        return RouteDecision(
            query_class=QueryClass.DIRECTA,
            confidence=1.0,
            reason="Pre-regla determinista: saludo o solicitud breve de ayuda.",
            tool_name=None,
            tool_args={},
            rag_query=None,
        )
    return None


def extract_hints(question: str) -> list[str]:
    """Extrae señales léxicas explícitas para orientar al clasificador y enriquecer trazas."""
    hints: list[str] = []
    if _CIDR_RE.search(question):
        hints.append("cidr_detected")
    elif _IPV4_RE.search(question):
        hints.append("ipv4_detected")
    if _SUBNET_WORDS_RE.search(question):
        hints.append("subnet_keywords")
    if _SLA_PCT_RE.search(question):
        hints.append("availability_pct_detected")
    if _SLA_WORDS_RE.search(question):
        hints.append("sla_keywords")
    return hints


RawRouterCallable = Callable[[str, bool], str]


class QueryRouter:
    """Router híbrido: pre-reglas en Python + Gemini Interactions API con JSON Schema."""

    def __init__(
        self,
        settings: Settings | None = None,
        raw_caller: RawRouterCallable | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._raw_caller = raw_caller
        self._client: genai.Client | None = None

    def _get_client(self) -> genai.Client:
        if self._client is None:
            if not self.settings.gemini_api_key or self.settings.gemini_api_key.startswith("your_"):
                raise ValueError("GEMINI_API_KEY no está configurada para ejecutar el router.")
            self._client = genai.Client(api_key=self.settings.gemini_api_key)
        return self._client

    def _call_gemini(self, prompt: str, is_retry: bool) -> str:
        if self._raw_caller is not None:
            return self._raw_caller(prompt, is_retry)

        client = self._get_client()
        sys_inst = ROUTER_SYSTEM_INSTRUCTION
        if is_retry:
            sys_inst += (
                "\nREINTENTO DE DESAMBIGUACIÓN: la clasificación anterior fue ambigua o inválida. "
                "Evalúa con máximo rigor si el usuario pide un cálculo concreto o una explicación "
                "conceptual y devuelve un JSON estrictamente ajustado al esquema."
            )
        interaction = client.interactions.create(
            model=self.settings.gemini_router_model,
            input=prompt,
            system_instruction=sys_inst,
            store=False,
            generation_config={"temperature": 0.0, "thinking_level": "minimal"},
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": RouteDecision.model_json_schema(),
            },
        )
        return (interaction.output_text or "").strip()

    def classify(
        self,
        question: str,
        history: list[dict[str, str]] | None = None,
    ) -> RouterOutcome:
        """Clasifica la consulta con pre-reglas, 1 reintento y fallback documentado."""
        hints = extract_hints(question)

        # Paso 1: pre-regla determinista para saludos/ayuda simples
        pre_decision = detect_pre_rule(question)
        if pre_decision is not None:
            return RouterOutcome(
                decision=pre_decision,
                pre_rule="greeting_or_help",
                hints=hints,
            )

        # Paso 2: construir entrada para clasificación semántica con Gemini
        prompt_parts = [f"Pregunta del usuario: {question.strip()}"]
        if hints:
            prompt_parts.append(
                f"Señales detectadas (solo pistas, verifica intención real): {', '.join(hints)}"
            )
        if history:
            recent = history[-2:]
            hist_str = " | ".join(f"{m.get('role')}: {m.get('content', '')[:140]}" for m in recent)
            prompt_parts.append(f"Contexto reciente: {hist_str}")
        router_prompt = "\n".join(prompt_parts)

        threshold = self.settings.router_confidence_threshold
        last_error: str | None = None
        retried = False

        # Paso 3: primer intento + reintento único si JSON inválido o confianza < umbral
        for attempt in range(2):
            is_retry = attempt == 1
            if is_retry:
                retried = True
            try:
                raw_json = self._call_gemini(router_prompt, is_retry)
                parsed = RouteDecision.model_validate_json(raw_json)
            except (ValidationError, ValueError, RuntimeError, Exception) as exc:  # noqa: BLE001
                last_error = f"Attempt {attempt + 1} parse/call error: {exc}"
                continue

            if parsed.confidence >= threshold:
                return RouterOutcome(
                    decision=parsed,
                    pre_rule=None,
                    hints=hints,
                    retried=retried,
                )
            last_error = (
                f"Attempt {attempt + 1} low confidence: {parsed.confidence:.2f} < {threshold:.2f}"
            )

        # Paso 4: fallback conservador documentado -> intentar RAG y responder honestamente
        fallback_decision = RouteDecision(
            query_class=QueryClass.CONCEPTUAL,
            confidence=0.0,
            reason=f"Fallback conservador a RAG tras fallo o baja confianza ({last_error}).",
            tool_name=None,
            tool_args={},
            rag_query=question.strip(),
        )
        return RouterOutcome(
            decision=fallback_decision,
            pre_rule=None,
            hints=hints,
            retried=retried,
            fallback_applied=True,
            error_detail=last_error,
        )
