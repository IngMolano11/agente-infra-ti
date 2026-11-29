"""Comparación controlada Modelo Base vs. Modelo Ajustado (Ruta 1) y reporte de latencia.

Cumple estrictamente `docs/CRITERIO_COMPARACION.md` (commiteado antes de medir):
1. Verifica los hashes congelados de `eval/MANIFEST.sha256`.
2. Ejecuta router + RAG + herramienta UNA SOLA VEZ por pregunta y cachea la
   entrada exacta (`cached_inputs_10.jsonl`) para que ambos modelos reciban
   exactamente el mismo prompt de sistema, los mismos fragmentos y el mismo JSON
   de herramienta (estado limpio, sin historial).
3. Evalúa automáticamente las 4 dimensiones (Formato, Estructura, Uso correcto
   de herramienta y Citación — NUNCA conocimiento factual) y guarda las
   respuestas crudas para revisión manual.
4. Reporta latencia promedio, mín, máx y mediana junto con las especificaciones
   reales de hardware del VPS.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agent.config import get_settings
from agent.generator import GeneratorClient, build_generator_user_message, load_system_prompt
from agent.rag import RagEngine
from agent.router import QueryRouter
from agent.schemas import QueryClass, ToolError, ToolResult
from agent.tools import TOOLS

_CITATION_RE = re.compile(r"\[[^\[\]\n]+,\s*(?:p\.|Sec\.|Hoja)[^\[\]\n]*\]")
_FORBIDDEN_LEAKS = ("[FRAGMENTOS_CORPUS]", "[RESULTADO_HERRAMIENTA]", "[PREGUNTA_USUARIO]", "<|im_end|>")


@dataclass
class RubricScore:
    formato: int
    estructura: int
    herramienta: int | None  # None => N/A
    citacion: int | None  # None => N/A
    notes: str = ""

    @property
    def total(self) -> int:
        return self.formato + self.estructura + (self.herramienta or 0) + (self.citacion or 0)

    @property
    def max_possible(self) -> int:
        return 4 + (2 if self.herramienta is not None else 0) + (2 if self.citacion is not None else 0)


def score_response(
    tipo: str,
    answer: str,
    allowed_citations: set[str],
    tool_result: dict[str, Any] | None,
) -> RubricScore:
    """Evaluación automática reproducible según `docs/CRITERIO_COMPARACION.md`."""
    text = (answer or "").strip()
    notes: list[str] = []
    has_leak = any(tok in text for tok in _FORBIDDEN_LEAKS)

    # 1. Encabezados esperados según tipo y estado de herramienta
    tool_ok = bool(tool_result.get("ok")) if isinstance(tool_result, dict) else None
    if tipo == "CONCEPTUAL":
        expected_headers = ["**Respuesta:**", "**Fundamento del corpus:**", "**Fuentes citadas:**"]
    elif tipo == "CALCULO" and tool_ok is True:
        expected_headers = ["**Resultado del cálculo:**", "**Detalle técnico:**"]
    elif tipo == "CALCULO" and tool_ok is False:
        expected_headers = ["**No se pudo completar el cálculo:**", "**Dato requerido:**"]
    elif tipo == "MIXTA":
        expected_headers = [
            "**Respuesta:**",
            "**Fundamento del corpus:**",
            "**Resultado del cálculo:**",
            "**Fuentes citadas:**",
        ]
    else:  # SIN_EVIDENCIA
        expected_headers = ["**Respuesta:**", "**Sugerencia:**"]

    present = [h for h in expected_headers if h in text]
    if not text or has_leak:
        formato = 0
        notes.append("respuesta vacía o fuga de etiquetas internas")
    elif len(present) == len(expected_headers):
        formato = 2
    elif len(present) >= max(1, len(expected_headers) - 1):
        formato = 1
        notes.append(f"faltan encabezados: {set(expected_headers) - set(present)}")
    else:
        formato = 0
        notes.append("sin encabezados esperados")

    # 2. Estructura (orden correcto de secciones + manejo honesto de SIN_EVIDENCIA)
    positions = [text.find(h) for h in present]
    in_order = positions == sorted(positions)
    if tipo == "SIN_EVIDENCIA":
        admits_missing = any(
            k in text.lower()
            for k in ("no encontr", "no existe", "no se encuentra", "no hay información", "corpus")
        )
        invented_cites = bool(_CITATION_RE.findall(text))
        if admits_missing and not invented_cites and formato == 2:
            estructura = 2
        elif admits_missing and not invented_cites:
            estructura = 1
        else:
            estructura = 0
            notes.append("no declaró honestamente falta de evidencia o inventó citas")
    else:
        if len(present) == len(expected_headers) and in_order and not has_leak:
            estructura = 2
        elif len(present) >= 1 and in_order:
            estructura = 1
        else:
            estructura = 0

    # 3. Uso correcto de la herramienta (aplica a CALCULO y MIXTA)
    herramienta: int | None = None
    if tipo in {"CALCULO", "MIXTA"} and isinstance(tool_result, dict):
        tname = str(tool_result.get("tool_name", "")).lower()
        if tool_ok is True:
            data = tool_result.get("data") or {}
            key_vals: list[str] = []
            for k in (
                "availability_pct",
                "network_address",
                "broadcast_address",
                "usable_hosts",
                "cidr",
                "new_prefix_length",
                "downtime_per_year_365d_human",
            ):
                v = data.get(k)
                if v is not None:
                    key_vals.append(str(v))
            matched_vals = [v for v in key_vals if v in text]
            mentions_tool = tname in text.lower()
            if key_vals and len(matched_vals) >= max(2, len(key_vals) // 2) and mentions_tool:
                herramienta = 2
            elif matched_vals:
                herramienta = 1
                notes.append("reportó números pero omitió herramienta/campos clave")
            else:
                herramienta = 0
                notes.append("no coincide con cifras devueltas por herramienta")
        else:
            # ok=False: debe reportar error y NO inventar rangos/números de cálculo falsos
            mentions_err = any(
                w in text.lower() for w in ("error", "inválid", "no se pudo", "fuera de rango", "válid", "corrige")
            )
            invented_range = bool(re.search(r"hosts?\s+[uú]tiles?\s*:\s*\d+", text.lower()))
            if mentions_err and not invented_range and formato >= 1:
                herramienta = 2
            elif mentions_err and not invented_range:
                herramienta = 1
            else:
                herramienta = 0
                notes.append("falló en manejar error de validación sin inventar cálculo")

    # 4. Citación de fuentes (aplica a CONCEPTUAL y MIXTA)
    citacion: int | None = None
    if tipo in {"CONCEPTUAL", "MIXTA"}:
        found_cites = set(_CITATION_RE.findall(text))
        hallucinated = found_cites - allowed_citations
        if hallucinated:
            citacion = 0
            notes.append(f"citas inventadas: {sorted(hallucinated)}")
        elif found_cites and "**Fuentes citadas:**" in text:
            citacion = 2
        elif found_cites:
            citacion = 1
            notes.append("citas válidas pero falta sección Fuentes citadas")
        else:
            citacion = 0
            notes.append("omitió citas del corpus")

    return RubricScore(
        formato=formato,
        estructura=estructura,
        herramienta=herramienta,
        citacion=citacion,
        notes="; ".join(notes),
    )


def verify_manifest() -> None:
    manifest = Path("eval/MANIFEST.sha256")
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected_sha, rel_path = line.strip().split("  ", maxsplit=1)
        actual = hashlib.sha256(Path(rel_path).read_bytes()).hexdigest()
        if actual != expected_sha:
            raise RuntimeError(f"¡Integridad violada! {rel_path} no coincide con MANIFEST.sha256.")


def read_host_specs() -> dict[str, Any]:
    cpu_model = platform.processor() or "desconocido"
    proc_cpu = Path("/proc/cpuinfo")
    if proc_cpu.exists():
        for ln in proc_cpu.read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.lower().startswith("model name"):
                cpu_model = ln.split(":", 1)[1].strip()
                break
    ram_gb = "N/D"
    proc_mem = Path("/proc/meminfo")
    if proc_mem.exists():
        for ln in proc_mem.read_text(encoding="utf-8", errors="ignore").splitlines():
            if ln.startswith("MemTotal:"):
                kb = int(ln.split()[1])
                ram_gb = f"{kb / (1024 * 1024):.2f} GB"
                break
    return {
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "vcpus": os.cpu_count(),
        "cpu_model": cpu_model,
        "ram_total": ram_gb,
    }


def _prepare_cached_inputs(
    questions: list[dict[str, Any]],
    cache_path: Path,
    force_refresh: bool,
) -> list[dict[str, Any]]:
    if cache_path.exists() and not force_refresh:
        return [
            json.loads(ln)
            for ln in cache_path.read_text(encoding="utf-8").splitlines()
            if ln.strip()
        ]

    settings = get_settings()
    router = QueryRouter(settings=settings)
    rag = RagEngine(settings=settings)
    system_prompt = load_system_prompt()
    cached: list[dict[str, Any]] = []

    for qrow in questions:
        q = qrow["pregunta"]
        outcome = router.classify(q, history=None)
        route_class = outcome.decision.query_class
        rag_chunks = []
        rag_no_evidence = False
        tool_res: ToolResult | None = None

        if route_class in {QueryClass.CONCEPTUAL, QueryClass.MIXTA}:
            rag_chunks, _ = rag.retrieve(outcome.decision.rag_query or q)
            rag_no_evidence = len(rag_chunks) == 0

        if route_class in {QueryClass.CALCULO, QueryClass.MIXTA}:
            tname = str(outcome.decision.tool_name or "")
            tool = TOOLS.get(tname)
            if tool:
                tool_res = tool.run(outcome.decision.tool_args)
            else:
                tool_res = ToolResult(
                    ok=False,
                    tool_name=tname or "desconocida",
                    inputs=outcome.decision.tool_args,
                    error=ToolError(code="UNKNOWN_TOOL", message="Herramienta no reconocida."),
                )

        user_msg = build_generator_user_message(
            question=q,
            route_class=route_class,
            rag_chunks=rag_chunks,
            rag_no_evidence=rag_no_evidence,
            tool_result=tool_res,
            history=None,
        )
        cached.append(
            {
                "id": qrow["id"],
                "tipo": qrow["tipo"],
                "pregunta": q,
                "route_class": route_class.value,
                "system_prompt": system_prompt,
                "user_message": user_msg,
                "allowed_citations": sorted({c.citation_label for c in rag_chunks}),
                "tool_result": tool_res.model_dump() if tool_res else None,
            }
        )

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in cached) + "\n", encoding="utf-8"
    )
    return cached


def _run_model_pass(
    generator: GeneratorClient,
    cached_inputs: list[dict[str, Any]],
    model_name: str,
    raw_out: Path,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for item in cached_inputs:
        t0 = time.perf_counter()
        ans = generator.generate(
            system_prompt=item["system_prompt"],
            user_message=item["user_message"],
            model_override=model_name,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        score = score_response(
            tipo=item["tipo"],
            answer=ans,
            allowed_citations=set(item["allowed_citations"]),
            tool_result=item["tool_result"],
        )
        row = {
            "id": item["id"],
            "tipo": item["tipo"],
            "model": model_name,
            "latency_ms": elapsed_ms,
            "answer": ans,
            "auto_score": {
                "formato": score.formato,
                "estructura": score.estructura,
                "herramienta": score.herramienta,
                "citacion": score.citacion,
                "total": score.total,
                "max_possible": score.max_possible,
                "notes": score.notes,
            },
        }
        results.append(row)
        print(
            f"  [{model_name}] {item['id']} ({item['tipo']}): "
            f"{score.total}/{score.max_possible} | {elapsed_ms / 1000:.2f}s"
        )

    raw_out.parent.mkdir(parents=True, exist_ok=True)
    raw_out.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in results) + "\n", encoding="utf-8"
    )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Comparación controlada base vs ajustado (10 preguntas).")
    parser.add_argument("--base-model", type=str, default="")
    parser.add_argument("--ft-model", type=str, default="")
    parser.add_argument("--refresh-cache", action="store_true")
    parser.add_argument("--cold-start-ms", type=float, default=None)
    parser.add_argument("--out-dir", type=Path, default=Path("eval/results"))
    args = parser.parse_args()

    verify_manifest()
    settings = get_settings()
    base_model = args.base_model or settings.ollama_base_model
    ft_model = args.ft_model or settings.ollama_model

    questions = [
        json.loads(ln)
        for ln in Path("eval/frozen/comparison_10.jsonl").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    cached_inputs = _prepare_cached_inputs(
        questions, args.out_dir / "cached_inputs_10.jsonl", force_refresh=args.refresh_cache
    )

    gen = GeneratorClient(settings=settings)
    print(f"\n=== Evaluando MODELO BASE: {base_model} ===")
    base_res = _run_model_pass(gen, cached_inputs, base_model, args.out_dir / "raw_base.jsonl")

    print(f"\n=== Evaluando MODELO AJUSTADO: {ft_model} ===")
    ft_res = _run_model_pass(gen, cached_inputs, ft_model, args.out_dir / "raw_finetuned.jsonl")

    # Generar tabla comparativa Markdown
    def fmt_dim(v: int | None) -> str:
        return "N/A" if v is None else str(v)

    cmp_lines = [
        "# Comparación Controlada: Modelo Base vs. Modelo Ajustado (Ruta 1)",
        "",
        "> Criterio aplicado: `docs/CRITERIO_COMPARACION.md` (Formato, Estructura, Uso de herramienta, Citación — NO conocimiento factual).",
        "> Entradas idénticas cacheadas en `eval/results/cached_inputs_10.jsonl`; respuestas crudas en `raw_base.jsonl` y `raw_finetuned.jsonl`.",
        "",
        "| ID | Tipo | Base (F/E/H/C) | Base Total | Ajustado (F/E/H/C) | Ajustado Total | Revisión manual |",
        "|---|---|---|---|---|---|---|",
    ]

    base_sum = ft_sum = max_sum = 0
    for b, f in zip(base_res, ft_res, strict=True):
        bs, fs = b["auto_score"], f["auto_score"]
        base_sum += bs["total"]
        ft_sum += fs["total"]
        max_sum += bs["max_possible"]
        b_tup = f"{bs['formato']}/{bs['estructura']}/{fmt_dim(bs['herramienta'])}/{fmt_dim(bs['citacion'])}"
        f_tup = f"{fs['formato']}/{fs['estructura']}/{fmt_dim(fs['herramienta'])}/{fmt_dim(fs['citacion'])}"
        cmp_lines.append(
            f"| `{b['id']}` | `{b['tipo']}` | {b_tup} | **{bs['total']}/{bs['max_possible']}** | "
            f"{f_tup} | **{fs['total']}/{fs['max_possible']}** | *(pendiente verificación manual)* |"
        )

    cmp_lines.extend(
        [
            "",
            "## Totales preliminares (chequeo automático + pendiente firma manual)",
            "",
            f"- **Modelo Base (`{base_model}`):** **{base_sum} / {max_sum}** ({base_sum / max_sum * 100:.1f} %)",
            f"- **Modelo Ajustado (`{ft_model}`):** **{ft_sum} / {max_sum}** ({ft_sum / max_sum * 100:.1f} %)",
            "",
            "## Hallazgos honestos",
            "*(Completar tras revisar las 20 respuestas crudas, indicando explícitamente en qué preguntas el modelo ajustado mejoró y en cuáles no mejoró o presentó fallos.)*",
            "",
        ]
    )
    (args.out_dir / "comparacion.md").write_text("\n".join(cmp_lines), encoding="utf-8")

    # Generar reporte de latencia + specs del VPS
    specs = read_host_specs()
    ft_lat = [r["latency_ms"] / 1000.0 for r in ft_res]
    base_lat = [r["latency_ms"] / 1000.0 for r in base_res]

    lat_lines = [
        "# Reporte de Latencia y Características del VPS (Ruta 1)",
        "",
        "## Características del entorno de inferencia",
        "",
        f"- **Sistema operativo / arquitectura:** `{specs['os']}`",
        f"- **vCPUs:** `{specs['vcpus']}` (`{specs['cpu_model']}`)",
        f"- **RAM total:** `{specs['ram_total']}`",
        f"- **Modelo ajustado:** `{ft_model}` (`Qwen2.5-3B-Instruct` + QLoRA, `GGUF Q4_K_M`, `num_ctx={settings.generator_num_ctx}`)",
        f"- **Modelo base:** `{base_model}` (`Qwen2.5-3B-Instruct`, `GGUF Q4_K_M`, mismo Modelfile)",
        f"- **Proveedor:** `{settings.generator_provider}` (`OLLAMA_NUM_PARALLEL=1`, `OLLAMA_KEEP_ALIVE=-1`)",
        "",
        "## Latencia medida sobre las 10 preguntas de comparación",
        "",
        "| Modelo | Promedio (s) | Mediana (s) | Mínima (s) | Máxima (s) |",
        "|---|---|---|---|---|",
        f"| `{ft_model}` (ajustado) | **{statistics.mean(ft_lat):.2f}** | {statistics.median(ft_lat):.2f} | {min(ft_lat):.2f} | {max(ft_lat):.2f} |",
        f"| `{base_model}` (base) | **{statistics.mean(base_lat):.2f}** | {statistics.median(base_lat):.2f} | {min(base_lat):.2f} | {max(base_lat):.2f} |",
        "",
    ]
    if args.cold_start_ms is not None:
        lat_lines.append(
            f"- **Latencia de arranque en frío (Plan B endpoint con escalado a cero):** `{args.cold_start_ms / 1000:.2f} s` (reportada por separado)."
        )
    (args.out_dir / "latencia.md").write_text("\n".join(lat_lines), encoding="utf-8")

    print(f"\nReportes generados en {args.out_dir}/comparacion.md y {args.out_dir}/latencia.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
