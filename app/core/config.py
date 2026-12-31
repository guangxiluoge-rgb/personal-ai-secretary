from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Personal AI Secretary"
    app_version: str = "0.7.0"
    env: str = "development"
    database_url: str = "postgresql+psycopg://postgres:postgres@db:5432/ai_secretary"
    jwt_secret: str = "CHANGE_ME"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60 * 24 * 7
    cors_origins: str = "http://localhost:5173"
    ai_api_url: str = ""
    ai_api_key: str = ""
    ai_model: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_success_url: str = "http://localhost:5173/billing/success"
    stripe_cancel_url: str = "http://localhost:5173/billing/cancel"
    stripe_price_pro_monthly: str = ""
    stripe_price_health_pro_monthly: str = ""
    stripe_price_premium_monthly: str = ""
    wechat_enabled: bool = False
    wechat_app_id: str = ""
    wechat_mch_id: str = ""
    wechat_api_v3_key: str = ""
    wechat_serial_no: str = ""
    wechat_private_key: str = ""
    wechat_platform_public_key: str = ""
    wechat_notify_url: str = ""
    alipay_enabled: bool = False
    alipay_app_id: str = ""
    alipay_private_key: str = ""
    alipay_public_key: str = ""
    alipay_notify_url: str = ""
    alipay_return_url: str = ""
    alipay_gateway_url: str = "https://openapi.alipay.com/gateway.do"
    storage_dir: str = "/data/uploads"
    max_upload_mb: int = 10
    admin_bootstrap_email: str = ""
    admin_bootstrap_password: str = ""
    settings_encryption_key: str = ""
    desktop_mode: bool = False
    desktop_origin: str = ""
    voice_model_dir: str = "./data/voice-models"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    @model_validator(mode="after")
    def validate_production_security(self):
        if self.env.lower() in {"production", "prod"}:
            if not self.jwt_secret or self.jwt_secret == "CHANGE_ME":
                raise ValueError("JWT_SECRET must be explicitly configured in production")
            if self.database_url.startswith("postgresql+psycopg://postgres:postgres@db:"):
                raise ValueError("DATABASE_URL must be explicitly configured in production")
            if not self.settings_encryption_key:
                raise ValueError("SETTINGS_ENCRYPTION_KEY must be explicitly configured in production")
        return self


settings = Settings()
