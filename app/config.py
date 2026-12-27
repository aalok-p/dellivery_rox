from functools import lru_cache
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
    app_name: str = "dellivery_rescue"
    pii_salt: str = "dellivery-rescue"
    supabase_db_url: SecretStr = SecretStr("")
    tms_base_url: str = "https://d2fx6o52qv8n2b.cloudfront.net"
    tms_api_key: SecretStr = SecretStr("")
    tms_rate_limit: int = 28
    tms_timeout: float = 10.0
    openrouter_api_key: SecretStr = SecretStr("")
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "z-ai/glm-5.3:free"
    openrouter_timeout: float = 30.0
    telegram_bot_token: SecretStr = SecretStr("")
    reminder_delay_minutes: int = 30
    no_reply_delay_minutes: int = 60
    llm_input_usd_per_million: float = 0.0
    llm_output_usd_per_million: float = 0.0
    usd_to_inr: float = 88.0
    scheduler_enabled: bool = True
    scheduler_interval_seconds: int = 60

@lru_cache
def get_settings() -> Settings:
    return Settings()
