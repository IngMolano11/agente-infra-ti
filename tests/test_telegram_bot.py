"""Pruebas unitarias del bot de Telegram (split, rate limiter, typing y handlers)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from agent.channels.telegram_bot import (
    TelegramAgentBot,
    UserRateLimiter,
    split_telegram_message,
)
from agent.config import Settings
from agent.schemas import AgentResponse, LatencyBreakdown, QueryClass, TraceEvent


def test_split_telegram_message_respects_max_len() -> None:
    long_text = "\n\n".join([f"Párrafo {i}: " + ("texto técnico " * 30) for i in range(15)])
    chunks = split_telegram_message(long_text, max_len=1000)
    assert len(chunks) > 1
    assert all(len(c) <= 1000 for c in chunks)
    assert "Párrafo 0:" in chunks[0]
    assert "Párrafo 14:" in chunks[-1]


def test_user_rate_limiter_sliding_window() -> None:
    limiter = UserRateLimiter(max_requests=2, window_seconds=60.0)
    assert limiter.allow(100, now=0.0) is True
    assert limiter.allow(100, now=10.0) is True
    assert limiter.allow(100, now=20.0) is False
    assert limiter.allow(100, now=61.0) is True


class DummyOrchestrator:
    def handle(self, question: str, **_kwargs) -> AgentResponse:
        trace = TraceEvent(
            conversation_id="tg-1",
            question=question,
            route_class=QueryClass.DIRECTA,
            confidence=1.0,
            decision_action="direct_response",
            generator_model="qwen2.5-3b-test",
            latency_ms=LatencyBreakdown(total_ms=10.0),
            response="Respuesta de prueba",
        )
        return AgentResponse(
            answer="Respuesta de prueba",
            route_class=QueryClass.DIRECTA,
            decision_action="direct_response",
            trace=trace,
        )


@pytest.mark.asyncio
async def test_telegram_handle_text_sends_typing_and_reply() -> None:
    bot = TelegramAgentBot(orchestrator=DummyOrchestrator(), settings=Settings(_env_file=None))
    reply_mock = AsyncMock()
    action_mock = AsyncMock()

    update = SimpleNamespace(
        message=SimpleNamespace(text="Hola", reply_text=reply_mock),
        effective_chat=SimpleNamespace(id=12345),
        effective_user=SimpleNamespace(id=999),
    )
    context = SimpleNamespace(bot=SimpleNamespace(send_chat_action=action_mock))

    await bot.handle_text(update, context)
    assert action_mock.await_count >= 1
    reply_mock.assert_awaited_once_with("Respuesta de prueba")


@pytest.mark.asyncio
async def test_telegram_non_text_responds_politely() -> None:
    bot = TelegramAgentBot(orchestrator=DummyOrchestrator(), settings=Settings(_env_file=None))
    reply_mock = AsyncMock()
    update = SimpleNamespace(message=SimpleNamespace(reply_text=reply_mock))
    context = SimpleNamespace()

    await bot.handle_non_text(update, context)
    assert reply_mock.await_count == 1
    assert "solo puedo procesar mensajes de texto" in reply_mock.call_args.args[0].lower()
