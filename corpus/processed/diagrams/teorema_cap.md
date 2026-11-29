# Infografía del curso (2/3): Teorema CAP

> **Fuente verificable:** `corpus/raw/curso/Teorema CAP.png` (Material gráfico de la asignatura Infraestructura de TI — CT07052).

<!-- PAGE: 1 -->
## Teorema CAP: ¿Qué ocurre cuando la red se divide?

Las tres propiedades del Teorema CAP son:
- **C — Consistencia:** Cada lectura ve el último valor confirmado o falla.
- **A — Disponibilidad:** Todo nodo operativo responde, aunque el dato pueda estar atrasado.
- **P — Tolerancia a Particiones:** El sistema opera pese a pérdida o retraso de mensajes en la red.

## Compromiso durante una partición (CP vs AP)

Durante una partición de red, se prioriza **C** o **A** según la operación o el servicio:
- **CP (Consistencia + Tolerancia a Particiones):** Protege invariantes; puede bloquear, rechazar solicitudes o ponerlas en espera.
- **AP (Disponibilidad + Tolerancia a Particiones):** Mantiene la respuesta activa; puede aceptar divergencia temporal de datos y reconciliar después.

**Regla fundamental:** CAP **NO** significa escoger siempre dos de tres propiedades. La partición de red no es una elección de diseño, sino una falla inevitable que la arquitectura distribuida debe soportar.
