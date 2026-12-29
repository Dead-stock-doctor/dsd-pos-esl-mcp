"""Settings for pos_esl_mcp, read from the environment (see .env.example)."""
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "dev"
    log_level: str = "INFO"
    redis_url: str = "redis://redis:6379/0"
    simulator_url: str = "http://simulator:8004"
    # simulator: the simulator's shelf labels (default). real: the store's POS/ESL gateway, used only when
    # POS_ESL_WEBHOOK_URL is set; otherwise the simulator is used and the fallback is logged.
    pos_esl_adapter: Literal["simulator", "real"] = "simulator"
    pos_esl_webhook_url: str = ""
    pos_esl_token: str = ""  # secret, sent as a bearer token when set


settings = Settings()
