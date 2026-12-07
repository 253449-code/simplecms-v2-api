import os


def _parse_origins(raw: str) -> list[str]:
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


class Settings:
    """Application settings loaded from environment variables."""

    def __init__(self) -> None:
        self.environment: str = os.getenv("ENVIRONMENT", "development").lower()
        self.database_url: str = os.getenv("DATABASE_URL", "")
        self.jwt_secret_key: str = os.getenv(
            "JWT_SECRET_KEY", "dev-only-change-me-in-production-32chars"
        )
        self.jwt_algorithm: str = "HS256"
        self.jwt_expire_minutes: int = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))
        self.allowed_origins: list[str] = _parse_origins(
            os.getenv(
                "ALLOWED_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173",
            )
        )
        self.ssg_builder_url: str = os.getenv("SSG_BUILDER_URL", "").rstrip("/")
        self.ssg_service_token: str = os.getenv("SSG_SERVICE_TOKEN", "")
        self.admin_default_password: str = os.getenv("SEED_ADMIN_PASSWORD", "Admin123!")
        self.editor_default_password: str = os.getenv("SEED_EDITOR_PASSWORD", "Editor123!")
        self.lector_default_password: str = os.getenv("SEED_LECTOR_PASSWORD", "Lector123!")


settings = Settings()
