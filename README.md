# Agente de IA para Infraestructura de TI (Ruta 1 — Fine-Tuning QLoRA)

Agente académico individual especializado en **Infraestructura de TI y Sistemas Distribuidos** (`CT07052`), construido bajo la **Ruta 1** de [Reto_Infra.md](Reto_Infra.md).

## 1. Arquitectura y división de modelos

```mermaid
flowchart TD
    U["Usuario en Telegram"] --> BOT["telegram_bot.py (long polling + typing c/4s)"]
    BOT --> DEC["decision.py: handle(question, history)"]
    DEC --> PRE["1. Pre-reglas deterministas"]
    PRE --> RTR["2. router.py (Gemini: gemini-3.5-flash-lite JSON Schema)"]
    RTR -->|"CONCEPTUAL"| RAG["3a. rag.py (gemini-embedding-001 + Qdrant)"]
    RTR -->|"CALCULO"| TOOL["3b. tools/ (availability.py | subnets.py)"]
    RTR -->|"MIXTA"| MIX["3c. RAG + Herramienta"]
    RTR -->|"DIRECTA / FUERA_DE_ALCANCE"| DIR["3d. Sin contexto externo"]
    RAG --> GEN["4. generator.py -> Ollama (Qwen2.5-3B-Instruct QLoRA GGUF Q4_K_M)"]
    TOOL --> GEN
    MIX --> GEN
    DIR --> GEN
    GEN --> BOT
    DEC -. "traza en cada decisión/error" .-> LOG[("traces/conversations.jsonl")]
```

| Rol | Modelo / Motor | Ubicación | Justificación |
|---|---|---|---|
| **Router (clasificación y argumentos JSON)** | `gemini-3.5-flash-lite` (`google-genai` Interactions API) | API externa | Permitido en Ruta 1; salida JSON Schema validada con Pydantic en ~0.84 s (`thinking_level="minimal"`) sin cargar un segundo modelo en el VPS. |
| **Embeddings RAG y auditoría de fuga** | `gemini-embedding-001` (768 dims, L2) | API externa | Multilingüe (corpus en español e inglés) con **0 MB de RAM** en el VPS (sin PyTorch). |
| **Generador de respuesta final** | `Qwen/Qwen2.5-3B-Instruct` **ajustado con QLoRA** (`GGUF Q4_K_M`) | Local en VPS (Ollama CPU) | Pesos abiertos de 3B (rango 1B–4B, Apache 2.0). Aporta la **forma** aprendida (formato, estructura, uso fiel de herramientas y citación `[Documento, sec./p.]`), mientras el RAG aporta el contenido factual. |

Documentación completa de arquitectura en [docs/arquitectura.md](docs/arquitectura.md) y especificación del ciclo manual en [docs/decision_spec.md](docs/decision_spec.md).

---

## 2. Declaración de separación entre entrenamiento y evaluación

Para evitar **fuga de datos** (Regla 2 de `Reto_Infra.md`), se aplicó el siguiente procedimiento reproducible **antes** de construir el dataset de entrenamiento:

1. **Reserva previa (`corpus/HOLDOUT.md` y `corpus/holdout_rules.json`):** se reservaron explícitamente páginas/secciones de 17 documentos del corpus y escenarios numéricos concretos de cálculo (bloques CIDR y valores SLA) de uso exclusivo para evaluación.
2. **Congelación inmutable (`eval/MANIFEST.sha256`):** se redactaron y congelaron con SHA-256 las 20 preguntas de `eval/frozen/eval_set.jsonl` y las 10 preguntas balanceadas de `eval/frozen/comparison_10.jsonl`, verificadas automáticamente por `tests/test_frozen_eval.py`.
3. **Generación aislada (`scripts/build_dataset.py`):** el dataset de entrenamiento excluye programáticamente toda página listada en `corpus/holdout_rules.json` y todo escenario numérico reservado.
4. **Auditoría automática en 4 capas + HOLDOUT (`scripts/leakage_check.py --fail-on-match`):** cada entrada de `training/dataset/train.jsonl` y `val.jsonl` se contrasta contra las 30 preguntas congeladas mediante: (a) igualdad exacta, (b) igualdad normalizada (minúsculas sin tildes ni signos), (c) similitud Jaccard de 3-gramas (`>= 0.50`), (d) similitud coseno con `gemini-embedding-001` (`>= 0.82`), (e) verificación de ausencia de secciones HOLDOUT y (f) verificación de escenarios numéricos reservados. El entrenamiento solo se ejecuta cuando `training/dataset/LEAKAGE_REPORT.md` reporta **0 coincidencias**.

---

## 3. Requisitos y puesta en marcha (local con `uv`)

