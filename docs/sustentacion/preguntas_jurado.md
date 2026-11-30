# Banco de Preguntas del Jurado (>=42 Preguntas y Respuestas Técnicas)

## A. Lógica de decisión y arquitectura (1–12)

1. **¿Por qué no usaste `AgentExecutor` ni `create_react_agent`?**  
   Porque el reto exige escribir y explicar línea por línea el ciclo de decisión. En `src/agent/decision.py` cada rama (`CONCEPTUAL`, `CALCULO`, `MIXTA`, `DIRECTA`, `FUERA_DE_ALCANCE`) es explícita, auditable, medible en latencia y verificable con `pytest`.
2. **¿Por qué usas dos modelos (Gemini para el router y Qwen2.5-3B para responder)?**  
   La Ruta 1 permite API para clasificación/decisión y exige el modelo ajustado para redactar la respuesta final. Usar `gemini-3.5-flash-lite` (`thinking_level="minimal"`) con JSON Schema garantiza enrutamiento rápido (~0.84 s) y estructurado sin consumir RAM adicional en el VPS.
3. **¿Cómo evitas que una pregunta teórica con "99.9%" o "/31" dispare falsamente la herramienta?**  
   Las expresiones regulares en `extract_hints()` solo aportan pistas informativas; la decisión la toma el clasificador semántico con instrucciones explícitas que distinguen teoría de solicitud de cálculo.
4. **¿Qué sucede si Gemini devuelve JSON inválido o una confianza menor a 0.65?**  
   `QueryRouter.classify()` reintenta exactamente una vez con un prompt de desambiguación; si vuelve a fallar, aplica el fallback conservador a `CONCEPTUAL` (intenta RAG y, si no hay evidencia, responde honestamente).
5. **¿Qué pasa si `handle()` recibe una cadena vacía o falla Ollama?**  
   La entrada vacía se corta antes de llamar a cualquier servicio. Si Ollama o Qdrant fallan, el `except` devuelve un mensaje cortés y el bloque `finally` escribe igualmente la traza en `traces/conversations.jsonl` con `error_flag=true`.
6. **¿Por qué elegiste `Qwen2.5-3B-Instruct` y no un modelo de 7B o 1B?**  
   La Ruta 1 exige 1B–4B. 3B en `Q4_K_M` ocupa ~2.6 GB en RAM (cabe cómodo en 8 GB junto a Qdrant y el bot), tiene licencia Apache 2.0, plantilla ChatML estable sin modo `<think>` y mejor fidelidad estructural en español que 1B.
7. **¿Por qué no usaste LiteLLM?**  
   El enunciado restringe LiteLLM a escenarios de gateway para múltiples APIs. Aquí solo usamos el SDK oficial `google-genai` para Gemini y HTTP directo a Ollama (`httpx`), reduciendo dependencias y complejidad.
8. **¿Qué ocurre en una consulta `MIXTA`?**  
   Se ejecutan ambas capas: `rag.retrieve()` obtiene los fragmentos verificables y `TOOLS[name].run()` ejecuta el cálculo determinista; ambos bloques (`[FRAGMENTOS_CORPUS]` y `[RESULTADO_HERRAMIENTA]`) se entregan juntos al generador.
9. **¿Por qué la misma función `build_generator_user_message()` se usa en entrenamiento y producción?**  
   Para garantizar cero divergencia entre la distribución de entrada vista por el modelo durante QLoRA y la que recibe en producción y en la comparación controlada.
10. **¿Cómo proteges la privacidad del usuario en las trazas?**  
    `hash_user_id()` aplica SHA-256 truncado al identificador numérico de Telegram antes de persistirlo en `user_id_hash`.
11. **¿Dónde vive el historial de conversación y cómo evitas que contamine la evaluación?**  
    En Telegram se mantiene un historial corto acotado (últimos 3 turnos por `chat_id`) en memoria del canal; en `eval_retrieval.py` y `compare_models.py` siempre se pasa `history=None`.
12. **¿Cuál fue la decisión incorrecta real que encontraste y cómo la corregiste?**  
    *(Referir directamente a `docs/evidencias/decision_incorrecta.md` tras ejecutar `simulate_conversations.py` con la API real: mostrar traza original, causa raíz, commit del arreglo y nueva traza).*

## B. Sistema RAG y Corpus (13–21)

13. **¿De dónde proviene tu corpus y cómo garantizas que es verificable?**  
    Integra 24 fuentes: 11 materiales oficiales de la asignatura CT07052 (5 PDFs, 5 diagramas PNG transcritos y el catálogo Excel) más 13 estándares públicos de acceso abierto tomados del propio catálogo (NIST, IETF RFCs, USENIX Raft, CNCF, OpenGitOps e INCIBE), todos registrados con URL, licencia y SHA-256 en `corpus/SOURCES.md`.
