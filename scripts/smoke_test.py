"""Smoke test end-to-end del despliegue (Qdrant + Ollama + RAG + herramientas + trazas).

Uso:
    uv run python scripts/smoke_test.py
    docker compose exec agent python scripts/smoke_test.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

from agent.config import get_settings
from agent.decision import AgentOrchestrator
from agent.rag import RagEngine
from agent.tools import TOOLS


def main() -> int:
    settings = get_settings()
    failures: list[str] = []

    print("=== Smoke Test End-to-End (Agente Infraestructura de TI — Ruta 1) ===")

    # 1. Qdrant + puntos del corpus
    try:
        rag = RagEngine(settings=settings)
        count = rag.count_points()
        if count <= 0:
            failures.append("Qdrant accesible pero colección vacía (ejecuta scripts/ingest.py).")
        else:
            print(f"[OK] Qdrant activo: {count} fragmentos indexados en '{settings.qdrant_collection}'.")
    except Exception as exc:  # noqa: BLE001
        failures.append(f"Qdrant error: {exc}")

    # 2. Ollama + modelo cargado
    if settings.generator_provider == "ollama":
        try:
            resp = httpx.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags", timeout=10.0)
            resp.raise_for_status()
            names = [m["name"] for m in resp.json().get("models", [])]
            matched = any(settings.ollama_model in n for n in names)
            if not matched:
                failures.append(
                    f"Ollama activo pero no contiene el modelo '{settings.ollama_model}' (disponibles: {names})."
                )
            else:
                print(f"[OK] Ollama activo con modelo '{settings.ollama_model}'.")
        except Exception as exc:  # noqa: BLE001
            failures.append(f"Ollama error: {exc}")

    # 3. Herramientas deterministas
    r_av = TOOLS["availability"].run({"operation": "sla_downtime", "availability_pct": 99.9})
    r_sn = TOOLS["subnets"].run({"operation": "inspect", "network": "192.168.1.0/24"})
    if r_av.ok and r_sn.ok:
        print("[OK] Herramientas 'availability' y 'subnets' operativas.")
    else:
        failures.append("Falló la prueba determinista de herramientas.")

    if failures:
        for f in failures:
            print(f"[FAIL] {f}")
        return 1

    # 4. Flujo completo de decisión + generación + traza JSONL
    orch = AgentOrchestrator(settings=settings)
    resp = orch.handle(
        question="Inspecciona la subred 192.168.10.0/26.",
        conversation_id="smoke-test",
        user_id="smoke",
    )
    print(
        f"[OK] Flujo completo ejecutado: class={resp.route_class.value} | "
        f"action={resp.decision_action} | total_ms={resp.trace.latency_ms.total_ms:.0f}"
    )

    trace_path = Path(settings.traces_path)
    if not trace_path.exists():
        print(f"[FAIL] No se escribió la traza en {trace_path}")
        return 1
    last_line = trace_path.read_text(encoding="utf-8").strip().splitlines()[-1]
    parsed = json.loads(last_line)
    assert parsed["conversation_id"] == "smoke-test"
    print(f"[OK] Traza JSONL verificada en {trace_path}.")
    print("====================================================================")
    print("SMOKE TEST COMPLETADO CON ÉXITO.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
