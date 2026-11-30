# Dataset Card — Fine-Tuning QLoRA (Ruta 1)

- **Total de ejemplos finales tras poda anti-fuga:** `113` (`train.jsonl`: 102, `val.jsonl`: 11; generados inicialmente: 176 válidos, 63 podados por similitud conservadora >= 0.82 coseno o >= 0.50 Jaccard).
- **Propósito:** Enseñar exclusivamente la **forma** de la respuesta (encabezados Markdown, estructura por clase, integración fiel de salidas/errores de herramientas y citación `[Documento, sec./p.]`).
- **Separación verificada:** 0 coincidencias contra `eval/frozen/eval_set.jsonl` (20), `eval/frozen/comparison_10.jsonl` (10) y `corpus/holdout_rules.json` (ver `training/dataset/LEAKAGE_REPORT.md`).

## Distribución final por categoría

| Categoría | Cantidad | Porcentaje |
|---|---|---|
| `CALCULO_ERR` | 3 | 2.7 % |
| `CALCULO_OK` | 8 | 7.1 % |
| `CONCEPTUAL` | 55 | 48.7 % |
| `DIRECTA` | 7 | 6.2 % |
| `FUERA_DE_ALCANCE` | 7 | 6.2 % |
| `MIXTA` | 17 | 15.0 % |
| `SIN_EVIDENCIA` | 16 | 14.2 % |
