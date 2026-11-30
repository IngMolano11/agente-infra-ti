"""Pruebas base de configuración, esquemas y sanidad del entorno."""

from pathlib import Path

from agent.config import Settings
from agent.schemas import QueryClass, RagChunk, RouteDecision


def test_settings_defaults() -> None:
    cfg = Settings(_env_file=None)
    assert cfg.gemini_router_model == "gemini-3.5-flash-lite"
    assert cfg.gemini_embedding_model == "gemini-embedding-001"
    assert cfg.rag_top_k == 5
    assert cfg.generator_provider == "ollama"


def test_rag_chunk_citation_label() -> None:
    chunk = RagChunk(
        chunk_id="c1",
        doc_id="nist-sp-800-145",
        title="NIST SP 800-145",
        section="Essential Characteristics",
        page=2,
        text="On-demand self-service...",
        score=0.87,
    )
    assert chunk.citation_label == "[NIST SP 800-145, Essential Characteristics, p. 2]"


def test_route_decision_validation() -> None:
    decision = RouteDecision(
        query_class=QueryClass.CALCULO,
        confidence=0.92,
        reason="Solicita calcular subredes IPv4 CIDR.",
        tool_name="subnets",
        tool_args={"operation": "inspect", "network": "192.168.1.0/24"},
    )
    assert decision.query_class == QueryClass.CALCULO
    assert decision.tool_name == "subnets"


def test_env_example_exists_and_has_no_real_keys() -> None:
    content = Path(".env.example").read_text(encoding="utf-8")
    assert "GEMINI_API_KEY=" in content
    assert "TELEGRAM_BOT_TOKEN=" in content
    assert "AIza" not in content
