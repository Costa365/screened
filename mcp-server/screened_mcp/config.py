from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    screened_api_url: str = "http://localhost:8000"
    # Comma-separated Host headers to accept. "name:*" matches any port.
    mcp_allowed_hosts: str = "localhost:*,127.0.0.1:*"
    # Decides what "today" means when a film is logged without a date.
    mcp_timezone: ZoneInfo = ZoneInfo("UTC")

    @property
    def allowed_hosts(self) -> list[str]:
        return [host.strip() for host in self.mcp_allowed_hosts.split(",") if host.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
