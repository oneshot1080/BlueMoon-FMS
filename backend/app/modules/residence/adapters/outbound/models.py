import uuid
from datetime import date, datetime

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.adapters.persistence.database import Base


class CanHoORM(Base):
    __tablename__ = "CAN_HO"
    __table_args__ = (
        CheckConstraint("tang > 0", name="ck_can_ho_tang"),
        CheckConstraint("dien_tich_m2 > 0", name="ck_can_ho_dien_tich"),
        CheckConstraint("trang_thai IN ('DANG_O', 'TRONG')", name="ck_can_ho_trang_thai"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ma_can_ho: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    tang: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    dien_tich_m2: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    trang_thai: Mapped[str] = mapped_column(String(15), nullable=False, default="TRONG")


class HoKhauORM(Base):
    __tablename__ = "HO_KHAU"
    __table_args__ = (
        CheckConstraint("trang_thai IN ('HIEU_LUC', 'DA_DONG')", name="ck_ho_khau_trang_thai"),
        Index(
            "uq_ho_khau_can_ho_hieu_luc",
            "can_ho_id",
            unique=True,
            postgresql_where=text("trang_thai = 'HIEU_LUC'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ma_ho_khau: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    can_ho_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("CAN_HO.id", ondelete="RESTRICT"), nullable=False
    )
    chu_ho_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "NHAN_KHAU.id",
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
            use_alter=True,
            name="fk_ho_khau_chu_ho",
        ),
        nullable=True,
    )
    ngay_lap: Mapped[date] = mapped_column(Date, nullable=False)
    trang_thai: Mapped[str] = mapped_column(String(15), nullable=False, default="HIEU_LUC")
    ghi_chu: Mapped[str | None] = mapped_column(String(255), nullable=True)


class LichSuHoKhauORM(Base):
    __tablename__ = "LICH_SU_HO_KHAU"
    __table_args__ = (
        CheckConstraint(
            "loai_bien_dong IN ('LAP_MOI', 'TACH_HO', 'DOI_CHU_HO', 'DONG_HO')",
            name="ck_lich_su_hk_loai",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ho_khau_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("HO_KHAU.id", ondelete="RESTRICT"), nullable=False
    )
    loai_bien_dong: Mapped[str] = mapped_column(String(30), nullable=False)
    noi_dung: Mapped[str] = mapped_column(Text, nullable=False)
    nguoi_thuc_hien_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("TAI_KHOAN.id", ondelete="RESTRICT"), nullable=False
    )
    thoi_diem: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class NhanKhauORM(Base):
    __tablename__ = "NHAN_KHAU"
    __table_args__ = (
        CheckConstraint("gioi_tinh IN ('NAM', 'NU', 'KHAC')", name="ck_nhan_khau_gioi_tinh"),
        CheckConstraint(
            "trang_thai IN ('THUONG_TRU', 'TAM_TRU', 'TAM_VANG', 'DA_CHUYEN_DI', 'DA_MAT')",
            name="ck_nhan_khau_trang_thai",
        ),
        Index(
            "uq_nhan_khau_cccd_hmac_active",
            "so_cccd_hmac",
            unique=True,
            postgresql_where=text(
                "so_cccd_hmac IS NOT NULL AND trang_thai IN ('THUONG_TRU', 'TAM_TRU')"
            ),
        ),
        Index("ix_nhan_khau_cccd_last4", "so_cccd_last4"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ho_khau_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("HO_KHAU.id", ondelete="RESTRICT"), nullable=False
    )
    ho_ten: Mapped[str] = mapped_column(String(100), nullable=False)
    ngay_sinh: Mapped[date] = mapped_column(Date, nullable=False)
    gioi_tinh: Mapped[str] = mapped_column(String(10), nullable=False)
    so_cccd_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    so_cccd_hmac: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    so_cccd_last4: Mapped[str | None] = mapped_column(CHAR(4), nullable=True)
    quan_he_chu_ho: Mapped[str | None] = mapped_column(String(40), nullable=True)
    email_lien_he: Mapped[str | None] = mapped_column(String(255), nullable=True)
    trang_thai: Mapped[str] = mapped_column(String(20), nullable=False, default="THUONG_TRU")


class TamTruTamVangORM(Base):
    __tablename__ = "TAM_TRU_TAM_VANG"
    __table_args__ = (
        CheckConstraint("loai IN ('TAM_TRU', 'TAM_VANG')", name="ck_tttv_loai"),
        CheckConstraint("den_ngay >= tu_ngay", name="ck_tttv_ngay"),
        CheckConstraint(
            "trang_thai IN ('HIEU_LUC', 'HET_HAN', 'DA_HUY')", name="ck_tttv_trang_thai"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nhan_khau_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("NHAN_KHAU.id", ondelete="RESTRICT"), nullable=True
    )
    can_ho_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("CAN_HO.id", ondelete="RESTRICT"), nullable=False
    )
    ho_ten_khach: Mapped[str] = mapped_column(String(100), nullable=False)
    so_cccd_khach_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    so_cccd_khach_last4: Mapped[str | None] = mapped_column(CHAR(4), nullable=True)
    loai: Mapped[str] = mapped_column(String(15), nullable=False)
    tu_ngay: Mapped[date] = mapped_column(Date, nullable=False)
    den_ngay: Mapped[date] = mapped_column(Date, nullable=False)
    ly_do: Mapped[str | None] = mapped_column(String(255), nullable=True)
    trang_thai: Mapped[str] = mapped_column(String(15), nullable=False, default="HIEU_LUC")


class PhuongTienORM(Base):
    __tablename__ = "PHUONG_TIEN"
    __table_args__ = (
        CheckConstraint("loai_xe IN ('XE_MAY', 'O_TO', 'XE_DIEN')", name="ck_phuong_tien_loai"),
        CheckConstraint("trang_thai IN ('DANG_GUI', 'DA_HUY')", name="ck_phuong_tien_trang_thai"),
        Index(
            "uq_phuong_tien_bien_so_active",
            "bien_so",
            unique=True,
            postgresql_where=text("trang_thai = 'DANG_GUI'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ho_khau_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("HO_KHAU.id", ondelete="RESTRICT"), nullable=False
    )
    loai_xe: Mapped[str] = mapped_column(String(20), nullable=False)
    bien_so: Mapped[str] = mapped_column(String(20), nullable=False)
    ngay_bat_dau: Mapped[date] = mapped_column(Date, nullable=False)
    trang_thai: Mapped[str] = mapped_column(String(15), nullable=False, default="DANG_GUI")
