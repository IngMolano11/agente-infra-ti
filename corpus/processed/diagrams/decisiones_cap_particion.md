# Infografía del curso (3/3): Decisiones CAP durante una Partición

> **Fuente verificable:** `corpus/raw/curso/Decisiones CAP durante una partición.png` (Material gráfico de la asignatura Infraestructura de TI — CT07052).

<!-- PAGE: 1 -->
## Árbol de decisión: ¿Cómo elegir el comportamiento por servicio?

1. **¿Existe pérdida de comunicación entre nodos (partición)?**
   - **NO:** CAP no decide en ausencia de partición; analice el compromiso entre latencia y consistencia con **PACELC**.
   - **SÍ:** continúe al paso 2.
2. **¿La operación protege una invariante que no puede violarse?**
   - **SÍ -> CP:** Bloquear, rechazar o poner en espera la operación.
   - **NO:** continúe al paso 3.
3. **¿El servicio debe seguir respondiendo con datos posiblemente atrasados?**
   - **SÍ -> AP:** Responder, versionar y reconciliar posteriormente.
   - **NO -> CP:** Degradar el servicio de forma segura.

## Ejemplos aplicados por servicio universitario

- **Matrícula — CP:** Evitar doble asignación de cupos.
- **Identidad — MIXTA:** Priorizar revocaciones y limitar vigencia de credenciales/tokens.
- **Cartelera — AP:** Mantenerse disponible aunque un aviso llegue tarde.
- **Contenido — AP:** Servir cachés y copias locales.
- **Progreso — AP:** Guardar localmente y sincronizar después.

**Lista de comprobación arquitectónica:** Verificar siempre cuatro dimensiones: **Decisión + comportamiento visible + riesgo + recuperación**.
