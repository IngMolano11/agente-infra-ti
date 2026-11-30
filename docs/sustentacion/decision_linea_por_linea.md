# Guía de Sustentación Línea por Línea: Lógica de Decisión y Herramientas

Esta guía resume el **por qué** de cada bloque en `src/agent/decision.py`, `src/agent/router.py`, `src/agent/tools/availability.py` y `src/agent/tools/subnets.py` para poder explicarlos en la sustentación individual sin depender de abstracciones ocultas.

---

## 1. Recorrido de `src/agent/decision.py` (`AgentOrchestrator.handle`)

1. **Inicialización de contexto y cronómetro:** se crea un `conversation_id`, se anonimiza el `user_id` con SHA-256 (`hash_user_id`), se inicializa `LatencyBreakdown` y todas las variables de estado (`pre_rule`, `route_class`, `rag_chunks`, `tool_result`, `error_flag`).  
   *Por qué:* garantiza que el bloque `finally` siempre tenga datos válidos para escribir la traza JSONL aunque ocurra un fallo en cualquier etapa intermedia.
2. **Guardia de entrada vacía:** si `question.strip()` está vacío, responde inmediatamente con instrucciones de uso sin gastar latencia ni cuotas de API/CPU.
3. **Clasificación (`self.router.classify`):** delega en `router.py`, que ejecuta primero pre-reglas deterministas y luego Gemini `gemini-3.5-flash-lite` (`thinking_level="minimal"`, ~0.84 s) con esquema JSON restringido (`RouteDecision`). Se mide `router_ms`.
4. **Rama RAG (`CONCEPTUAL` o `MIXTA`):** invoca `self.rag.retrieve(rag_query)` sobre Qdrant usando embeddings `gemini-embedding-001`. Si ningún fragmento supera `RAG_SCORE_THRESHOLD`, marca `rag_no_evidence = True` (pero guarda `raw_rag_chunks` en la traza para poder diagnosticar por qué no superó el umbral).
5. **Rama Herramienta (`CALCULO` o `MIXTA`):** busca `tool_name` en el diccionario explícito `TOOLS` (`availability` o `subnets`) y ejecuta `tool.run(tool_args)`. Si falta algún argumento o un valor está fuera de rango, la herramienta devuelve `ToolResult(ok=False, error=...)` en lugar de lanzar excepciones.
6. **Etiquetado explícito de decisión (`_resolve_action_label`):** asigna una etiqueta auditable (`rag_with_citations`, `rag_no_evidence`, `tool_ok`, `tool_validation_error`, `mixed_...`, `fallback_rag_...`, `direct_response`, `out_of_scope_refusal`).
7. **Generación final (`self.generator.generate`):** empaqueta los bloques estándar (`[FRAGMENTOS_CORPUS]`, `[RESULTADO_HERRAMIENTA]`, `[SIN_EVIDENCIA_EN_CORPUS]` o `[MODO_RESPUESTA]`) mediante `build_generator_user_message` — la **misma función** usada al crear el dataset de entrenamiento — y llama al modelo 3B ajustado (`qwen2.5-3b-infra-ft`), admitiendo `model_override` para comparar contra el modelo base bajo las mismas entradas.
8. **Manejo de errores y `finally`:** cualquier excepción de red o timeout se captura para devolver un mensaje amable al usuario y marcar `error_flag=True` en la traza. El bloque `finally` calcula `total_ms` y llama a `self.tracer.write(trace)`.

---

## 2. Recorrido de `src/agent/router.py` (`QueryRouter.classify`)

- **`detect_pre_rule`:** evita llamadas innecesarias a Gemini cuando el usuario solo envía un saludo o "ayuda".
- **`extract_hints`:** detecta patrones CIDR, IPv4 o porcentajes SLA y los pasa como **pistas informativas**, no como reglas rígidas. *Por qué:* una pregunta como *"¿Qué dice el RFC 3021 sobre prefijos /31?"* contiene `/31` pero es `CONCEPTUAL`, no `CALCULO`.
- **Salida JSON estructurada (`interactions.create` + `response_format`):** obliga al clasificador a ajustarse al JSON Schema generado por `RouteDecision.model_json_schema()` y se valida luego con `RouteDecision.model_validate_json()`.
- **Reintento único + fallback conservador:** si falla el parseo o `confidence < 0.65`, reintenta una sola vez con una instrucción de desambiguación; si persiste, cae de forma segura a `CONCEPTUAL` (intenta RAG y, si no hay evidencia sobre el umbral, responde honestamente que no encontró información en el corpus).

---

## 3. Preguntas probables del jurado sobre este código

1. **¿Por qué no usaste `AgentExecutor` o `create_react_agent`?**  
   Porque esos bucles ocultan el ciclo de decisión detrás de prompts internos y tool loops opacos. Escribir `handle()` en ~110 líneas en Python puro permite auditar, probar con `pytest`, medir latencias por etapa y explicar cada rama línea por línea.
2. **¿Por qué las pre-reglas regex no deciden directamente `CALCULO`?**  
   Porque las expresiones regulares no distinguen intención semántica (ej. preguntar teoría sobre `/31` o `99.9%` vs pedir calcularlo). Usarlas como pistas + clasificación semántica con umbral de confianza reduce falsos positivos.
3. **¿Cómo evitas que el modelo 3B invente resultados cuando faltan datos de cálculo?**  
   Las herramientas devuelven `ToolResult(ok=False, error=...)` con códigos tipados (`MISSING_REQUIRED_FIELD`, `VALIDATION_ERROR`, `INVALID_NETWORK`, `INSUFFICIENT_ADDRESS_SPACE`), y el modelo 3B se entrenó explícitamente con ejemplos `ok=false` para reportar el error y pedir el dato faltante sin inventar cifras.
4. **¿Qué ocurre si falla Qdrant o Ollama durante una consulta?**  
   El bloque `except` en `handle()` captura la excepción, devuelve un mensaje controlado al usuario y el `finally` guarda igualmente la traza en `traces/conversations.jsonl` con `error_flag=true` y el detalle del error.
