# Agente de IA para Infraestructura de TI (Ruta 1 — Fine-Tuning QLoRA)

Agente académico individual especializado en **Infraestructura de TI y Sistemas Distribuidos** (`CT07052`), construido, entrenado con QLoRA, desplegado permanentemente en VPS con Docker Compose y evaluado bajo la **Ruta 1 (hasta 20 puntos)** de [Reto_Infra.md](Reto_Infra.md).

---

## 1. Arquitectura y división de modelos

```mermaid
flowchart TD
    U["Usuario en Telegram (@myfisrtInfrabot)"] --> BOT["telegram_bot.py (long polling + typing c/4s)"]
    BOT --> DEC["decision.py: handle(question, history)"]
    DEC --> PRE["1. Pre-reglas deterministas (saludos/ayuda + pistas CIDR/SLA)"]
    PRE --> RTR["2. router.py (Gemini: gemini-3.5-flash-lite JSON Schema)"]
    RTR -->|"CONCEPTUAL"| RAG["3a. rag.py (gemini-embedding-001 + Qdrant 1244 fragmentos)"]
    RTR -->|"CALCULO"| TOOL["3b. tools/ (availability.py | subnets.py)"]
    RTR -->|"MIXTA"| MIX["3c. RAG + Herramienta en secuencia"]
    RTR -->|"DIRECTA / FUERA_DE_ALCANCE"| DIR["3d. Sin contexto externo"]
    RAG --> GEN["4. generator.py -> Ollama (Qwen2.5-3B-Instruct QLoRA GGUF Q4_K_M)"]
    TOOL --> GEN
    MIX --> GEN
    DIR --> GEN
    GEN --> BOT
    DEC -. "traza JSONL en cada decisión/error" .-> LOG[("traces/conversations.jsonl")]
```

| Rol | Modelo / Motor | Ubicación | Justificación técnica |
|---|---|---|---|
| **Router (clasificación y argumentos JSON)** | `gemini-3.5-flash-lite` (`google-genai` Interactions API) | API externa (HTTPS) | Permitido en Ruta 1; entrega JSON Schema validado con Pydantic en ~1.5 s (`thinking_level="minimal"`) sin cargar un segundo LLM en CPU del VPS. |
| **Embeddings RAG y auditoría de fuga** | `gemini-embedding-001` (`768` dims, L2) | API externa (HTTPS) | Alto recall multilingüe (español del curso + inglés de RFCs/NIST) con **0 MB de RAM** en el VPS (sin PyTorch). |
| **Generador de respuesta final** | `Qwen/Qwen2.5-3B-Instruct` **ajustado con QLoRA** (`GGUF Q4_K_M`) | Local en VPS (Ollama CPU) | Modelo abierto de 3B parámetros (rango 1B–4B, Apache 2.0). Aporta la **forma** aprendida (formato, estructura, fidelidad a herramientas y citación `[Documento, sec./p.]`), mientras el RAG y las herramientas aportan el contenido verificable. |

Documentación detallada en [docs/arquitectura.md](docs/arquitectura.md) y especificación del ciclo manual en [docs/decision_spec.md](docs/decision_spec.md).

---

## 2. Declaración de separación entre entrenamiento y evaluación

Para garantizar **0 fuga de datos** (Regla 2 de `Reto_Infra.md`), se aplicó un protocolo reproducible **antes** de generar el dataset de entrenamiento:

