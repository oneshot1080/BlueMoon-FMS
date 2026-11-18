from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class PeriodSummary:
    id: int
    ten_dot: str
    trang_thai: str
    han_nop: date


@dataclass
class ReminderLogEntry:
    id: int
    dot_thu_id: int
    ho_khau_id: int
    email_nhan: str
    tong_no_nhac: int
    trang_thai: str
    thoi_diem_gui: datetime | None = None
