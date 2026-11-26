from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    keitaro_url: str = "https://keitaro-for-tests.etolegko.com"
    keitaro_api_key: str = ""
    keitaro_timeout: float = 20.0

    campaign_prefix: str = "test_kuliyev_"
    default_domain_id: int = 1813
    default_group_id: int = 10332
    default_traffic_source_id: int = 836
    geo_redirect_url: str = "https://google.com"

    database_url: str = "sqlite+aiosqlite:///./app.db"
    offers_cache_ttl: int = 300

    @property
    def keitaro_api_base(self) -> str:
        return self.keitaro_url.rstrip("/") + "/admin_api/v1"

    def campaign_admin_url(self, campaign_id: int) -> str:
        return f"{self.keitaro_url.rstrip('/')}/admin/#!/campaign.editor/{campaign_id}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
