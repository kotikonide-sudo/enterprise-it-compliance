from pydantic_settings import BaseSettings
from typing import List
import os


class Settings(BaseSettings):
    DATABASE_URL: str = "mysql+pymysql://compliance_user:SecurePassword123!@localhost:3306/it_compliance"
    SECRET_KEY: str = "change-this-in-production-minimum-32-characters-long"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    CORS_ORIGINS: str = "http://localhost:5173"
    AGENT_SECRET: str = "agent-registration-secret"
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"
    # Only enable behind a reverse proxy that overwrites X-Forwarded-For; otherwise clients can spoof their IP
    TRUST_PROXY_HEADERS: bool = False
    # Path to the built React app (frontend/dist); when set, the API process also serves the console
    FRONTEND_DIST: str = ""

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",")]

    class Config:
        # The Windows service points this at its own file in ProgramData, leaving backend/.env for development
        env_file = os.environ.get("APP_ENV_FILE", ".env")
        case_sensitive = True


settings = Settings()
