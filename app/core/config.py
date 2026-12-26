from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    bot_token: str
    database_url: str = "postgresql+asyncpg://market:market@localhost:5432/market"
    redis_url: str = "redis://localhost:6379/0"
    admin_ids: str = ""

    # payments
    payment_window_minutes: int = 60
    max_proof_attempts: int = 5
    # Public receipt endpoints used by the auto-verifiers. Defaults are based on the endpoints the
    # open-source Ethiopian verifier projects use; CONFIRM them and override via .env if they change.
    telebirr_receipt_base: str = "https://transactioninfo.ethiotelecom.et/receipt"
    cbe_receipt_base: str = "https://apps.cbe.com.et:100/"
    cbe_verify_ssl: bool = True
    verifier_proxy: str = (
        ""  # e.g. http://user:pass@host:port (an Ethiopian IP may be required)
    )
    verifier_timeout: int = 15

    # where SELLERS pay the platform for plans. Format: provider|number|holder name[|bank label] ; separated
    # e.g. telebirr|0911223344|Abebe Kebede;other|1000123456789|Abebe Kebede|Awash Bank
    platform_accounts: str = ""
    # featured placement bought on its own: the shop is listed first for BOOST_DAYS (0 price = not offered)
    boost_price: int = 200
    boost_days: int = 7

    # --- advert website (site/ in this repository) ---
    # SITE_API_KEY: shared secret the website's server sends to /api/site/* (empty = those endpoints are off).
    # SITE_URL: the website's address, e.g. https://dir.fidelhub.com (empty = no website links or switch).
    site_api_key: str = ""
    site_url: str = ""

    # --- Cloudflare Workers AI (trial of search by meaning: /aitest) ---
    cf_account_id: str = ""
    cf_ai_token: str = ""

    # --- trust & safety ---
    kyc_keep_documents: bool = False  # False: ID/selfie photo references are erased as soon as an admin decides
    report_alert_threshold: int = (
        3  # distinct open reports that trigger an alert to the admins
    )

    # --- deployment ---
    # Empty WEBHOOK_BASE_URL = local polling mode (development). Set it to https://your.domain for production.
    webhook_base_url: str = ""
    webhook_secret: str = ""  # A-Z a-z 0-9 _ -  (16+ chars). Used in the URL path AND as Telegram's secret header.
    web_host: str = "0.0.0.0"
    web_port: int = Field(8080, validation_alias=AliasChoices("PORT", "WEB_PORT"))  # Railway sets PORT
    throttle_limit: int = (
        20  # max updates per user per window; the rest are dropped silently
    )
    throttle_window: int = 5  # seconds

    webapp_base_url: str = ""  # optional override (e.g. an https tunnel); normally derived from WEBHOOK_BASE_URL
    railway_public_domain: str = ""  # set by Railway, e.g. myshop.up.railway.app; fills WEBHOOK_BASE_URL when it is empty

    # daily database backup, sent as a file to this Telegram chat (empty = off: the dump contains buyers' details)
    backup_chat_id: int | None = None

    @field_validator("database_url")
    @classmethod
    def _async_driver(cls, url: str) -> str:
        """Railway and most hosts give postgresql:// or postgres://; the app talks to Postgres through asyncpg."""
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+asyncpg://" + url[len(prefix):]
        return url

    @field_validator("backup_chat_id", mode="before")
    @classmethod
    def _empty_is_off(cls, v):
        return None if v in ("", None) else v

    @model_validator(mode="after")
    def _railway_domain(self):
        if not self.webhook_base_url and self.railway_public_domain:
            self.webhook_base_url = f"https://{self.railway_public_domain}"
        return self

    @property
    def public_url(self) -> str:
        """The bot's public https address (no trailing slash), or '' in local polling mode."""
        base = (self.webapp_base_url or self.webhook_base_url).rstrip("/")
        return base if base.startswith("https://") else ""

    @property
    def webapp_url(self) -> str:
        """https URL of the Mini App, or '' when no public https address is configured (local polling mode)."""
        base = self.webapp_base_url or self.webhook_base_url
        return f"{base.rstrip('/')}/app" if base.startswith("https://") else ""

    @property
    def admin_id_set(self) -> set[int]:
        return {int(x) for x in self.admin_ids.split(",") if x.strip().isdigit()}


settings = Settings()
