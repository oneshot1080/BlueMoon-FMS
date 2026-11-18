"""ORM-to-domain mappers for billing persistence models."""

from app.modules.billing.adapters.outbound.models import (
    BangGiaBacThangORM,
    ChiSoDichVuORM,
    ChiTietPhieuThuORM,
    CongNoHoKhauORM,
    DotThuKhoanThuORM,
    DotThuORM,
    KhoanThuORM,
    PhieuThuORM,
)
from app.modules.billing.domain.entities import (
    BillingPeriod,
    FeeType,
    HouseholdDebt,
    MeterReading,
    PeriodFeeSnapshot,
    PriceTierRecord,
    Receipt,
    ReceiptLine,
)


def to_fee(row: KhoanThuORM) -> FeeType:
    return FeeType(
        id=row.id,
        ten_khoan_thu=row.ten_khoan_thu,
        loai=row.loai,
        cach_tinh=row.cach_tinh,
        loai_dich_vu=row.loai_dich_vu,
        don_gia_mac_dinh=int(row.don_gia_mac_dinh),
        don_vi=row.don_vi,
        is_active=row.is_active,
    )


def to_tier(row: BangGiaBacThangORM) -> PriceTierRecord:
    return PriceTierRecord(
        id=row.id,
        khoan_thu_id=row.khoan_thu_id,
        doi_tuong=row.doi_tuong,
        bac_tu=row.bac_tu,
        bac_den=row.bac_den,
        don_gia=int(row.don_gia),
    )


def to_period(row: DotThuORM) -> BillingPeriod:
    return BillingPeriod(
        id=row.id,
        ten_dot=row.ten_dot,
        ky_thang=row.ky_thang,
        ngay_bat_dau=row.ngay_bat_dau,
        han_nop=row.han_nop,
        trang_thai=row.trang_thai,
    )


def to_snapshot(row: DotThuKhoanThuORM) -> PeriodFeeSnapshot:
    return PeriodFeeSnapshot(
        dot_thu_id=row.dot_thu_id,
        khoan_thu_id=row.khoan_thu_id,
        don_gia_ap_dung=int(row.don_gia_ap_dung),
        bang_gia_snapshot=row.bang_gia_snapshot,
    )


def to_debt(row: CongNoHoKhauORM) -> HouseholdDebt:
    return HouseholdDebt(
        id=row.id,
        dot_thu_id=row.dot_thu_id,
        ho_khau_id=row.ho_khau_id,
        khoan_thu_id=row.khoan_thu_id,
        so_tien_phai_nop=int(row.so_tien_phai_nop),
        so_tien_da_nop=int(row.so_tien_da_nop),
        trang_thai=row.trang_thai,
    )


def to_receipt(row: PhieuThuORM) -> Receipt:
    return Receipt(
        id=row.id,
        ma_phieu_thu=row.ma_phieu_thu,
        dot_thu_id=row.dot_thu_id,
        ho_khau_id=row.ho_khau_id,
        tong_tien_nop=int(row.tong_tien_nop),
        hinh_thuc_nop=row.hinh_thuc_nop,
        ngay_nop=row.ngay_nop,
        nguoi_thu_id=row.nguoi_thu_id,
        trang_thai=row.trang_thai,
        ly_do_huy=row.ly_do_huy,
        phieu_goc_id=row.phieu_goc_id,
        idempotency_key=row.idempotency_key,
    )


def to_receipt_line(row: ChiTietPhieuThuORM) -> ReceiptLine:
    return ReceiptLine(
        id=row.id,
        phieu_thu_id=row.phieu_thu_id,
        cong_no_id=row.cong_no_id,
        khoan_thu_id=row.khoan_thu_id,
        so_tien_phan_bo=int(row.so_tien_phan_bo),
    )


def to_meter(row: ChiSoDichVuORM) -> MeterReading:
    return MeterReading(
        id=row.id,
        can_ho_id=row.can_ho_id,
        ky_thang=row.ky_thang,
        loai_dich_vu=row.loai_dich_vu,
        chi_so_cu=row.chi_so_cu,
        chi_so_moi=row.chi_so_moi,
        ghi_chu_goi=row.ghi_chu_goi,
    )