1. **Reserva previa (`corpus/HOLDOUT.md` y `corpus/holdout_rules.json`):** se reservaron páginas/secciones de 17 documentos del corpus y escenarios numéricos concretos (bloques CIDR y porcentajes SLA) de uso exclusivo para evaluación.
2. **Congelación inmutable (`eval/MANIFEST.sha256`):** se redactaron y congelaron con SHA-256 las 20 preguntas de [`eval/frozen/eval_set.jsonl`](eval/frozen/eval_set.jsonl) y las 10 preguntas balanceadas de [`eval/frozen/comparison_10.jsonl`](eval/frozen/comparison_10.jsonl), verificadas automáticamente por `tests/test_frozen_eval.py`.
3. **Generación aislada (`scripts/build_dataset.py`):** excluye programáticamente toda sección en `corpus/holdout_rules.json` y los tokens numéricos reservados.
4. **Auditoría en 6 capas (`scripts/leakage_check.py --prune --fail-on-match`):** valida cada ejemplo de `training/dataset/train.jsonl` (102) y `val.jsonl` (11) contra las 30 preguntas congeladas por: (1) igualdad exacta, (2) igualdad normalizada, (3) similitud Jaccard de 3-gramas (`>= 0.50`), (4) similitud coseno con `gemini-embedding-001` (`>= 0.82`), (5) secciones HOLDOUT y (6) tokens numéricos reservados. Resultado verificado en [`training/dataset/LEAKAGE_REPORT.md`](training/dataset/LEAKAGE_REPORT.md): **113 ejemplos aprobados con 0 coincidencias en todas las capas** (63 candidatos podados por precaución).

---

## 3. Resultados medidos en producción (VPS Azure)

### 3.1 Fine-tuning QLoRA (Google Colab Tesla T4)
- **Modelo base:** `unsloth/Qwen2.5-3B-Instruct-bnb-4bit` (`Qwen/Qwen2.5-3B-Instruct`, Apache 2.0) | **LoRA:** `r=16`, `alpha=32`, pérdida solo sobre respuestas del `assistant` (`train_on_responses_only`), `seed=42`, 3 épocas (`436.95 s`).
- **Dataset:** `113` ejemplos verificados sin fuga (`train=102`, `val=11`, ver [`dataset_card.md`](training/dataset/dataset_card.md)).
- **Convergencia:** `train_loss` bajó de **`0.789` a `0.210`** y `eval_loss` bajó de **`0.505` a `0.237`** (métricas completas en [`training_metrics.json`](docs/evidencias/finetuning/training_metrics.json), diagnóstico limpio en [`before_after_diagnostic.json`](docs/evidencias/finetuning/before_after_diagnostic.json) y hashes SHA-256 en [`ARTIFACT_HASHES.json`](docs/evidencias/finetuning/ARTIFACT_HASHES.json)).

![Curvas de pérdida QLoRA](docs/evidencias/finetuning/loss_curves.png)

### 3.2 Recuperación RAG (`recall@k` sobre 20 preguntas congeladas)
Evaluado con `scripts/eval_retrieval.py --k 5 --extra-k 3` sobre **1244 fragmentos** de las **24 fuentes verificables** indexados en Qdrant (`gemini-embedding-001`, `768` dims, `RAG_SCORE_THRESHOLD=0.68`). Reporte completo en [`eval/results/recall_at_k.md`](eval/results/recall_at_k.md).

| Métrica (`eval/frozen/eval_set.jsonl`, 100 % HOLDOUT) | Resultado | Porcentaje |
|---|---|---|
| Documento correcto en top-5 (`k = 5` declarado) | **20 de 20** | **100.0 %** |
| Fragmento exacto (documento + página/sección) en top-5 | **20 de 20** | **100.0 %** |
| Documento correcto en top-3 (`k = 3`) | **20 de 20** | **100.0 %** |
| Fragmento exacto (documento + página/sección) en top-3 | **20 de 20** | **100.0 %** |

*(Scores Top-1 reales entre `0.714` y `0.819`, muy por encima del umbral `0.68`.)*

### 3.3 Comparación controlada: Modelo Base vs. Modelo Ajustado (10 preguntas congeladas)
Criterio declarado **antes** de medir en [`docs/CRITERIO_COMPARACION.md`](docs/CRITERIO_COMPARACION.md) (commit `2aa3723`). Ambos modelos (`qwen2.5-3b-base` y `qwen2.5-3b-infra-ft`, cuantización `Q4_K_M`, `Modelfile` ChatML idéntico, `temperature=0.1`, `seed=42`, `num_ctx=4096`) recibieron exactamente las mismas 10 entradas cacheadas ([`cached_inputs_10.jsonl`](eval/results/cached_inputs_10.jsonl)). Revisión manual completa sobre [`raw_base.jsonl`](eval/results/raw_base.jsonl) y [`raw_finetuned.jsonl`](eval/results/raw_finetuned.jsonl) en [`eval/results/comparacion.md`](eval/results/comparacion.md).

