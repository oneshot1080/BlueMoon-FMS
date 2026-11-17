import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.adapters.persistence.database import Base


class NhatKyTruyCapORM(Base):
    __tablename__ = "NHAT_KY_TRUY_CAP"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tai_khoan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("TAI_KHOAN.id", ondelete="RESTRICT"), nullable=False
    )
    hanh_dong: Mapped[str] = mapped_column(String(20), nullable=False)
    doi_tuong: Mapped[str] = mapped_column(String(60), nullable=False)
    du_lieu_thay_doi: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    dia_chi_ip: Mapped[str | None] = mapped_column(INET, nullable=True)
    thoi_diem: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
