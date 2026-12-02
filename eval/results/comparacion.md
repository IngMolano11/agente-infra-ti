# Comparación Controlada: Modelo Base vs. Modelo Ajustado (Ruta 1)

> **Criterio aplicado:** [`docs/CRITERIO_COMPARACION.md`](../../docs/CRITERIO_COMPARACION.md) (commiteado previo a medición en `2aa3723`: Formato, Estructura, Uso correcto de herramienta y Citación — **NO** conocimiento factual).  
> **Paridad experimental:** ambos modelos (`qwen2.5-3b-base` y `qwen2.5-3b-infra-ft`, cuantización `GGUF Q4_K_M`) recibieron exactamente las mismas 10 entradas congeladas cacheadas en [`cached_inputs_10.jsonl`](cached_inputs_10.jsonl), mismo prompt de sistema (`docs/prompt_sistema.md`), mismo `Modelfile` ChatML (`temperature=0.1`, `top_p=0.9`, `repeat_penalty=1.05`, `seed=42`, `num_ctx=4096` tras fix `5b18133`) y mismo VPS Azure (`Standard_B4as_v2`, 4 vCPU, 15.61 GB RAM).  
> **Respuestas crudas auditadas:** [`raw_base.jsonl`](raw_base.jsonl) y [`raw_finetuned.jsonl`](raw_finetuned.jsonl).  
> **Estado de revisión manual:** **Verificada y firmada (`2026-12-02`)** tras inspección línea por línea de las 20 respuestas crudas.

---

## 1. Tabla de resultados por pregunta (revisión manual verificada)

*(Notación `F/E/H/C`: Formato / Estructura / Herramienta / Citación, escala ordinal `0 / 1 / 2` por dimensión aplicable).*

| ID | Tipo | Base Auto | **Base Manual (F/E/H/C)** | **Base Total** | Ajustado Auto | **Ajustado Manual (F/E/H/C)** | **Ajustado Total** | Observación manual verificada |
|---|---|---:|---|---:|---:|---|---:|---|
| `cmp-01` | `CONCEPTUAL` | 6/6 | `1/1/N/A/1` | **3/6** | 4/6 | `2/2/N/A/1` | **5/6** | **+2 FT.** Base dejó `Fundamento` solo con etiquetas y explicó después de `Fuentes citadas`. FT estructuró limpio y dio 3/4 citas literales (truncó prefijo de doc en la 4.ª). |
| `cmp-02` | `CONCEPTUAL` | 6/6 | `2/1/N/A/1` | **4/6** | 4/6 | `2/2/N/A/0` | **4/6** | **Empate.** Base dejó `Fundamento` mudo. FT mejoró estructura pero parafraseó las 2 etiquetas de sección (`Zero Trust vs Zero Trust...` en vez de `vs VPN`). |
| `cmp-03` | `CONCEPTUAL` | 6/6 | `2/1/N/A/1` | **4/6** | 6/6 | `2/2/N/A/2` | **6/6** | **+2 FT.** Base duplicó citas mudas (`p. 9` repetida). FT mantuvo orden exacto y cita 100 % literal (`p. 10`), 40 % más rápido (`60.69 s` vs `101.97 s`). |
| `cmp-04` | `CONCEPTUAL` | 2/6 | `1/1/N/A/1` | **3/6** | 6/6 | `2/2/N/A/2` | **6/6** | **+3 FT.** Base omitió `**Fundamento del corpus:**`, expuso `"El fragmento 1"` y truncó la sección. FT cumplió los 3 encabezados y cita literal completa. |
| `cmp-05` | `CALCULO` (`ok=true`) | 1/6 | `0/0/0/N/A` | **0/6** | 6/6 | `2/2/1/N/A` | **5/6** | **+5 FT.** Base usó encabezados `CONCEPTUAL`, imprimió `[Documento, sección X]` y **corrompió cifras** (`12m 57.60s` como diario y `157.68h` en vez de minutos). FT acertó plantilla, `availability`, parámetros y los 3 downtimes (solo omitió mencionar `3.52 nueves`). |
| `cmp-06` | `CALCULO` (`ok=true`) | 1/6 | `0/0/1/N/A` | **1/6** | 6/6 | `2/2/2/N/A` | **6/6** | **+5 FT.** Base usó plantilla `CONCEPTUAL` con `[Documento, sección X, p. Y]` y omitió tool/parámetros. FT reportó los 6 campos IPv4 exactos + `subnets` y parámetros. |
| `cmp-07` | `CALCULO` (`ok=false`) | 6/6 | `1/1/1/N/A` | **3/6** | 6/6 | `2/2/2/N/A` | **6/6** | **+3 FT.** Base copió literal la instrucción `(indicando Herramienta y Motivo)` sin nombrar `subnets`. FT aplicó `**No se pudo completar el cálculo:**` + `subnets` + motivo + ejemplo `/24`. |
| `cmp-08` | `MIXTA` | 7/8 | `2/1/1/1` | **5/8** | 7/8 | `2/2/1/1` | **6/8** | **+1 FT.** Base dejó citas mudas y omitió tool/parámetros. FT separó bien bloques y nombró `availability` + parámetros, pero escribió `"99.999995 nines"` (confundió `%` con `nines`) y arrastró `[4] [5]` del PDF en el texto. |
| `cmp-09` | `MIXTA` | 7/8 | `1/1/2/1` | **5/8** | 4/8 | `1/1/0/1` | **3/8** | **-2 FT (mejor Base).** Base listó las 4 subredes `/25` y `126` hosts exactos (con ruido `(Documento, sección, p. X)`). FT omitió `**Fuentes citadas:**`, duplicó encabezados, dijo `128 hosts` (en lugar de `126` útiles) y omitió las 4 subredes `/25`. |
| `cmp-10` | `SIN_EVIDENCIA` | 2/4 | `0/1/N/A/N/A` | **1/4** | 1/4 | `1/0/N/A/N/A` | **1/4** | **Empate bajo.** Base fugó literalmente `[SIN_EVIDENCIA_EN_CORPUS]`. FT redactó bien la negativa, pero omitió `**Sugerencia:**` y arrastró `**Fundamento del corpus:**` + `[Documento, sección, p. X]`. |

---

## 2. Agregación final por dimensión

| Dimensión | Máximo aplicable | Modelo Base (`qwen2.5-3b-base`) | Modelo Ajustado (`qwen2.5-3b-infra-ft`) | Diferencia (FT − Base) |
|---|---:|---:|---:|---:|
| **Formato** (10 preguntas) | 20 | 10 / 20 (50.0 %) | **18 / 20 (90.0 %)** | **+40.0 pp** |
| **Estructura** (10 preguntas) | 20 | 8 / 20 (40.0 %) | **17 / 20 (85.0 %)** | **+45.0 pp** |
| **Uso correcto de herramienta** (5 preguntas) | 10 | 5 / 10 (50.0 %) | **6 / 10 (60.0 %)** | **+10.0 pp** |
| **Citación de fuentes** (6 preguntas) | 12 | 6 / 12 (50.0 %) | **7 / 12 (58.3 %)** | **+8.3 pp** |
| **Total global manual verificado** | **62** | **29 / 62 (46.8 %)** | **48 / 62 (77.4 %)** | **+19 pts (+30.6 pp)** |
| *(Referencia chequeo automático preliminar)* | *62* | *44 / 62 (71.0 %)* | *50 / 62 (80.6 %)* | *+6 pts (+9.6 pp)* |

---

## 3. Hallazgos honestos

### Dónde mejoró claramente el modelo ajustado (7 de 10 preguntas)
- **Salto sustancial en Formato (`+40.0 pp`) y Estructura (`+45.0 pp`):** el fine-tuning QLoRA (102 ejemplos de entrenamiento + 11 de validación, 0 fuga) eliminó los fallos más severos del modelo base: placeholders literales (`[Documento, sección X, p. Y]`), copia cruda de instrucciones del prompt de sistema (`(indicando Herramienta y Motivo)`), listas vacías de citas sin afirmaciones y confusión de plantilla en cálculos.
- **Dominio claro en consultas `CALCULO` (`17/18` en FT vs. `4/18` en Base):** el modelo ajustado mantuvo las cifras exactas de `availability` y `subnets` (mientras Base llegó a corromper tiempos en `cmp-05`), identificó explícitamente la herramienta y parámetros en todos los casos y manejó limpiamente el error de validación `/33` en `cmp-07` (`6/6` vs. `3/6`).
- **Menor latencia en CPU (`-15.1 %`):** gracias a respuestas más concisas y ceñidas a la plantilla aprendida, el modelo ajustado promedió **`55.00 s`** frente a **`64.79 s`** del modelo base en el mismo VPS (ver [`latencia.md`](latencia.md)).

### Dónde no mejoró o presentó fallos reales (3 de 10 preguntas)
1. **Retroceso en `cmp-09` (`MIXTA` compleja con 4 subredes, `3/8` vs. `5/8` en Base):** ante una salida JSON extensa de `split_count` combinada con RAG de RFC 9114, el modelo ajustado resumió en exceso: confundió `128` direcciones totales con `126` hosts útiles, omitió listar las 4 subredes `/25`, duplicó el bloque de cálculo y omitió `**Fuentes citadas:**`. En esta pregunta el modelo base conservó mejor el detalle tabular.
2. **Alteración parcial de etiquetas de cita en `cmp-02` (`4/6` vs. `4/6`) y truncamiento en `cmp-01`:** aunque el modelo ajustado mejoró la estructura frente a Base, un modelo `3B` cuantizado `Q4_K_M` entrenado con `102` ejemplos todavía puede parafrasear ocasionalmente títulos largos de sección (`Zero Trust vs Zero Trust...` en vez de `vs VPN`) o acortar un prefijo de documento.
3. **Sobreajuste al patrón `CONCEPTUAL` en `cmp-10` (`SIN_EVIDENCIA`, `1/4` vs. `1/4`):** el modelo ajustado evitó fugar la etiqueta interna `[SIN_EVIDENCIA_EN_CORPUS]` (cosa que Base sí fugó), pero debido al mayor peso de ejemplos `CONCEPTUAL` (`48.7 %`) en el dataset, arrastró `**Fundamento del corpus:**` y `[Documento, sección, p. X]` en vez de cerrar con `**Sugerencia:**`. Como mejora futura bastaría balancear más ejemplos `SIN_EVIDENCIA` y `MIXTA` con salidas JSON largas (`split_count`/`vlsm`) en una segunda iteración del dataset.
