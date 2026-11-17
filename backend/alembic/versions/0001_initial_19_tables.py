"""Initial 19-table PostgreSQL 16 schema synchronized with D02 v1.2 and D05 v1.0."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial_19_tables"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. TAI_KHOAN
    op.create_table(
        "TAI_KHOAN",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("ho_ten", sa.String(100), nullable=False),
        sa.Column("vai_tro", sa.String(20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
        sa.Column("failed_attempts", sa.SmallInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("vai_tro IN ('ADMIN', 'TO_TRUONG', 'KE_TOAN')", name="ck_tai_khoan_vai_tro"),
    )

    # 2. CAN_HO
    op.create_table(
        "CAN_HO",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ma_can_ho", sa.String(20), nullable=False, unique=True),
        sa.Column("tang", sa.SmallInteger(), nullable=False),
        sa.Column("dien_tich_m2", sa.Numeric(6, 2), nullable=False),
        sa.Column("trang_thai", sa.String(15), nullable=False, server_default="TRONG"),
        sa.CheckConstraint("tang > 0", name="ck_can_ho_tang"),
        sa.CheckConstraint("dien_tich_m2 > 0", name="ck_can_ho_dien_tich"),
        sa.CheckConstraint("trang_thai IN ('DANG_O', 'TRONG')", name="ck_can_ho_trang_thai"),
    )

    # 3. HO_KHAU (chu_ho_id FK added after NHAN_KHAU with DEFERRABLE INITIALLY DEFERRED)
    op.create_table(
        "HO_KHAU",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ma_ho_khau", sa.String(30), nullable=False, unique=True),
        sa.Column("can_ho_id", sa.Integer(), sa.ForeignKey("CAN_HO.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("chu_ho_id", sa.Integer(), nullable=True),
        sa.Column("ngay_lap", sa.Date(), nullable=False),
        sa.Column("trang_thai", sa.String(15), nullable=False, server_default="HIEU_LUC"),
        sa.Column("ghi_chu", sa.String(255), nullable=True),
        sa.CheckConstraint("trang_thai IN ('HIEU_LUC', 'DA_DONG')", name="ck_ho_khau_trang_thai"),
    )
    op.create_index(
        "uq_ho_khau_can_ho_hieu_luc",
        "HO_KHAU",
        ["can_ho_id"],
        unique=True,
        postgresql_where=sa.text("trang_thai = 'HIEU_LUC'"),
    )

    # 4. LICH_SU_HO_KHAU
    op.create_table(
        "LICH_SU_HO_KHAU",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ho_khau_id", sa.Integer(), sa.ForeignKey("HO_KHAU.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("loai_bien_dong", sa.String(30), nullable=False),
        sa.Column("noi_dung", sa.Text(), nullable=False),
        sa.Column("nguoi_thuc_hien_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("TAI_KHOAN.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("thoi_diem", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("loai_bien_dong IN ('LAP_MOI', 'TACH_HO', 'DOI_CHU_HO', 'DONG_HO')", name="ck_lich_su_hk_loai"),
    )

    # 5. NHAN_KHAU
    op.create_table(
        "NHAN_KHAU",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ho_khau_id", sa.Integer(), sa.ForeignKey("HO_KHAU.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ho_ten", sa.String(100), nullable=False),
        sa.Column("ngay_sinh", sa.Date(), nullable=False),
        sa.Column("gioi_tinh", sa.String(10), nullable=False),
        sa.Column("so_cccd_enc", sa.Text(), nullable=True),
        sa.Column("so_cccd_hmac", sa.CHAR(64), nullable=True),
        sa.Column("so_cccd_last4", sa.CHAR(4), nullable=True),
        sa.Column("quan_he_chu_ho", sa.String(40), nullable=True),
        sa.Column("email_lien_he", sa.String(255), nullable=True),
        sa.Column("trang_thai", sa.String(20), nullable=False, server_default="THUONG_TRU"),
        sa.CheckConstraint("gioi_tinh IN ('NAM', 'NU', 'KHAC')", name="ck_nhan_khau_gioi_tinh"),
        sa.CheckConstraint("trang_thai IN ('THUONG_TRU', 'TAM_TRU', 'TAM_VANG', 'DA_CHUYEN_DI', 'DA_MAT')", name="ck_nhan_khau_trang_thai"),
    )
    op.create_index(
        "uq_nhan_khau_cccd_hmac_active",
        "NHAN_KHAU",
        ["so_cccd_hmac"],
        unique=True,
        postgresql_where=sa.text("so_cccd_hmac IS NOT NULL AND trang_thai IN ('THUONG_TRU', 'TAM_TRU')"),
    )
    op.create_index("ix_nhan_khau_cccd_last4", "NHAN_KHAU", ["so_cccd_last4"])

    op.create_foreign_key(
        "fk_ho_khau_chu_ho",
        "HO_KHAU",
        "NHAN_KHAU",
        ["chu_ho_id"],
        ["id"],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    )

    # 6. TAM_TRU_TAM_VANG
    op.create_table(
        "TAM_TRU_TAM_VANG",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("nhan_khau_id", sa.Integer(), sa.ForeignKey("NHAN_KHAU.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("can_ho_id", sa.Integer(), sa.ForeignKey("CAN_HO.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ho_ten_khach", sa.String(100), nullable=False),
        sa.Column("so_cccd_khach_enc", sa.Text(), nullable=True),
        sa.Column("so_cccd_khach_last4", sa.CHAR(4), nullable=True),
        sa.Column("loai", sa.String(15), nullable=False),
        sa.Column("tu_ngay", sa.Date(), nullable=False),
        sa.Column("den_ngay", sa.Date(), nullable=False),
        sa.Column("ly_do", sa.String(255), nullable=True),
        sa.Column("trang_thai", sa.String(15), nullable=False, server_default="HIEU_LUC"),
        sa.CheckConstraint("loai IN ('TAM_TRU', 'TAM_VANG')", name="ck_tttv_loai"),
        sa.CheckConstraint("den_ngay >= tu_ngay", name="ck_tttv_ngay"),
        sa.CheckConstraint("trang_thai IN ('HIEU_LUC', 'HET_HAN', 'DA_HUY')", name="ck_tttv_trang_thai"),
    )

    # 7. PHUONG_TIEN
    op.create_table(
        "PHUONG_TIEN",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ho_khau_id", sa.Integer(), sa.ForeignKey("HO_KHAU.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("loai_xe", sa.String(20), nullable=False),
        sa.Column("bien_so", sa.String(20), nullable=False),
        sa.Column("ngay_bat_dau", sa.Date(), nullable=False),
        sa.Column("trang_thai", sa.String(15), nullable=False, server_default="DANG_GUI"),
        sa.CheckConstraint("loai_xe IN ('XE_MAY', 'O_TO', 'XE_DIEN')", name="ck_phuong_tien_loai"),
        sa.CheckConstraint("trang_thai IN ('DANG_GUI', 'DA_HUY')", name="ck_phuong_tien_trang_thai"),
    )
    op.create_index(
        "uq_phuong_tien_bien_so_active",
        "PHUONG_TIEN",
        ["bien_so"],
        unique=True,
        postgresql_where=sa.text("trang_thai = 'DANG_GUI'"),
    )

    # 8. CHI_SO_DICH_VU
    op.create_table(
        "CHI_SO_DICH_VU",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("can_ho_id", sa.Integer(), sa.ForeignKey("CAN_HO.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ky_thang", sa.CHAR(7), nullable=False),
        sa.Column("loai_dich_vu", sa.String(15), nullable=False),
        sa.Column("chi_so_cu", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("chi_so_moi", sa.Integer(), nullable=False),
        sa.Column("ghi_chu_goi", sa.String(100), nullable=True),
        sa.UniqueConstraint("can_ho_id", "ky_thang", "loai_dich_vu", name="uq_chi_so_can_ho_ky_loai"),
        sa.CheckConstraint("loai_dich_vu IN ('DIEN', 'NUOC', 'INTERNET')", name="ck_chi_so_loai_dv"),
        sa.CheckConstraint("chi_so_cu >= 0", name="ck_chi_so_cu"),
        sa.CheckConstraint("chi_so_moi >= chi_so_cu", name="ck_chi_so_moi"),
    )

    # 9. KHOAN_THU
    op.create_table(
        "KHOAN_THU",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ten_khoan_thu", sa.String(120), nullable=False),
        sa.Column("loai", sa.String(15), nullable=False),
        sa.Column("cach_tinh", sa.String(20), nullable=False),
        sa.Column("loai_dich_vu", sa.String(15), nullable=True),
        sa.Column("don_gia_mac_dinh", sa.Numeric(14, 0), nullable=False, server_default=sa.text("0")),
        sa.Column("don_vi", sa.String(30), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
        sa.CheckConstraint("loai IN ('BAT_BUOC', 'TU_NGUYEN')", name="ck_khoan_thu_loai"),
        sa.CheckConstraint("cach_tinh IN ('THEO_M2', 'THEO_XE', 'THEO_CHI_SO', 'CO_DINH', 'TU_NGUYEN')", name="ck_khoan_thu_cach_tinh"),
        sa.CheckConstraint("don_gia_mac_dinh >= 0", name="ck_khoan_thu_don_gia"),
        sa.CheckConstraint("loai_dich_vu IS NULL OR loai_dich_vu IN ('DIEN', 'NUOC', 'INTERNET')", name="ck_khoan_thu_loai_dv"),
        sa.CheckConstraint("cach_tinh != 'THEO_CHI_SO' OR loai_dich_vu IS NOT NULL", name="ck_khoan_thu_chi_so_req_dv"),
    )

    # 10. BANG_GIA_BAC_THANG
    op.create_table(
        "BANG_GIA_BAC_THANG",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("khoan_thu_id", sa.Integer(), sa.ForeignKey("KHOAN_THU.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("doi_tuong", sa.String(30), nullable=True),
        sa.Column("bac_tu", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("bac_den", sa.Integer(), nullable=True),
        sa.Column("don_gia", sa.Numeric(14, 0), nullable=False),
        sa.CheckConstraint("bac_tu >= 0", name="ck_bang_gia_bac_tu"),
        sa.CheckConstraint("bac_den IS NULL OR bac_den >= bac_tu", name="ck_bang_gia_bac_den"),
        sa.CheckConstraint("don_gia >= 0", name="ck_bang_gia_don_gia"),
    )

    # 11. DOT_THU
    op.create_table(
        "DOT_THU",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ten_dot", sa.String(120), nullable=False),
        sa.Column("ky_thang", sa.CHAR(7), nullable=True),
        sa.Column("ngay_bat_dau", sa.Date(), nullable=False),
        sa.Column("han_nop", sa.Date(), nullable=False),
        sa.Column("trang_thai", sa.String(15), nullable=False, server_default="DANG_THU"),
        sa.CheckConstraint("han_nop >= ngay_bat_dau", name="ck_dot_thu_han_nop"),
        sa.CheckConstraint("trang_thai IN ('DANG_THU', 'DA_KHOA')", name="ck_dot_thu_trang_thai"),
    )

    # 12. DOT_THU_KHOAN_THU
    op.create_table(
        "DOT_THU_KHOAN_THU",
        sa.Column("dot_thu_id", sa.Integer(), sa.ForeignKey("DOT_THU.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("khoan_thu_id", sa.Integer(), sa.ForeignKey("KHOAN_THU.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("don_gia_ap_dung", sa.Numeric(14, 0), nullable=False),
        sa.Column("bang_gia_snapshot", postgresql.JSONB(), nullable=True),
    )

    # 13. CONG_NO_HO_KHAU
    op.create_table(
        "CONG_NO_HO_KHAU",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("dot_thu_id", sa.Integer(), sa.ForeignKey("DOT_THU.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ho_khau_id", sa.Integer(), sa.ForeignKey("HO_KHAU.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("khoan_thu_id", sa.Integer(), sa.ForeignKey("KHOAN_THU.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("so_tien_phai_nop", sa.Numeric(14, 0), nullable=False),
        sa.Column("so_tien_da_nop", sa.Numeric(14, 0), nullable=False, server_default=sa.text("0")),
        sa.Column("trang_thai", sa.String(20), nullable=False, server_default="CHUA_NOP"),
        sa.UniqueConstraint("dot_thu_id", "ho_khau_id", "khoan_thu_id", name="uq_cong_no_dot_hk_kt"),
        sa.CheckConstraint("so_tien_phai_nop >= 0", name="ck_cong_no_phai_nop"),
        sa.CheckConstraint("so_tien_da_nop >= 0", name="ck_cong_no_da_nop"),
        sa.CheckConstraint("trang_thai IN ('CHUA_NOP', 'NOP_MOT_PHAN', 'DA_DU')", name="ck_cong_no_trang_thai"),
    )

    # 14. PHIEU_THU
    op.create_table(
        "PHIEU_THU",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ma_phieu_thu", sa.String(30), nullable=False, unique=True),
        sa.Column("dot_thu_id", sa.Integer(), sa.ForeignKey("DOT_THU.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ho_khau_id", sa.Integer(), sa.ForeignKey("HO_KHAU.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("tong_tien_nop", sa.Numeric(14, 0), nullable=False),
        sa.Column("hinh_thuc_nop", sa.String(20), nullable=False),
        sa.Column("ngay_nop", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("nguoi_thu_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("TAI_KHOAN.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("trang_thai", sa.String(15), nullable=False, server_default="HIEU_LUC"),
        sa.Column("ly_do_huy", sa.String(255), nullable=True),
        sa.Column("phieu_goc_id", sa.Integer(), sa.ForeignKey("PHIEU_THU.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=True, unique=True),
        sa.CheckConstraint("tong_tien_nop > 0", name="ck_phieu_thu_tong_tien"),
        sa.CheckConstraint("hinh_thuc_nop IN ('TIEN_MAT', 'CHUYEN_KHOAN')", name="ck_phieu_thu_hinh_thuc"),
        sa.CheckConstraint("trang_thai IN ('HIEU_LUC', 'DA_HUY')", name="ck_phieu_thu_trang_thai"),
        sa.CheckConstraint("trang_thai != 'DA_HUY' OR ly_do_huy IS NOT NULL", name="ck_phieu_thu_ly_do_huy"),
    )

    # 15. CHI_TIET_PHIEU_THU
    op.create_table(
        "CHI_TIET_PHIEU_THU",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("phieu_thu_id", sa.Integer(), sa.ForeignKey("PHIEU_THU.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("cong_no_id", sa.Integer(), sa.ForeignKey("CONG_NO_HO_KHAU.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("khoan_thu_id", sa.Integer(), sa.ForeignKey("KHOAN_THU.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("so_tien_phan_bo", sa.Numeric(14, 0), nullable=False),
        sa.CheckConstraint("so_tien_phan_bo > 0", name="ck_chi_tiet_pt_so_tien"),
    )

    # 16. LICH_SU_NHAC_NO
    op.create_table(
        "LICH_SU_NHAC_NO",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("dot_thu_id", sa.Integer(), sa.ForeignKey("DOT_THU.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ho_khau_id", sa.Integer(), sa.ForeignKey("HO_KHAU.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("email_nhan", sa.String(255), nullable=False),
        sa.Column("tong_no_nhac", sa.Numeric(14, 0), nullable=False),
        sa.Column("trang_thai", sa.String(20), nullable=False, server_default="DANG_CHO"),
        sa.Column("thoi_diem_gui", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("trang_thai IN ('DANG_CHO', 'THANH_CONG', 'LOI_GUI', 'KHONG_CO_EMAIL')", name="ck_nhac_no_trang_thai"),
    )

    # 17. NHAT_KY_TRUY_CAP
    op.create_table(
        "NHAT_KY_TRUY_CAP",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("tai_khoan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("TAI_KHOAN.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("hanh_dong", sa.String(20), nullable=False),
        sa.Column("doi_tuong", sa.String(60), nullable=False),
        sa.Column("du_lieu_thay_doi", postgresql.JSONB(), nullable=True),
        sa.Column("dia_chi_ip", postgresql.INET(), nullable=True),
        sa.Column("thoi_diem", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # 18. PHIEN_DANG_NHAP
    op.create_table(
        "PHIEN_DANG_NHAP",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tai_khoan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("TAI_KHOAN.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("jti", postgresql.UUID(as_uuid=True), nullable=False, unique=True),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
    )

    # 19. CASBIN_RULE
    op.create_table(
        "CASBIN_RULE",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ptype", sa.String(10), nullable=False),
        sa.Column("v0", sa.String(255), nullable=True),
        sa.Column("v1", sa.String(255), nullable=True),
        sa.Column("v2", sa.String(255), nullable=True),
        sa.Column("v3", sa.String(255), nullable=True),
        sa.Column("v4", sa.String(255), nullable=True),
        sa.Column("v5", sa.String(255), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("CASBIN_RULE")
    op.drop_table("PHIEN_DANG_NHAP")
    op.drop_table("NHAT_KY_TRUY_CAP")
    op.drop_table("LICH_SU_NHAC_NO")
    op.drop_table("CHI_TIET_PHIEU_THU")
    op.drop_table("PHIEU_THU")
    op.drop_table("CONG_NO_HO_KHAU")
    op.drop_table("DOT_THU_KHOAN_THU")
    op.drop_table("DOT_THU")
    op.drop_table("BANG_GIA_BAC_THANG")
    op.drop_table("KHOAN_THU")
    op.drop_table("CHI_SO_DICH_VU")
    op.drop_table("PHUONG_TIEN")
    op.drop_table("TAM_TRU_TAM_VANG")
    op.drop_constraint("fk_ho_khau_chu_ho", "HO_KHAU", type_="foreignkey")
    op.drop_table("NHAN_KHAU")
    op.drop_table("LICH_SU_HO_KHAU")
    op.drop_table("HO_KHAU")
    op.drop_table("CAN_HO")
    op.drop_table("TAI_KHOAN")