| Dimensión evaluada (escala `0/1/2`) | Máx. | Modelo Base (`qwen2.5-3b-base`) | Modelo Ajustado (`qwen2.5-3b-infra-ft`) | Diferencia |
|---|---:|---:|---:|---:|
| **Formato** (10 preguntas) | 20 | 10 / 20 (50.0 %) | **18 / 20 (90.0 %)** | **+40.0 pp** |
| **Estructura** (10 preguntas) | 20 | 8 / 20 (40.0 %) | **17 / 20 (85.0 %)** | **+45.0 pp** |
| **Uso correcto de herramienta** (5 preguntas) | 10 | 5 / 10 (50.0 %) | **6 / 10 (60.0 %)** | **+10.0 pp** |
| **Citación de fuentes** (6 preguntas) | 12 | 6 / 12 (50.0 %) | **7 / 12 (58.3 %)** | **+8.3 pp** |
| **Total global manual verificado** | **62** | **29 / 62 (46.8 %)** | **48 / 62 (77.4 %)** | **+19 pts (+30.6 pp)** |
| *(Chequeo automático preliminar)* | *62* | *44 / 62 (71.0 %)* | *50 / 62 (80.6 %)* | *+6 pts (+9.6 pp)* |

**Resumen honesto:** el modelo ajustado mejoró en **7/10 preguntas** (destacando `CALCULO`: `17/18` vs. `4/18` de Base, Formato `+40 pp` y Estructura `+45 pp`), empató en **2/10** (`cmp-02` donde mejoró estructura pero parafraseó 2 etiquetas de cita; `cmp-10` donde evitó fugar `[SIN_EVIDENCIA_EN_CORPUS]` pero arrastró la plantilla `CONCEPTUAL`) y retrocedió en **1/10** (`cmp-09` mixta compleja, `3/8` vs. `5/8` de Base al omitir el listado de las 4 subredes `/25` y confundir `128` direcciones totales con `126` hosts útiles).

### 3.4 Latencia promedio y características del VPS
Medido directamente en el VPS de producción mediante `scripts/compare_models.py` (reporte completo en [`eval/results/latencia.md`](eval/results/latencia.md)):

- **Proveedor / VM:** Microsoft Azure (`chilecentral`, `vps-reto-infra`, plan `Standard_B4as_v2`)
- **Hardware y SO:** **4 vCPU** (`AMD EPYC 7763 64-Core Processor`), **15.61 GB RAM** (`16 GiB` aprovisionados) + **4.0 GiB swap**, **Ubuntu 24.04 LTS (`x86_64`)**
- **Inferencia:** Ollama CPU (`OLLAMA_NUM_PARALLEL=1`, `OLLAMA_KEEP_ALIVE=-1`, `num_ctx=4096`), `GGUF Q4_K_M`, 3 contenedores Docker Compose (`infra_qdrant`, `infra_ollama`, `infra_agent`), persistencia verificada tras `sudo reboot`.

| Modelo (`GGUF Q4_K_M`, mismo `Modelfile`) | Promedio (s) | Mediana (s) | Mínima (s) | Máxima (s) |
|---|---:|---:|---:|---:|
| **`qwen2.5-3b-infra-ft` (ajustado en producción)** | **55.00** | 50.58 | 8.96 | 112.92 |
| `qwen2.5-3b-base` (base) | **64.79** | 49.78 | 5.58 | 132.04 |

