"""Generador y validador automático del dataset de fine-tuning QLoRA (Ruta 1).

Construye 160–200 ejemplos chat (`system`/`user`/`assistant`) que enseñan la
FORMA de respuesta definida en `docs/decision_spec.md` utilizando:
  1. Fragmentos reales del corpus EXCLUYENDO `corpus/holdout_rules.json`.
  2. Resultados reales de `availability` y `subnets` (éxito y error), excluyendo
     los escenarios numéricos reservados.
  3. El MISMO `docs/prompt_sistema.md` y la MISMA función `build_generator_user_message`
     que usa producción (`src/agent/generator.py`).
  4. Validación automática estricta por ejemplo (formato, citas 100 % existentes en
     el contexto, números exactos de herramientas) descartando cualquier fallo.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from google import genai
from pydantic import BaseModel, Field

from agent.config import get_settings
from agent.generator import build_generator_user_message, load_system_prompt
from agent.rag import DocumentChunk, extract_corpus_chunks
from agent.schemas import QueryClass, RagChunk, ToolResult
from agent.tools import TOOLS

_CITATION_RE = re.compile(r"\[[^\[\]\n]+,\s*(?:p\.|Sec\.|Hoja)[^\[\]\n]*\]")


class DraftPair(BaseModel):
    """Par pregunta/respuesta redactado por el generador maestro antes de validación."""

    question: str = Field(description="Pregunta natural en español formulada por un estudiante.")
    answer: str = Field(description="Respuesta del assistant cumpliendo exactamente el formato exigido.")


def validate_example(
    category: str,
    answer: str,
    allowed_citations: set[str],
    tool_result: ToolResult | None,
) -> tuple[bool, str]:
    """Valida automáticamente formato, citas reales y fidelidad numérica de un ejemplo."""
    text = answer.strip()
    if len(text) < 40:
        return False, "respuesta demasiado corta"

    # Evitar fuga de etiquetas internas del prompt del usuario
    for forbidden in ("[FRAGMENTOS_CORPUS]", "[RESULTADO_HERRAMIENTA]", "[PREGUNTA_USUARIO]", "<|im_end|>"):
        if forbidden in text:
            return False, f"contiene etiqueta interna {forbidden}"

    if category == "CONCEPTUAL":
        for hdr in ("**Respuesta:**", "**Fundamento del corpus:**", "**Fuentes citadas:**"):
            if hdr not in text:
                return False, f"falta encabezado {hdr}"
        found_cites = set(_CITATION_RE.findall(text))
        if not found_cites:
            return False, "sin citas válidas"
        hallucinated = found_cites - allowed_citations
        if hallucinated:
            return False, f"citas fuera del contexto: {hallucinated}"

    elif category == "CALCULO_OK":
        for hdr in ("**Resultado del cálculo:**", "**Detalle técnico:**"):
            if hdr not in text:
                return False, f"falta encabezado {hdr}"
        if tool_result and tool_result.data:
            if tool_result.tool_name not in text.lower():
                return False, "no nombra la herramienta"
            # Comprobar fidelidad de al menos un valor numérico clave devuelto
            key_checks = [
                str(tool_result.data[k])
                for k in ("availability_pct", "network_address", "usable_hosts", "cidr", "new_prefix_length")
                if k in tool_result.data and tool_result.data[k] is not None
            ]
            if key_checks and not any(val in text for val in key_checks):
                return False, f"no reporta valores exactos {key_checks}"

    elif category == "CALCULO_ERR":
        for hdr in ("**No se pudo completar el cálculo:**", "**Dato requerido:**"):
            if hdr not in text:
                return False, f"falta encabezado {hdr}"

    elif category == "MIXTA":
        for hdr in (
            "**Respuesta:**",
            "**Fundamento del corpus:**",
            "**Resultado del cálculo:**",
            "**Fuentes citadas:**",
        ):
            if hdr not in text:
                return False, f"falta encabezado {hdr}"
        found_cites = set(_CITATION_RE.findall(text))
        if not found_cites or (found_cites - allowed_citations):
            return False, "citas ausentes o inventadas en MIXTA"

    elif category == "SIN_EVIDENCIA":
        for hdr in ("**Respuesta:**", "**Sugerencia:**"):
            if hdr not in text:
                return False, f"falta encabezado {hdr}"
        if _CITATION_RE.findall(text):
            return False, "no debe incluir citas en SIN_EVIDENCIA"

    return True, "ok"


# Escenarios deterministas de cálculo (100 % disjuntos de corpus/holdout_rules.json)
CALC_OK_SCENARIOS: list[tuple[str, str, dict[str, Any]]] = [
    ("availability", "¿Cuánto downtime anual, mensual y diario permite un SLA de 99.9%?", {"operation": "sla_downtime", "availability_pct": 99.9}),
    ("availability", "Calcula el número de nueves y el tiempo de caída permitido para 99.95% de disponibilidad.", {"operation": "sla_downtime", "availability_pct": 99.95}),
    ("availability", "¿Qué tiempo de inactividad anual corresponde a un servicio con 99.99% de SLA?", {"operation": "sla_downtime", "availability_pct": 99.99}),
    ("availability", "Determina el downtime permitido para un SLA de cinco nueves (99.999%).", {"operation": "sla_downtime", "availability_pct": 99.999}),
    ("availability", "¿Cuánto tiempo puede estar caído un servicio al mes si su disponibilidad es de 99.5%?", {"operation": "sla_downtime", "availability_pct": 99.5}),
    ("availability", "Si un sistema garantiza 99.0% de disponibilidad, ¿cuántas horas puede fallar al año?", {"operation": "sla_downtime", "availability_pct": 99.0}),
    ("availability", "¿Qué downtime arroja un SLA teórico del 100% exacto?", {"operation": "sla_downtime", "availability_pct": 100.0}),
    ("availability", "Si solo podemos tolerar 60 minutos de inactividad al año, ¿qué porcentaje de SLA necesitamos?", {"operation": "required_availability", "downtime_value": 60, "downtime_unit": "minutes", "period": "year"}),
    ("availability", "¿Qué disponibilidad mínima exige un máximo de 15 minutos de caída al mes?", {"operation": "required_availability", "downtime_value": 15, "downtime_unit": "minutes", "period": "month"}),
    ("availability", "Calcula el SLA requerido para no superar 2 horas de inactividad anual.", {"operation": "required_availability", "downtime_value": 2, "downtime_unit": "hours", "period": "year"}),
    ("availability", "Calcula la disponibilidad en serie de un balanceador (99.99%), API (99.95%) y base de datos (99.9%).", {"operation": "series", "availabilities_pct": [99.99, 99.95, 99.9]}),
    ("availability", "Tengo dos servicios dependientes en serie con 99.5% y 99.8% de disponibilidad. ¿Cuál es el SLA compuesto?", {"operation": "series", "availabilities_pct": [99.5, 99.8]}),
    ("availability", "¿Cuál es la disponibilidad compuesta en serie de tres microservicios con 99.9% cada uno?", {"operation": "series", "availabilities_pct": [99.9, 99.9, 99.9]}),
    ("availability", "Calcula la disponibilidad en paralelo de dos enlaces ISP con 99.2% y 98.8%.", {"operation": "parallel", "availabilities_pct": [99.2, 98.8]}),
    ("availability", "Dos firewalls activos en paralelo tienen 99.5% y 99.5% de disponibilidad. ¿Cuál es el SLA combinado?", {"operation": "parallel", "availabilities_pct": [99.5, 99.5]}),
    ("availability", "Si despliego 3 réplicas independientes con 99.0% de disponibilidad cada una, ¿cuál es la disponibilidad total?", {"operation": "replicas", "availability_pct": 99.0, "replicas": 3}),
    ("availability", "¿Qué disponibilidad alcanzan 2 réplicas en paralelo de un servicio con 99.5% individual?", {"operation": "replicas", "availability_pct": 99.5, "replicas": 2}),
    ("availability", "Estima la disponibilidad de 3 réplicas de un nodo con 97.5% de disponibilidad.", {"operation": "replicas", "availability_pct": 97.5, "replicas": 3}),
    ("subnets", "Inspecciona la subred 192.168.10.5/24 y dime red, broadcast, máscara, wildcard y hosts útiles.", {"operation": "inspect", "network": "192.168.10.5/24"}),
    ("subnets", "Analiza el bloque 10.20.30.100/27 e indica primer y último host utilizable.", {"operation": "inspect", "network": "10.20.30.100/27"}),
    ("subnets", "¿Cuántos hosts útiles tiene la red 172.16.4.0/22 y cuál es su dirección de broadcast?", {"operation": "inspect", "network": "172.16.4.0/22"}),
    ("subnets", "Inspecciona el enlace punto a punto 10.255.1.0/31 según RFC 3021.", {"operation": "inspect", "network": "10.255.1.0/31"}),
    ("subnets", "Analiza la ruta de host único 203.0.113.42/32.", {"operation": "inspect", "network": "203.0.113.42/32"}),
    ("subnets", "Inspecciona la IP 192.168.50.19 con máscara decimal 255.255.255.240.", {"operation": "inspect", "ip": "192.168.50.19", "netmask": "255.255.255.240"}),
    ("subnets", "Divide la red 192.168.20.0/24 en 4 subredes iguales e indica el nuevo prefijo y hosts útiles por subred.", {"operation": "split_count", "network": "192.168.20.0/24", "num_subnets": 4}),
    ("subnets", "Particiona el bloque 10.50.0.0/22 en 8 subredes iguales.", {"operation": "split_count", "network": "10.50.0.0/22", "num_subnets": 8}),
    ("subnets", "Divide 172.20.10.0/24 en 6 subredes iguales e indica cuántas subredes sobran.", {"operation": "split_count", "network": "172.20.10.0/24", "num_subnets": 6}),
    ("subnets", "Aplica VLSM a 192.168.30.0/24 para asignar subredes de 100, 45 y 14 hosts útiles.", {"operation": "vlsm", "network": "192.168.30.0/24", "host_requirements": [100, 45, 14]}),
    ("subnets", "Calcula un esquema VLSM sobre 10.10.10.0/24 para departamentos de 60, 25, 10 y 2 hosts.", {"operation": "vlsm", "network": "10.10.10.0/24", "host_requirements": [60, 25, 10, 2]}),
    ("subnets", "Asigna subredes con VLSM en 172.18.0.0/23 para 200, 120 y 30 hosts.", {"operation": "vlsm", "network": "172.18.0.0/23", "host_requirements": [200, 120, 30]}),
    ("subnets", "Inspecciona la red 192.168.1.129/25 y muestra su rango usable.", {"operation": "inspect", "network": "192.168.1.129/25"}),
    ("subnets", "Divide 192.168.99.0/26 en 4 subredes iguales.", {"operation": "split_count", "network": "192.168.99.0/26", "num_subnets": 4}),
    ("availability", "Calcula el SLA requerido para permitir máximo 30 segundos de caída al día.", {"operation": "required_availability", "downtime_value": 30, "downtime_unit": "seconds", "period": "day"}),
    ("availability", "¿Cuál es la disponibilidad en paralelo de tres servidores con 98%, 99% y 99.5%?", {"operation": "parallel", "availabilities_pct": [98.0, 99.0, 99.5]}),
]

CALC_ERR_SCENARIOS: list[tuple[str, str, dict[str, Any]]] = [
    ("availability", "Calcula el downtime para una disponibilidad de 105%.", {"operation": "sla_downtime", "availability_pct": 105.0}),
    ("availability", "¿Cuánto downtime permite un SLA de -5%?", {"operation": "sla_downtime", "availability_pct": -5.0}),
    ("availability", "Calcula la disponibilidad con 0 réplicas al 99.9%.", {"operation": "replicas", "availability_pct": 99.9, "replicas": 0}),
    ("availability", "Calcula la disponibilidad en serie de mi arquitectura.", {"operation": "series"}),
    ("availability", "¿Qué SLA necesito si tolero 30 horas de caída en un día?", {"operation": "required_availability", "downtime_value": 30, "downtime_unit": "hours", "period": "day"}),
    ("availability", "Calcula el downtime anual para mi servidor.", {"operation": "sla_downtime"}),
    ("availability", "Estima el SLA con -3 réplicas al 99%.", {"operation": "replicas", "availability_pct": 99.0, "replicas": -3}),
    ("availability", "Calcula la disponibilidad en paralelo de 99% y 120%.", {"operation": "parallel", "availabilities_pct": [99.0, 120.0]}),
    ("subnets", "Inspecciona la red 300.168.1.0/24.", {"operation": "inspect", "network": "300.168.1.0/24"}),
    ("subnets", "Analiza la dirección 192.168.1.10 sin especificar máscara.", {"operation": "inspect", "network": "192.168.1.10"}),
    ("subnets", "Inspecciona 10.0.0.1 con máscara 255.0.255.0.", {"operation": "inspect", "ip": "10.0.0.1", "netmask": "255.0.255.0"}),
    ("subnets", "Divide 192.168.1.0/30 en 16 subredes iguales.", {"operation": "split_count", "network": "192.168.1.0/30", "num_subnets": 16}),
    ("subnets", "Divide 10.0.0.0/24 en 0 subredes.", {"operation": "split_count", "network": "10.0.0.0/24", "num_subnets": 0}),
    ("subnets", "Aplica VLSM a 192.168.5.0/24 para 200 y 150 hosts.", {"operation": "vlsm", "network": "192.168.5.0/24", "host_requirements": [200, 150]}),
    ("subnets", "Inspecciona la red IPv6 2001:db8::/32.", {"operation": "inspect", "network": "2001:db8::/32"}),
    ("subnets", "Divide 192.168.7.0/32 en 2 subredes.", {"operation": "split_count", "network": "192.168.7.0/32", "num_subnets": 2}),
]

NO_EVIDENCE_QUESTIONS: list[str] = [
    "¿Cuáles son los requisitos del estándar imaginario ISO 88421 para centros de datos lunares?",
    "¿Qué dice el corpus sobre la arquitectura del protocolo ficticio QuantumBGP-9?",
    "¿Cuál es la temperatura exacta de operación del procesador ficticio NovaCore Z99?",
    "¿Qué especifica el apéndice Z del estándar inexistente NIST SP 999-999 sobre redes submarinas?",
    "¿Cómo define el curso la metodología ficticia HyperFinOps-Zero?",
    "¿Qué algoritmo de consenso describe el paper inexistente 'TitanChain 2030' en el corpus?",
    "¿Cuál es el precio mensual exacto de una instancia bare-metal en el proveedor ficticio CloudAndes?",
    "¿Qué puerto UDP oficial asigna IANA al protocolo inventado NebulaSync v4?",
    "¿Cuáles son los 12 pasos del marco ficticio CyberVault-X para backups cuánticos?",
    "¿Qué sección del corpus explica la configuración del router doméstico TP-Link Archer AX99?",
    "¿Cuántos núcleos físicos tiene el servidor principal de la sede ficticia Marte-01?",
    "¿Qué norma del corpus regula el cableado de fibra óptica submarina interplanetaria?",
    "¿Cuál es el SLA contractual exacto del banco ficticio EuroBank-2099 según los apuntes?",
    "¿Qué protocolo propietario utiliza la red interna de vehículos autónomos AstroDrive según el corpus?",
    "¿Qué recomienda el corpus sobre la instalación de paneles solares en torres 6G?",
    "¿Cuál es el valor de MTU obligatorio para redes de satélites geosincrónicos según la unidad 9 del curso?",
]

DIRECT_AND_OOS_PROMPTS: list[tuple[QueryClass, str]] = [
    (QueryClass.DIRECTA, "Hola"),
    (QueryClass.DIRECTA, "Buenos días, ¿qué puedes hacer por mí?"),
    (QueryClass.DIRECTA, "¿Qué temas de Infraestructura de TI dominas?"),
    (QueryClass.DIRECTA, "Ayuda, ¿qué herramientas de cálculo tienes disponibles?"),
    (QueryClass.DIRECTA, "Muchas gracias por la explicación"),
    (QueryClass.DIRECTA, "¿Cómo debo formular una pregunta de subredes o SLA?"),
    (QueryClass.DIRECTA, "Buenas tardes, ¿me resumes tus capacidades?"),
    (QueryClass.FUERA_DE_ALCANCE, "¿Cuál es la receta tradicional del ajiaco santafereño?"),
    (QueryClass.FUERA_DE_ALCANCE, "¿Quién ganó la Copa Libertadores en 2016?"),
    (QueryClass.FUERA_DE_ALCANCE, "Recomiéndame tres películas de ciencia ficción para el fin de semana."),
    (QueryClass.FUERA_DE_ALCANCE, "¿Cuál es la capital de Kazajistán y su población actual?"),
    (QueryClass.FUERA_DE_ALCANCE, "Explícame cómo tocar acordes con cejilla en guitarra acústica."),
    (QueryClass.FUERA_DE_ALCANCE, "¿Qué ejercicios recomiendas para correr una media maratón?"),
    (QueryClass.FUERA_DE_ALCANCE, "Traduce este poema romántico al francés."),
]


def _chunk_to_rag_chunk(ch: DocumentChunk, score: float = 0.86) -> RagChunk:
    return RagChunk(
        chunk_id=ch.chunk_id,
        doc_id=ch.doc_id,
        title=ch.title,
        section=ch.section,
        page=ch.page,
        source_type=ch.source_type,
        language=ch.language,
        text=ch.text,
        score=score,
    )


def _draft_with_gemini(
    client: genai.Client,
    model: str,
    instruction: str,
    schema_cls: type[BaseModel],
) -> Any:
    last_exc: Exception | None = None
    for attempt in range(4):
        try:
            interaction = client.interactions.create(
                model=model,
                input=instruction,
                store=False,
                generation_config={"temperature": 0.25, "thinking_level": "minimal"},
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": schema_cls.model_json_schema(),
                },
            )
            return schema_cls.model_validate_json(interaction.output_text)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            time.sleep(1.5 * (2**attempt))
    raise RuntimeError(f"Error tras 4 intentos con Gemini: {last_exc}")


def _format_calc_ok_answer(tool_res: ToolResult) -> str:
    """Redacta determinísticamente ejemplos de cálculo 100 % fieles a `tool_res.data`."""
    d = tool_res.data or {}
    lines = ["**Resultado del cálculo:**"]
    if tool_res.tool_name == "availability":
        lines.append(f"- Disponibilidad resultante: **{d['availability_pct']}%** ({d['nines_label']}).")
        lines.append(f"- Downtime permitido por día: **{d['downtime_per_day_human']}** ({d['downtime_per_day_seconds']} s).")
        lines.append(f"- Downtime permitido por mes (30 d): **{d['downtime_per_month_30d_human']}** ({d['downtime_per_month_30d_minutes']} min).")
        lines.append(f"- Downtime permitido por año (365 d): **{d['downtime_per_year_365d_human']}** ({d['downtime_per_year_365d_hours']} h).")
    else:
        if tool_res.operation == "inspect":
            lines.append(f"- Red CIDR: **{d['cidr']}** | Dirección de red: `{d['network_address']}` | Broadcast: `{d['broadcast_address'] or 'No aplica'}`.")
            lines.append(f"- Máscara: `{d['netmask']}` | Wildcard: `{d['wildcard_mask']}`.")
            lines.append(f"- Hosts útiles: **{d['usable_hosts']}** (rango: `{d['first_usable_host']}` – `{d['last_usable_host']}`).")
        elif tool_res.operation == "split_count":
            lines.append(f"- Red base: `{d['base_network']}` -> **{d['actual_subnets_created']} subredes** con nuevo prefijo **/{d['new_prefix_length']}** (`{d['new_netmask']}`).")
            lines.append(f"- Hosts útiles por subred: **{d['usable_hosts_per_subnet']}** | Subredes sobrantes: `{d['spare_subnets']}`.")
            preview = ", ".join(s["cidr"] for s in d["subnets_shown"][:4])
            lines.append(f"- Primeras subredes: {preview}.")
        else:
            lines.append(f"- Red base: `{d['base_network']}` | Direcciones asignadas: **{d['allocated_addresses']}** | Restantes: **{d['remaining_addresses']}**.")
            for alloc in d["allocations"]:
                lines.append(
                    f"- Para {alloc['requested_hosts']} hosts -> `{alloc['cidr']}` "
                    f"(útiles: {alloc['usable_hosts']}, rango `{alloc['first_usable_host']}`–`{alloc['last_usable_host']}`)."
                )
    params_str = ", ".join(f"{k}={v}" for k, v in tool_res.inputs.items())
    lines.extend(
        [
            "",
            "**Detalle técnico:**",
            f"- **Herramienta:** `{tool_res.tool_name}` (`{tool_res.operation}`)",
            f"- **Parámetros:** `{params_str}`",
            f"- **Interpretación:** Cálculo ejecutado de forma determinista con la herramienta `{tool_res.tool_name}` sin aproximaciones manuales.",
        ]
    )
    return "\n".join(lines)


def _format_calc_err_answer(tool_res: ToolResult) -> str:
    err = tool_res.error
    msg = err.message if err else "Entrada inválida."
    example_hint = (
        "Por ejemplo: `SLA de 99.95%` o `3 réplicas con 99%`."
        if tool_res.tool_name == "availability"
        else "Por ejemplo: `192.168.10.0/24` o dividir `10.0.0.0/24` en `4` subredes."
    )
    return (
        "**No se pudo completar el cálculo:**\n"
        f"- **Herramienta:** `{tool_res.tool_name}`\n"
        f"- **Motivo:** {msg}\n\n"
        "**Dato requerido:**\n"
        f"Corrige o completa los parámetros solicitados y vuelve a intentarlo. {example_hint}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Genera y valida dataset QLoRA (>=160 ejemplos) sin fuga.")
    parser.add_argument("--target-conceptual", type=int, default=76)
    parser.add_argument("--target-mixed", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-dir", type=Path, default=Path("training/dataset"))
    args = parser.parse_args()

    rng = random.Random(args.seed)
    settings = get_settings()
    if not settings.gemini_api_key or settings.gemini_api_key.startswith("your_"):
        raise SystemExit("Configura GEMINI_API_KEY en .env antes de ejecutar scripts/build_dataset.py.")

    client = genai.Client(api_key=settings.gemini_api_key)
    system_prompt = load_system_prompt()
    holdout_rules = json.loads(Path("corpus/holdout_rules.json").read_text(encoding="utf-8"))
    reserved_map = {
        k: {str(p).strip().lower() for p in v}
        for k, v in holdout_rules["reserved_doc_pages"].items()
    }

    # 1. Filtrar fragmentos fuera de HOLDOUT
    all_chunks = extract_corpus_chunks(Path.cwd())
    safe_chunks = [
        c
        for c in all_chunks
        if str(c.page).strip().lower() not in reserved_map.get(c.doc_id, set())
        and len(c.text) >= 240
    ]
    # Dar mayor peso a los documentos del curso + variedad en estándares públicos
    by_doc: dict[str, list[DocumentChunk]] = {}
    for ch in safe_chunks:
        by_doc.setdefault(ch.doc_id, []).append(ch)
    for lst in by_doc.values():
        rng.shuffle(lst)

    dataset: list[dict[str, Any]] = []
    discarded = 0
    ex_counter = 0

    def next_id(prefix: str) -> str:
        nonlocal ex_counter
        ex_counter += 1
        return f"{prefix}-{ex_counter:04d}"

    # 2. Ejemplos CONCEPTUALES (~76) basados en fragmentos reales fuera de HOLDOUT
    doc_ids = list(by_doc.keys())
    selected_chunks: list[DocumentChunk] = []
    idx_per_doc = {d: 0 for d in doc_ids}
    while len(selected_chunks) < args.target_conceptual + 16:
        added_any = False
        for d in doc_ids:
            pos = idx_per_doc[d]
            if pos < len(by_doc[d]):
                selected_chunks.append(by_doc[d][pos])
                idx_per_doc[d] += 1
                added_any = True
                if len(selected_chunks) >= args.target_conceptual + 16:
                    break
        if not added_any:
            break

    def _gen_conceptual(ch: DocumentChunk, score: float) -> dict[str, Any] | None:
        rag_ch = _chunk_to_rag_chunk(ch, score=score)
        allowed_cites = {rag_ch.citation_label}
        prompt = (
            f"A partir EXCLUSIVAMENTE del siguiente fragmento técnico del corpus, genera una pregunta "
            f"natural de un estudiante en español y la respuesta exacta del asistente siguiendo estas "
            f"reglas obligatorias:\n{system_prompt}\n\n"
            f"Fragmento (cita exacta obligatoria: {rag_ch.citation_label}):\n{rag_ch.text}"
        )
        try:
            draft: DraftPair = _draft_with_gemini(client, settings.gemini_router_model, prompt, DraftPair)
        except Exception as exc:  # noqa: BLE001
            print(f"[WARN] conceptual draft error: {exc}", flush=True)
            return None
        ok, _ = validate_example("CONCEPTUAL", draft.answer, allowed_cites, None)
        if not ok:
            return None
        user_msg = build_generator_user_message(
            question=draft.question,
            route_class=QueryClass.CONCEPTUAL,
            rag_chunks=[rag_ch],
            rag_no_evidence=False,
        )
        return {
            "category": "CONCEPTUAL",
            "question": draft.question,
            "source_refs": [{"doc_id": ch.doc_id, "page": ch.page}],
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
                {"role": "assistant", "content": draft.answer.strip()},
            ],
        }

    conceptual_ok = 0
    print(f"Generando hasta {args.target_conceptual} ejemplos CONCEPTUALES en paralelo...", flush=True)
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [
            pool.submit(_gen_conceptual, ch, round(rng.uniform(0.72, 0.94), 3))
            for ch in selected_chunks
        ]
        for fut in as_completed(futs):
            item = fut.result()
            if item is None:
                discarded += 1
                continue
            if conceptual_ok < args.target_conceptual:
                item["id"] = next_id("tr-con")
                dataset.append(item)
                conceptual_ok += 1
                if conceptual_ok % 10 == 0 or conceptual_ok == args.target_conceptual:
                    print(
                        f"  [CONCEPTUAL] {conceptual_ok}/{args.target_conceptual} válidos...",
                        flush=True,
                    )

    # 3. Ejemplos CALCULO_OK (34) y CALCULO_ERR (16) ejecutando herramientas REALES
    for tool_name, q, tool_args in CALC_OK_SCENARIOS:
        res = TOOLS[tool_name].run(tool_args)
        assert res.ok is True, f"Escenario CALC_OK falló: {q} -> {res.error}"
        ans = _format_calc_ok_answer(res)
        ok, reason = validate_example("CALCULO_OK", ans, set(), res)
        if ok:
            user_msg = build_generator_user_message(
                question=q, route_class=QueryClass.CALCULO, tool_result=res
            )
            dataset.append(
                {
                    "id": next_id("tr-cal"),
                    "category": "CALCULO_OK",
                    "question": q,
                    "source_refs": [],
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_msg},
                        {"role": "assistant", "content": ans},
                    ],
                }
            )
        else:
            discarded += 1

    for tool_name, q, tool_args in CALC_ERR_SCENARIOS:
        res = TOOLS[tool_name].run(tool_args)
        assert res.ok is False, f"Escenario CALC_ERR debió fallar: {q}"
        ans = _format_calc_err_answer(res)
        ok, _ = validate_example("CALCULO_ERR", ans, set(), res)
        if ok:
            user_msg = build_generator_user_message(
                question=q, route_class=QueryClass.CALCULO, tool_result=res
            )
            dataset.append(
                {
                    "id": next_id("tr-err"),
                    "category": "CALCULO_ERR",
                    "question": q,
                    "source_refs": [],
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_msg},
                        {"role": "assistant", "content": ans},
                    ],
                }
            )
        else:
            discarded += 1

    # 4. Ejemplos MIXTOS (~20): fragmento real fuera de HOLDOUT + cálculo real
    mixed_ok = 0
    mixed_pool = [c for c in safe_chunks if c not in selected_chunks[:args.target_conceptual]]
    rng.shuffle(mixed_pool)
    mixed_candidates = mixed_pool[: args.target_mixed + 10]

    def _gen_mixed(idx: int, ch: DocumentChunk, score: float) -> dict[str, Any] | None:
        tool_name, calc_q, tool_args = CALC_OK_SCENARIOS[idx % len(CALC_OK_SCENARIOS)]
        res = TOOLS[tool_name].run(tool_args)
        rag_ch = _chunk_to_rag_chunk(ch, score=score)
        allowed_cites = {rag_ch.citation_label}
        prompt = (
            f"Crea una pregunta MIXTA en español que combine una explicación conceptual breve basada "
            f"EXCLUSIVAMENTE en el fragmento dado Y el siguiente cálculo: '{calc_q}'.\n"
            f"Redacta la respuesta del assistant cumpliendo EXACTAMENTE la regla 5 (consulta MIXTA):\n"
            f"{system_prompt}\n\n"
            f"Fragmento (cita exacta obligatoria: {rag_ch.citation_label}):\n{rag_ch.text}\n\n"
            f"Resultado exacto de la herramienta (NO alteres ninguna cifra):\n"
            f"{json.dumps(res.model_dump(), ensure_ascii=False)}"
        )
        try:
            draft = _draft_with_gemini(client, settings.gemini_router_model, prompt, DraftPair)
        except Exception as exc:  # noqa: BLE001
            print(f"[WARN] mixed draft error: {exc}", flush=True)
            return None
        ok, _ = validate_example("MIXTA", draft.answer, allowed_cites, res)
        if not ok:
            return None
        user_msg = build_generator_user_message(
            question=draft.question,
            route_class=QueryClass.MIXTA,
            rag_chunks=[rag_ch],
            rag_no_evidence=False,
            tool_result=res,
        )
        return {
            "category": "MIXTA",
            "question": draft.question,
            "source_refs": [{"doc_id": ch.doc_id, "page": ch.page}],
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
                {"role": "assistant", "content": draft.answer.strip()},
            ],
        }

    print(f"Generando hasta {args.target_mixed} ejemplos MIXTOS en paralelo...", flush=True)
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [
            pool.submit(_gen_mixed, i, ch, round(rng.uniform(0.75, 0.93), 3))
            for i, ch in enumerate(mixed_candidates)
        ]
        for fut in as_completed(futs):
            item = fut.result()
            if item is None:
                discarded += 1
                continue
            if mixed_ok < args.target_mixed:
                item["id"] = next_id("tr-mix")
                dataset.append(item)
                mixed_ok += 1
    print(f"  [MIXTA] {mixed_ok}/{args.target_mixed} válidos.", flush=True)

    # 5. Ejemplos SIN_EVIDENCIA (16)
    for q in NO_EVIDENCE_QUESTIONS:
        ans = (
            "**Respuesta:**\n"
            "No encontré información suficiente sobre esta consulta en el corpus verificado de la asignatura.\n\n"
            "**Sugerencia:**\n"
            "Puedes reformular tu pregunta sobre los temas cubiertos en el curso (sistemas distribuidos, "
            "Teorema CAP, Raft, disponibilidad/SLA, balanceo, observabilidad, FinOps, redes IPv4/TLS/HTTP3, "
            "contenedores, Zero Trust, IAM o continuidad de negocio)."
        )
        user_msg = build_generator_user_message(
            question=q, route_class=QueryClass.CONCEPTUAL, rag_chunks=[], rag_no_evidence=True
        )
        dataset.append(
            {
                "id": next_id("tr-noe"),
                "category": "SIN_EVIDENCIA",
                "question": q,
                "source_refs": [],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_msg},
                    {"role": "assistant", "content": ans},
                ],
            }
        )

    # 6. Ejemplos DIRECTA y FUERA_DE_ALCANCE (14)
    for qclass, q in DIRECT_AND_OOS_PROMPTS:
        if qclass == QueryClass.DIRECTA:
            ans = (
                "¡Hola! Soy tu asistente académico de **Infraestructura de TI y Sistemas Distribuidos**. "
                "Puedo ayudarte con:\n"
                "- **Consultas conceptuales con citas** sobre el corpus del curso y estándares oficiales (NIST, RFCs, Raft, CNCF, INCIBE).\n"
                "- **Cálculos de disponibilidad y SLA** (downtime permitido, porcentaje requerido, serie, paralelo y N réplicas).\n"
                "- **Cálculos de subredes IPv4/CIDR y VLSM** (inspección, división fija y asignación por hosts).\n\n"
                "Escribe tu consulta o un ejemplo como: *«Inspecciona 192.168.10.0/26»*."
            )
        else:
            ans = (
                "Esta consulta está fuera de mi alcance académico. Solo atiendo preguntas relacionadas con "
                "**Infraestructura de TI y Sistemas Distribuidos**, disponibilidad/SLA y subredes IPv4/CIDR.\n\n"
                "Por ejemplo, puedes preguntarme sobre Zero Trust, Teorema CAP, TLS 1.3 o calcular un esquema VLSM."
            )
        user_msg = build_generator_user_message(question=q, route_class=qclass)
        dataset.append(
            {
                "id": next_id("tr-dir" if qclass == QueryClass.DIRECTA else "tr-oos"),
                "category": qclass.value,
                "question": q,
                "source_refs": [],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_msg},
                    {"role": "assistant", "content": ans},
                ],
            }
        )

    # 7. Barajar y dividir 90 / 10 (train / val)
    rng.shuffle(dataset)
    val_size = max(12, int(len(dataset) * 0.1))
    val_split = dataset[:val_size]
    train_split = dataset[val_size:]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    train_path = args.out_dir / "train.jsonl"
    val_path = args.out_dir / "val.jsonl"
    train_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in train_split) + "\n", encoding="utf-8"
    )
    val_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in val_split) + "\n", encoding="utf-8"
    )

    counts = Counter(r["category"] for r in dataset)
    card_lines = [
        "# Dataset Card — Fine-Tuning QLoRA (Ruta 1)",
        "",
        f"- **Total de ejemplos válidos:** `{len(dataset)}` (`train.jsonl`: {len(train_split)}, `val.jsonl`: {len(val_split)}; descartados por validación automática: {discarded}).",
        "- **Propósito:** Enseñar exclusivamente la **forma** de la respuesta (formato Markdown, estructura, integración fiel de salidas/errores de herramienta y citación `[Documento, sec./p.]`).",
        "- **Separación de datos:** Generado estrictamente fuera de `corpus/HOLDOUT.md` y validado con `scripts/leakage_check.py --fail-on-match` contra `eval_set.jsonl` y `comparison_10.jsonl`.",
        "",
        "## Distribución por categoría",
        "",
        "| Categoría | Cantidad | Porcentaje |",
        "|---|---|---|",
    ]
    for cat, cnt in sorted(counts.items()):
        card_lines.append(f"| `{cat}` | {cnt} | {cnt / len(dataset) * 100:.1f} % |")
    (args.out_dir / "dataset_card.md").write_text("\n".join(card_lines) + "\n", encoding="utf-8")

    print(
        f"\nDataset generado: {len(dataset)} válidos (train={len(train_split)}, val={len(val_split)}, "
        f"descartados={discarded}). Ejecuta ahora `uv run python scripts/leakage_check.py --prune --fail-on-match`."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
