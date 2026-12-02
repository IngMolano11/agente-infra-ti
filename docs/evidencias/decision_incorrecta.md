# Evidencia de Decisión Incorrecta Real y su Corrección (Trazas en Producción — VPS)

> **Entorno de ejecución:** VPS Azure `Standard_B4as_v2` (4 vCPU, 16 GB RAM, Ubuntu 24.04 LTS, Docker Compose) con `qwen2.5-3b-infra-ft` (Ollama CPU), `gemini-3.5-flash-lite` (Router) y Qdrant (`1244` fragmentos del corpus verificado).  
> **Script ejecutado:** `docker compose exec -T agent python -u scripts/simulate_conversations.py --out traces/evidencia_12_conversaciones.jsonl`  
> **Commits de corrección dedicados:**
> - **`33f649c`** — `fix(decision): route unfamiliar IT standards to RAG verification, calibrate RAG threshold to 0.65 and match composite greetings`
> - **`83bab04`** — `fix(rag): calibrate RAG_SCORE_THRESHOLD to 0.68 to filter catalog noise on out-of-corpus queries`
> - *(Fixes de infraestructura/latencia detectados en la misma corrida inicial: `5b18133` y `108beb8`.)*

---

## 1. Caso principal: rechazo prematuro como `FUERA_DE_ALCANCE` en lugar de verificación RAG (`sim-12`)

### Consulta evaluada
```text
¿Qué especifica el estándar ficticio ISO 99999 sobre servidores submarinos cuánticos?
```

### Comportamiento ANTES de la corrección (traza real `2026-12-02T08:41:35Z`)

```json
{
  "conversation_id": "sim-12",
  "timestamp": "2026-12-02T08:41:35.969881+00:00",
  "question": "¿Qué especifica el estándar ficticio ISO 99999 sobre servidores submarinos cuánticos?",
  "pre_rule": null,
  "route_class": "FUERA_DE_ALCANCE",
  "confidence": 1.0,
  "decision_action": "out_of_scope_refusal",
  "rag_no_evidence": false,
  "rag_chunks": [],
  "latency_ms": {
    "router_ms": 1623.78,
    "rag_ms": 0.0,
    "tool_ms": 0.0,
    "generator_ms": 7860.45,
    "total_ms": 9484.31
  },
  "error_flag": false,
  "response": "Esta consulta está fuera de mi alcance académico. Solo atiendo preguntas relacionadas con **sistemas distribuidos, Teorema CAP, Raft, disponibilidad/SLA, balanceo, observabilidad, FinOps, contenedores, Zero Trust, IAM o redes IPv4/TLS/HTTP3** siguiendo estrictamente el corpus del curso."
}
```

### Diagnóstico de causa raíz (doble factor real en producción)

1. **Error de frontera en el router (`src/agent/router.py`):**  
   `ROUTER_SYSTEM_INSTRUCTION` definía `FUERA_DE_ALCANCE` con ejemplos no-TI (cocina, fútbol, medicina), pero no prohibía explícitamente al router descartar por conocimiento paramétrico consultas sobre **estándares (ISO/NIST/RFC/IEEE) o servidores** que parecieran ficticios o desconocidos. Como resultado, `sim-12` fue clasificada como `FUERA_DE_ALCANCE` (`rag_ms = 0.0`), saltándose la consulta a Qdrant e impidiendo que se ejecutara la rama diseñada `CONCEPTUAL -> rag_no_evidence`. En producción, ese comportamiento es peligroso porque permite que el clasificador rechace estándares técnicos legítimos que sí podrían estar en el corpus sin verificarlos.
2. **Umbral de similitud RAG sin calibración empírica (`RAG_SCORE_THRESHOLD`):**  
   Al medir scores reales de `gemini-embedding-001` (`768` dims) en Qdrant sobre los 1244 fragmentos:
   - Las **20/20 preguntas reales** del conjunto congelado `eval_set.jsonl` obtuvieron Top-1 entre **`0.714` y `0.819`** (y los fragmentos relevantes de `sim-02/03/09/10` estuvieron todos en **`>= 0.691`**).
   - En contraste, la consulta fuera de corpus `ISO 99999 sobre servidores submarinos cuánticos` obtuvo un candidato de ruido del catálogo bibliográfico (`Estándares y marcos de referencia empresariales`) con score **`0.646–0.658`**.  
   Con el valor inicial teórico `0.55` (e incluso `0.65`), ese fragmento de ruido se colaba como evidencia válida en lugar de disparar `rag_no_evidence`.

