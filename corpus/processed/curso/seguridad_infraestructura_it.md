# Seguridad en Infraestructura de IT (Seguridad en la Nube y Gestión de Identidades)

> **Fuente verificable:** `corpus/raw/curso/Seguridad en Infraestructura de IT.pdf` (Ingeniería de Sistemas — 2026 | Arquitectura de Ciberseguridad, caso de estudio BancaMiaColombia). Transcripción fiel diapositiva por diapositiva para indexación RAG preservando el número de página original.

<!-- PAGE: 1 -->
## Portada: Seguridad en la Nube y Gestión de Identidades

Infraestructura Cloud y On-Premise: El Caso BancaMiaColombia. Ingeniería de Sistemas — 2026, Arquitectura de Ciberseguridad.
Componentes visuales de arquitectura híbrida: On-Premise Data Center (Network Servers) conectado mediante Dedicated Connection hacia una Cloud Node Matrix con Global Security Framework e Identity Management Hub.

<!-- PAGE: 2 -->
## Por qué esto importa ahora mismo

El perímetro físico ha muerto. La identidad es el nuevo vector de ataque principal.
Indicadores del Estudio de Fuerza Laboral de Ciberseguridad ISC2, 2025:
- 95 % de los equipos reportan brechas críticas de habilidades.
- 88 % sufrieron incidentes por falta de talento.
- 36 % demandan habilidades en Seguridad Cloud como prioridad.

<!-- PAGE: 3 -->
## BancaMiaColombia: Nuestro Caso de Estudio

Ecosistema híbrido: core bancario aislado y canales digitales ágiles en la nube, con sincronización bidireccional.
- **ON-PREMISE (Físico):** Core Bancario, transacciones y cuentas, motor de riesgo crediticio, infraestructura aislada (Air-gapped) con biometría.
- **CLOUD (Nube Pública):** Azure (IaaS) para Portal Web y App Backend; AWS RDS (PaaS) para Base de datos analítica; M365 (SaaS) para Colaboración interna.
- **Escala:** 1.200 empleados, 600.000 clientes y 80.000 transacciones por día (tx/día).

<!-- PAGE: 4 -->
## Modelo de Responsabilidad Compartida

La regla de oro: El proveedor asegura **LA nube**; el cliente asegura **LO QUE PONE EN la nube**.
- **Responsabilidad del Proveedor:** Hardware físico y redes del datacenter.
- **Responsabilidad del Cliente:** Datos e información, e identidades y accesos.

<!-- PAGE: 5 -->
## Responsabilidad según el Modelo de Servicio

Cómo se desplaza la línea divisoria en BancaMiaColombia entre proveedor y cliente:
- **IaaS (Azure VMs):** El proveedor gestiona Hardware e Hypervisor; el cliente gestiona Sistema Operativo (OS), Aplicaciones (App) y Datos.
- **PaaS (AWS RDS):** El proveedor gestiona Hardware, Hypervisor y Sistema Operativo (OS); el cliente gestiona Aplicaciones (App), permisos de tabla, cifrado y Datos.
- **SaaS (Microsoft 365):** El proveedor gestiona Hardware, Hypervisor, Sistema Operativo (OS) y Aplicaciones (App); el cliente gestiona Identidades, DLP (prevención de pérdida de datos) y Datos.

<!-- PAGE: 6 -->
## Las 4 Responsabilidades que NUNCA se delegan

Sin importar el modelo de servicio en la nube (IaaS, PaaS o SaaS), el banco siempre responde ante la ley y los clientes por cuatro pilares:
1. **Datos:** Confidencialidad e integridad total.
2. **Identidades:** Accesos y credenciales únicas.
3. **Configuración:** Postura de seguridad y ajustes por defecto.
4. **Cumplimiento:** SFC (Superintendencia Financiera de Colombia), PCI DSS y Ley 1581.

<!-- PAGE: 7 -->
## IAM — Gestión de Identidades y Accesos

Define quién eres y qué puedes hacer dentro de BancaMiaColombia, bajo el principio de credenciales individuales, nunca compartidas. Se compone de cuatro elementos:
- **Usuarios:** Credenciales individuales, nunca compartidas.
- **Grupos:** Colecciones por área (por ejemplo, Grupo "Cajeros").
- **Roles:** Permisos temporales asumidos por servicios.
- **Políticas:** Reglas granulares de qué y cómo se puede acceder.

