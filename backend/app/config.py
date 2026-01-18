from typing import List

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Application
    env: str = "development"
    debug: bool = True
    log_level: str = "INFO"
    sentry_dsn: str = ""

    # Server
    api_host: str = "0.0.0.0"  # nosec B104
    api_port: int = 8000
    cors_origins: List[str] = ["http://localhost:5173", "http://localhost:3000"]

    # Algorithm Parameters
    league_avg_goals: float = 2.7
    home_advantage: float = 1.3
    max_goals: int = 6

    # Betting Parameters
    default_bankroll: float = 1000.0
    kelly_fraction: float = 0.25
    min_edge_threshold: float = 5.0
    confidence_threshold_high: float = 0.10
    confidence_threshold_medium: float = 0.05

    # Mock Data
    use_mock_data: bool = True
    mock_match_count: int = 8

    class Config:
        env_file = ".env"
        case_sensitive = False


settings = Settings()
