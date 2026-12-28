"""Centralized configuration for FinTrace-Bench."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


DEFAULT_PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(DEFAULT_PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Paths
    project_root: str = str(DEFAULT_PROJECT_ROOT)
    dataset_path: str = r"D:\personal work\Fellowship\FinTrace_Bench_Docs_and_Dataset"
    storage_root: str = str(DEFAULT_PROJECT_ROOT / "storage")
    database_url: str = ""
    chroma_persist_directory: str = ""

    # Ollama / LLM
    ollama_base_url: str = "http://localhost:11434"
    default_llm_model: str = "llama3.1:8b"
    default_embedding_model: str = "nomic-embed-text:latest"
    llm_temperature: float = 0.0
    llm_timeout_seconds: int = 120
    # Optional external API keys (never required for baseline execution)
    openai_api_key: str = ""
    anthropic_api_key: str = ""

    # Server
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    frontend_port: int = 5173
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Retrieval & Agent defaults
    chunk_size: int = 800
    chunk_overlap: int = 120
    default_top_k: int = 5
    default_retrieval_strategy: str = "hybrid"
    agent_max_iterations: int = 4
    app_version: str = "0.1.0"
    log_level: str = "INFO"

    @property
    def resolved_project_root(self) -> Path:
        return Path(self.project_root).resolve()

    @property
    def resolved_dataset_path(self) -> Path:
        return Path(self.dataset_path).resolve()

    @property
    def resolved_storage_root(self) -> Path:
        p = Path(self.storage_root)
        if not p.is_absolute():
            p = (self.resolved_project_root / p).resolve()
        return p

    @property
    def resolved_database_path(self) -> Path:
        if self.database_url.startswith("sqlite:///"):
            raw = self.database_url.replace("sqlite:///", "", 1)
            p = Path(raw)
            if not p.is_absolute():
                p = (self.resolved_project_root / p).resolve()
            return p
        return (self.resolved_storage_root / "database" / "fintrace.db").resolve()

    @property
    def effective_database_url(self) -> str:
        if self.database_url and not self.database_url.startswith("sqlite:///"):
            return self.database_url
        db_path = self.resolved_database_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{db_path.as_posix()}"

    @property
    def resolved_chroma_dir(self) -> Path:
        if self.chroma_persist_directory:
            p = Path(self.chroma_persist_directory)
            if not p.is_absolute():
                p = (self.resolved_project_root / p).resolve()
            return p
        return (self.resolved_storage_root / "chroma").resolve()

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def ensure_storage_dirs(self) -> None:
        for sub in ("database", "chroma", "experiments", "reports", "logs"):
            (self.resolved_storage_root / sub).mkdir(parents=True, exist_ok=True)
        self.resolved_chroma_dir.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_storage_dirs()
    return settings
