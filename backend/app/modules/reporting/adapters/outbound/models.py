from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.adapters.persistence.database import Base


class LichSuNhacNoORM(Base):
    __tablename__ = "LICH_SU_NHAC_NO"
    __table_args__ = (
        CheckConstraint(
            "trang_thai IN ('DANG_CHO', 'THANH_CONG', 'LOI_GUI', 'KHONG_CO_EMAIL')",
            name="ck_nhac_no_trang_thai",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dot_thu_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("DOT_THU.id", ondelete="RESTRICT"), nullable=False
    )
    ho_khau_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("HO_KHAU.id", ondelete="RESTRICT"), nullable=False
    )
    email_nhan: Mapped[str] = mapped_column(String(255), nullable=False)
    tong_no_nhac: Mapped[int] = mapped_column(Numeric(14, 0), nullable=False)
    trang_thai: Mapped[str] = mapped_column(String(20), nullable=False, default="DANG_CHO")
    thoi_diem_gui: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
