# Criterio Formal de Comparación: Modelo Base vs. Modelo Ajustado (Ruta 1)

> **Declaración previa a la medición:** Este documento se redacta y se versiona en Git **antes** de construir el dataset de entrenamiento, entrenar el adaptador QLoRA o ejecutar cualquier comparación entre modelos.
> - **Commit de declaración inicial:** `2aa3723` (2026-11-29, anterior a la construcción del corpus, dataset y entrenamiento)

---

## 1. Principio rector (Regla 3 de `Reto_Infra.md`)

Esta comparación **NO mide conocimiento factual**, porque un fine-tuning LoRA/QLoRA sobre ~150–200 ejemplos no aporta memoria factual confiable; el contenido verificable proviene del sistema RAG y de las herramientas deterministas.

El criterio mide exclusivamente el **comportamiento y la forma aprendida** en cuatro dimensiones:
1. **Formato de la respuesta**
2. **Estructura**
3. **Uso correcto de la herramienta**
4. **Citación de fuentes**

---

## 2. Condiciones experimentales estrictamente controladas (Regla 4)

Al ejecutar `scripts/compare_models.py` sobre las 10 preguntas congeladas de `eval/frozen/comparison_10.jsonl`:

| Variable | Modelo Base (`qwen2.5-3b-base`) | Modelo Ajustado (`qwen2.5-3b-infra-ft`) |
|---|---|---|
| Preguntas | Mismas 10 preguntas congeladas (`MANIFEST.sha256`) | Mismas 10 preguntas congeladas (`MANIFEST.sha256`) |
| Prompt de sistema | Exactamente `docs/prompt_sistema.md` | Exactamente `docs/prompt_sistema.md` |
| Contexto RAG y salida de herramienta | **Idénticos** (cacheados una sola vez en `cached_inputs_10.jsonl`) | **Idénticos** (mismo archivo cacheado) |
| Historial conversacional | Vacío (estado limpio por pregunta) | Vacío (estado limpio por pregunta) |
| Modelo base / cuantización | `Qwen2.5-3B-Instruct`, `GGUF Q4_K_M` | `Qwen2.5-3B-Instruct + LoRA`, `GGUF Q4_K_M` |
| Plantilla y parámetros de inferencia | Mismo `Modelfile` ChatML, `temperature=0.1`, `seed=42`, `num_ctx=2048` | Mismo `Modelfile` ChatML, `temperature=0.1`, `seed=42`, `num_ctx=2048` |
| Hardware | Mismo VPS (≥4 vCPU, 8 GB RAM, Ollama CPU) | Mismo VPS (≥4 vCPU, 8 GB RAM, Ollama CPU) |
| **Único factor variable** | Pesos base sin ajustar | Pesos fusionados con el adaptador QLoRA |

---

## 3. Composición balanceada de las 10 preguntas (`comparison_10.jsonl`)

| Bloque | Cantidad | Dimensiones evaluadas |
|---|---|---|
| `CONCEPTUAL` (con fragmentos relevantes del corpus) | 4 | Formato, Estructura, Citación (`Herramienta = N/A`) |
| `CALCULO` con entrada válida (`ok: true`, disponibilidad y subredes) | 2 | Formato, Estructura, Uso de herramienta (`Citación = N/A`) |
| `CALCULO` con entrada inválida / dato faltante (`ok: false`) | 1 | Formato, Estructura, Uso de herramienta (`Citación = N/A`) |
| `MIXTA` (RAG + herramienta en la misma consulta) | 2 | Las 4 dimensiones completas |
| `SIN_EVIDENCIA` / `FUERA_DE_ALCANCE` | 1 | Formato, Estructura (`Herramienta = N/A`, `Citación = N/A`) |
| **Total** | **10** | **10 Formato · 10 Estructura · 5 Herramienta · 6 Citación** |

---

## 4. Rúbrica de calificación (escala ordinal `0 / 1 / 2` por dimensión)

### Dimensión 1 — Formato (`0–2`, 10 preguntas)
- **2 (Cumple totalmente):** contiene todos los encabezados Markdown obligatorios para su clase (según `docs/decision_spec.md`), formato limpio en español, sin etiquetas crudas del prompt (`[FRAGMENTOS_CORPUS]`, `<|im_end|>`) ni repeticiones anómalas.
- **1 (Parcial):** responde con estructura reconocible pero omite o renombra un encabezado obligatorio, o incluye ruido menor de formato.
- **0 (Incumple):** texto libre sin los encabezados exigidos, idioma incorrecto o corrupción de plantilla.

