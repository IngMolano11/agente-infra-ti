# Diagrama del curso: Ejemplo Topología de Red 1 (Fábrica sin Redundancia)

> **Fuente verificable:** `corpus/raw/curso/EJEMPLO DIAGRAMA DE TOPOLOGIA DE RED 1.png` (Material gráfico de la asignatura Infraestructura de TI — CT07052).

<!-- PAGE: 1 -->
## Componentes y zonas de la Topología de Red 1 (Fábrica)

Diagrama de topología básica correspondiente a una sede "Fábrica" con acceso único a Internet y sin componentes en alta disponibilidad (múltiples puntos únicos de falla):

- **Enlace externo y perímetro:** Nube de Internet conectada mediante un único enlace a un router de borde, que pasa por un único firewall perimetral hacia un switch principal.
- **Zona DataCenter:** Conectada a través de un switch interno que agrupa cuatro servidores:
  - Servidor de **Autenticación**.
  - Servidor de **Reporting PRODUCCIÓN**.
  - Base de datos única **DB1**.
  - Servidor auxiliar / conectividad inalámbrica.
- **Zona Oficinas:** Conectada desde el switch principal hacia dos switches de acceso departamentales:
  - **Área de Inventarios** (estaciones de trabajo de usuarios).
  - **Área de Contabilidad** (estaciones de trabajo de usuarios).

**Observación de infraestructura:** Al existir un solo enlace ISP, un solo firewall, un solo switch principal y una sola base de datos (`DB1`) sin clúster de conmutación por error ni DMZ separada, cualquier falla en esos elementos interrumpe la operación completa.
