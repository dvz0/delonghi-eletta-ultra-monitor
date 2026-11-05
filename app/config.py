from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    mcl_email: str = ""
    mcl_password: str = ""
    mcl_serial: str = ""
    mcl_host: str = "192.168.1.71"
    mcl_pool: str = "EU"
    refresh_seconds: int = 120
    data_dir: str = "data"
    # Reserved.
    control_enabled: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