<!-- PAGE: 8 -->
## Principio de Menor Privilegio (Least Privilege)

Cada identidad accede solo a lo estrictamente necesario para su función y nada más.
El acceso total representa un riesgo crítico y una bomba de tiempo regulatoria y operativa. Para llegar a un acceso seguro de cajero se aplican capas de filtrado granular:
- Filtrado granular 1: Solo transacciones de sucursal.
- Filtrado granular 2: Límite máximo de \$5.000.000.
- Filtrado granular 3: Permiso exclusivo de lectura/escritura necesario.

<!-- PAGE: 9 -->
## Modelos de Control de Acceso: RBAC vs ABAC

Evolución de la identidad estática a la decisión dinámica contextual:
- **RBAC (Basado en Roles):**
  - Evaluación: Quién eres.
  - Mecánica: Eres "Cajero", luego pasas.
  - Riesgo: Funciona en cualquier lugar si la clave es robada.
- **ABAC (Basado en Atributos):**
  - Evaluación: Contexto dinámico (hora, ubicación, estado del dispositivo).
  - Mecánica: "Cajero" + Lunes 8:00 AM + Oficina Corporativa + Dispositivo corporativo limpio.
  - Ventaja: Bloquea contextos anómalos automáticamente.

<!-- PAGE: 10 -->
## IAM en Híbrido: Active Directory y Azure Entra ID

Federación de identidades para evitar el caos de contraseñas múltiples mediante **Azure AD Connect** con sincronización en tiempo real:
- **Active Directory (On-Premise):** Controla servidores físicos e impresoras; utiliza autenticación Kerberos.
- **Azure Entra ID (Cloud):** Controla Azure VMs, M365 y AWS; utiliza autenticación OAuth 2.0 / SAML 2.0.

<!-- PAGE: 11 -->
## Autenticación y Autorización

Son dos procesos secuenciales, nunca intercambiables:
- **Paso 1 — Autenticación (¿Quién eres?):** Valida la identidad del usuario. Mecanismos: contraseñas, biometría, MFA y Passkeys.
- **Paso 2 — Autorización (¿Qué puedes hacer?):** Valida los permisos de acceso tras la identificación para decidir si la solicitud queda permitida o bloqueada. Mecanismos: políticas IAM, OAuth 2.1 y Tokens JWT.

<!-- PAGE: 12 -->
## MFA: Factores y Tipos en Infraestructura Bancaria

La autenticación multifactor (MFA) es el estándar mínimo aceptable, exigido por PCI DSS v4.0. Niveles de seguridad de menor a mayor:
- **Nivel Básico (Desaconsejado):** SMS / Email — vulnerable a SIM swapping.
- **Nivel Medio (Estándar):** TOTP / Push (Authenticator) — vulnerable a fatiga de notificaciones.
- **Nivel Alto (Dispositivo Físico):** YubiKey / Smartcards — resistente a phishing remoto.
- **Nivel Máximo (Sin Contraseña):** Passkeys FIDO2 — inmune a phishing por diseño.

<!-- PAGE: 13 -->
## Passkeys FIDO2: El Futuro de la Autenticación

Eliminan el secreto compartido: nada que phishear, nada que adivinar. Cuentan con un 69 % de adopción de usuarios a nivel global (2025).
- **Criptografía Asimétrica:** El dispositivo genera un par de claves; la clave privada nunca sale del chip TPM.
- **Autenticación Local:** El usuario aprueba la firma criptográfica usando su biometría local o PIN.
- **Sincronización vs Hardware bound:** Passkeys sincronizadas para clientes; llaves vinculadas a hardware físico (hardware bound) para administradores del banco.

<!-- PAGE: 14 -->
## OAuth 2.0 y la Evolución hacia OAuth 2.1

Autorización delegada segura: permite que un sistema acceda a otro sin compartir contraseñas.
**Los 4 Roles Clave:**
1. Resource Owner (Usuario).
2. Client (App solicitante).
3. Authorization Server (por ejemplo, Azure Entra ID).
4. Resource Server (por ejemplo, API del Banco).

