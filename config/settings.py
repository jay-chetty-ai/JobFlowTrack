"""Application configuration via environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """JobFlowTrack application settings. All config via JOBFLOWTRACK_ prefixed env vars."""

    # Database
    database_url: str = Field(default="sqlite:///./jobflowtrack.db", description="SQLAlchemy database URL")

    # Email
    email_address: str = Field(default="", description="Dedicated job-search email address")

    # LLM Provider
    llm_provider: Literal["gemini", "claude", "openai", "ollama"] = Field(
        default="gemini", description="Active LLM provider"
    )
    llm_model: str = Field(default="gemini-2.0-flash", description="LLM model name")

    # API Keys
    gemini_api_key: str = Field(default="", description="Google Gemini API key")
    anthropic_api_key: str = Field(default="", description="Anthropic Claude API key")
    openai_api_key: str = Field(default="", description="OpenAI API key")

    # Ollama
    ollama_base_url: str = Field(default="http://localhost:11434", description="Ollama server URL")

    # Gmail OAuth2
    gmail_client_id: str = Field(default="", description="Gmail OAuth2 client ID")
    gmail_client_secret: str = Field(default="", description="Gmail OAuth2 client secret")

    # Server
    api_host: str = Field(default="0.0.0.0", description="FastAPI host")
    api_port: int = Field(default=8000, description="FastAPI port")
    dashboard_port: int = Field(default=8501, description="Streamlit port")

    # Notifications
    clawdbot_webhook_url: str = Field(default="", description="Clawdbot webhook URL for WhatsApp notifications")

    # Resume Storage
    resume_dir: str = Field(default="./resumes", description="Directory for stored resumes")

    # Logging
    log_level: str = Field(default="INFO", description="Log level: DEBUG, INFO, WARNING, ERROR, CRITICAL")
    log_file: str = Field(default="", description="Log file path (enables rotation). Empty = stdout only")
    log_json: bool = Field(default=True, description="Use JSON log format (True) or plain text (False)")

    # Rate Limiting
    rate_limit_default: str = Field(default="60/minute", description="Default API rate limit (e.g., '60/minute')")
    rate_limit_scoring: str = Field(default="10/minute", description="Rate limit for scoring endpoint (LLM calls)")

    # Backup
    backup_dir: str = Field(default="./backups", description="Directory for database backups")
    backup_retention: int = Field(default=30, description="Number of backups to retain")

    # Email polling
    email_poll_interval: int = Field(default=5, description="Email poll interval in minutes")

    # URL Extraction
    extract_timeout: int = Field(default=15, description="HTTP timeout for URL fetching (seconds)")
    extract_max_chars: int = Field(default=15000, description="Max page text chars to send to LLM")
    extract_user_agent: str = Field(
        default="Mozilla/5.0 (compatible; JobFlowTrack/1.0)",
        description="User-Agent header for URL fetching"
    )
    extract_use_playwright: bool = Field(default=True, description="Use Playwright headless browser as fallback for JS-rendered pages")

    model_config = {
        "env_prefix": "JOBFLOWTRACK_",
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
    }


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