14. **¿Qué hiciste con `Seguridad en Infraestructura de IT.pdf`, que tenía páginas como imágenes?**  
    En la auditoría con `pypdf` detectamos que 16 de 21 páginas eran diapositivas en imagen sin capa de texto. Se transcribieron fielmente conservando el número exacto de página (`<!-- PAGE: 1..21 -->`) en `corpus/processed/curso/seguridad_infraestructura_it.md` para no perder contenido ni citas.
15. **¿Cómo funciona la ingesta idempotente en Qdrant?**  
    Cada fragmento recibe un `UUIDv5` determinista calculado a partir de `(doc_id, page, section, chunk_index, text_hash)`. Volver a correr `scripts/ingest.py` hace `upsert` sobre los mismos IDs sin crear duplicados.
16. **¿Por qué elegiste Qdrant en Docker en vez de embeddings locales con PyTorch?**  
    Qdrant corre en Rust con ~80 MB de RAM, y `gemini-embedding-001` vía API consume 0 MB de RAM en el VPS (ahorrando ~1.5–2 GB de PyTorch/`sentence-transformers`), evitando OOM en 8 GB RAM.
17. **¿Por qué normalizas en L2 los vectores de 768 dimensiones de `gemini-embedding-001`?**  
    Al reducir la dimensionalidad (Matryoshka `output_dimensionality=768`), normalizar en L2 asegura que la distancia coseno en Qdrant sea consistente y comparable con el umbral `RAG_SCORE_THRESHOLD`.
18. **¿Qué ocurre si el corpus no contiene respuesta para una pregunta?**  
    Si ningún fragmento supera `RAG_SCORE_THRESHOLD`, `decision.py` marca `rag_no_evidence=True`, guarda los scores brutos en la traza y envía `[SIN_EVIDENCIA_EN_CORPUS]` para que el modelo responda honestamente sin inventar contenido ni citas.
19. **¿Cómo sabes si una cita de tu agente es inventada?**  
    En `build_dataset.py` y `compare_models.py`, un verificador extrae cada etiqueta `[...]` de la respuesta y exige que pertenezca exactamente al conjunto de `citation_label` recuperados en esa consulta.
20. **¿Qué mide `recall@k` y qué valor de `k` declaraste?**  
    Mide en cuántas de las 20 preguntas congeladas de `eval_set.jsonl` aparece el fragmento correcto entre los `k` primeros resultados recuperados. Declaramos `k=5` en producción y reportamos también `k=3` para diagnóstico.
21. **¿Por qué filtraste `cncf_cloud_native_definition.md` solo a inglés y español?**  
    El archivo oficial de CNCF incluye 26 traducciones en el mismo Markdown; filtrar al parsear conserva el archivo original y su SHA-256 intactos mientras evita duplicados en árabe, chino o japonés dentro del índice vectorial.

## C. Herramientas propias de cálculo (22–27)

22. **¿Por qué hay validación Pydantic y nunca excepciones sin controlar?**  
    Porque un LLM puede extraer argumentos incompletos o el usuario puede ingresar `/33` o `105%`. Devolver `ToolResult(ok=False, error=...)` permite que el agente explique el fallo y pida el dato correcto de forma controlada.
23. **¿Cómo manejas el caso límite `100 %` exacto en disponibilidad?**  
    Evitamos `log10(0)` devolviendo `downtime = 0s`, `nines = None` (JSON válido sin `Infinity`) y `nines_label = "infinito (100 % exacto, sin inactividad)"`.
24. **¿Por qué `/31` tiene 2 hosts útiles y no 0?**  
    Por el **RFC 3021** (incluido además en nuestro corpus RAG): en enlaces punto a punto IPv4 no se necesita dirección de broadcast, por lo que ambas direcciones del `/31` son asignables a los extremos.
25. **¿Cómo verificaste la exactitud de tu calculadora de subredes?**  
    Contrastando los resultados contra `ipaddress.IPv4Network` de la biblioteca estándar de Python en pruebas parametrizadas y verificando que las subredes resultantes de `split_count` y `vlsm` no se solapan (`not a.overlaps(b)`).
26. **¿Por qué en VLSM ordenas los requisitos de hosts de mayor a menor?**  
    Para garantizar alineación a potencias de 2 sin fragmentación interna de direcciones dentro del bloque padre.
27. **¿Por qué rechazas `bool` en los validadores numéricos de `availability.py`?**  
    Porque en Python `bool` es subclase de `int` (`isinstance(True, int) == True`), y aceptar `True` como `1%` o `1 réplica` sería un bug silencioso.

## D. Fine-Tuning, Fuga de Datos y Comparación (28–36)

28. **¿Qué garantiza que no hubo fuga de datos entre entrenamiento y evaluación?**  
    Tres barreras: (1) congelación previa de `eval_set.jsonl` y `comparison_10.jsonl` con `eval/MANIFEST.sha256` antes de generar el dataset; (2) exclusión de páginas y escenarios numéricos en `corpus/HOLDOUT.md`; (3) auditoría automática en 4 capas (exacta, normalizada, Jaccard 3-gramas ≥ 0.50 y coseno `gemini-embedding-001` ≥ 0.82) en `scripts/leakage_check.py` con resultado **0 coincidencias**.
