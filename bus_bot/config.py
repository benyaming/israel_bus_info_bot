import re

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Telegram's allowed alphabet for setWebhook's secret_token (1-256 chars); 32+
# so a guessable value is refused.
WEBHOOK_SECRET_RE = re.compile(r'[A-Za-z0-9_-]{32,256}')


class Env(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8')

    TOKEN: str

    WEBAPP_HOST: str | None = None
    WEBAPP_PORT: int | None = None
    WEBHOOK_PATH: str | None = None
    WEBHOOK_URL: str | None = None
    # Shared secret Telegram sends in X-Telegram-Bot-Api-Secret-Token with every
    # webhook update; required in DOCKER_MODE (webhook). Without it anyone who
    # knows the webhook URL can post forged updates as any user. Generate with
    # `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
    WEBHOOK_SECRET: str | None = None

    DOCKER_MODE: bool = False

    DB_URL: str = 'localhost'
    DB_NAME: str
    DB_COLLECTION_NAME: str

    API_URL: str
    # Key for israel-public-transport-api, sent as X-API-Key on requests to
    # API_URL only (the shared HTTP client also talks to Mapbox). Without one
    # the API serves only its keyless per-IP quota, or refuses outright. Not
    # API_KEY: that name is the API's own upstream SIRI credential.
    TRANSPORT_API_KEY: str | None = None
    MAPBOX_TOKEN: str

    PERIOD: int = 5  # how often message updates (seconds)
    TTL: int = 5  # how long message updates (seconds)

    THROTTLE_QUANTITY: int = 30
    THROTTLE_PERIOD: int = 3

    METRICS_DSN: str | None = None
    METRICS_TABLE_NAME: str | None = None
    SENTRY_KEY: str | None = None

    MONITORING_INTERVAL: int = 30

    @model_validator(mode='after')
    def require_webhook_secret_in_webhook_mode(self):
        # aiogram's SimpleRequestHandler skips the check when its secret is
        # empty, so webhook mode must not start without a real one.
        secret = self.WEBHOOK_SECRET
        if self.DOCKER_MODE and not (secret and WEBHOOK_SECRET_RE.fullmatch(secret)):
            raise ValueError('DOCKER_MODE needs WEBHOOK_SECRET: 32-256 chars of A-Z, a-z, 0-9, _ or -')
        return self


env = Env()
