# Especificación de la Lógica de Decisión y Contratos del Agente

Este documento define el comportamiento del ciclo de decisión **antes de implementarlo** en `src/agent/decision.py` y `src/agent/router.py`, sin frameworks prefabricados (`AgentExecutor`, `create_react_agent`, OpenClaw, etc.).

---

## 1. Clases de consulta (`QueryClass`)

| Clase | Cuándo aplica | Acción del agente |
|---|---|---|
| `CONCEPTUAL` | Pregunta teórica, normativa o arquitectónica sobre Infraestructura de TI (sistemas distribuidos, CAP, Raft, SLA/SLO, balanceo, observabilidad, FinOps, redes/TLS/HTTP3, seguridad, contenedores, continuidad). | Consulta RAG en Qdrant (`top-k`, umbral de relevancia) -> Generador redacta con citas `[Documento, sec./p.]` o declara falta de evidencia. |
| `CALCULO` | Solicitud de cálculo numérico de disponibilidad/SLA (serie, paralelo, N réplicas, nueves, downtime permitido o conversión inversa) o de subredes IPv4/CIDR/VLSM. | Ejecuta la herramienta determinista seleccionada (`availability` o `subnets`) con los argumentos extraídos -> Generador reporta los resultados exactos o el error de validación. |
| `MIXTA` | Combina una explicación teórica/arquitectónica respaldada por el corpus y un cálculo concreto con alguna de las dos herramientas. | Ejecuta RAG + herramienta en secuencia y entrega ambos bloques etiquetados al generador. |
| `DIRECTA` | Saludos, agradecimientos, preguntas sobre qué sabe hacer el bot o cómo formular consultas. | Sin RAG ni herramienta -> Generador responde brevemente indicando capacidades y ejemplos. |
| `FUERA_DE_ALCANCE` | Temas ajenos a Infraestructura de TI (recetas, deportes, historia, farándula, programación sin relación con infraestructura, etc.). | Sin RAG ni herramienta -> Generador rechaza cortésmente y recuerda su ámbito académico. |

---

## 2. Flujo paso a paso de `handle(question, history)`

1. **Normalización y validación de entrada:** limpia espacios; si la pregunta está vacía, devuelve mensaje de ayuda y registra traza.
2. **Pre-reglas deterministas (`router.py`):**
   - **Atajo seguro de cortesía/ayuda:** saludos puros (`hola`, `buenos días`, `gracias`, `qué puedes hacer`) se clasifican como `DIRECTA` (`confidence=1.0`, `pre_rule="greeting_or_help"`) sin llamada externa.
   - **Detector de señales (`extract_hints`):** expresiones regulares explícitas detectan menciones de CIDR/IPv4 (`\d+\.\d+\.\d+\.\d+/\d+`, `VLSM`, `subred`, `máscara`) y señales de SLA/disponibilidad (`99\.\d+%`, `downtime`, `nueves`, `serie`, `paralelo`, `réplicas`). Estas pistas **no reemplazan** la clasificación semántica (una pregunta teórica puede mencionar "99.9%" sin pedir cálculo), pero se pasan al clasificador y quedan registradas en la traza.
3. **Clasificación con Gemini (`router.py`):**
   - Llama a `client.interactions.create(model="gemini-3.5-flash-lite", store=False, generation_config={"temperature": 0.0, "thinking_level": "minimal"}, response_format=...)` con el esquema JSON de `RouteDecision`.
   - **Política ante JSON inválido o baja confianza (`confidence < 0.65`):** reintenta **una sola vez** con instrucciones explícitas de desambiguación (temperatura `0.0`).
   - **Decisión por defecto documentada:** si el segundo intento vuelve a fallar o mantiene confianza `< 0.65`, aplica fallback conservador a `CONCEPTUAL` (`decision_action="fallback_rag_low_confidence"`) para intentar respaldar la respuesta con el corpus y, si el score RAG tampoco supera el umbral, informar honestamente la falta de evidencia.
4. **Ejecución de la rama seleccionada:**
   - **Rama `CONCEPTUAL`:** llama a `rag.retrieve(query, k=RAG_TOP_K)`. Filtra los fragmentos con `score >= RAG_SCORE_THRESHOLD` (valor inicial `0.55`, calibrable en Fase 5). Si no queda ningún fragmento sobre el umbral, marca `rag_no_evidence=True` y entrega un bloque explícito `[SIN_EVIDENCIA_EN_CORPUS]` al generador.
   - **Rama `CALCULO`:** valida que `tool_name` exista en `TOOLS`. Ejecuta `TOOLS[tool_name].run(tool_args)`. Si `tool_name` es nulo o faltan argumentos obligatorios, la herramienta devuelve `{ok: false, error: {code, message}}` sin lanzar excepciones no controladas.
   - **Rama `MIXTA`:** ejecuta tanto `rag.retrieve(...)` como `TOOLS[tool_name].run(tool_args)` y envía ambos bloques (`[FRAGMENTOS_CORPUS]` y `[RESULTADO_HERRAMIENTA]`) al generador.
   - **Rama `DIRECTA` / `FUERA_DE_ALCANCE`:** construye el bloque `[MODO_RESPUESTA]` correspondiente sin contexto externo.
5. **Generación final con el modelo ajustado (`generator.py`):**
   - Envía el prompt de sistema único (`docs/prompt_sistema.md`) y el mensaje de usuario estructurado (bloques de contexto + pregunta) al generador (`qwen2.5-3b-infra-ft` en producción, o `qwen2.5-3b-base` en la comparación controlada de Fase 10).
