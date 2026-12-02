# Evaluación de Recuperación RAG (`recall@k`)

- **Conjunto evaluado:** `eval/frozen/eval_set.jsonl` (20 preguntas congeladas, 100 % sobre secciones HOLDOUT).
- **Parámetro `k` declarado en producción:** `k = 5` (umbral configurado: `0.68`).
- **Modelo de embeddings:** `gemini-embedding-001` (`768` dims) sobre Qdrant.

## Resumen de métricas medidas

| Métrica | Resultado | Porcentaje |
|---|---|---|
| Documento correcto en top-5 | **20 de 20** | 100.0 % |
| Fragmento exacto (documento + página/sección) en top-5 | **20 de 20** | 100.0 % |
| Documento correcto en top-3 | **20 de 20** | 100.0 % |
| Fragmento exacto (documento + página/sección) en top-3 | **20 de 20** | 100.0 % |

## Detalle por pregunta

| ID | Pregunta (resumen) | Fuente esperada | Top-1 recuperado (score) | Doc en top-5 | Frag. exacto en top-5 | Frag. exacto en top-3 |
|---|---|---|---|---|---|---|
| `eval-01` | ¿Por qué es falsa la quinta falacia de la computación d… | `curso-unidad1-sd` (p. 18) | [Unidad 1 Sistemas Distribuidos, INFRAESTRUCTURA DE TI · CT07052 · 2026-2 · INGENIERA SOLANGIE GARAVITO, p. 18] (0.798) | Sí | Sí | Sí |
| `eval-02` | ¿Cómo se define un fallo de detención (crash) dentro de… | `curso-unidad1-sd` (p. 25) | [Unidad 1 Sistemas Distribuidos, INFRAESTRUCTURA DE TI · CT07052 · 2026-2 · INGENIERA SOLANGIE GARAVITO, p. 26] (0.716) | Sí | Sí | Sí |
| `eval-03` | ¿Cuáles son las limitaciones principales del escalamien… | `curso-disp-obs-finops` (p. 4) | [Disponibilidad Balanceo Observabilidad FinOps, ESCALABILIDAD, p. 4] (0.751) | Sí | Sí | Sí |
| `eval-04` | ¿Qué diferencia existe entre un Health Check de capa 4 … | `curso-disp-obs-finops` (p. 14) | [Disponibilidad Balanceo Observabilidad FinOps, BALANCEO DE CARGA, p. 14] (0.736) | Sí | Sí | Sí |
| `eval-05` | ¿Cuál es la diferencia entre monitoring tradicional y o… | `curso-disp-obs-finops` (p. 20) | [Disponibilidad Balanceo Observabilidad FinOps, OBSERVABILIDAD, p. 20] (0.769) | Sí | Sí | Sí |
| `eval-06` | ¿Cómo define FinOps Foundation el concepto de FinOps y … | `curso-disp-obs-finops` (p. 25) | [Disponibilidad Balanceo Observabilidad FinOps, FINOPS, p. 25] (0.753) | Sí | Sí | Sí |
| `eval-07` | ¿Qué estereotipos utiliza un Deployment Diagram de UML … | `curso-doc-infra` (p. 19) | [Documentación de Infraestructura, DIAGRAMA 04 · DEPLOYMENT, p. 19] (0.745) | Sí | Sí | Sí |
| `eval-08` | ¿Cuáles son las cuatro responsabilidades de seguridad q… | `curso-seguridad-it` (p. 6) | [Seguridad en Infraestructura de IT, Las 4 Responsabilidades que NUNCA se delegan, p. 6] (0.772) | Sí | Sí | Sí |
| `eval-09` | ¿Qué ventaja aporta el control de acceso ABAC frente a … | `curso-seguridad-it` (p. 9) | [Seguridad en Infraestructura de IT, Modelos de Control de Acceso: RBAC vs ABAC, p. 9] (0.770) | Sí | Sí | Sí |
| `eval-10` | ¿Qué cambios críticos de seguridad introduce OAuth 2.1 … | `curso-seguridad-it` (p. 14) | [Seguridad en Infraestructura de IT, OAuth 2.0 y la Evolución hacia OAuth 2.1, p. 14] (0.742) | Sí | Sí | Sí |
| `eval-11` | ¿Por qué no deben incluirse contraseñas en el Payload d… | `curso-seguridad-it` (p. 15) | [Seguridad en Infraestructura de IT, JWT: Estructura y Propiedades del Token, p. 15] (0.714) | Sí | Sí | Sí |
| `eval-12` | Según el árbol de decisiones CAP del curso, ¿qué debe a… | `curso-diag-cap-dec` (p. 1) | [Infografía Decisiones CAP, Árbol de decisión: ¿Cómo elegir el comportamiento por servicio?, p. 1] (0.803) | Sí | Sí | Sí |
| `eval-13` | En el diagrama de Topología de Red 2 del curso, ¿cómo s… | `curso-diag-topo2` (p. 1) | [Topología de Red 2 DataCenter HA, Arquitectura empresarial con Alta Disponibilidad (HA), SDN y conectividad redundante, p. 1] (0.777) | Sí | Sí | Sí |
| `eval-14` | Según NIST SP 800-145, ¿qué significa la característica… | `nist-sp-800-145` (p. 6) | [NIST SP 800-145 Cloud Computing, 2. The NIST Definition of Cloud Computing, p. 6] (0.757) | Sí | Sí | Sí |
| `eval-15` | ¿Qué establece el sexto principio (tenet 6) de Zero Tru… | `nist-sp-800-207` (p. 16) | [NIST SP 800-207 Zero Trust, NIST SP 800-207 ZERO TRUST ARCHITECTURE, p. 16] (0.757) | Sí | Sí | Sí |
| `eval-16` | ¿Para qué usan los orquestadores de contenedores una re… | `nist-sp-800-190` (p. 22) | [NIST SP 800-190 Container Security, NIST SP 800-190 APPLICATION CONTAINER SECURITY GUIDE, p. 22] (0.807) | Sí | Sí | Sí |
| `eval-17` | ¿En qué tres estados puede encontrarse un servidor en e… | `raft-usenix-2014` (p. 5) | [Paper Raft USENIX 2014, Invokedbycandidatestogathervotes(§5.2)., p. 4] (0.737) | Sí | Sí | Sí |
| `eval-18` | ¿Qué función cumple el protocolo TLS handshake en TLS 1… | `rfc-8446-tls13` (p. 10) | [RFC 8446 TLS 1.3, 2. Protocol Overview, p. 10] (0.777) | Sí | Sí | Sí |
| `eval-19` | Según el RFC 9114 (HTTP/3), ¿qué debe hacer un cliente … | `rfc-9114-http3` (p. Sec. 3.1) | [RFC 9114 HTTP/3, 3.1. Discovering an HTTP/3 Endpoint, Sec. 3.1] (0.785) | Sí | Sí | Sí |
| `eval-20` | ¿Por qué el RFC 3021 propone utilizar prefijos de 31 bi… | `rfc-3021-slash31` (p. 2) | [RFC 3021 IPv4 /31, 1. Introduction and Motivation, p. 1] (0.819) | Sí | Sí | Sí |
