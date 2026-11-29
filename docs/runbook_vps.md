# Runbook de Despliegue Permanente en VPS (Ruta 1 — Docker Compose)

Este runbook permite reproducir desde cero el despliegue permanente del agente, la base vectorial Qdrant y el modelo `Qwen2.5-3B-Instruct` ajustado con QLoRA (`GGUF Q4_K_M`) en un VPS Linux distinto al equipo local.

---

## 1. Requisitos mínimos y proveedores recomendados

Según `Reto_Infra.md`, el VPS debe contar con **al menos 4 vCPU y 8 GB de RAM** y almacenamiento SSD ≥ 25 GB.

| Opción | Plan sugerido | Recursos | Notas |
|---|---|---|---|
| **Hetzner Cloud** (económico) | `CX32` o `CPX31` (Ubuntu 24.04 LTS) | 4 vCPU, 8 GB RAM, 80 GB SSD | Muy estable en CPU (~7–14 USD/mes, cobro por hora). |
| **Azure for Students** (créditos educativos) | `Standard_B4ms` o `D4s_v3` | 4 vCPU, 8–16 GB RAM | Cubierto con USD 100 de crédito estudiantil sin tarjeta. |
| **DigitalOcean** (GitHub Student Pack) | Droplet Regular/Premium 4 vCPU / 8 GB | 4 vCPU, 8 GB RAM | Cubierto con USD 200 del Student Pack. |
| **Oracle Cloud Always Free** | VM `A1.Flex` (ARM64 Ampere) | 4 OCPU, 24 GB RAM | Gratuito permanente; nuestro `Dockerfile`, `qdrant` y `ollama` soportan `linux/arm64`. |

---

## 2. Aprovisionamiento y endurecimiento inicial (Ubuntu 24.04)

Conéctate por SSH como `root` la primera vez y crea un usuario no-root con firewall estricto y swap de seguridad:

```bash
# 1. Actualizar sistema y crear usuario no-root
apt update && apt upgrade -y
adduser deploy
usermod -aG sudo deploy
rsync --archive --chown=deploy:deploy ~/.ssh /home/deploy

# 2. Firewall UFW (solo SSH entrante; Telegram long polling y Gemini solo usan salidas HTTPS)
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw --force enable
ufw status

# 3. Swap de seguridad de 4 GB (protege ante picos de memoria en CPU)
fallocate -l 4G /swapfile
chmod 600 /swapfile
mkswap /swapfile
swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
free -h
```

---

## 3. Instalación de Docker Engine y Docker Compose

Cambia al usuario `deploy` (`ssh deploy@<IP_VPS>`) e instala Docker desde el repositorio oficial:

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker "$USER"
# Cierra sesión SSH y vuelve a entrar para aplicar el grupo docker
docker --version
docker compose version
```

---

## 4. Despliegue del repositorio, `.env` y modelos GGUF

```bash
# 1. Clonar repositorio
git clone <URL_DE_TU_REPO> ~/infra-ti-agent
cd ~/infra-ti-agent

# 2. Configurar variables de entorno (NUNCA subir .env a Git)
cp .env.example .env
nano .env
# Completa: GEMINI_API_KEY, TELEGRAM_BOT_TOKEN, OLLAMA_MODEL=qwen2.5-3b-infra-ft

# 3. Transferir los archivos GGUF Q4_K_M desde tu equipo local (o descargar desde Drive)
mkdir -p models
# Ejemplo desde Windows PowerShell local:
# scp .\models\qwen2.5-3b-infra-ft-q4_k_m.gguf deploy@<IP_VPS>:~/infra-ti-agent/models/
# scp .\models\qwen2.5-3b-base-q4_k_m.gguf     deploy@<IP_VPS>:~/infra-ti-agent/models/

# 4. Verificar integridad SHA-256 contra ARTIFACT_HASHES.json de Colab
sha256sum models/*.gguf
```

---

## 5. Arranque de servicios, registro de modelos e ingesta del corpus

```bash
# 1. Levantar primero Qdrant y Ollama
docker compose up -d qdrant ollama
docker compose ps

# 2. Registrar en Ollama el modelo ajustado Y el modelo base (con Modelfiles idénticos)
docker compose exec ollama ollama create qwen2.5-3b-infra-ft -f /configs/Modelfile.finetuned
docker compose exec ollama ollama create qwen2.5-3b-base     -f /configs/Modelfile.base
docker compose exec ollama ollama list

# 3. Construir y levantar el contenedor del agente (Telegram long polling)
docker compose up -d --build agent

# 4. Ingestar el corpus verificable en Qdrant (idempotente)
docker compose exec agent python scripts/ingest.py --query "Teorema CAP partición"

# 5. Ejecutar smoke test end-to-end (Qdrant + Ollama + RAG + tools + traza)
docker compose exec agent python scripts/smoke_test.py
```

---

## 6. Evidencia de despliegue y prueba de persistencia ante reinicio

Guarda estas salidas como evidencia en `docs/evidencias/vps/`:

```bash
nproc
lscpu | grep -E "Model name|CPU\(s\):"
free -h
docker compose ps
docker stats --no-stream
docker compose logs --tail=50 agent
```

Prueba obligatoria de reinicio automático:
```bash
sudo reboot
# Espera ~60 s, reconecta por SSH y comprueba:
docker compose ps
# Envía un mensaje real desde Telegram con tu equipo local apagado.
```

---

## 7. Plan B: Endpoint externo con escalado a cero

Si el VPS no logra sostener el modelo en CPU con latencia aceptable:
1. Mantén `agent` + `qdrant` + herramientas corriendo permanentemente en el VPS (`docker compose up -d qdrant agent`).
2. Sirve `qwen2.5-3b-infra-ft-q4_k_m.gguf` en un endpoint externo compatible con OpenAI (p. ej. Modal o RunPod Serverless con `llama-server`).
3. Edita `.env` en el VPS sin modificar código:
   ```env
   GENERATOR_PROVIDER=openai_compat
   OPENAI_COMPAT_BASE_URL=https://<tu-endpoint>/v1
   OPENAI_COMPAT_API_KEY=<tu-token>
   ```
4. Reinicia solo `agent` (`docker compose up -d agent`), mide y reporta **por separado** la latencia de arranque en frío (*cold start*) y mantén el endpoint precalentado antes de la sustentación.

---

## 8. Checklist previo a la sustentación

### 24 horas antes
- [ ] Verificar `docker compose ps` (los 3 contenedores `Up (healthy)`).
- [ ] Ejecutar `docker compose exec agent python scripts/smoke_test.py`.
- [ ] Confirmar cuotas vigentes de `GEMINI_API_KEY`.
- [ ] Confirmar espacio en disco (`df -h`) y memoria libre (`free -h`).
- [ ] Grabar un video corto de respaldo de la demo real en Telegram (contingencia de red).

### 1 hora antes
- [ ] Enviar una consulta de calentamiento por Telegram para verificar que Ollama tiene `qwen2.5-3b-infra-ft` cargado en RAM (`docker compose exec ollama ollama ps`).
- [ ] Probar una consulta RAG, una de herramienta y una fuera de alcance desde el móvil.
- [ ] Verificar que `traces/conversations.jsonl` registró las consultas recientes.
