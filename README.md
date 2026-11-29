# Agente de IA para Infraestructura de TI (Ruta 1: Fine-Tuning QLoRA)

Agente especializado en los temas de la asignatura **Infraestructura de TI**, construido bajo la **Ruta 1** del reto académico individual:

- **Sistema RAG verificable** sobre Qdrant con embeddings `gemini-embedding-001` y citación obligatoria `[Documento, sec./p.]`.
- **Herramientas propias de cálculo** con validación Pydantic y casos límite: calculadora de disponibilidad/SLA y calculadora de subredes IPv4/CIDR/VLSM.
- **Lógica de decisión manual** en Python puro (`src/agent/decision.py`), explicable línea por línea, con router JSON estructurado (`gemini-4-hydrogen`) y trazas JSONL en cada decisión.
- **Modelo de respuesta final ajustado con QLoRA** (`Qwen2.5-3B-Instruct`, `GGUF Q4_K_M` en Ollama CPU).
- **Canal oficial Telegram** (*long polling* + indicador *typing*) y **despliegue permanente en VPS** con Docker Compose.

> *Nota: Este README se completará con resultados medidos, declaración final de separación train/eval, diagrama exportado y guía completa de reproducción al finalizar el despliegue y la evaluación.*
