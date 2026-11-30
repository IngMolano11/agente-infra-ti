# Estado del Proyecto y Paso a Paso para Retomar — Ruta 1 (Meta: 20 puntos)

> **Última actualización:** `2026-11-29`  
> **Repositorio GitHub:** `https://github.com/IngMolano11/agente-infra-ti.git` (rama `main`, 0 secretos expuestos)  
> **Cómo retomar mañana con la skill:** escribe en el chat **`/explicame docs/ESTADO_Y_PASO_A_PASO.md`** (o **`/explicame`** para revisar cualquier módulo de código).

---

## 1. Avance global hacia la Ruta 1 (20 puntos)

**Avance estimado total: ~70 % completado | ~30 % restante**

- **Desarrollo, diseño, pruebas, corpus y dataset sin fuga:** **100 % terminado** (106/106 tests en verde, `ruff` limpio, 24 fuentes con SHA-256, 113 ejemplos validados con 0 fuga).
- **Lo que falta (~30 %):** **no requiere programar arquitectura nueva**; son únicamente las ejecuciones en vivo y evidencias reales (entrenar en Google Colab T4, desplegar en VPS ≥4 vCPU / 8 GB RAM, correr las mediciones reales de `recall@k` / comparación / latencia y ensayar la sustentación).

### Semáforo detallado contra los 16 entregables de `Reto_Infra.md` (Ruta 1)

| # | Entregable / Requisito (Ruta 1) | Avance | Estado actual | Qué falta para 100 % |
|---|---|---|---|---|
| 1 | Repositorio limpio con `.env.example` y sin secretos | **100 %** | ✅ Completo y en GitHub | Nada (mantener `.env` fuera de Git) |
| 2 | Corpus RAG verificable y lista de fuentes | **100 %** | ✅ 24 fuentes con SHA-256 en `corpus/SOURCES.md` | Nada |
| 3 | Herramienta(s) propia(s) con validación y casos límite | **100 %** | ✅ `availability.py` y `subnets.py` (78 tests en verde) | Nada |
| 4 | Criterio de comparación declarado ANTES de medir | **100 %** | ✅ Commiteado en `2aa3723` (`docs/CRITERIO_COMPARACION.md`) | Nada |
| 5 | Dataset de entrenamiento ≥100 ejemplos sin fuga | **100 %** | ✅ **113 ejemplos** (`train=102`, `val=11`), `LEAKAGE_REPORT.md` en **0 coincidencias** | Nada (solo subir a Drive/Colab) |
| 6 | Diagrama de arquitectura y división de modelos | **95 %** | ✅ Mermaid + tablas en `docs/arquitectura.md` y `README.md` | Opcional: exportar imagen PNG para la sustentación |
| 7 | README reproducible + declaración de separación | **85 %** | 🟡 Completo a nivel técnico y de separación | Pegar los resultados finales medidos (`recall@k`, tabla 10 preguntas, latencia VPS) |
| 8 | Canal Telegram (*long polling* + *typing*) | **70 %** | 🟡 `telegram_bot.py` + 4 tests + `@myfisrtInfrabot` verificado | Probar en vivo y guardar capturas en `docs/evidencias/telegram/` |
| 9 | Sustentación técnica individual | **65 %** | 🟡 Guía 3/10 min, recorrido línea por línea, 42 preguntas y skill `/explicame` | Practicar con `/explicame examen` hasta dominar `decision.py` sin leer |
| 10 | Lógica de decisión manual + ≥10 trazas (1 error real + fix) | **60 %** | 🟡 `decision.py`, `router.py`, `tracing.py` + 8 tests listos | Correr `simulate_conversations.py` en vivo, documentar 1 error real + fix y guardar ≥10 trazas finales con modelo ajustado |
| 11 | Evaluación 15–20 preguntas + fuente + tabla `recall@k` | **55 %** | 🟡 20 preguntas congeladas (`MANIFEST.sha256`) + `eval_retrieval.py` listos | Ingestar corpus en Qdrant y correr `eval_retrieval.py --k 5 --extra-k 3` |
| 12 | Fine-tuning QLoRA (1B–4B) y conversión a GGUF | **35 %** | 🟡 Notebook Colab, `lora_config.yaml`, Modelfiles y tests de paridad listos | **Ejecutar el notebook en Google Colab (GPU T4)** y descargar los 2 `.gguf` + `loss_curves.png` |
| 13 | Despliegue permanente en VPS (≥4 vCPU / 8 GB RAM) | **35 %** | 🟡 `Dockerfile`, `docker-compose.yml`, `runbook_vps.md` y `smoke_test.py` listos | **Aprovisionar VPS**, subir `.gguf`, levantar Compose, probar reinicio `sudo reboot` |
| 14 | Comparación controlada 10 preguntas (Base vs Ajustado) | **30 %** | 🟡 `comparison_10.jsonl` congelado + `compare_models.py` + tests de rúbrica | Ejecutar `compare_models.py` en el VPS y hacer revisión manual de las 20 respuestas crudas |
| 15 | Reporte de latencia promedio + características del VPS | **20 %** | 🟡 Automatizado en `compare_models.py` (`eval/results/latencia.md`) | Se genera automáticamente al correr el punto 14 en el VPS |
| 16 | Evidencias visuales/logs (RAG, tool, Telegram, FT, VPS) | **20 %** | 🟡 Rutas preparadas en `docs/evidencias/` | Guardar capturas y salidas reales tras puntos 11–14 |

