# Secciones y Escenarios Reservados (HOLDOUT) para Evaluación y Comparación

> **Propósito:** Garantizar la separación estricta entre los datos de entrenamiento (`training/dataset/`) y los conjuntos congelados de evaluación (`eval/frozen/eval_set.jsonl` y `eval/frozen/comparison_10.jsonl`), evitando fuga de datos conforme a la Regla 2 de `Reto_Infra.md`.
>
> **Regla operativa:** Ningún fragmento perteneciente a las páginas/secciones listadas abajo ni ninguno de los escenarios numéricos reservados puede utilizarse para generar ejemplos en `training/dataset/train.jsonl` o `val.jsonl`. Esta restricción se verifica programáticamente mediante `corpus/holdout_rules.json` y `scripts/leakage_check.py`.

## 1. Secciones documentales reservadas (exclusivas para evaluación)

| `doc_id` | Documento | Páginas / Secciones reservadas (HOLDOUT) |
|---|---|---|
| `curso-unidad1-sd` | Unidad 1 Sistemas Distribuidos | Páginas `18`, `25` (Falacia 5: topología no cambia; Tipos de fallo) |
| `curso-disp-obs-finops` | Disponibilidad Balanceo Observabilidad FinOps | Páginas `4`, `14`, `20`, `25` (Scale-Up vs Scale-Out, Health Checks L4/L7, Monitoring vs Observabilidad, FinOps) |
| `curso-doc-infra` | Documentación de Infraestructura | Página `19` (Diagrama 04: Deployment UML 2.5) |
| `curso-seguridad-it` | Seguridad en Infraestructura de IT | Páginas `6`, `9`, `14`, `15`, `19`, `20` (4 responsabilidades no delegables, RBAC vs ABAC, OAuth 2.1, JWT, Microsegmentación/JIT, ZTA vs VPN) |
| `curso-diag-cap-dec` | Infografía Decisiones CAP | Página `1` (Árbol CAP/PACELC y ejemplos universitarios) |
| `curso-diag-topo2` | Topología de Red 2 DataCenter HA | Página `1` (DMZ, Hypervisor 1/2, Failover Cluster, doble ISP, MPLS) |
| `nist-sp-800-145` | NIST SP 800-145 Cloud Computing | Páginas `6`, `7` (Definición NIST, elasticidad rápida, PaaS, modelos de despliegue) |
| `nist-sp-800-207` | NIST SP 800-207 Zero Trust | Página `16` (Tenets de Zero Trust) |
| `nist-sp-800-190` | NIST SP 800-190 Container Security | Página `22` (Orquestadores y redes overlay SDN) |
| `nist-sp-800-34r1` | NIST SP 800-34 Contingency Planning | Página `20` (Disponibilidad FIPS 199 y controles CP) |
| `nist-csf-2-0` | NIST CSF 2.0 | Página `10` (Funciones concurrentes del CSF 2.0) |
| `raft-usenix-2014` | Paper Raft USENIX 2014 | Página `5` (Estados leader/follower/candidate, términos y RPCs RequestVote/AppendEntries) |
| `rfc-8446-tls13` | RFC 8446 TLS 1.3 | Página `10` (Protocol Overview y TLS Handshake) |
| `rfc-9114-http3` | RFC 9114 HTTP/3 | Secciones `Sec. 2`, `Sec. 3.1` (HTTP/3 sobre QUIC, ALPN y fallback TCP) |
| `rfc-4632-cidr` | RFC 4632 CIDR | Página `4` (Agotamiento de direcciones Clase B) |
| `rfc-3021-slash31` | RFC 3021 IPv4 /31 | Página `2` (Motivación de prefijos /31 en enlaces punto a punto sin broadcast) |
| `incibe-continuidad` | INCIBE Continuidad de Negocio | Página `5` (Puntos clave y caducidad del plan de continuidad) |

## 2. Escenarios numéricos de cálculo reservados (prohibidos en entrenamiento)

Para evitar fuga en preguntas de herramientas (`comparison_10.jsonl`), los siguientes bloques CIDR y valores numéricos quedan reservados exclusivamente para comparación y bloqueados en `scripts/build_dataset.py` y `scripts/leakage_check.py`:

- **Subredes reservadas:** `172.24.48.130/26`, `10.77.12.0/23`, `198.51.100.64/28`, `192.168.88.0/33` (caso inválido).
- **Valores SLA reservados:** `99.97%`, `98.5%` con `4` réplicas, `35` minutos anuales (`required_availability`), `108%` (caso inválido).