### 3.5 Trazas de decisiones y error real corregido
- **12 conversaciones reales con traza completa:** [`traces/evidencia_12_conversaciones.jsonl`](traces/evidencia_12_conversaciones.jsonl) (`12/12` sin errores cubriendo `DIRECTA`, `CONCEPTUAL`, `CALCULO` OK, `CALCULO` error, `MIXTA`, `FUERA_DE_ALCANCE` y `rag_no_evidence`).
- **Caso documentado de decisión incorrecta real y su fix:** [`docs/evidencias/decision_incorrecta.md`](docs/evidencias/decision_incorrecta.md) — en la primera corrida en vivo, `sim-12` (*estándar ficticio ISO 99999 sobre servidores submarinos cuánticos*) se rechazó prematuramente como `FUERA_DE_ALCANCE` (`rag_ms=0`) sin consultar Qdrant, y `sim-01` omitió la pre-regla `_GREETING_RE`. Corregido en commits dedicados **`33f649c`** y **`83bab04`** (más fixes de contexto/latencia CPU **`5b18133`** y **`108beb8`**), verificado en vivo en el VPS (`sim-12 -> CONCEPTUAL / rag_no_evidence`, `sim-01 -> greeting_or_help` en `0.04 ms`).

---

## 4. Evidencias visuales de producción (Telegram y VPS)

### Despliegue permanente en VPS (Azure + Docker Compose + Ollama)
- Estado de CPU/RAM, `docker compose ps`, `docker stats` y `qwen2.5-3b-infra-ft` cargado en RAM (`2.2 GB`, `UNTIL: Forever`): [01_vps_estado_docker.png](docs/evidencias/vps/01_vps_estado_docker.png)
- Máquina virtual `vps-reto-infra` (`Standard B4as v2`, 4 vCPU, 16 GiB RAM, Ubuntu 24.04) en ejecución en Azure: [02_azure_vm.png](docs/evidencias/vps/02_azure_vm.png)

| Recursos y contenedores Docker en el VPS | Instancia `vps-reto-infra` en Microsoft Azure |
|---|---|
| ![Estado Docker y Ollama en VPS](docs/evidencias/vps/01_vps_estado_docker.png) | ![VM Azure en ejecución](docs/evidencias/vps/02_azure_vm.png) |

### Canal Telegram en vivo (`@myfisrtInfrabot` — long polling + `typing`)
- Indicador `escribiendo...` (`typing`) en CPU: [01_typing.png](docs/evidencias/telegram/01_typing.png)
- Consulta conceptual RAG con citas verificables: [02_rag_con_citas.png](docs/evidencias/telegram/02_rag_con_citas.png)
- Herramienta propia (`availability` / SLA válido): [03_tool_ok.png](docs/evidencias/telegram/03_tool_ok.png)
- Herramienta propia con validación de error (`/33` sin inventar rangos): [04_tool_error.png](docs/evidencias/telegram/04_tool_error.png)
- Rechazo fuera de alcance: [05_fuera_de_alcance.png](docs/evidencias/telegram/05_fuera_de_alcance.png)
- Consulta mixta (RAG + herramienta en la misma consulta): [06_mixta_Part1.png](docs/evidencias/telegram/06_mixta_Part1.png) y [06_mixta_Part2.png](docs/evidencias/telegram/06_mixta_Part2.png)

---

## 5. Requisitos y puesta en marcha reproducible

