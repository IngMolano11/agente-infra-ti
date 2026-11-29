# Actividad opcional individual: agente de IA para Infraestructura de TI

> **Incentivo:** el estudiante que entregue y sustente satisfactoriamente esta actividad podrá reemplazar puntos del parcial: **hasta 20 puntos en la Ruta 1** y **hasta 10 puntos en la Ruta 2**. La actividad y su sustentación técnica son **individuales**.

## Descripción general

El estudiante construye un agente especializado en los temas de la asignatura. El agente:

- Responde preguntas consultando un corpus de documentos verificables mediante **recuperación aumentada por generación (RAG)**.
- Ejecuta **al menos una herramienta de cálculo propia**.
- Decide en cada consulta si recupera documentos, ejecuta la herramienta o responde directamente.

El estudiante escribe esa lógica de decisión y debe poder explicarla **línea por línea** en la sustentación.

---

## Componentes obligatorios (ambas rutas)

| Componente | Requisitos |
|---|---|
| **Sistema RAG** | Corpus propio de documentos técnicos y académicos verificables. Toda respuesta basada en el corpus indica el documento y la sección o página de origen. Las respuestas de contenido se construyen sobre los fragmentos recuperados, no sobre el conocimiento paramétrico del modelo. |
| **Herramienta propia** | Al menos una herramienta relacionada con la asignatura (p. ej., calculadora de disponibilidad y SLA, calculadora de subredes IPv4 o estimador de capacidad de infraestructura). Valida sus entradas y maneja los casos límite. |
| **Lógica de decisión** | El agente clasifica la pregunta y, según su tipo, consulta el corpus, ejecuta la herramienta o responde directamente. Cada decisión queda registrada en trazas. |
| **Canal de mensajería** | Telegram o Slack, mediante sus API oficiales. Se recomienda Telegram con *long polling*, que no requiere dominio, IP pública ni certificado. Con Slack se usa Socket Mode o una URL pública con HTTPS. |
| **Despliegue** | En un VPS accesible de forma permanente, distinto del equipo del estudiante, con Docker y Docker Compose, y en funcionamiento el día de la sustentación. |

---

## Reglas de evaluación (ambas rutas)

1. **Tamaño del conjunto de ejemplos.** El dataset de entrenamiento (Ruta 1) y el banco de ejemplos (Ruta 2) tienen al menos **100 entradas**.

2. **Separación entre entrenamiento y evaluación.** Ninguna pregunta del conjunto de evaluación ni de las diez preguntas de comparación aparece, literalmente ni reformulada, en el dataset o en el banco de ejemplos.
   - Esa coincidencia constituye **fuga de datos** e invalida la comparación, porque mide memorización y no generalización.
   - El README declara el procedimiento usado para garantizar la separación.

3. **Criterio de comparación.** La comparación entre las dos versiones del agente mide:
   - el formato de la respuesta,
   - su estructura,
   - el uso correcto de la herramienta,
   - la citación de fuentes.

   **No** mide conocimiento factual: ni un fine-tuning con un dataset de este tamaño ni el few-shot dinámico aportan conocimiento confiable, y esa función la cumple el corpus del RAG. El criterio se declara **por escrito antes de medir**.

4. **Condiciones de la comparación.** Las dos versiones reciben las mismas preguntas, el mismo prompt de sistema y los mismos fragmentos recuperados. Solo varía el elemento evaluado.

---

## Ruta 1: modelo ajustado mediante fine-tuning (hasta 20 puntos)

El estudiante ajusta un modelo de pesos abiertos con **LoRA o QLoRA**, y el agente genera sus respuestas finales con ese modelo. El ajuste entrena un adaptador de bajo rango a partir de ejemplos; el comportamiento aprendido queda incorporado al modelo y no se envía en cada consulta.

### Modelo y entrenamiento

- El modelo base tiene entre **1 000 y 4 000 millones de parámetros (1B–4B)**. Cuantizado, un modelo de ese tamaño puede ejecutarse en un VPS sin GPU. Usar un modelo menor no penaliza: se califica el proceso completo, no el tamaño.
- El entrenamiento puede hacerse en Google Colab, Kaggle o una GPU alquilada.
- El adaptador puede fusionarse con el modelo base y convertirse a un formato de inferencia en CPU (p. ej., GGUF para llama.cpp u Ollama).

### Servicio y arquitectura

- El modelo ajustado se sirve según el componente *Despliegue* y genera las respuestas finales del agente.
- La clasificación de preguntas y la lógica de decisión pueden usar un modelo accedido por API, y el modelo ajustado redacta la respuesta final. La documentación indica la función de cada modelo y la justificación.
- Un modelo de este tamaño tiene poco conocimiento paramétrico. Por eso redacta a partir de los fragmentos recuperados: **el fine-tuning aporta la forma de la respuesta, no su contenido**.

### Infraestructura

- El VPS tiene **al menos 4 vCPU y 8 GB de RAM**; uno de 1–2 GB no aloja a la vez el modelo, la base vectorial y el agente.
- En CPU, el tiempo por respuesta puede ser de decenas de segundos. El bot indica al usuario que la respuesta está en proceso (p. ej., con la acción *typing* de Telegram).
- **Alternativa de servicio:** si el VPS no sostiene el modelo, este puede servirse desde un endpoint externo con escalado a cero. El agente, el RAG y la herramienta permanecen en el VPS, y el endpoint está activo durante la sustentación.

