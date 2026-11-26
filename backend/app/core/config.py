from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_debug: bool = True
    secret_key: str = "dev-secret-key-change-in-production"
    cors_origins: str = "http://localhost:5173,http://localhost:80"

    # Databases
    database_url: str = "postgresql+asyncpg://lexintel:lexintel_dev@localhost:5432/lexintel"
    database_sync_url: str = "postgresql+psycopg://lexintel:lexintel_dev@localhost:5432/lexintel"
    redis_url: str = "redis://localhost:6379/0"

    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "lexintel_neo4j_dev"

    # S3 / MinIO
    s3_endpoint_url: str = "http://localhost:9000"
    s3_bucket: str = "lexintel-documents"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_region: str = "ap-south-1"

    # Auth
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 7
    max_failed_logins: int = 10

    # LLM
    llm_provider: Literal["gemini", "openai_compatible", "mock"] = "mock"
    llm_model: str = "gemini-2.0-flash"
    llm_api_key: str = ""
    llm_base_url: str = ""

    # Embeddings & Reranker
    embedding_provider: Literal["sentence_transformers", "mock"] = "mock"
    embedding_model: str = "BAAI/bge-m3"
    embedding_model_revision: str = "main"
    embedding_dim: int = 1024
    reranker_provider: Literal["sentence_transformers", "mock"] = "mock"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"

    # Ingestion
    ocr_engine: str = "tesseract"
    ocr_languages: str = "eng"
    ocr_min_chars_per_page: int = 25
    ocr_low_confidence_threshold: float = 0.70
    max_upload_mb: int = 100
    max_pages: int = 2000

    # Retrieval & Agents
    rrf_k: int = 60
    retrieval_low_confidence_threshold: float = 0.30
    agent_max_subquestions: int = 8
    agent_max_iterations: int = 3

    # Observability
    langfuse_host: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    otel_exporter_otlp_endpoint: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
