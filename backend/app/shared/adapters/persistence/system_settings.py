from datetime import UTC, datetime
from urllib.parse import urlparse

from sqlalchemy import DateTime, String, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.config.settings import Settings
from app.shared.adapters.persistence.database import Base
from app.shared.domain.exceptions import ValidationError


class SystemSettingORM(Base):
    __tablename__ = "CAU_HINH_HE_THONG"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


SETTING_DESCRIPTIONS: dict[str, str] = {
    "building_name": "Tên tòa nhà / chung cư hiển thị trên giao diện và báo cáo",
    "app_subtitle": "Phụ đề hiển thị trên trang đăng nhập và thanh tiêu đề",
    "management_board_name": "Tên đơn vị quản lý / Ban Quản trị in trên phiếu thu và email",
    "report_filename_prefix": "Tiền tố tên tệp khi xuất báo cáo Excel / PDF",
    "reminder_subject_prefix": "Tiền tố tiêu đề email nhắc nộp phí",
    "smtp_host": "Máy chủ SMTP gửi email nhắc nợ",
    "smtp_port": "Cổng SMTP",
    "smtp_from_email": "Địa chỉ email người gửi",
    "smtp_daily_quota": "Giới hạn số email gửi mỗi ngày",
    "grafana_url": "Đường dẫn bảng điều khiển giám sát vận hành",
    "login_email_placeholder": "Gợi ý email hiển thị trên ô đăng nhập",
    "sample_apartment_code": "Mã căn hộ ví dụ trên các ô tìm kiếm và tệp Excel mẫu",
    "sample_period_hint": "Kỳ tháng ví dụ trên bộ lọc và biểu mẫu",
    "sample_fee_hint": "Tên khoản thu ví dụ trên biểu mẫu tạo phí",
    "sample_vehicle_hint": "Biển số xe ví dụ trên biểu mẫu đăng ký xe",
    "include_template_samples": "Bao gồm dòng dữ liệu mẫu khi tải tệp Excel nhập liệu (true/false)",
}

EDITABLE_SETTING_KEYS: frozenset[str] = frozenset(SETTING_DESCRIPTIONS.keys())
PUBLIC_SETTING_KEYS: tuple[str, ...] = (
    "building_name",
    "app_subtitle",
    "management_board_name",
    "login_email_placeholder",
    "sample_apartment_code",
    "sample_period_hint",
    "sample_fee_hint",
    "sample_vehicle_hint",
)


def default_settings_map(cfg: Settings) -> dict[str, str]:
    """Build default runtime configuration map sourced from Settings (.env fallback)."""
    return {
        "building_name": cfg.building_name,
        "app_subtitle": cfg.app_subtitle,
        "management_board_name": cfg.management_board_name,
        "report_filename_prefix": cfg.report_filename_prefix,
        "reminder_subject_prefix": cfg.reminder_subject_prefix,
        "smtp_host": cfg.smtp_host,
        "smtp_port": str(cfg.smtp_port),
        "smtp_from_email": cfg.smtp_from_email,
        "smtp_daily_quota": str(cfg.smtp_daily_quota),
        "grafana_url": cfg.grafana_url,
        "login_email_placeholder": "email@example.com",
        "sample_apartment_code": "A-1205",
        "sample_period_hint": "2026-11",
        "sample_fee_hint": "Phí quản lý chung cư",
        "sample_vehicle_hint": "29E2-123.45",
        "include_template_samples": "true",
    }


def seed_default_system_settings(session: Session, cfg: Settings) -> None:
    """Insert missing default keys into CAU_HINH_HE_THONG without overwriting user edits."""
    defaults = default_settings_map(cfg)
    existing = {row.key for row in session.scalars(select(SystemSettingORM))}
    for key, val in defaults.items():
        if key not in existing:
            session.add(
                SystemSettingORM(
                    key=key,
                    value=val,
                    description=SETTING_DESCRIPTIONS.get(key),
                )
            )


def get_effective_settings(session: Session | None, cfg: Settings) -> dict[str, str]:
    """Return merged default + DB-persisted configuration map."""
    merged = default_settings_map(cfg)
    if session is None:
        return merged
    try:
        rows = list(session.scalars(select(SystemSettingORM)))
    except Exception:
        return merged
    for row in rows:
        if row.key in EDITABLE_SETTING_KEYS:
            merged[row.key] = row.value
    return merged


def _validate_positive_int_setting(key: str, clean: str) -> str:
    if not clean.isdigit() or int(clean) <= 0:
        raise ValidationError(f"Cấu hình '{key}' phải là số nguyên dương.")
    return clean


def _validate_sender_email(clean: str) -> str:
    if "@" not in clean or " " in clean or "." not in clean.split("@", 1)[1]:
        raise ValidationError("Địa chỉ email người gửi không hợp lệ.")
    return clean


def _validate_grafana_url(clean: str) -> str:
    if clean.startswith("/"):
        if clean.startswith("//"):
            raise ValidationError("Đường dẫn giám sát nội bộ không được bắt đầu bằng '//'.")
        return clean
    parsed = urlparse(clean)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValidationError(
            "Đường dẫn giám sát chỉ chấp nhận path nội bộ (/...) hoặc URL http(s)://."
        )
    return clean


def _validate_bool_flag(clean: str) -> str:
    lowered = clean.lower()
    if lowered not in {"true", "false"}:
        raise ValidationError("include_template_samples phải là 'true' hoặc 'false'.")
    return lowered


def _validate_filename_prefix(clean: str) -> str:
    safe = "".join(ch for ch in clean if ch.isalnum() or ch in ("-", "_"))
    if not safe:
        raise ValidationError("Tiền tố tên file chỉ gồm chữ, số, '-' hoặc '_'.")
    return safe


def _validate_setting_value(key: str, raw_value: str) -> str:
    if key not in EDITABLE_SETTING_KEYS:
        raise ValidationError(f"Khóa cấu hình '{key}' không hợp lệ.")
    clean = raw_value.strip()
    if not clean:
        raise ValidationError(f"Giá trị cấu hình '{key}' không được để trống.")
    if any(ch in clean for ch in ("\r", "\n", "\x00")):
        raise ValidationError(f"Giá trị cấu hình '{key}' chứa ký tự điều khiển không hợp lệ.")
    if len(clean) > 500:
        raise ValidationError(f"Giá trị cấu hình '{key}' tối đa 500 ký tự.")
    validators = {
        "smtp_port": lambda v: _validate_positive_int_setting(key, v),
        "smtp_daily_quota": lambda v: _validate_positive_int_setting(key, v),
        "smtp_from_email": _validate_sender_email,
        "grafana_url": _validate_grafana_url,
        "include_template_samples": _validate_bool_flag,
        "report_filename_prefix": _validate_filename_prefix,
    }
    validator = validators.get(key)
    return validator(clean) if validator is not None else clean


def update_system_settings(
    session: Session, *, cfg: Settings, updates: dict[str, str]
) -> dict[str, str]:
    """Validate and persist editable configuration keys into CAU_HINH_HE_THONG."""
    now = datetime.now(UTC)
    for key, val in updates.items():
        clean = _validate_setting_value(key, val)
        row = session.get(SystemSettingORM, key)
        if row is None:
            session.add(
                SystemSettingORM(
                    key=key,
                    value=clean,
                    description=SETTING_DESCRIPTIONS.get(key),
                    updated_at=now,
                )
            )
        else:
            row.value = clean
            row.updated_at = now
    session.flush()
    return get_effective_settings(session, cfg)
