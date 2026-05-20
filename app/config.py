from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    # Database
    database_url: str = "sqlite+aiosqlite:///auditflow.db"

    # Auth
    api_key: str = "dev-api-key-change-in-production"

    # File storage
    storage_root: str = "storage"
    max_attachment_size_mb: int = 10

    # AI
    ai_api_key: str | None = None
    ai_base_url: str | None = None
    ai_model: str = "qwen3.6-plus-2026-04-02"

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    @property
    def max_attachment_size_bytes(self) -> int:
        return self.max_attachment_size_mb * 1024 * 1024


settings = Settings()
