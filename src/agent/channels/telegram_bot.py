"""Canal oficial de Telegram con long polling y acción `typing` periódica.

Desacoplado de `src/agent/decision.py`: el bot solo gestiona mensajería,
rate limiting, historial corto por chat, indicador `typing` mientras el modelo
3B infiere en CPU y división segura de respuestas largas.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict, deque

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from agent.config import Settings, get_settings
from agent.decision import AgentOrchestrator

logger = logging.getLogger(__name__)

TELEGRAM_MAX_LEN = 4096
TYPING_INTERVAL_SECONDS = 4.0
SLOW_NOTICE_SECONDS = 25.0
RATE_LIMIT_MAX_REQUESTS = 8
RATE_LIMIT_WINDOW_SECONDS = 60.0
MAX_HISTORY_TURNS = 3

WELCOME_MESSAGE = (
    "¡Hola! Soy tu agente académico de **Infraestructura de TI y Sistemas Distribuidos**.\n\n"
    "Puedo ayudarte con:\n"
    "1. **Consultas conceptuales con citas verificables** del corpus del curso y estándares (NIST, RFCs, Raft, CNCF, INCIBE).\n"
    "2. **Cálculos de disponibilidad y SLA** (downtime permitido, porcentaje requerido, serie, paralelo y N réplicas).\n"
    "3. **Cálculos de subredes IPv4/CIDR y VLSM** (inspección, división fija y asignación por hosts).\n\n"
    "Usa /ayuda para ver ejemplos de preguntas."
)

HELP_MESSAGE = (
    "**Ejemplos de consultas que puedes hacerme:**\n"
    "- *Conceptual (RAG):* «¿Qué diferencia hay entre RBAC y ABAC según la presentación de seguridad?»\n"
    "- *Disponibilidad/SLA:* «Calcula el downtime anual y mensual de un SLA de 99.95%»\n"
    "- *Subredes IPv4:* «Aplica VLSM a 192.168.10.0/24 para 100, 50 y 12 hosts»\n"
    "- *Mixta:* «Explica qué es un Health Check L7 y calcula 3 réplicas al 99%»\n\n"
    "*Nota:* La respuesta final se genera con el modelo 3B ajustado en CPU, por lo que puede tardar unos segundos."
)


def split_telegram_message(text: str, max_len: int = TELEGRAM_MAX_LEN) -> list[str]:
    """Divide mensajes largos respetando saltos de línea para no superar 4096 caracteres."""
    clean = (text or "").strip()
    if not clean:
        return ["(Respuesta vacía)"]
    if len(clean) <= max_len:
        return [clean]

    parts: list[str] = []
    remaining = clean
    while len(remaining) > max_len:
        cut = remaining.rfind("\n\n", 0, max_len)
        if cut < max_len // 3:
            cut = remaining.rfind("\n", 0, max_len)
        if cut < max_len // 3:
            cut = remaining.rfind(" ", 0, max_len)
        if cut <= 0:
            cut = max_len
        parts.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        parts.append(remaining)
    return parts


class UserRateLimiter:
    """Límite de tasa en ventana deslizante por usuario para proteger el CPU del VPS."""

    def __init__(
        self,
        max_requests: int = RATE_LIMIT_MAX_REQUESTS,
        window_seconds: float = RATE_LIMIT_WINDOW_SECONDS,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[int, deque[float]] = defaultdict(deque)

    def allow(self, user_id: int, now: float | None = None) -> bool:
        ts = now if now is not None else time.monotonic()
        bucket = self._hits[user_id]
        cutoff = ts - self.window_seconds
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            return False
        bucket.append(ts)
        return True


class TelegramAgentBot:
    """Envoltorio desacoplado de `python-telegram-bot` sobre `AgentOrchestrator`."""

    def __init__(
        self,
        orchestrator: AgentOrchestrator,
        settings: Settings | None = None,
        rate_limiter: UserRateLimiter | None = None,
    ) -> None:
        self.orchestrator = orchestrator
        self.settings = settings or get_settings()
        self.rate_limiter = rate_limiter or UserRateLimiter()
        self._histories: dict[int, deque[dict[str, str]]] = defaultdict(
            lambda: deque(maxlen=MAX_HISTORY_TURNS * 2)
        )
        self._active_users: set[int] = set()

    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message:
            await update.message.reply_text(WELCOME_MESSAGE)

    async def cmd_ayuda(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message:
            await update.message.reply_text(HELP_MESSAGE)

    async def handle_non_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message:
            await update.message.reply_text(
                "Por ahora solo puedo procesar mensajes de texto. "
                "Escribe tu pregunta sobre Infraestructura de TI, SLA o subredes IPv4."
            )

    async def handle_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.message or not update.effective_chat or not update.effective_user:
            return

        chat_id = update.effective_chat.id
        user_id = update.effective_user.id
        question = (update.message.text or "").strip()
        if not question:
            return

        if user_id in self._active_users:
            await update.message.reply_text(
                "Todavía estoy generando tu respuesta anterior en CPU. Espera unos segundos por favor."
            )
            return

        if not self.rate_limiter.allow(user_id):
            await update.message.reply_text(
                "Has alcanzado el límite temporal de consultas por minuto. "
                "Espera un momento e inténtalo de nuevo."
            )
            return

        self._active_users.add(user_id)
        done_event = asyncio.Event()
        notice_sent = False

        async def _typing_keepalive() -> None:
            nonlocal notice_sent
            started = time.monotonic()
            while not done_event.is_set():
                try:
                    await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
                except Exception:  # noqa: BLE001
                    logger.debug("No se pudo enviar ChatAction.TYPING", exc_info=True)
                if not notice_sent and (time.monotonic() - started) >= SLOW_NOTICE_SECONDS:
                    notice_sent = True
                    try:
                        await update.message.reply_text(
                            "Sigo procesando tu consulta con el modelo local en CPU, un momento más..."
                        )
                    except Exception:  # noqa: BLE001
                        logger.debug("No se pudo enviar aviso de espera", exc_info=True)
                try:
                    await asyncio.wait_for(done_event.wait(), timeout=TYPING_INTERVAL_SECONDS)
                except TimeoutError:
                    continue

        typing_task = asyncio.create_task(_typing_keepalive())
        try:
            history_snapshot = list(self._histories[chat_id])
            response = await asyncio.wait_for(
                asyncio.to_thread(
                    self.orchestrator.handle,
                    question=question,
                    history=history_snapshot,
                    conversation_id=f"tg-{chat_id}",
                    user_id=user_id,
                ),
                timeout=self.settings.generator_timeout_seconds + 20.0,
            )
            answer_text = response.answer
            self._histories[chat_id].append({"role": "user", "content": question})
            self._histories[chat_id].append({"role": "assistant", "content": answer_text[:600]})
        except TimeoutError:
            answer_text = (
                "La generación excedió el tiempo máximo configurado en CPU. "
                "Por favor intenta nuevamente con una pregunta más concreta."
            )
        except Exception:  # noqa: BLE001
            logger.exception("Error inesperado atendiendo mensaje de Telegram")
            answer_text = (
                "Ocurrió un error interno al procesar tu mensaje. "
                "El incidente quedó registrado; intenta de nuevo en unos momentos."
            )
        finally:
            done_event.set()
            await typing_task
            self._active_users.discard(user_id)

        for chunk in split_telegram_message(answer_text):
            await update.message.reply_text(chunk)

    def build_application(self) -> Application:
        token = self.settings.telegram_bot_token
        if not token or token.startswith("your_"):
            raise ValueError("TELEGRAM_BOT_TOKEN no está configurado en .env.")
        app = Application.builder().token(token).build()
        app.add_handler(CommandHandler("start", self.cmd_start))
        app.add_handler(CommandHandler(["ayuda", "help"], self.cmd_ayuda))
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_text))
        app.add_handler(MessageHandler(~filters.TEXT & ~filters.COMMAND, self.handle_non_text))
        return app


def main() -> None:
    logging.basicConfig(
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        level=logging.INFO,
    )
    # Evitar que httpx/httpcore impriman la URL con el token del bot en los logs de Docker.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    settings = get_settings()
    orchestrator = AgentOrchestrator(settings=settings)
    bot = TelegramAgentBot(orchestrator=orchestrator, settings=settings)
    app = bot.build_application()
    logger.info(
        "Iniciando bot de Telegram en modo long polling (modelo generador: %s)",
        settings.ollama_model,
    )
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