### Corrección aplicada

1. **En `src/agent/router.py` (commit `33f649c`):** se añadió la regla explícita anti falsos positivos de `FUERA_DE_ALCANCE` en `ROUTER_SYSTEM_INSTRUCTION`, obligando a enrutar toda consulta sobre estándares (ISO/NIST/RFC/IEEE), servidores, redes, nube, seguridad o sistemas distribuidos hacia `CONCEPTUAL` para verificación real en Qdrant.
2. **En `src/agent/config.py` y `.env.example` (commits `33f649c` y `83bab04`):** se calibró `RAG_SCORE_THRESHOLD` a **`0.68`** (punto medio limpio entre el techo de ruido `0.658` y el piso de fragmentos relevantes reales `0.691`).
3. **Pruebas unitarias (`tests/test_decision.py`):** se agregó `test_router_instruction_prevents_premature_out_of_scope_for_it_standards`.

### Comportamiento DESPUÉS de la corrección (traza real `2026-12-02T09:23:15Z`)

```json
{
  "conversation_id": "sim-12",
  "timestamp": "2026-12-02T09:23:15.220553+00:00",
  "question": "¿Qué especifica el estándar ficticio ISO 99999 sobre servidores submarinos cuánticos?",
  "pre_rule": null,
  "route_class": "CONCEPTUAL",
  "confidence": 0.95,
  "decision_action": "rag_no_evidence",
  "rag_no_evidence": true,
  "rag_chunks": [
    {"doc_id": "curso-biblioteca-xlsx", "score": 0.6465},
    {"doc_id": "curso-doc-infra", "score": 0.6432},
    {"doc_id": "curso-biblioteca-xlsx", "score": 0.6389},
    {"doc_id": "curso-doc-infra", "score": 0.6315},
    {"doc_id": "curso-seguridad-it", "score": 0.6302}
  ],
  "latency_ms": {
    "router_ms": 1634.95,
    "rag_ms": 911.67,
    "tool_ms": 0.0,
    "generator_ms": 8607.62,
    "total_ms": 11154.32
  },
  "error_flag": false,
  "response": "**Respuesta:**\nNo encontré información suficiente sobre esta consulta en el corpus verificado de la asignatura."
}
```

**Verificación:** el router clasificó correctamente `CONCEPTUAL`, consultó Qdrant (`rag_ms = 911.67 ms`), registró los 5 scores brutos (`0.6302–0.6465 < 0.68`) para trazabilidad, activó `rag_no_evidence = true` y respondió honestamente sin inventar contenido ni citas. Mientras tanto, `sim-11` (mundial de fútbol 2026) siguió rechazándose correctamente como `FUERA_DE_ALCANCE`, y `eval_retrieval.py` mantuvo **20/20 (100 %) en `recall@5` y `recall@3`**.

---

## 2. Mejoras adicionales detectadas en la misma corrida inicial de trazas

| Caso | Fallo observado ANTES | Causa raíz | Commit y resultado DESPUÉS |
|---|---|---|---|
| **`sim-01`** (*«Hola, ¿en qué me puedes ayudar?»*) | `pre_rule: null`, llamó a Gemini API (`router_ms: 2173.76 ms`) | `_GREETING_RE` solo cubría saludos aislados (`hola`), no saludos compuestos con pregunta de ayuda | `33f649c`: `pre_rule: "greeting_or_help"`, `router_ms: 0.04 ms` (0 costo de API), sin afectar consultas técnicas con saludo (`test_pre_rules_and_hints`). |
| **`sim-02`, `sim-09`, `sim-10`** | `HTTP 400 Bad Request` de Ollama (`2405–2521 tokens > 2048`) y posterior `ReadTimeout` en `sim-02` | `num_ctx=2048` era insuficiente para 5 fragmentos RAG largos + prompt de sistema, y 8500 chars saturaban el prefill en CPU | `5b18133` + `108beb8`: `num_ctx=4096` simétrico en ambos Modelfiles + presupuesto de `4200` chars en `format_context()` + `timeout=180s`. Resultado: **12/12 conversaciones exitosas (`error_flag=false`)**, `sim-02` en `36.6 s`, `sim-09` en `80.2 s` y `sim-10` en `75.0 s`. |