**Actualizaciones Críticas en OAuth 2.1:**
- PKCE obligatorio para todos los clientes.
- Flujo Implicit completamente eliminado por inseguro.
- Tokens prohibidos en URLs (solo permitidos en cabeceras `Authorization`).

<!-- PAGE: 15 -->
## JWT: Estructura y Propiedades del Token

JSON Web Token (JWT): autocontenido, verificable y con expiración obligatoria. Consta de tres partes:
- **Header (Encabezado):** Define el tipo de token y el algoritmo de firma. Visible en Base64.
- **Payload (Claims):** Contiene datos de sesión, roles y expiración obligatoria. Advertencia: NO está encriptado, por lo que nunca se deben incluir contraseñas.
- **Signature (Firma):** Firma criptográfica que garantiza que nadie alteró el token en tránsito.

<!-- PAGE: 16 -->
## Zero Trust Architecture (ZTA)

El fin del perímetro de red tradicional:
- **El Paradigma Obsoleto (Castillo y Foso):** Premisa de que si estás dentro de la red corporativa eres confiable. Fallo: el movimiento lateral es ilimitado si un atacante cruza la VPN.
- **El Nuevo Estándar (NIST SP 800-207):** Premisa "nunca confíes, siempre verifica". Solución: autenticación individual por recurso y sesión, sin importar la ubicación física.

<!-- PAGE: 17 -->
## Los 7 Principios de Zero Trust según NIST SP 800-207

Las reglas inquebrantables de la arquitectura sin confianza implícita:
1. Todo es un recurso (laptop, API, base de datos).
2. Comunicación siempre cifrada.
3. Acceso otorgado por sesión individual.
4. Decisiones dinámicas y contextuales.
5. Autenticación y autorización estricta siempre.
6. Monitoreo continuo de postura del dispositivo.
7. Recolección de telemetría constante.

<!-- PAGE: 18 -->
## Los 5 Pilares de CISA ZTMM v2.0

Modelo de madurez Zero Trust (Zero Trust Maturity Model v2.0) para implementación estructural en un banco:
1. **Identidad:** ¿Quién entra? MFA y Passkeys.
2. **Dispositivos:** ¿Con qué equipo? Parches al día y disco cifrado.
3. **Redes:** ¿Desde dónde? Microsegmentación estricta.
4. **Aplicaciones:** ¿A qué servicio? Autorización granular inyectada.
5. **Datos:** ¿Qué información? Cifrado y DLP.

<!-- PAGE: 19 -->
## Contención del Daño: Microsegmentación y Acceso JIT

Técnicas para aislar ataques y limitar la exposición:
- **Microsegmentación:** Dividir la red en zonas diminutas. Un compromiso en el servidor de correo no permite movimiento lateral hacia el core bancario (movimiento lateral bloqueado).
- **Acceso Just-In-Time (JIT):** El fin de los superusuarios permanentes. Los permisos elevados se otorgan solo por horas (por ejemplo, ventana temporal de 02:00:00) bajo aprobación y son auto-revocables al vencer el tiempo.

<!-- PAGE: 20 -->
## Zero Trust vs VPN en BancaMiaColombia

Transición de confiar en la red a verificar cada solicitud de manera individual:
- **Modelo VPN Clásico:** El usuario remoto se conecta a la VPN, recibe una IP interna y obtiene acceso indiscriminado a la intranet bancaria.
- **Modelo ZTA (ZTNA):** El usuario remoto no entra a la red entera. El Gateway ZTNA realiza validación MFA, verifica el estado del equipo y ejecuta verificación continua, otorgando acceso exclusivo a una sola aplicación mientras mantiene los demás segmentos aislados y con acceso denegado.

<!-- PAGE: 21 -->
## Cifrado en Tránsito y en Reposo

Protección criptográfica incluso si el medio físico es comprometido:
- **Datos en Tránsito (La Red) — Estándar TLS 1.3:** Elimina algoritmos obsoletos, ofrece un handshake más veloz de 1-RTT y exige Forward Secrecy obligatorio.
- **Datos en Reposo (El Almacenamiento) — Estándar AES-256:** Protege bases de datos RDS y almacenamiento S3. Regla crítica: un backup sin cifrar es la mayor vulnerabilidad de una infraestructura.