### Comparación y latencia

- **Comparación:** las mismas diez preguntas se responden con el modelo base y con el modelo ajustado, según el criterio declarado.
- **Latencia:** se reporta la latencia promedio sobre las diez preguntas de comparación y las características del VPS. Si se usa un endpoint con escalado a cero, se reporta aparte la latencia de arranque en frío.

> **Nota:** si el estudiante entrena el modelo pero no lo pone en producción, entrega la evidencia del entrenamiento y la comparación, y se califica en la **Ruta 2**.

---

## Ruta 2: few-shot dinámico (hasta 10 puntos)

El estudiante implementa few-shot dinámico, una forma de aprendizaje en contexto. En cada consulta, el agente selecciona ejemplos resueltos e instrucciones especializadas y los incluye en el prompt. Los ejemplos varían según la pregunta. Los pesos del modelo no cambian; cambia la entrada de cada petición.

- El banco de ejemplos es **propio**, está **versionado en el repositorio** y se organiza **por tipo de pregunta**.
- La selección de ejemplos se hace **clasificando el tipo de pregunta**, y ese es el criterio activo por defecto.
  - La selección por similitud vectorial (p. ej., `SemanticSimilarityExampleSelector` de LangChain) es una técnica válida, pero aquí no sustituye a la clasificación: la clasificación exige una lógica explícita y explicable, distinta de la recuperación del RAG.
  - El estudiante puede implementar también la selección por similitud y comparar ambos criterios, lo cual **suma puntos**.
- Un prompt fijo, aunque sea extenso, **no** es few-shot dinámico y no se acepta.
- **Comparación:** las mismas diez preguntas se responden con el banco de ejemplos activo y sin él, según el criterio declarado.

### Diferencias que se explican en la sustentación

| | Few-shot dinámico | Fine-tuning |
|---|---|---|
| **Pesos del modelo** | No cambian | El comportamiento queda incorporado a los pesos o al adaptador |
| **Contexto por petición** | Cada petición consume tokens adicionales, lo que aumenta costo y latencia | No requiere enviar ejemplos en cada petición |
| **Portabilidad** | El banco puede reutilizarse con otro modelo sin reentrenar | Atado al modelo base; un cambio de modelo exige reentrenar |

---

## Herramientas permitidas

- Python, Node.js u otro lenguaje de programación.
- **LangChain o LangGraph** como librerías de orquestación, siempre que el ciclo de decisión del agente lo escriba el estudiante y no provenga de una función prefabricada.
- **Entrenamiento:** Hugging Face Transformers, PEFT, TRL, bitsandbytes o Unsloth.
- **Servidores de inferencia:** llama.cpp, Ollama u otro.
- **Bases vectoriales:** Chroma, FAISS, Qdrant, PostgreSQL con pgvector u otra alternativa justificada.
- **Mensajería:** Telegram Bot API o Slack API.
- Modelos y embeddings consumidos por API de pago por uso.
- **LiteLLM**, únicamente como gateway de acceso cuando se use más de un modelo.
- **Plataformas de entrenamiento:** Google Colab, Kaggle, Azure, AWS u otros proveedores.

---

## Restricciones

- **No** se permiten OpenClaw, Hermes ni plataformas equivalentes que entreguen resuelto el runtime del agente (sesiones, memoria, herramientas y conectores de canal).
- **No** se acepta una solución basada únicamente en:
  - un GPT personalizado,
  - un chatbot configurado desde una interfaz,
  - un prompt extenso,
  - un flujo no-code,
  - o una plataforma que construya y despliegue el agente,

  sin que el estudiante implemente y explique su arquitectura, su RAG, su fine-tuning o few-shot dinámico y su lógica de decisión.
- **No** se publican tokens, llaves de API ni credenciales en el repositorio. Los secretos van en un archivo `.env` excluido del control de versiones; el repositorio incluye un `.env.example`.

---

## Entregables

### Comunes a ambas rutas

- [ ] Repositorio de código con `.env.example` y sin secretos.
- [ ] README reproducible, con los pasos para levantar el proyecto y la declaración de separación entre datos de entrenamiento y de evaluación.
- [ ] Diagrama de arquitectura.
- [ ] Corpus del RAG y lista de fuentes.
- [ ] Conjunto de evaluación de **15 a 20 preguntas**, con la respuesta esperada y el documento fuente de cada una, y una tabla con el número de preguntas en que el fragmento correcto apareció entre los *k* primeros recuperados (*k* declarado).
- [ ] Trazas de **al menos 10 conversaciones** que muestren la decisión del agente, incluida una con una decisión incorrecta y su corrección.
- [ ] Criterio de comparación declarado por escrito y tabla de resultados de las diez preguntas.
- [ ] Evidencia del uso del RAG y de la herramienta propia.
- [ ] Evidencia de la integración con Telegram o Slack.
- [ ] Evidencia del despliegue en el VPS.
- [ ] Sustentación técnica individual.

### Específicos de la Ruta 1

- [ ] Dataset de entrenamiento (mínimo 100 ejemplos).
- [ ] Evidencia del fine-tuning.
- [ ] Comparación entre modelo base y modelo ajustado.
- [ ] Reporte de latencia con las características del VPS.

### Específicos de la Ruta 2

- [ ] Banco de ejemplos (mínimo 100 entradas) con su criterio de clasificación.
- [ ] Comparación con y sin ejemplos.
