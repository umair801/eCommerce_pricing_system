"""
Configuration management for pricing system
"""
from pydantic import BaseSettings, Field
from typing import Optional
import os
from dotenv import load_dotenv

load_dotenv()


class DatabaseConfig(BaseSettings):
    host: str = Field(default="localhost", env="DB_HOST")
    port: int = Field(default=5432, env="DB_PORT")
    name: str = Field(default="pricing_system", env="DB_NAME")
    user: str = Field(default="postgres", env="DB_USER")
    password: str = Field(env="DB_PASSWORD")

    @property
    def connection_string(self):
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.name}"


class RedisConfig(BaseSettings):
    host: str = Field(default="localhost", env="REDIS_HOST")
    port: int = Field(default=6379, env="REDIS_PORT")
    db: int = Field(default=0, env="REDIS_DB")

    @property
    def connection_string(self):
        return f"redis://{self.host}:{self.port}/{self.db}"


class ShopifyConfig(BaseSettings):
    shop_url: str = Field(env="SHOPIFY_SHOP_URL")
    access_token: str = Field(env="SHOPIFY_ACCESS_TOKEN")
    api_version: str = Field(default="2024-01", env="SHOPIFY_API_VERSION")


class WooCommerceConfig(BaseSettings):
    url: str = Field(env="WOOCOMMERCE_URL")
    consumer_key: str = Field(env="WOOCOMMERCE_CONSUMER_KEY")
    consumer_secret: str = Field(env="WOOCOMMERCE_CONSUMER_SECRET")


class ProxyConfig(BaseSettings):
    scraperapi_key: Optional[str] = Field(default=None, env="SCRAPERAPI_KEY")
    bright_data_username: Optional[str] = Field(default=None, env="BRIGHT_DATA_USERNAME")
    bright_data_password: Optional[str] = Field(default=None, env="BRIGHT_DATA_PASSWORD")
    use_proxies: bool = Field(default=True, env="USE_PROXIES")

    @property
    def scraperapi_url(self):
        if self.scraperapi_key:
            return f"http://scraperapi:{self.scraperapi_key}@proxy-server.scraperapi.com:8001"
        return None


class EmailConfig(BaseSettings):
    smtp_server: str = Field(env="SMTP_SERVER")
    smtp_port: int = Field(env="SMTP_PORT")
    email_from: str = Field(env="EMAIL_FROM")
    email_to: str = Field(env="EMAIL_TO")
    password: str = Field(env="EMAIL_PASSWORD")


class AlertConfig(BaseSettings):
    slack_webhook: Optional[str] = Field(default=None, env="SLACK_WEBHOOK_URL")
    telegram_bot_token: Optional[str] = Field(default=None, env="TELEGRAM_BOT_TOKEN")
    telegram_chat_id: Optional[str] = Field(default=None, env="TELEGRAM_CHAT_ID")


class PricingRulesConfig(BaseSettings):
    min_margin_percent: float = Field(default=15.0, env="MIN_MARGIN_PERCENT")
    max_discount_percent: float = Field(default=30.0, env="MAX_DISCOUNT_PERCENT")
    competitive_threshold: float = Field(default=0.95, env="COMPETITIVE_THRESHOLD")
    price_change_limit: float = Field(default=10.0, env="PRICE_CHANGE_LIMIT")
    stock_sensitivity: bool = Field(default=True, env="STOCK_SENSITIVITY")


class ScrapingConfig(BaseSettings):
    interval_hours: int = Field(default=4, env="SCRAPING_INTERVAL_HOURS")
    max_concurrent_requests: int = Field(default=8, env="MAX_CONCURRENT_REQUESTS")
    download_delay: int = Field(default=2, env="DOWNLOAD_DELAY")
    retry_times: int = Field(default=3, env="RETRY_TIMES")


class SystemConfig(BaseSettings):
    debug: bool = Field(default=False, env="DEBUG")
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    sentry_dsn: Optional[str] = Field(default=None, env="SENTRY_DSN")


class Settings:
    """Main settings aggregator"""
    
    def __init__(self):
        self.database = DatabaseConfig()
        self.redis = RedisConfig()
        self.shopify = ShopifyConfig()
        self.woocommerce = WooCommerceConfig()
        self.proxy = ProxyConfig()
        self.email = EmailConfig()
        self.alerts = AlertConfig()
        self.pricing_rules = PricingRulesConfig()
        self.scraping = ScrapingConfig()
        self.system = SystemConfig()


# Global settings instance
settings = Settings()
