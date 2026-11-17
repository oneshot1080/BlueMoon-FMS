from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Non-sensitive runtime configuration; secrets come from Docker Secrets (/run/secrets/*)."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_name: str = "BlueMoon-FMS"
    app_subtitle: str = "Hệ thống Quản lý Thu phí & Dân cư"
    building_name: str = "Chung cư BlueMoon"
    management_board_name: str = "Ban Quản trị Tòa nhà Chung cư BlueMoon"
    report_filename_prefix: str = "BlueMoon"
    reminder_subject_prefix: str = "[BlueMoon-FMS]"
    grafana_url: str = "/grafana/"
    tz: str = "Asia/Ho_Chi_Minh"

    initial_admin_email: str = "admin@bluemoon-fms.local"
    initial_admin_password: str | None = None

    postgres_host: str = "db"
    postgres_port: int = 5432
    postgres_db: str = "bluemoon_fms"
    postgres_user: str = "bluemoon_app"

    smtp_host: str = "smtp-relay.brevo.com"
    smtp_port: int = 587
    smtp_from_email: str = "no-reply@bluemoon-fms.local"
    smtp_daily_quota: int = 300
    smtp_rate_limit_per_sec: int = 2

    session_idle_timeout_minutes: int = 30
    session_absolute_hours: int = 12
    login_max_failed_attempts: int = 5
    login_lockout_minutes: int = 15

    secrets_dir: str = "/run/secrets"
    casbin_model_path: str = str(Path(__file__).with_name("casbin_model.conf"))

    def build_database_url(self, db_password: str) -> str:
        return (
            f"postgresql+psycopg://{self.postgres_user}:{db_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )
