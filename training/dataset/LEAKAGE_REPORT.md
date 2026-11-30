# Reporte de Control de Fuga de Datos (`LEAKAGE_REPORT`)

- **Ejemplos auditados (`train.jsonl` + `val.jsonl`):** `113`
- **Conjuntos protegidos:** `eval/frozen/eval_set.jsonl` (20) + `eval/frozen/comparison_10.jsonl` (10) + `corpus/holdout_rules.json`.
- **Umbral Jaccard 3-gramas:** `>= 0.5`
- **Umbral similitud coseno (`gemini-embedding-001`):** `>= 0.82` (activo)
- **Resultado global:** **APROBADO — 0 coincidencias**

## Conteo por capa de verificación

| Capa de control | Coincidencias detectadas |
|---|---|
| `exact` | 0 |
| `normalized` | 0 |
| `ngram_jaccard` | 0 |
| `embedding_cosine` | 0 |
| `holdout_section` | 0 |
| `reserved_calc_token` | 0 |
