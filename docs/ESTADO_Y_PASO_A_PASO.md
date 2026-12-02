# Estado del Proyecto — Ruta 1 (Meta: 20 puntos) — COMPLETADO TÉCNICAMENTE

> **Última actualización:** `2026-12-02`  
> **Repositorio GitHub:** `https://github.com/IngMolano11/agente-infra-ti.git` (rama `main`, 0 secretos expuestos, 0 `.gguf` trackeados)  
> **VPS en producción:** Microsoft Azure `vps-reto-infra` (`Standard_B4as_v2`, 4 vCPU AMD EPYC 7763, 16 GiB RAM, Ubuntu 24.04 LTS, Docker Compose, persistencia validada tras `sudo reboot`)  
> **Cómo ensayar la sustentación:** escribe en el chat **`/explicame linea a linea src/agent/decision.py`** o **`/explicame examen`** para simulacros con preguntas de jurado.

---

## 1. Avance global hacia la Ruta 1 (20 puntos)

**Avance técnico y entregables de repositorio: 100 % COMPLETADO**  
**Único pendiente personal previo a la entrega oral:** ensayar la sustentación individual (explicar `decision.py` y `router.py` línea por línea sin leer).

### Semáforo final contra los 16 entregables de `Reto_Infra.md` (Ruta 1)

| # | Entregable / Requisito (Ruta 1) | Avance | Estado actual | Evidencia principal |
|---|---|---|---|---|
| 1 | Repositorio limpio con `.env.example` y sin secretos | **100 %** | ✅ Completo y auditado | `.gitignore`, `.env.example`, auditoría sin secretos ni `.gguf` |
| 2 | Corpus RAG verificable y lista de fuentes | **100 %** | ✅ 24 fuentes con SHA-256 (`1244` fragmentos en Qdrant) | `corpus/SOURCES.md` |
| 3 | Herramienta(s) propia(s) con validación y casos límite | **100 %** | ✅ `availability.py` y `subnets.py` (78 tests en verde) | `src/agent/tools/` + `tests/test_tools_*.py` |
| 4 | Criterio de comparación declarado ANTES de medir | **100 %** | ✅ Commiteado en `2aa3723` | `docs/CRITERIO_COMPARACION.md` |
| 5 | Dataset de entrenamiento ≥100 ejemplos sin fuga | **100 %** | ✅ **113 ejemplos** (`train=102`, `val=11`), **0 coincidencias** en 6 capas | `training/dataset/LEAKAGE_REPORT.md` |
| 6 | Diagrama de arquitectura y división de modelos | **100 %** | ✅ Mermaid + tablas justificadas | `docs/arquitectura.md`, `README.md` |
| 7 | README reproducible + declaración de separación | **100 %** | ✅ Completo con todas las tablas y evidencias medidas en VPS | `README.md` |
| 8 | Canal Telegram (*long polling* + *typing*) | **100 %** | ✅ `@myfisrtInfrabot` activo en VPS + 7 capturas reales | `docs/evidencias/telegram/` (`01_typing.png`..`06_mixta_Part2.png`) |
| 9 | Sustentación técnica individual | **80 %** | 🟡 Guías listas; **falta ensayo oral personal** | `docs/sustentacion/` + `/explicame examen` |
| 10 | Lógica de decisión manual + ≥10 trazas (1 error real + fix) | **100 %** | ✅ 12/12 trazas sin error + fix real `sim-12`/`sim-01` (`33f649c`, `83bab04`) | `traces/evidencia_12_conversaciones.jsonl`, `docs/evidencias/decision_incorrecta.md` |
| 11 | Evaluación 15–20 preguntas + fuente + tabla `recall@k` | **100 %** | ✅ **20/20 (100.0 %)** en `recall@5` y `recall@3` | `eval/results/recall_at_k.md` |
| 12 | Fine-tuning QLoRA (1B–4B) y conversión a GGUF | **100 %** | ✅ Entrenado en T4 (`eval_loss` `0.505 -> 0.237`), 2 `.gguf` verificados por SHA-256 | `docs/evidencias/finetuning/` (`loss_curves.png`, JSONs) |
| 13 | Despliegue permanente en VPS (≥4 vCPU / 8 GB RAM) | **100 %** | ✅ Azure `Standard_B4as_v2` (4 vCPU / 16 GiB RAM), `smoke_test.py` OK y **`sudo reboot` superado** | `docs/evidencias/vps/` (`01_vps_estado_docker.png`, `02_azure_vm.png`) |
| 14 | Comparación controlada 10 preguntas (Base vs Ajustado) | **100 %** | ✅ Manual verificada: **Base `29/62` (46.8 %) vs. Ajustado `48/62` (77.4 %)** (`+30.6 pp`) | `eval/results/comparacion.md`, `raw_base.jsonl`, `raw_finetuned.jsonl` |
| 15 | Reporte de latencia promedio + características del VPS | **100 %** | ✅ Ajustado **`55.00 s`** vs. Base **`64.79 s`** (`-15.1 %`) | `eval/results/latencia.md` |
| 16 | Evidencias visuales/logs (RAG, tool, Telegram, FT, VPS) | **100 %** | ✅ Todas las evidencias organizadas, sanitizadas y enlazadas en `README.md` | `docs/evidencias/` |

---

## 2. Checklist rápido antes de sustentar

1. **24 horas antes (en `ssh vps-reto`):**
   - `cd ~/infra-ti-agent && docker compose ps` (los 3 contenedores `Up` / `healthy`).
   - `docker compose exec agent python scripts/smoke_test.py` (confirmar `[OK]` en todas las capas).
   - Confirmar cuota vigente de `GEMINI_API_KEY`.
2. **1 hora antes:**
   - Enviar un mensaje de prueba a `@myfisrtInfrabot` y confirmar con `docker compose exec ollama ollama ps` que `qwen2.5-3b-infra-ft:latest` sigue residente en RAM (`UNTIL: Forever`).
3. **Práctica oral con `/explicame`:**
   - `/explicame linea a linea src/agent/decision.py`
   - `/explicame linea a linea src/agent/router.py`
   - `/explicame docs/evidencias/decision_incorrecta.md`
   - `/explicame examen`