29. **¿Por qué no evaluaste conocimiento factual en la comparación Base vs Ajustado?**  
    Porque la Regla 3 de `Reto_Infra.md` lo prohíbe y técnicamente ~160–200 ejemplos de QLoRA no construyen memoria factual fiable; el conocimiento sale del RAG y el fine-tuning se evalúa en formato, estructura, uso de herramienta y citación.
30. **¿Cómo garantizaste condiciones idénticas entre el modelo base y el ajustado?**  
    `scripts/compare_models.py` cachea una sola vez los fragmentos RAG y salidas de herramienta (`cached_inputs_10.jsonl`), usa exactamente `docs/prompt_sistema.md`, misma cuantización `Q4_K_M`, mismo `Modelfile` ChatML, `temperature=0.1`, `seed=42`, `num_ctx=2048` y mismo VPS.
31. **¿Qué es `train_on_responses_only` y por qué es importante?**  
    Enmascara con `-100` los tokens del `system` y del `user` al calcular la pérdida de entropía cruzada, de modo que el adaptador LoRA solo aprende a generar la respuesta del `assistant` y no desperdicia capacidad modelando fragmentos del contexto.
32. **¿Por qué verificas paridad de plantilla ChatML con `test_chat_template_parity.py`?**  
    Uno de los errores más frecuentes al exportar a GGUF/Ollama es entrenar con una plantilla (`<|im_start|>`) e inferir con otra distinta, lo que degrada severamente el formato aprendido.
33. **¿Cómo detectas sobreajuste durante el fine-tuning?**  
    Separando 10 % en `val.jsonl`, evaluando `eval_loss` cada pocos pasos y activando `load_best_model_at_end=True` para conservar el checkpoint con menor pérdida de validación.
34. **¿Qué significa exactamente la dimensión "uso correcto de la herramienta" en tu comparación?**  
    Mide si el generador 3B reporta con 100 % de fidelidad los valores exactos devueltos en `[RESULTADO_HERRAMIENTA]`, indica herramienta y parámetros, y cuando `ok=false` explica el error sin inventar cifras.
35. **¿Qué diferencia hay entre cuantización 4-bit `NF4` durante QLoRA y `GGUF Q4_K_M` en inferencia?**  
    `NF4` (bitsandbytes) optimiza el almacenamiento en GPU durante el entrenamiento QLoRA; tras fusionar el adaptador en 16 bits, `GGUF Q4_K_M` empaqueta los pesos fusionados para inferencia rápida en CPU con `llama.cpp`/Ollama.
36. **¿Qué harías si el modelo ajustado no supera al base en alguna de las 10 preguntas?**  
    Reportarlo con total honestidad en `eval/results/comparacion.md`, diagnosticar la causa (distribución de ejemplos, hiperparámetros, longitud o plantilla) y documentar la iteración sin modificar nunca `eval/frozen/`.

## E. Telegram, Despliegue en VPS y Seguridad (37–42)

37. **¿Por qué elegiste Telegram con *long polling* en vez de webhooks?**  
    Porque *long polling* solo requiere conexiones HTTPS salientes desde el VPS; no necesita dominio, IP pública expuesta, certificado TLS ni puertos abiertos en el firewall (`ufw` deja solo SSH).
38. **¿Por qué usas `asyncio.to_thread()` y una tarea `typing_loop` en Telegram?**  
    Porque la inferencia en CPU tarda ~15–30 s; correr `handle()` en un hilo evita bloquear el *event loop* de Telegram mientras `typing_loop` renueva `ChatAction.TYPING` cada 4 s y avisa al usuario si supera 25 s.
39. **¿Cómo evitas que Ollama recargue el modelo en cada pregunta o sature el CPU?**  
    Configurando `OLLAMA_KEEP_ALIVE=-1` (mantiene los ~2.6 GB en RAM entre consultas), `OLLAMA_NUM_PARALLEL=1` y `OLLAMA_MAX_LOADED_MODELS=1` en `docker-compose.yml`.
40. **¿Qué medidas de seguridad aplicaste en Docker, VPS y Git?**  
    Usuario no-root en VPS y en `Dockerfile`, `ufw` cerrando puertos entrantes salvo SSH, secretos solo en `.env` (excluido en `.gitignore`, con `.env.example` limpio), rotación de logs y auditoría con `detect-secrets`.
41. **¿Cómo demuestras que el servicio es permanente y sobrevive a reinicios?**  
    Usando `restart: unless-stopped` y volúmenes persistentes (`qdrant_storage`, `ollama_models`, `./traces`), ejecutando `sudo reboot` en el VPS y comprobando respuesta real por Telegram con el equipo local apagado.
42. **¿Cómo activarías el Plan B si el VPS se quedara corto de CPU/RAM?**  
    Cambiando en `.env` únicamente `GENERATOR_PROVIDER=openai_compat` y `OPENAI_COMPAT_BASE_URL` hacia un endpoint serverless con el mismo GGUF, manteniendo agente, Qdrant y herramientas en el VPS y midiendo aparte la latencia de arranque en frío.
