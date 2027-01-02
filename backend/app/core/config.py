from typing import List
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    APP_NAME: str = "Mend"
    # development, testing, demo, production.
    # "demo" is a public hosted demo: it keeps every production security check
    # (strong secrets, secure cookies, Origin required, no test-only endpoints)
    # but allows sandbox payments and console email, which production refuses.
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./mend.db"
    DATABASE_URL_SYNC: str = "sqlite:///./mend.db"

    # Security
    SECRET_KEY: str = "dev-insecure-secret-key-change-in-production-mend-2026-xyz"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    MIN_PASSWORD_LENGTH: int = 10

    # Rate Limiting
    RATE_LIMIT_LOGIN_PER_MIN: int = 5
    # Wrong passwords allowed per account (email) before it must wait. This does
    # not depend on the visitor's address, so proxies can't get around it.
    LOGIN_FAILURES_PER_ACCOUNT: int = 5
    LOGIN_FAILURE_WINDOW_SECONDS: int = 900
    RATE_LIMIT_REGISTER_PER_MIN: int = 5
    RATE_LIMIT_REFRESH_PER_MIN: int = 30
    RATE_LIMIT_INVITE_ACCEPT_PER_MIN: int = 10
    RATE_LIMIT_MAX_TRACKED_IPS: int = 10000

    # Reverse Proxy & Network Security
    TRUSTED_PROXIES: List[str] = ["127.0.0.1", "::1"]
    # Number of proxies always in front of the app (0 = do not trust X-Forwarded-For
    # unless the peer is in TRUSTED_PROXIES). See core/rate_limit.get_client_ip.
    FORWARDED_TRUSTED_HOPS: int = 0

    # Payments & Sandbox
    PAYMENT_PROVIDER: str = "SANDBOX_UPI"
    ENABLE_SANDBOX_PAYMENTS: bool = True
    WEBHOOK_SECRET: str = "dev-insecure-webhook-secret-2026"

    # Verification & Notification Providers
    EMAIL_PROVIDER: str = "console"  # console, smtp, brevo
    EMAIL_API_KEY: str = ""
    EMAIL_FROM: str = ""

    # SMTP Configuration
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@mend.local"
    SMTP_USE_TLS: bool = True

    # Verification Policies & Bounds
    VERIFICATION_CODE_TTL_MINUTES: int = 10
    VERIFICATION_MAX_ATTEMPTS: int = 5
    VERIFICATION_RESEND_COOLDOWN_SECONDS: int = 60
    VERIFICATION_HOURLY_CAP: int = 5

    # Payment Gating Policies
    REQUIRE_EMAIL_VERIFICATION_FOR_PAYMENTS: bool = True

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
    ]

    # Timezone
    DEFAULT_TIMEZONE: str = "Asia/Kolkata"

    # Public demo: shared demo logins whose password cannot be changed, so one
    # visitor cannot lock everyone else out. Only used when APP_ENV is "demo".
    DEMO_LOCKED_EMAILS: List[str] = []

    # The demo's shared family login. It sees family bills only: no private bills or loans.
    DEMO_FAMILY_ONLY_EMAILS: List[str] = ["demo.family@example.com"]

    @property
    def is_hosted(self) -> bool:
        """True when the app is reachable from the internet (demo or production)."""
        return self.APP_ENV in ("demo", "production")

    @field_validator("DATABASE_URL")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        """Accept the plain postgres URLs that hosts such as Neon or Render hand out.

        asyncpg needs the ``postgresql+asyncpg`` scheme and takes ``ssl`` instead of
        libpq's ``sslmode``; it does not understand ``channel_binding`` at all.
        """
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                v = "postgresql+asyncpg://" + v[len(prefix):]
                break
        if not v.startswith("postgresql+asyncpg://"):
            return v
        parts = urlsplit(v)
        query = []
        for key, value in parse_qsl(parts.query, keep_blank_values=True):
            if key == "channel_binding":
                continue
            if key == "sslmode":
                key = "ssl"
            query.append((key, value))
        return urlunsplit(parts._replace(query=urlencode(query)))

    @field_validator("ENABLE_SANDBOX_PAYMENTS")
    @classmethod
    def validate_sandbox_in_production(cls, v: bool, info) -> bool:
        env = info.data.get("APP_ENV")
        if env == "production" and v is True:
            raise ValueError(
                "CRITICAL SECURITY CONFIGURATION ERROR: "
                "ENABLE_SANDBOX_PAYMENTS cannot be true when APP_ENV is production."
            )
        return v

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key_in_production(cls, v: str, info) -> str:
        env = info.data.get("APP_ENV")
        if env in ("demo", "production") and ("dev-insecure" in v or len(v) < 32):
            raise ValueError(
                "CRITICAL SECURITY CONFIGURATION ERROR: "
                "A hosted deployment requires a strong SECRET_KEY of at least 32 characters."
            )
        return v

    @field_validator("WEBHOOK_SECRET")
    @classmethod
    def validate_webhook_secret_in_production(cls, v: str, info) -> str:
        env = info.data.get("APP_ENV")
        if env in ("demo", "production") and ("dev-insecure" in v or len(v) < 32):
            raise ValueError(
                "CRITICAL SECURITY CONFIGURATION ERROR: "
                "A hosted deployment requires a strong WEBHOOK_SECRET of at least 32 characters."
            )
        return v

    @field_validator("EMAIL_PROVIDER")
    @classmethod
    def validate_email_provider_in_production(cls, v: str, info) -> str:
        env = info.data.get("APP_ENV")
        if env == "production" and v == "console":
            raise ValueError(
                "CRITICAL SECURITY CONFIGURATION ERROR: "
                "EMAIL_PROVIDER cannot be 'console' when APP_ENV is production."
            )
        return v

    @model_validator(mode="after")
    def require_brevo_settings(self):
        if self.EMAIL_PROVIDER == "brevo" and not (self.EMAIL_API_KEY and self.EMAIL_FROM):
            raise ValueError("EMAIL_PROVIDER=brevo needs EMAIL_API_KEY and EMAIL_FROM.")
        return self


settings = Settings()
