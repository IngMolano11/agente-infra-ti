# Reporte de Latencia y Características del VPS (Ruta 1)

## Características del entorno de inferencia

- **Sistema operativo / arquitectura:** `Linux 7.0.0-1020-azure (x86_64)`
- **vCPUs:** `4` (`AMD EPYC 7763 64-Core Processor`)
- **RAM total:** `15.61 GB`
- **Modelo ajustado:** `qwen2.5-3b-infra-ft` (`Qwen2.5-3B-Instruct` + QLoRA, `GGUF Q4_K_M`, `num_ctx=4096`)
- **Modelo base:** `qwen2.5-3b-base` (`Qwen2.5-3B-Instruct`, `GGUF Q4_K_M`, mismo Modelfile)
- **Proveedor:** `ollama` (`OLLAMA_NUM_PARALLEL=1`, `OLLAMA_KEEP_ALIVE=-1`)

## Latencia medida sobre las 10 preguntas de comparación

| Modelo | Promedio (s) | Mediana (s) | Mínima (s) | Máxima (s) |
|---|---|---|---|---|
| `qwen2.5-3b-infra-ft` (ajustado) | **55.00** | 50.58 | 8.96 | 112.92 |
| `qwen2.5-3b-base` (base) | **64.79** | 49.78 | 5.58 | 132.04 |
