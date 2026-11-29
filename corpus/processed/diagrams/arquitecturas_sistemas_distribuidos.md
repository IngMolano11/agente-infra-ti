# Infografía del curso (1/3): Arquitecturas de Sistemas Distribuidos

> **Fuente verificable:** `corpus/raw/curso/Arquitecturas de sistemas distribuidos.png` (Material gráfico de la asignatura Infraestructura de TI — CT07052).

<!-- PAGE: 1 -->
## ¿Dónde reside el control y cómo colaboran los nodos?

La infografía clasifica las arquitecturas de sistemas distribuidos en cuatro modelos principales:

1. **Arquitectura Centralizada:**
   - Control en un centro lógico.
   - Ventaja: gobierno simple.
   - Riesgo: punto único de falla (SPOF).
   - Ejemplo: sistema institucional único.
2. **Arquitectura Descentralizada:**
   - Autonomía local entre varios centros.
   - Ventaja: resiliencia.
   - Riesgo: coordinación compleja.
   - Ejemplo: sedes federadas.
3. **Arquitectura Peer-to-Peer (P2P):**
   - Cada par consume y comparte recursos.
   - Ventaja: distribuye la carga.
   - Riesgo: disponibilidad variable.
   - Ejemplo: distribución de archivos.
4. **Arquitectura Híbrida:**
   - Combina control central y ejecución distribuida.
   - Ventaja: adapta el modelo por función.
   - Riesgo: integración y sincronización.
   - Ejemplo: identidad central más cachés distribuidos.

**Aclaración clave:** No confundir: una arquitectura descentralizada no es necesariamente Peer-to-Peer (descentralizada ≠ necesariamente P2P).
