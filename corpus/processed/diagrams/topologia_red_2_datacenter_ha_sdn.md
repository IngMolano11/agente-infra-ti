# Diagrama del curso: Ejemplo Topología de Red 2 (DataCenter HA, SDN y Sucursal)

> **Fuente verificable:** `corpus/raw/curso/EJEMPLO DIAGRAMA DE TOPOLOGIA DE RED 2.png` (Material gráfico de la asignatura Infraestructura de TI — CT07052).

<!-- PAGE: 1 -->
## Arquitectura empresarial con Alta Disponibilidad (HA), SDN y conectividad redundante

Diagrama de topología empresarial dividida en un **DataCenter principal**, enlaces WAN redundantes y una **Sucursal 1**:

### 1. DataCenter Principal
- **Zona DMZ:** Aislada del núcleo interno; aloja tres servidores web **IIS Externo Producción** (`IIS Externo Front Producción`, `IIS Externo 2 Producción`, `IIS Externo 3 Producción`) distribuidos detrás de un **Balanceador de Carga**.
- **Perímetro y núcleo de red en Alta Disponibilidad (HA):**
  - **Firewall (HA) compatible SDN** conectado hacia la DMZ, el Switch Core y los enlaces externos.
  - **Switch Core (HA) compatible SDN** interconectando la virtualización y servicios de seguridad.
  - Servidores dedicados de **Proxy** y **Receiver SIEM compatible SDN** para visibilidad y seguridad.
- **Ambientes de Producción (`Hypervisor 1 compatible SDN`):**
  - Conectado a almacenamiento **SAN Storage** y **Virtual Switch 1**, con **SDN Services HA**.
  - Servicios productivos virtualizados: Monitoreo Producción, Biometría Producción, Active Directory Producción, Middleware Preproducción, Reporting Producción e IIS Preproducción.
  - Alta disponibilidad de base de datos mediante **DB1 y DB2 en Failover Cluster**.
- **Ambientes de Desarrollo, Pruebas y Preproductivo (`Hypervisor 2 compatible SDN`):**
  - Separado físicamente en un segundo hipervisor con su **SAN Storage** y **Virtual Switch 2**.
  - Aloja instancias aisladas de Monitoreo, Biometría, Autenticación, Middleware Preproducción, Reporting Pruebas e IIS Preproducción.

### 2. Conectividad WAN, Nube y Redundancia de Enlaces
- **Doble proveedor de Internet en DataCenter:** Enlaces redundantes **Internet CLARO** e **Internet TIGO**.
- **Servicios Cloud y acceso remoto:** Conexión hacia **Azure** y **Office 365**, y acceso para **Usuarios Internet (ISP)** mediante **VPN Client**.
- **Interconexión con Sucursal 1:** Enlace principal **MPLS VLAN Extendida**, respaldado por **Internet ETB** e **Internet Satelital**.

### 3. Sucursal 1
- Perímetro protegido por **Firewall (HA) compatible SDN** conectado a un **Switch Core (HA) compatible SDN** y un controlador **Active Directory** local.
- Capa de acceso segmentada con **Switches de Borde** para **Área de Administración** y **Área de Ingeniería**, más **Access Point compatible SDN** para telefonía/dispositivos inalámbricos.
