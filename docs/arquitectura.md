# Arquitectura del Agente de IA para Infraestructura de TI (Ruta 1)

## 1. Visión general

El agente atiende consultas sobre los temas de la asignatura **Infraestructura de TI y Sistemas Distribuidos** combinando cuatro capas desacopladas:

1. **Canal de mensajería (`telegram_bot.py`):** recibe consultas por Telegram mediante *long polling* (sin necesidad de dominio ni IP pública) y mantiene activo el indicador `typing` mientras el modelo local genera la respuesta en CPU.
2. **Lógica de decisión escrita a mano (`decision.py` + `router.py`):** clasifica cada consulta mediante pre-reglas deterministas y una llamada con salida JSON estructurada (`RouteDecision`), decide si consulta el RAG, ejecuta una herramienta de cálculo, combina ambos o responde directamente, y registra una traza completa en JSONL.
3. **Capa de conocimiento y cálculo determinista (`rag.py` + `tools/`):**
   - **RAG (`rag.py` + Qdrant):** recupera fragmentos verificables del corpus de la asignatura y estándares abiertos, conservando documento, sección y página.
   - **Herramientas propias (`availability.py`, `subnets.py`):** cálculos deterministas en Python puro validados con Pydantic y pruebas de casos límite.
4. **Generador de respuesta final (`generator.py` + Ollama):** ejecuta el modelo de pesos abiertos **`Qwen/Qwen2.5-3B-Instruct` ajustado con QLoRA** (cuantizado a `GGUF Q4_K_M`) para redactar la respuesta final con el formato, la estructura, el uso fiel de herramientas y las citas aprendidas.

---

## 2. Flujo de una consulta

```mermaid
flowchart TD
    U["Usuario en Telegram"] --> BOT["telegram_bot.py (long polling + typing c/4s)"]
    BOT --> DEC["decision.py: handle(question, history)"]

    DEC --> PRE["1. Pre-reglas deterministas (saludos, ayuda, pistas CIDR/SLA)"]
    PRE --> RTR["2. router.py (Gemini API: gemini-3.5-flash-lite, JSON validado Pydantic)"]

    RTR -->|"CONCEPTUAL"| RAG["3a. rag.py: embed (gemini-embedding-001) + Qdrant top-k y umbral"]
    RTR -->|"CALCULO"| TOOL["3b. tools/: availability.py o subnets.py (validación Pydantic)"]
    RTR -->|"MIXTA"| MIX["3c. RAG + Herramienta en secuencia"]
    RTR -->|"DIRECTA / FUERA_DE_ALCANCE"| DIR["3d. Sin contexto externo"]

    RAG --> GEN["4. generator.py -> Ollama (Qwen2.5-3B-Instruct QLoRA GGUF Q4_K_M)"]
    TOOL --> GEN
    MIX --> GEN
    DIR --> GEN

    GEN --> OUT["Respuesta estructurada con citas [Doc, sec./p.] o resultado exacto"]
    OUT --> BOT

    DEC -. "traza en CADA decisión/error" .-> LOG[("traces/conversations.jsonl")]
    RAG -. "fragmentos y scores" .-> LOG
    TOOL -. "args y ok/error" .-> LOG
```

---

## 3. Despliegue en VPS (Docker Compose)

```mermaid
flowchart LR
    subgraph VPS["VPS Linux (>=4 vCPU, 8 GB RAM, Docker Compose + UFW)"]
        AG["agent (Python 3.12, no-root, ~350 MB RAM)"]
        QD["qdrant (Rust vector DB, ~80 MB RAM)"]
        OL["ollama (Qwen2.5-3B-FT Q4_K_M, ~2.6 GB RAM)"]
        VOL1[("vol: qdrant_storage")]
        VOL2[("vol: ollama_models")]
        VOL3[("bind: ./traces")]
        AG <-->|"HTTP interno :6333"| QD
        AG <-->|"HTTP interno :11434"| OL
        QD --- VOL1
        OL --- VOL2
        AG --- VOL3
    end

    TG["Telegram Bot API (HTTPS outbound)"] <--> AG
    GM["Google Gemini API (router + embeddings)"] <--> AG
```

### Presupuesto de memoria estimado (VPS de 8 GB RAM)

| Componente | Consumo típico en RAM | Límite en Compose |
|---|---|---|
| Sistema operativo Linux + Docker daemon | ~0.6 GB | — |
| Contenedor `qdrant` (Rust) | ~0.08–0.15 GB | `512m` |
| Contenedor `agent` (Python 3.12 sin PyTorch) | ~0.25–0.35 GB | `1024m` |
| Contenedor `ollama` (`Qwen2.5-3B-Instruct Q4_K_M`, `num_ctx=2048`) | ~2.4–2.8 GB | `4608m` |
| **Total estimado** | **~3.4–3.9 GB** | **~4 GB de margen libre + 4 GB swap** |

---

## 4. División de modelos y justificación

En la Ruta 1 del enunciado se permite utilizar un modelo por API para la clasificación y lógica de decisión, reservando el modelo de pesos abiertos ajustado para la generación de las respuestas finales:

| Rol | Modelo / Motor | Ejecución | Justificación técnica |
|---|---|---|---|
| **Router (clasificación y extracción de argumentos JSON)** | `gemini-3.5-flash-lite` (`google-genai` Interactions API, `thinking_level="minimal"`) | API externa (HTTPS) | Entrega salida JSON restringida por esquema Pydantic en ~0.84 s (frente a >100 s de modelos con razonamiento profundo activo), evitando cargar un segundo LLM en CPU. |
| **Embeddings para RAG y control de fuga** | `gemini-embedding-001` (768 dimensiones) | API externa (HTTPS) | Excelente desempeño multilingüe (español + inglés de estándares NIST/IETF) con **0 MB de RAM** en el VPS, eliminando PyTorch del contenedor. |
| **Generador de respuesta final** | `Qwen/Qwen2.5-3B-Instruct` **ajustado con QLoRA** (`GGUF Q4_K_M`) | Local en VPS (Ollama CPU) | Pesos abiertos de 3B (dentro del rango 1B–4B), licencia Apache 2.0 y plantilla ChatML estable sin modo `<think>`. El fine-tuning incorpora la **forma** de la respuesta (formato, estructura, fidelidad a herramientas y citación), mientras el RAG aporta el contenido factual. |

### Alternativa de contingencia (Plan B)

El cliente `src/agent/generator.py` abstrae el proveedor mediante `GENERATOR_PROVIDER` (`ollama` u `openai_compat`). Si el VPS llegara a tener restricciones de CPU/RAM, basta con apuntar `OPENAI_COMPAT_BASE_URL` en `.env` a un endpoint externo con escalado a cero manteniendo intactos el agente, Qdrant y las herramientas en el VPS, reportando por separado la latencia de arranque en frío.