6. **Registro obligatorio de traza (`tracing.py`):**
   - En un bloque `finally`, persiste un objeto `TraceEvent` como una línea JSON en `traces/conversations.jsonl`, incluyendo desglose de latencias (`router_ms`, `rag_ms`, `tool_ms`, `generator_ms`, `total_ms`) y cualquier bandera de error.

---

## 3. Contratos de las herramientas propias

Todas las herramientas exponen `name`, `description`, `args_schema` (Pydantic / JSON Schema) y `run(args: dict) -> ToolResult`.

### 3.1 `availability` (`src/agent/tools/availability.py`)
- Operaciones:
  - `sla_downtime`: `{"operation": "sla_downtime", "availability_pct": float}`
  - `required_availability`: `{"operation": "required_availability", "downtime_value": float, "downtime_unit": "seconds"|"minutes"|"hours", "period": "day"|"month"|"year"}`
  - `series`: `{"operation": "series", "availabilities_pct": list[float]}`
  - `parallel`: `{"operation": "parallel", "availabilities_pct": list[float]}`
  - `replicas`: `{"operation": "replicas", "availability_pct": float, "replicas": int}`
- Errores estructurados: `INVALID_OPERATION`, `VALIDATION_ERROR`, `OUT_OF_RANGE`, `MISSING_REQUIRED_FIELD`.

### 3.2 `subnets` (`src/agent/tools/subnets.py`)
- Operaciones:
  - `inspect`: `{"operation": "inspect", "network": "192.168.10.0/24"}` o `{"operation": "inspect", "ip": "192.168.10.5", "netmask": "255.255.255.0"}`
  - `split_count`: `{"operation": "split_count", "network": "10.0.0.0/24", "num_subnets": 4}`
  - `vlsm`: `{"operation": "vlsm", "network": "192.168.1.0/24", "host_requirements": [100, 50, 12, 2]}`
- Errores estructurados: `INVALID_OPERATION`, `INVALID_NETWORK`, `INSUFFICIENT_ADDRESS_SPACE`, `VALIDATION_ERROR`, `MISSING_REQUIRED_FIELD`.

---

## 4. Formato exacto esperado de la respuesta final

Este formato es el comportamiento objetivo del **fine-tuning** (Ruta 1):

### Caso A — Consulta `CONCEPTUAL` (con fragmentos relevantes)
```markdown
**Respuesta:**
<Síntesis clara y directa en 2–4 líneas basada exclusivamente en los fragmentos.>

**Fundamento del corpus:**
- <Idea técnica 1 basada en un fragmento.> [Documento, sección, p. X]
- <Idea técnica 2 basada en un fragmento.> [Documento, sección, p. Y]

**Fuentes citadas:**
- [Documento, sección, p. X]
- [Documento, sección, p. Y]
```

### Caso B — Consulta `CALCULO` con éxito (`ok: true`)
```markdown
**Resultado del cálculo:**
- <Métrica principal 1 con el valor exacto devuelto por la herramienta>
- <Métrica principal 2 con el valor exacto devuelto por la herramienta>

**Detalle técnico:**
- **Herramienta:** `<nombre_herramienta>` (`<operación>`)
- **Parámetros:** <parámetros de entrada exactos>
- **Interpretación:** <1–2 líneas explicando el resultado sin alterar ni recalcular cifras>
```

### Caso C — Consulta `CALCULO` con error o datos faltantes (`ok: false`)
```markdown
**No se pudo completar el cálculo:**
- **Herramienta:** `<nombre_herramienta>`
- **Motivo:** <mensaje de error exacto de validación devuelto por la herramienta>

**Dato requerido:**
<Indica claramente qué dato falta o debe corregirse y da un ejemplo válido. Nunca inventes un resultado numérico.>
```

### Caso D — Consulta `MIXTA` (RAG + herramienta)
Combina en orden:
1. `**Respuesta:**` (síntesis integrada)
2. `**Fundamento del corpus:**` (viñetas con `[Documento, sección, p. X]`)
3. `**Resultado del cálculo:**` (valores exactos + herramienta y parámetros)
4. `**Fuentes citadas:**` (lista de citas del corpus)

### Caso E — Sin evidencia suficiente en el corpus (`rag_no_evidence: true`)
```markdown
**Respuesta:**
No encontré información suficiente sobre esta consulta en el corpus verificado de la asignatura.

**Sugerencia:**
Puedes reformular la pregunta enfocándola en los temas cubiertos (sistemas distribuidos, disponibilidad/SLA, balanceo, observabilidad, FinOps, redes IPv4/TLS/HTTP3, contenedores/cloud o seguridad en infraestructura de TI).
```

### Caso F — `DIRECTA` o `FUERA_DE_ALCANCE`
- **`DIRECTA`:** saludo breve y lista en viñetas de las capacidades (consultas con citas sobre el corpus, cálculo de disponibilidad/SLA y cálculo de subredes IPv4/CIDR/VLSM).
- **`FUERA_DE_ALCANCE`:** indica cortésmente en 2–3 líneas que el agente solo atiende consultas de Infraestructura de TI y ofrece un ejemplo de pregunta válida.

---

## 5. Esquema de la traza JSONL (`traces/conversations.jsonl`)

Cada línea es un JSON independiente con el esquema `TraceEvent` (`src/agent/schemas.py`):
`timestamp`, `conversation_id`, `user_id_hash`, `question`, `pre_rule`, `hints`, `route_class`, `confidence`, `router_retried`, `decision_action`, `rag_chunks`, `rag_no_evidence`, `tool_call`, `generator_model`, `latency_ms`, `response`, `error_flag`, `error_detail`.
