from dataclasses import dataclass
from datetime import date

from app.shared.domain.exceptions import ConflictError


@dataclass(frozen=True)
class DebtorTarget:
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    ten_chu_ho: str | None
    email_lien_he: str | None
    tong_no_con_lai: int


@dataclass(frozen=True)
class PlannedReminder:
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    ten_chu_ho: str | None
    email_nhan: str
    tong_no_nhac: int
    trang_thai: str  # 'DANG_CHO' or 'KHONG_CO_EMAIL'


def build_reminder_outbox_plan(
    *,
    dot_trang_thai: str,
    debtors: list[DebtorTarget],
    sent_today_count: int,
    daily_quota: int,
) -> tuple[list[PlannedReminder], int]:
    """Plan reminder outbox rows enforcing BR08 (only open periods, >0 debt, daily SMTP quota)."""
    if dot_trang_thai == "DA_KHOA":
        raise ConflictError("Đợt thu đã khóa sổ (DA_KHOA), không thể gửi nhắc nợ (BR08).")

    remaining_quota = max(0, daily_quota - sent_today_count)
    planned: list[PlannedReminder] = []

    for d in debtors:
        if d.tong_no_con_lai <= 0:
            continue
        clean_email = (d.email_lien_he or "").strip()
        if not clean_email:
            planned.append(
                PlannedReminder(
                    ho_khau_id=d.ho_khau_id,
                    ma_ho_khau=d.ma_ho_khau,
                    ma_can_ho=d.ma_can_ho,
                    ten_chu_ho=d.ten_chu_ho,
                    email_nhan="",
                    tong_no_nhac=d.tong_no_con_lai,
                    trang_thai="KHONG_CO_EMAIL",
                )
            )
            continue
        if remaining_quota <= 0:
            continue
        remaining_quota -= 1
        planned.append(
            PlannedReminder(
                ho_khau_id=d.ho_khau_id,
                ma_ho_khau=d.ma_ho_khau,
                ma_can_ho=d.ma_can_ho,
                ten_chu_ho=d.ten_chu_ho,
                email_nhan=clean_email,
                tong_no_nhac=d.tong_no_con_lai,
                trang_thai="DANG_CHO",
            )
        )

    return planned, remaining_quota


def render_reminder_email(
    *,
    ten_dot: str,
    han_nop: date,
    ma_can_ho: str,
    ma_ho_khau: str,
    ten_chu_ho: str | None,
    tong_no_nhac: int,
    subject_prefix: str = "[BlueMoon-FMS]",
    management_board_name: str = "Ban Quản trị Chung cư BlueMoon",
) -> tuple[str, str]:
    """Render concise Vietnamese subject & body for debt reminder email (UC13)."""
    subject = f"{subject_prefix} Thông báo nhắc nộp phí {ten_dot} - Căn hộ {ma_can_ho}"
    greeting = ten_chu_ho or "Quý cư dân"
    body = (
        f"Kính gửi Ông/Bà {greeting} (Hộ khẩu {ma_ho_khau} - Căn hộ {ma_can_ho}),\n\n"
        f"{management_board_name} trân trọng thông báo số tiền phí còn phải nộp "
        f"tính đến {ten_dot} (hạn nộp {han_nop.strftime('%d/%m/%Y')}) là: "
        f"{tong_no_nhac:,} VNĐ.\n\n"
        "Kính mong Quý hộ gia đình hoàn tất thanh toán đúng hạn tại Văn phòng BQL "
        "hoặc chuyển khoản.\n"
        f"Trân trọng,\n{management_board_name}."
    )
    return subject, body
