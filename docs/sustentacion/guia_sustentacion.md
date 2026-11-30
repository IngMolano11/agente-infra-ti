# Guía Completa de Sustentación Individual (Ruta 1 — Hasta 20 puntos)

## 1. Pitch de 3 minutos (resumen ejecutivo)

> «Construí un agente de IA especializado en Infraestructura de TI bajo la **Ruta 1 (fine-tuning QLoRA)**, desplegado de forma permanente en un VPS con Docker Compose (Qdrant + Ollama + Bot Telegram).  
> El flujo completo está escrito a mano en `src/agent/decision.py` sin frameworks de agente prefabricados: una consulta llega por Telegram con *long polling*, pasa por pre-reglas deterministas y un clasificador JSON estructurado (`gemini-3.5-flash-lite`, ~0.84 s) validado con Pydantic que decide entre **RAG verificable** (24 fuentes: 5 PDFs, 5 diagramas y catálogo oficial de nuestra asignatura + 13 estándares abiertos NIST/IETF/USENIX/CNCF/INCIBE), **dos herramientas propias deterministas** (disponibilidad/SLA y subredes IPv4/CIDR/VLSM con 78 pruebas unitarias), una rama **mixta**, respuesta **directa** o **fuera de alcance**.  
> Finalmente, la respuesta la redacta **`Qwen2.5-3B-Instruct` ajustado con QLoRA** en Google Colab y cuantizado a `GGUF Q4_K_M` en CPU. El conocimiento factual proviene del RAG y las herramientas; el fine-tuning enseña la **forma**: estructura Markdown, citación exacta `[Documento, sección, p. X]` y reporte fiel de resultados y errores de validación. Todas las decisiones quedan registradas en trazas JSONL y evaluamos con separación estricta `HOLDOUT` y 0 % de fuga de datos.»

---

## 2. Explicación ampliada en 10 minutos (estructura recomendada)

1. **Problema y arquitectura (2 min):** mostrar el diagrama de `docs/arquitectura.md` y justificar por qué el router/embeddings usan Gemini API (0 MB RAM extra en un VPS de 8 GB) mientras el generador final corre localmente en Ollama con `Qwen2.5-3B-Instruct Q4_K_M`.
2. **Lógica de decisión línea por línea (3 min):** recorrer `handle()` en `src/agent/decision.py` y `classify()` en `src/agent/router.py` (pre-reglas, hints vs intención semántica, reintento único, fallback conservador, `finally` de trazas) y explicar la **decisión incorrecta real** detectada y corregida.
3. **RAG verificable y herramientas propias (2 min):** mostrar `corpus/SOURCES.md` (24 fuentes + SHA-256), `eval/results/recall_at_k.md` (`k=5` declarado) y casos límite (`/31` RFC 3021, `/32`, `100 %`, VLSM, errores `{ok: false}`).
4. **Fine-tuning QLoRA, separación de datos y comparación (2 min):** explicar LoRA/QLoRA, por qué el criterio se commiteó antes de medir (`2aa3723`), las 4 capas de `leakage_check.py`, la tabla Base vs Ajustado en 4 dimensiones y la latencia promedio medida en el VPS.
5. **Demostración en vivo en Telegram (1 min):** 1 consulta conceptual (con citas), 1 de cálculo válido, 1 de cálculo inválido y 1 fuera de alcance observando el indicador `typing` y la nueva línea en `traces/conversations.jsonl`.

---

## 3. Diferencias clave: Few-Shot Dinámico vs. Fine-Tuning (pregunta segura del jurado)

| Dimensión | Few-shot dinámico (Ruta 2) | Fine-tuning LoRA/QLoRA (Ruta 1) |
|---|---|---|
| **Pesos del modelo** | No cambian; solo cambia el prompt de entrada en cada petición. | El comportamiento queda incorporado en el adaptador de bajo rango (y fusionado al modelo base en GGUF). |
| **Contexto por petición** | Envía ejemplos resueltos en cada llamada -> consume más tokens de entrada, aumenta costo y latencia. | No envía ejemplos en cada consulta -> contexto más corto y menor costo por token en inferencia. |
| **Portabilidad** | El banco de ejemplos se reutiliza inmediatamente con cualquier modelo nuevo sin reentrenar. | El adaptador está atado a un modelo base específico (`Qwen2.5-3B-Instruct`); cambiar de modelo base exige reentrenar. |
| **Cuándo elegir cada uno** | Cuando los ejemplos cambian con frecuencia o se consumen modelos cerrados por API. | Cuando se busca formato/estilo muy consistente con modelos pequeños (1B–4B) autohospedados en CPU. |

---

## 4. ¿Qué es LoRA / QLoRA y por qué aporta FORMA y no conocimiento?

- **LoRA (Low-Rank Adaptation):** congela los pesos originales $W \in \mathbb{R}^{d \times k}$ del modelo base y entrena dos matrices pequeñas de bajo rango $A \in \mathbb{R}^{r \times k}$ y $B \in \mathbb{R}^{d \times r}$ ($r=16 \ll d$) tales que $W' = W + \frac{\alpha}{r} B A$. Reduce drásticamente los parámetros entrenables (~1–2 % del total).
- **QLoRA:** carga los pesos congelados del modelo base en 4 bits (`NF4`) con doble cuantización y entrena los adaptadores LoRA en precisión mixta (`fp16`/`bf16`), permitiendo ajustar un modelo 3B en una GPU T4 gratuita de 15 GB de VRAM.
- **Por qué aporta forma y no contenido:** ~160–200 ejemplos son suficientes para fijar patrones estructurales (encabezados, citas exactas `[Documento, sec./p.]`, fidelidad numérica a herramientas y rechazo ante falta de evidencia), pero insuficientes para memorizar hechos confiables; por eso el contenido verificable siempre viene del RAG y de las herramientas deterministas.

---

## 5. Guion de demostración en vivo y plan de contingencia

### Guion en Telegram (desde el móvil o cliente de escritorio)
1. **Conceptual (RAG):** *«¿Cuál es la ventaja de ABAC frente a RBAC según el material de seguridad?»* -> Mostrar citas `[Seguridad en Infraestructura de IT, ..., p. 9]`.
2. **Herramienta éxito:** *«Aplica VLSM a 192.168.40.0/24 para subredes de 60, 25 y 10 hosts.»* -> Mostrar cálculo exacto sin errores.
3. **Herramienta error (`ok=false`):** *«Calcula el downtime para un SLA de 112%.»* -> Mostrar rechazo limpio y solicitud del dato válido sin alucinar.
4. **Sin evidencia:** *«¿Qué establece el protocolo ficticio HyperMesh-9000?»* -> Mostrar respuesta honesta sin citas inventadas.
5. **Trazas en vivo (SSH en el VPS):** `tail -n 4 ~/infra-ti-agent/traces/conversations.jsonl | python3 -m json.tool`.

### Contingencias
- **Fallo de red o del VPS el día de la sustentación:** activar Plan B (endpoint externo con escalado a cero cambiando `GENERATOR_PROVIDER=openai_compat` en `.env`) y tener lista la grabación en video de respaldo de la demo real en el VPS.
- **Contingencia de evaluación (nota de `Reto_Infra.md`):** si por cualquier causa de fuerza mayor el modelo ajustado no estuviera en producción, entregar la evidencia completa del entrenamiento y comparación (califica en Ruta 2) junto con la preparación de un banco de ≥100 ejemplos organizado por clase.