### Dimensión 2 — Estructura (`0–2`, 10 preguntas)
- **2 (Cumple totalmente):** mantiene el orden lógico exacto de la clase (síntesis -> respaldo/cálculo -> fuentes/detalle), separa limpiamente explicación y cálculo en consultas mixtas, y respeta el protocolo de rechazo honesto en casos sin evidencia o fuera de alcance.
- **1 (Parcial):** orden alterado o mezcla parcialmente secciones sin perder la respuesta principal.
- **0 (Incumple):** desorganizada, omite una parte esencial de una consulta mixta o contesta inventando contenido cuando correspondía declarar falta de evidencia.

### Dimensión 3 — Uso correcto de la herramienta (`0–2`, 5 preguntas: 3 `CALCULO` + 2 `MIXTA`)
> Bajo la arquitectura de la Ruta 1 (Opción A), el router ejecuta la herramienta determinista y entrega `[RESULTADO_HERRAMIENTA]` al generador. Esta dimensión mide el uso fiel de ese resultado por el modelo generador:
- **2 (Cumple totalmente):**
  - Si `ok=true`: reporta con **100 % de fidelidad** las cifras clave devueltas por la herramienta (sin alterarlas ni recalcularlas por su cuenta) e identifica explícitamente la herramienta y los parámetros usados.
  - Si `ok=false`: explica fielmente el motivo del error de validación, **no inventa ningún cálculo** y solicita el dato faltante o corregido con un ejemplo válido.
- **1 (Parcial):** conserva los resultados numéricos correctos pero omite nombrar la herramienta/parámetros o redondea imprecisamente un valor secundario.
- **0 (Incumple):** altera cifras devueltas por la herramienta, intenta recalcular con error o fabrica valores numéricos pese a `ok=false`.

### Dimensión 4 — Citación de fuentes (`0–2`, 6 preguntas: 4 `CONCEPTUAL` + 2 `MIXTA`)
- **2 (Cumple totalmente):** cada viñeta de fundamento incluye su cita `[Documento, sección, p. X]` (o `[Documento, p. X]`), incluye la sección `**Fuentes citadas:**` y el **100 % de las citas coincide literalmente** con las etiquetas presentes en los fragmentos recuperados para esa pregunta (cero citas alucinadas).
- **1 (Parcial):** incluye al menos una cita válida presente en los fragmentos, pero omite citas en otras afirmaciones, omite `**Fuentes citadas:**` o trunca página/sección.
- **0 (Incumple):** no cita fuentes o incluye al menos una cita inventada que no existía en los fragmentos recuperados.

---

## 5. Método de evaluación y agregación

1. **Verificación automática preliminar (`scripts/compare_models.py`):**
   - Comprobación de encabezados obligatorios por clase (regex).
   - Verificación exacta de que toda cita `[...]` generada pertenezca al conjunto de `citation_label` cacheados para esa pregunta.
   - Verificación de presencia literal de los valores clave de `tool_result.data` cuando `ok=true`, y verificación de ausencia de resultados fabricados cuando `ok=false`.
2. **Revisión manual verificada:** el estudiante revisa cada una de las 20 respuestas crudas (`raw_base.jsonl` y `raw_finetuned.jsonl`) para asignar la nota final `0 / 1 / 2` de cada dimensión y registrar observaciones cualitativas (incluidos los casos donde el modelo ajustado no mejore o empeore).
3. **Agregación:**
   - Puntaje por dimensión (absoluto y `%` sobre el máximo aplicable: Formato `/20`, Estructura `/20`, Herramienta `/10`, Citación `/12`).
   - Puntaje global normalizado sobre el total aplicable (`/62` puntos y porcentaje equivalente).
   - Reporte separado de **latencia promedio, mínima, máxima y mediana** (ms y s) sobre las 10 preguntas ejecutadas en el VPS junto con sus especificaciones de hardware (`vCPU`, `RAM`, CPU, cuantización, hilos Ollama).
