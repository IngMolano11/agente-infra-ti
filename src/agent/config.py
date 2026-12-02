"""Configuración tipada del agente cargada desde variables de entorno (.env).

Centraliza todas las variables en un único modelo Pydantic para evitar acceder
directamente a `os.environ` en múltiples módulos y prevenir fugas de secretos.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Parámetros de ejecución del agente, RAG, router, generador y canal."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Google Gemini API (router JSON estructurado + embeddings RAG)
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_router_model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_ROUTER_MODEL")
    gemini_embedding_model: str = Field(
        default="gemini-embedding-001", alias="GEMINI_EMBEDDING_MODEL"
    )
    gemini_embedding_dim: int = Field(default=768, alias="GEMINI_EMBEDDING_DIM")

    # Canal Telegram
    telegram_bot_token: str = Field(default="", alias="TELEGRAM_BOT_TOKEN")

    # Base vectorial Qdrant
    qdrant_url: str = Field(default="http://localhost:6333", alias="QDRANT_URL")
    qdrant_collection: str = Field(default="infra_ti_corpus", alias="QDRANT_COLLECTION")

    # Generador final (modelo 3B ajustado en Ollama o Plan B OpenAI-compatible)
    generator_provider: Literal["ollama", "openai_compat"] = Field(
        default="ollama", alias="GENERATOR_PROVIDER"
    )
    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str = Field(default="qwen2.5-3b-infra-ft", alias="OLLAMA_MODEL")
    ollama_base_model: str = Field(default="qwen2.5-3b-base", alias="OLLAMA_BASE_MODEL")
    generator_temperature: float = Field(default=0.1, alias="GENERATOR_TEMPERATURE")
    generator_seed: int = Field(default=42, alias="GENERATOR_SEED")
    generator_num_ctx: int = Field(default=4096, alias="GENERATOR_NUM_CTX")
    generator_timeout_seconds: float = Field(default=180.0, alias="GENERATOR_TIMEOUT_SECONDS")

    # Plan B opcional (endpoint serverless OpenAI-compatible)
    openai_compat_base_url: str = Field(default="", alias="OPENAI_COMPAT_BASE_URL")
    openai_compat_api_key: str = Field(default="", alias="OPENAI_COMPAT_API_KEY")

    # RAG y lógica de decisión
    rag_top_k: int = Field(default=5, alias="RAG_TOP_K")
    rag_score_threshold: float = Field(default=0.65, alias="RAG_SCORE_THRESHOLD")
    router_confidence_threshold: float = Field(default=0.65, alias="ROUTER_CONFIDENCE_THRESHOLD")

    # Trazas y logging
    traces_path: Path = Field(default=Path("traces/conversations.jsonl"), alias="TRACES_PATH")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devuelve una instancia cacheada de Settings."""
    return Settings()
