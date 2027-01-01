# Stores and loads application settings from environment variables.

# Examples:
# - Database URL.
# - JWT secret key.
# - Stripe API key.
# - Redis URL.


from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):

    APP_NAME: str = "SeatLock"
    APP_ENV: str = "development"
    DEBUG: bool = False

    DATABASE_URL: str

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"

    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # A just-rotated refresh token is still accepted for this long, so
    # parallel requests (e.g. two tabs) don't log the user out. 0 disables it.
    REFRESH_REUSE_GRACE_SECONDS: int = 10

    REDIS_URL: str = "redis://localhost:6379/0"

    LOGIN_RATE_LIMIT_IP: int = 20
    LOGIN_RATE_LIMIT_EMAIL: int = 10
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 900

    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