---

## 2. Paso a paso exacto para mañana (meta: 20/20 en Ruta 1)

> **Nota clave:** Puedes elegir el **Camino más corto** (ir directo a **Colab -> VPS**, sin necesitar Docker Desktop en tu PC) o hacer primero el **Paso 0 opcional** en tu PC si quieres ver el bot funcionando en local antes de crear el VPS.

### Paso 0 (OPCIONAL — solo si quieres probar en tu PC antes del VPS)
1. Abre **Docker Desktop** desde el menú Inicio de Windows y espera a que diga **Engine running**.
2. Pídele al asistente: *"Docker ya está abierto, levanta Qdrant/Ollama, ingesta el corpus y prueba `@myfisrtInfrabot`"*.
3. Comandos que se ejecutarán:
   ```bash
   docker compose up -d qdrant ollama
   docker compose exec ollama ollama pull qwen2.5:3b
   uv run python -u scripts/ingest.py --query "Teorema CAP partición"
   uv run python scripts/eval_retrieval.py --k 5 --extra-k 3
   ```

---

### Paso 1 (OBLIGATORIO) — Entrenamiento QLoRA en Google Colab (~15–20 min)
*Por qué:* Tu equipo local tiene GPU AMD integrada (sin CUDA); Colab da GPU NVIDIA T4 gratuita.

1. Abre tu **Google Drive** normal y crea esta carpeta:
   `MyDrive/reto_infra_ruta1/dataset/`
2. Sube ahí estos **2 archivos** desde tu PC:
   - `training/dataset/train.jsonl` (102 ejemplos)
   - `training/dataset/val.jsonl` (11 ejemplos)