### Requisitos previos
- [uv](https://docs.astral.sh/uv/) (gestiona Python 3.12 aislado automáticamente)
- Docker Desktop / Docker Engine + Docker Compose v2
- Claves en `.env` (copia desde `.env.example`, **nunca** subir `.env` a Git): `GEMINI_API_KEY` y `TELEGRAM_BOT_TOKEN`

### Pasos reproducibles en local (Windows o Linux)

```bash
# 1. Instalar entorno aislado Python 3.12 y dependencias fijadas (uv.lock)
uv sync --python 3.12

# 2. Copiar plantilla de entorno y completar credenciales
cp .env.example .env

# 3. Verificar entorno, lint y suite de pruebas
uv run python scripts/doctor.py
uv run ruff check src scripts tests
uv run pytest -v

# 4. Levantar Qdrant (y Ollama) en Docker
docker compose up -d qdrant ollama

# 5. Ingestar las 24 fuentes verificables del corpus (idempotente)
uv run python scripts/ingest.py --query "Teorema CAP partición"

# 6. Evaluar recuperación RAG (recall@k con k=5 declarado)
uv run python scripts/eval_retrieval.py --k 5 --extra-k 3

# 7. Ejecutar simulación de 12 conversaciones y trazas
uv run python scripts/simulate_conversations.py

# 8. Generar dataset (>=160 ejemplos) y auditar fuga de datos (0 coincidencias)
uv run python scripts/build_dataset.py
uv run python scripts/leakage_check.py --prune --fail-on-match

# 9. Entrenar QLoRA en Google Colab (GPU T4) con training/notebooks/finetune_qlora_colab.ipynb
#    y copiar qwen2.5-3b-infra-ft-q4_k_m.gguf y qwen2.5-3b-base-q4_k_m.gguf a ./models/

# 10. Registrar ambos modelos en Ollama con Modelfiles idénticos
docker compose exec ollama ollama create qwen2.5-3b-infra-ft -f /configs/Modelfile.finetuned
docker compose exec ollama ollama create qwen2.5-3b-base     -f /configs/Modelfile.base

# 11. Levantar bot de Telegram y verificar end-to-end
docker compose up -d --build agent
docker compose exec agent python scripts/smoke_test.py

# 12. Comparación controlada Base vs Ajustado y reporte de latencia
docker compose exec agent python scripts/compare_models.py
```

Para el despliegue permanente en **VPS (≥4 vCPU, 8 GB RAM)**, hardening `ufw`, swap, prueba de reinicio y Plan B serverless, consulta [docs/runbook_vps.md](docs/runbook_vps.md).

---

## 4. Mapa de entregables

- **Arquitectura y diseño:** [docs/arquitectura.md](docs/arquitectura.md), [docs/decision_spec.md](docs/decision_spec.md), [docs/prompt_sistema.md](docs/prompt_sistema.md)
- **Criterio de comparación (commiteado previo a medición, `2aa3723`):** [docs/CRITERIO_COMPARACION.md](docs/CRITERIO_COMPARACION.md)
- **Corpus y fuentes verificables (24 fuentes con SHA-256):** [corpus/SOURCES.md](corpus/SOURCES.md), [corpus/HOLDOUT.md](corpus/HOLDOUT.md)
- **Herramientas propias:** [src/agent/tools/availability.py](src/agent/tools/availability.py), [src/agent/tools/subnets.py](src/agent/tools/subnets.py)
- **Lógica de decisión manual y trazas:** [src/agent/decision.py](src/agent/decision.py), [src/agent/router.py](src/agent/router.py), [src/agent/tracing.py](src/agent/tracing.py)
- **Evaluación congelada (`MANIFEST.sha256`):** [eval/frozen/eval_set.jsonl](eval/frozen/eval_set.jsonl), [eval/frozen/comparison_10.jsonl](eval/frozen/comparison_10.jsonl)
- **Fine-tuning QLoRA (Ruta 1):** [training/notebooks/finetune_qlora_colab.ipynb](training/notebooks/finetune_qlora_colab.ipynb), [training/configs/lora_config.yaml](training/configs/lora_config.yaml)
- **Canal Telegram y VPS:** [src/agent/channels/telegram_bot.py](src/agent/channels/telegram_bot.py), [Dockerfile](Dockerfile), [docker-compose.yml](docker-compose.yml), [docs/runbook_vps.md](docs/runbook_vps.md)
- **Sustentación individual:** [docs/sustentacion/guia_sustentacion.md](docs/sustentacion/guia_sustentacion.md), [docs/sustentacion/decision_linea_por_linea.md](docs/sustentacion/decision_linea_por_linea.md), [docs/sustentacion/preguntas_jurado.md](docs/sustentacion/preguntas_jurado.md)
