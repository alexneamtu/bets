from typing import List, Optional, Union

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Application
    env: str = "development"
    debug: bool = True
    log_level: str = "INFO"
    sentry_dsn: str = ""

    # Authentication (Clerk)
    clerk_domain: str = ""  # e.g., "your-app.clerk.accounts.dev"

    # Server
    api_host: str = "0.0.0.0"  # nosec B104
    api_port: int = 8000
    cors_origins: Union[List[str], str] = ["http://localhost:5173", "http://localhost:3000"]
    allowed_hosts: List[str] = []  # Empty = disable TrustedHostMiddleware, set in production

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        """Parse CORS origins from comma-separated string or list"""
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    # Algorithm Parameters
    league_avg_goals: float = 2.7
    home_advantage: float = 1.3
    max_goals: int = 6

    # Betting Parameters
    default_bankroll: float = 1000.0
    kelly_fraction: float = 0.25
    min_edge_threshold: float = 0.10  # 10% edge threshold for value bets
    confidence_threshold_high: float = 0.10
    confidence_threshold_medium: float = 0.05

    # Telegram
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Scheduler
    scheduler_timezone: str = "Europe/Bucharest"
    daily_scrape_hour: int = 9
    daily_scrape_minute: int = 0
    results_check_hour: int = 0
    results_check_minute: int = 0
    match_refresh_interval_minutes: int = 15

    # Value Betting
    max_value_bets: int = 10
    daily_budget_ron: float = 50.0

    # Mock Data
    use_mock_data: bool = True
    mock_match_count: int = 8

    # Google Custom Search API
    google_search_api_key: str = ""
    google_search_cx: str = ""
    google_search_enabled: bool = True

    # LLM API (for search processing)
    deepseek_api_key: str = ""
    anthropic_api_key: str = ""  # Keep as fallback option
    llm_provider: str = "deepseek"  # "deepseek" or "anthropic"
    llm_processing_enabled: bool = True

    # Football Data API (for match results)
    football_data_api_key: str = ""

    # Scraping Configuration
    scraping_enabled: bool = True
    scraping_timeout: int = 30
    scraping_headless: bool = True
    scraping_max_retries: int = 2
    scraping_rate_limit_per_hour: int = 20

    # Cache Configuration
    scraping_cache_ttl: int = 900  # 15 minutes
    scraping_stale_threshold: int = 3600  # 1 hour

    # Data persistence
    data_dir: str = "/app/data"  # Persistent data directory

    # Browser Configuration
    scraping_user_agents: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36,"
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36,"
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"
    )

    # Playwright Configuration
    playwright_browsers_path: Optional[str] = None
    playwright_viewport_width: int = 1920
    playwright_viewport_height: int = 1080

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
    )

    def get_user_agents(self) -> List[str]:
        """Parse comma-separated user agents into list"""
        return [ua.strip() for ua in self.scraping_user_agents.split(",")]


settings = Settings()