### Requisitos previos
- [uv](https://docs.astral.sh/uv/) (Python 3.12 gestionado con `uv.lock`)
- Docker Engine + Docker Compose v2
- Archivo `.env` basado en [`.env.example`](.env.example) (**nunca** subir `.env` a Git) con `GEMINI_API_KEY` y `TELEGRAM_BOT_TOKEN`

### Pasos reproducibles

```bash
# 1. Instalar entorno aislado Python 3.12 y dependencias fijadas (uv.lock)
uv sync --python 3.12

# 2. Copiar plantilla de entorno y completar credenciales
cp .env.example .env

# 3. Verificar entorno, lint y suite de pruebas (108 tests)
uv run python scripts/doctor.py
uv run ruff check src scripts tests
uv run pytest -v

# 4. Levantar Qdrant y Ollama en Docker Compose
docker compose up -d qdrant ollama

# 5. Entrenar QLoRA en Google Colab (GPU T4) con training/notebooks/finetune_qlora_colab.ipynb
#    y colocar qwen2.5-3b-infra-ft-q4_k_m.gguf y qwen2.5-3b-base-q4_k_m.gguf en ./models/

# 6. Registrar ambos modelos en Ollama con Modelfiles idénticos (num_ctx=4096)
docker compose exec ollama ollama create qwen2.5-3b-infra-ft -f /configs/Modelfile.finetuned
docker compose exec ollama ollama create qwen2.5-3b-base     -f /configs/Modelfile.base

# 7. Construir y levantar el agente (Telegram long polling)
docker compose up -d --build agent

# 8. Ingestar las 24 fuentes verificables del corpus (reanudable e idempotente)
docker compose exec agent python -u scripts/ingest.py --query "Teorema CAP partición"

# 9. Verificar end-to-end, recall@k, trazas y comparación Base vs Ajustado
docker compose exec agent python scripts/smoke_test.py
docker compose exec agent python scripts/eval_retrieval.py --k 5 --extra-k 3
docker compose exec agent python scripts/simulate_conversations.py --out traces/evidencia_12_conversaciones.jsonl
docker compose exec agent python scripts/compare_models.py
```

Para el aprovisionamiento completo del VPS (hardening `ufw`, swap, prueba de reinicio `sudo reboot` y Plan B serverless), consulta [docs/runbook_vps.md](docs/runbook_vps.md).

---

## 6. Mapa de entregables (Ruta 1)

- **Arquitectura y diseño:** [docs/arquitectura.md](docs/arquitectura.md), [docs/decision_spec.md](docs/decision_spec.md), [docs/prompt_sistema.md](docs/prompt_sistema.md)
- **Criterio de comparación (commiteado previo a medición, `2aa3723`):** [docs/CRITERIO_COMPARACION.md](docs/CRITERIO_COMPARACION.md)
- **Corpus y fuentes verificables (24 fuentes con SHA-256):** [corpus/SOURCES.md](corpus/SOURCES.md), [corpus/HOLDOUT.md](corpus/HOLDOUT.md)
- **Herramientas propias:** [src/agent/tools/availability.py](src/agent/tools/availability.py), [src/agent/tools/subnets.py](src/agent/tools/subnets.py)
- **Lógica de decisión manual y trazas:** [src/agent/decision.py](src/agent/decision.py), [src/agent/router.py](src/agent/router.py), [src/agent/tracing.py](src/agent/tracing.py), [traces/evidencia_12_conversaciones.jsonl](traces/evidencia_12_conversaciones.jsonl), [docs/evidencias/decision_incorrecta.md](docs/evidencias/decision_incorrecta.md)
- **Evaluación congelada y resultados reales:** [eval/MANIFEST.sha256](eval/MANIFEST.sha256), [eval/results/recall_at_k.md](eval/results/recall_at_k.md), [eval/results/comparacion.md](eval/results/comparacion.md), [eval/results/latencia.md](eval/results/latencia.md)
- **Fine-tuning QLoRA (Ruta 1):** [training/notebooks/finetune_qlora_colab.ipynb](training/notebooks/finetune_qlora_colab.ipynb), [training/configs/lora_config.yaml](training/configs/lora_config.yaml), [training/dataset/LEAKAGE_REPORT.md](training/dataset/LEAKAGE_REPORT.md), [docs/evidencias/finetuning/](docs/evidencias/finetuning/)
- **Canal Telegram y VPS:** [src/agent/channels/telegram_bot.py](src/agent/channels/telegram_bot.py), [Dockerfile](Dockerfile), [docker-compose.yml](docker-compose.yml), [docs/runbook_vps.md](docs/runbook_vps.md), [docs/evidencias/telegram/](docs/evidencias/telegram/), [docs/evidencias/vps/](docs/evidencias/vps/)
- **Sustentación individual:** [docs/sustentacion/guia_sustentacion.md](docs/sustentacion/guia_sustentacion.md), [docs/sustentacion/decision_linea_por_linea.md](docs/sustentacion/decision_linea_por_linea.md), [docs/sustentacion/preguntas_jurado.md](docs/sustentacion/preguntas_jurado.md)