3. Abre [Google Colab](https://colab.research.google.com/), sube el notebook `training/notebooks/finetune_qlora_colab.ipynb`.
4. En el menú superior de Colab: **Entorno de ejecución -> Cambiar tipo de entorno de ejecución -> GPU T4**.
5. Ejecuta todas las celdas en orden (**Entorno de ejecución -> Ejecutar todas**).
6. Al finalizar, descarga desde `MyDrive/reto_infra_ruta1/outputs/`:
   - **A tu carpeta local `models/`** (ignorada por Git):
     - `qwen2.5-3b-infra-ft-q4_k_m.gguf` (tu modelo ajustado, ~2 GB)
     - `qwen2.5-3b-base-q4_k_m.gguf` (modelo base equivalente `Q4_K_M`, ~2 GB)
   - **A `docs/evidencias/finetuning/`** (sí va a Git como evidencia):
     - `loss_curves.png`
     - `training_metrics.json`
     - `before_after_diagnostic.json`
     - `ARTIFACT_HASHES.json`

---

### Paso 2 (OBLIGATORIO) — Aprovisionar VPS permanente (≥4 vCPU, 8 GB RAM)
*Por qué:* Requisito obligatorio de Ruta 1 (`Reto_Infra.md`). Si el modelo ajustado no corre en producción en un VPS distinto a tu equipo, la nota máxima baja a Ruta 2 (10 puntos).

1. Elige un proveedor (ver tabla en `docs/runbook_vps.md`):
   - **Azure for Students** (`Standard_B4ms` o `D4s_v3`, gratis con créditos estudiantiles),
   - **DigitalOcean** (créditos GitHub Student Pack),
   - **Hetzner Cloud** (`CX32` / `CPX31`, ~7–14 USD/mes), o
   - **Oracle Cloud Always Free** (ARM Ampere 4 OCPU / 24 GB RAM — nuestro `Dockerfile` soporta `arm64`).
2. Crea una VM con **Ubuntu 24.04 LTS** y sigue los comandos de `docs/runbook_vps.md`:
   - Usuario no-root `deploy`, firewall `ufw` (solo SSH), swap 4 GB y Docker + Compose.
   - `git clone https://github.com/IngMolano11/agente-infra-ti.git ~/infra-ti-agent`
   - Crea `.env` en el VPS con tu `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN` y `OLLAMA_MODEL=qwen2.5-3b-infra-ft`.
   - Sube los dos `.gguf` a `~/infra-ti-agent/models/` y verifica `sha256sum models/*.gguf`.
   - Levanta y registra modelos:
     ```bash
     docker compose up -d qdrant ollama
     docker compose exec ollama ollama create qwen2.5-3b-infra-ft -f /configs/Modelfile.finetuned
     docker compose exec ollama ollama create qwen2.5-3b-base     -f /configs/Modelfile.base
     docker compose up -d --build agent
     docker compose exec agent python -u scripts/ingest.py --query "Teorema CAP partición"
     docker compose exec agent python scripts/smoke_test.py
     ```
   - Prueba de permanencia: ejecuta `sudo reboot`, espera ~60 s, confirma `docker compose ps` y envía un mensaje real a `@myfisrtInfrabot` desde tu celular con tu PC apagado.

---

### Paso 3 (OBLIGATORIO) — Correr las mediciones y evidencias finales en el VPS
Ejecuta estos 3 comandos ya preparados dentro del VPS y guarda sus resultados en el repositorio:

1. **Evaluación `recall@k` sobre las 20 preguntas congeladas:**
   ```bash
   docker compose exec agent python scripts/eval_retrieval.py --k 5 --extra-k 3
   ```
   -> Genera `eval/results/recall_at_k.md`.

2. **Trazas de ≥10 conversaciones reales + 1 decisión incorrecta real y su corrección:**
   ```bash
   docker compose exec agent python scripts/simulate_conversations.py --out traces/evidencia_12_conversaciones.jsonl
   ```
   -> Revisamos las 12 trazas juntos, identificamos un fallo real de clasificación/decisión, aplicamos el ajuste en commit dedicado y documentamos el antes/después en `docs/evidencias/decision_incorrecta.md`.

3. **Comparación controlada Base vs Ajustado (10 preguntas) y latencia del VPS:**
   ```bash
   docker compose exec agent python scripts/compare_models.py
   ```
   -> Genera `eval/results/cached_inputs_10.jsonl`, `raw_base.jsonl`, `raw_finetuned.jsonl`, `comparacion.md` y `latencia.md`.  
   -> Revisamos manualmente las 20 respuestas crudas para firmar las notas finales y redactar hallazgos honestos (incluyendo dónde no mejoró).

---

### Paso 4 (OBLIGATORIO) — Cierre de evidencias, `README.md` y práctica de sustentación
1. Guardar en `docs/evidencias/` las capturas reales:
   - `telegram/`: conversación real con `@myfisrtInfrabot` (RAG con citas, cálculo válido, cálculo con error, mixta y fuera de alcance + indicador `typing`).
   - `vps/`: salidas de `docker compose ps`, `nproc`, `free -h`, `docker stats --no-stream`.
   - `finetuning/`: `loss_curves.png`, `training_metrics.json`, `ARTIFACT_HASHES.json`.
2. Pegar los números reales medidos (`recall@k`, puntajes Base vs Ajustado y latencia del VPS) en `README.md`.
3. Ejecutar auditoría final `detect-secrets` y `pytest -v`, hacer push final a GitHub.
4. Ensayar la sustentación individual con **`/explicame examen decision.py`** y **`/explicame examen router.py`** hasta explicar todo sin mirar el código.

---

## 3. Comandos rápidos para usar con `/explicame` mañana
- `/explicame docs/ESTADO_Y_PASO_A_PASO.md` — ver en qué punto exacto vamos y qué toca hoy.
- `/explicame linea a linea src/agent/decision.py` — dominar el ciclo de decisión para la sustentación.
- `/explicame linea a linea src/agent/router.py` — entender pre-reglas, hints, reintentos y fallback.
- `/explicame simple cómo funciona QLoRA y el paso a GGUF` — preparar las preguntas de fine-tuning.
- `/explicame examen` — simulacro real de preguntas del jurado una por una.
