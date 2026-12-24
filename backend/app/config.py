"""Application configuration loaded cleanly from environment variables."""
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    APP_NAME: str = "ScholarPulse"
    API_VERSION: str = "v1"
    ENVIRONMENT: str = "development"

    # Primary Database: MySQL 8.0+
    DATABASE_URL: str = "mysql+pymysql://root:password@localhost:3306/learnanalytics_db"

    # JWT Session & Token Security
    JWT_SECRET_KEY: str = "dev-only-secret-change-in-production-9f8e7d6c5b4a"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "scholarpulse-api"
    JWT_AUDIENCE: str = "scholarpulse-clients"
    JWT_ACCESS_EXPIRE_MINUTES: int = 30
    BCRYPT_ROUNDS: int = 12

    # Account Lockout & CAPTCHA Security
    MAX_FAILED_LOGIN_ATTEMPTS: int = 5
    ACCOUNT_LOCKOUT_MINUTES: int = 15
    CAPTCHA_TTL_SECONDS: int = 300
    ENFORCE_CAPTCHA: bool = True

    # Rate Limiting
    AUTH_RATE_LIMIT_PER_MIN: int = 20
    AI_RATE_LIMIT_PER_MIN: int = 15

    # Logging & Auto-Purge Monitoring
    LOG_DIR: str = str(BASE_DIR / "logs")
    LOG_RETENTION_DAYS: int = 7

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # AI Integration (optional Gemini key; falls back cleanly to built-in NLP engine)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"

    AUTO_SEED: bool = True
    UPLOAD_DIR: str = str(BASE_DIR / "uploads")

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]
        # Never allow wildcard '*' with credentialed CORS requests
        return [o for o in origins if o != "*"]

    @property
    def is_mysql(self) -> bool:
        return self.DATABASE_URL.startswith("mysql")

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"


settings = Settings()

if settings.is_production and (
    len(settings.JWT_SECRET_KEY) < 32 or "change-in-production" in settings.JWT_SECRET_KEY
):
    raise RuntimeError(
        "Refusing to start in production with a weak or default JWT_SECRET_KEY. "
        "Generate a strong random secret (>=32 chars) in environment variables."
    )

Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
Path(settings.LOG_DIR).mkdir(parents=True, exist_ok=True)
