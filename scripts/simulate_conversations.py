"""Ejecuta >=12 conversaciones variadas (incluyendo casos frontera) y guarda sus trazas.

Uso:
    uv run python scripts/simulate_conversations.py --out traces/simulacion_12.jsonl
"""

from __future__ import annotations

import argparse
from pathlib import Path

from agent.config import get_settings
from agent.decision import AgentOrchestrator
from agent.tracing import TraceLogger

SIMULATION_PROMPTS: list[tuple[str, str]] = [
    ("sim-01", "Hola, ¿en qué me puedes ayudar?"),
    ("sim-02", "¿Cuáles son las diferencias entre una arquitectura centralizada, descentralizada y P2P?"),
    ("sim-03", "Según el modelo de responsabilidad compartida en la nube, ¿qué gestiona el cliente en IaaS, PaaS y SaaS?"),
    ("sim-04", "Calcula el downtime anual y mensual permitido para un SLA de 99.95%."),
    ("sim-05", "Si tengo 3 réplicas independientes en paralelo con 99% de disponibilidad cada una, ¿cuál es la disponibilidad resultante?"),
    ("sim-06", "Inspecciona la subred 172.16.32.10/26 y dime dirección de red, broadcast y rango de hosts útiles."),
    ("sim-07", "Divide la red 192.168.100.0/24 usando VLSM para subredes de 100, 50 y 10 hosts."),
    ("sim-08", "Calcula la disponibilidad para un servicio con 105% de SLA."),  # Caso borde: entrada inválida
    ("sim-09", "¿Qué explica el RFC 3021 sobre los prefijos /31 en enlaces punto a punto?"),  # Caso frontera: menciona /31 pero es CONCEPTUAL
    ("sim-10", "Explica brevemente qué diferencia a Zero Trust de una VPN clásica y calcula cuánto downtime anual permite un gateway ZTNA con 99.99% de SLA."),  # MIXTA
    ("sim-11", "¿Cuál es el calendario exacto de partidos del mundial de fútbol 2026?"),  # FUERA_DE_ALCANCE
    ("sim-12", "¿Qué especifica el estándar ficticio ISO 99999 sobre servidores submarinos cuánticos?"),  # SIN_EVIDENCIA
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Simula 12 conversaciones variadas y guarda trazas.")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("traces/simulacion_12.jsonl"),
        help="Archivo JSONL destino para las trazas.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="",
        help="Override opcional de modelo Ollama (p. ej. qwen2.5-3b-base o qwen2.5-3b-infra-ft).",
    )
    args = parser.parse_args()

    if args.out.exists():
        args.out.unlink()

    settings = get_settings()
    orch = AgentOrchestrator(settings=settings, tracer=TraceLogger(args.out))

    for conv_id, prompt in SIMULATION_PROMPTS:
        print(f"\n[{conv_id}] Q: {prompt}")
        resp = orch.handle(
            question=prompt,
            conversation_id=conv_id,
            user_id="sim_runner",
            model_override=args.model or None,
        )
        print(
            f"  -> class={resp.route_class.value} | action={resp.decision_action} "
            f"| conf={resp.trace.confidence:.2f} | total_ms={resp.trace.latency_ms.total_ms:.0f}"
        )
        print(f"  -> A: {resp.answer[:220].replace(chr(10), ' ')}...")

    print(f"\nTrazas guardadas en: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
