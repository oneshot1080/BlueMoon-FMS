import uuid
from datetime import date, datetime

from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.adapters.persistence.database import Base


class ChiSoDichVuORM(Base):
    __tablename__ = "CHI_SO_DICH_VU"
    __table_args__ = (
        UniqueConstraint("can_ho_id", "ky_thang", "loai_dich_vu", name="uq_chi_so_can_ho_ky_loai"),
        CheckConstraint("loai_dich_vu IN ('DIEN', 'NUOC', 'INTERNET')", name="ck_chi_so_loai_dv"),
        CheckConstraint("chi_so_cu >= 0", name="ck_chi_so_cu"),
        CheckConstraint("chi_so_moi >= chi_so_cu", name="ck_chi_so_moi"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    can_ho_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("CAN_HO.id", ondelete="RESTRICT"), nullable=False
    )
    ky_thang: Mapped[str] = mapped_column(CHAR(7), nullable=False)
    loai_dich_vu: Mapped[str] = mapped_column(String(15), nullable=False)
    chi_so_cu: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chi_so_moi: Mapped[int] = mapped_column(Integer, nullable=False)
    ghi_chu_goi: Mapped[str | None] = mapped_column(String(100), nullable=True)


class KhoanThuORM(Base):
    __tablename__ = "KHOAN_THU"
    __table_args__ = (
        CheckConstraint("loai IN ('BAT_BUOC', 'TU_NGUYEN')", name="ck_khoan_thu_loai"),
        CheckConstraint(
            "cach_tinh IN ('THEO_M2', 'THEO_XE', 'THEO_CHI_SO', 'CO_DINH', 'TU_NGUYEN')",
            name="ck_khoan_thu_cach_tinh",
        ),
        CheckConstraint("don_gia_mac_dinh >= 0", name="ck_khoan_thu_don_gia"),
        CheckConstraint(
            "loai_dich_vu IS NULL OR loai_dich_vu IN ('DIEN', 'NUOC', 'INTERNET')",
            name="ck_khoan_thu_loai_dv",
        ),
        CheckConstraint(
            "cach_tinh != 'THEO_CHI_SO' OR loai_dich_vu IS NOT NULL",
            name="ck_khoan_thu_chi_so_req_dv",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ten_khoan_thu: Mapped[str] = mapped_column(String(120), nullable=False)
    loai: Mapped[str] = mapped_column(String(15), nullable=False)
    cach_tinh: Mapped[str] = mapped_column(String(20), nullable=False)
    loai_dich_vu: Mapped[str | None] = mapped_column(String(15), nullable=True)
    don_gia_mac_dinh: Mapped[int] = mapped_column(Numeric(14, 0), nullable=False, default=0)
    don_vi: Mapped[str | None] = mapped_column(String(30), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class BangGiaBacThangORM(Base):
    __tablename__ = "BANG_GIA_BAC_THANG"
    __table_args__ = (
        CheckConstraint("bac_tu >= 0", name="ck_bang_gia_bac_tu"),
        CheckConstraint("bac_den IS NULL OR bac_den >= bac_tu", name="ck_bang_gia_bac_den"),
        CheckConstraint("don_gia >= 0", name="ck_bang_gia_don_gia"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    khoan_thu_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("KHOAN_THU.id", ondelete="RESTRICT"), nullable=False
    )
    doi_tuong: Mapped[str | None] = mapped_column(String(30), nullable=True)
    bac_tu: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bac_den: Mapped[int | None] = mapped_column(Integer, nullable=True)
    don_gia: Mapped[int] = mapped_column(Numeric(14, 0), nullable=False)


class DotThuORM(Base):
    __tablename__ = "DOT_THU"
    __table_args__ = (
        CheckConstraint("han_nop >= ngay_bat_dau", name="ck_dot_thu_han_nop"),
        CheckConstraint("trang_thai IN ('DANG_THU', 'DA_KHOA')", name="ck_dot_thu_trang_thai"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ten_dot: Mapped[str] = mapped_column(String(120), nullable=False)
    ky_thang: Mapped[str | None] = mapped_column(CHAR(7), nullable=True)
    ngay_bat_dau: Mapped[date] = mapped_column(Date, nullable=False)
    han_nop: Mapped[date] = mapped_column(Date, nullable=False)
    trang_thai: Mapped[str] = mapped_column(String(15), nullable=False, default="DANG_THU")


class DotThuKhoanThuORM(Base):
    __tablename__ = "DOT_THU_KHOAN_THU"

    dot_thu_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("DOT_THU.id", ondelete="RESTRICT"), primary_key=True
    )
    khoan_thu_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("KHOAN_THU.id", ondelete="RESTRICT"), primary_key=True
    )
    don_gia_ap_dung: Mapped[int] = mapped_column(Numeric(14, 0), nullable=False)
    bang_gia_snapshot: Mapped[dict | list | None] = mapped_column(JSONB, nullable=True)


class CongNoHoKhauORM(Base):
    __tablename__ = "CONG_NO_HO_KHAU"
    __table_args__ = (
        UniqueConstraint("dot_thu_id", "ho_khau_id", "khoan_thu_id", name="uq_cong_no_dot_hk_kt"),
        CheckConstraint("so_tien_phai_nop >= 0", name="ck_cong_no_phai_nop"),
        CheckConstraint("so_tien_da_nop >= 0", name="ck_cong_no_da_nop"),
        CheckConstraint(
            "trang_thai IN ('CHUA_NOP', 'NOP_MOT_PHAN', 'DA_DU')",
            name="ck_cong_no_trang_thai",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dot_thu_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("DOT_THU.id", ondelete="RESTRICT"), nullable=False
    )
    ho_khau_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("HO_KHAU.id", ondelete="RESTRICT"), nullable=False
    )
    khoan_thu_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("KHOAN_THU.id", ondelete="RESTRICT"), nullable=False
    )
    so_tien_phai_nop: Mapped[int] = mapped_column(Numeric(14, 0), nullable=False)
    so_tien_da_nop: Mapped[int] = mapped_column(Numeric(14, 0), nullable=False, default=0)
    trang_thai: Mapped[str] = mapped_column(String(20), nullable=False, default="CHUA_NOP")


class PhieuThuORM(Base):
    __tablename__ = "PHIEU_THU"
    __table_args__ = (
        CheckConstraint("tong_tien_nop > 0", name="ck_phieu_thu_tong_tien"),
        CheckConstraint(
            "hinh_thuc_nop IN ('TIEN_MAT', 'CHUYEN_KHOAN')", name="ck_phieu_thu_hinh_thuc"
        ),
        CheckConstraint("trang_thai IN ('HIEU_LUC', 'DA_HUY')", name="ck_phieu_thu_trang_thai"),
        CheckConstraint(
            "trang_thai != 'DA_HUY' OR ly_do_huy IS NOT NULL",
            name="ck_phieu_thu_ly_do_huy",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ma_phieu_thu: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    dot_thu_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("DOT_THU.id", ondelete="RESTRICT"), nullable=False
    )
    ho_khau_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("HO_KHAU.id", ondelete="RESTRICT"), nullable=False
    )
    tong_tien_nop: Mapped[int] = mapped_column(Numeric(14, 0), nullable=False)
    hinh_thuc_nop: Mapped[str] = mapped_column(String(20), nullable=False)
    ngay_nop: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    nguoi_thu_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("TAI_KHOAN.id", ondelete="RESTRICT"), nullable=False
    )
    trang_thai: Mapped[str] = mapped_column(String(15), nullable=False, default="HIEU_LUC")
    ly_do_huy: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phieu_goc_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("PHIEU_THU.id", ondelete="RESTRICT"), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)


class ChiTietPhieuThuORM(Base):
    __tablename__ = "CHI_TIET_PHIEU_THU"
    __table_args__ = (CheckConstraint("so_tien_phan_bo > 0", name="ck_chi_tiet_pt_so_tien"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phieu_thu_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("PHIEU_THU.id", ondelete="RESTRICT"), nullable=False
    )
    cong_no_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("CONG_NO_HO_KHAU.id", ondelete="RESTRICT"), nullable=True
    )
    khoan_thu_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("KHOAN_THU.id", ondelete="RESTRICT"), nullable=False
    )
    so_tien_phan_bo: Mapped[int] = mapped_column(Numeric(14, 0), nullable=False)
