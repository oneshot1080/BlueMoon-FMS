from datetime import date, datetime

from fastapi import APIRouter, Depends, File, Header, Query, Request, Response, UploadFile, status
from pydantic import BaseModel, Field

from app.modules.audit.adapters.outbound.pg_audit import PostgresAuditAdapter
from app.modules.billing.adapters.outbound.pg_repos import (
    PostgresBillingContextQuery,
    PostgresCongNoRepository,
    PostgresDotThuRepository,
    PostgresKhoanThuRepository,
    PostgresPhieuThuRepository,
)
from app.modules.billing.application.use_cases import BillingUseCases, TierInput
from app.modules.billing.domain.allocator import VoluntaryContributionItem
from app.modules.billing.domain.excel_imports import build_meter_template_bytes
from app.modules.identity.adapters.inbound.dependencies import (
    AuthenticatedUser,
    get_client_ip,
    get_container,
    require_permission,
)
from app.shared.adapters.persistence.system_settings import get_effective_settings
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork
from app.shared.domain.upload_guard import read_validated_xlsx

router = APIRouter(prefix="/api/v1", tags=["Thu phí & Hóa đơn"])


class PriceTierDTO(BaseModel):
    id: int | None = None
    doi_tuong: str | None = None
    bac_tu: int = 0
    bac_den: int | None = None
    don_gia: int = Field(ge=0)


class KhoanThuDTO(BaseModel):
    id: int
    ten_khoan_thu: str
    loai: str
    cach_tinh: str
    loai_dich_vu: str | None
    don_gia_mac_dinh: int
    don_vi: str | None
    is_active: bool
    tiers: list[PriceTierDTO]


class CreateKhoanThuRequest(BaseModel):
    ten_khoan_thu: str = Field(min_length=2, max_length=120)
    loai: str
    cach_tinh: str
    loai_dich_vu: str | None = None
    don_gia_mac_dinh: int = Field(default=0, ge=0)
    don_vi: str | None = None
    tiers: list[PriceTierDTO] = Field(default_factory=list)


class UpdateKhoanThuRequest(BaseModel):
    ten_khoan_thu: str | None = Field(default=None, min_length=2, max_length=120)
    don_gia_mac_dinh: int | None = Field(default=None, ge=0)
    don_vi: str | None = None
    is_active: bool | None = None
    tiers: list[PriceTierDTO] | None = None


class DotThuDTO(BaseModel):
    id: int
    ten_dot: str
    ky_thang: str | None
    ngay_bat_dau: date
    han_nop: date
    trang_thai: str


class CreateDotThuRequest(BaseModel):
    ten_dot: str = Field(min_length=2, max_length=120)
    ky_thang: str | None = None
    ngay_bat_dau: date
    han_nop: date
    khoan_thu_ids: list[int] = Field(min_length=1)


class DotThuCreateResponse(BaseModel):
    dot_thu: DotThuDTO
    created_debts: int


class DotThuItemSnapshotDTO(BaseModel):
    khoan_thu_id: int
    ten_khoan_thu: str
    loai: str
    cach_tinh: str
    don_gia_ap_dung: int
    bang_gia_snapshot: list[dict[str, object]] | dict[str, object] | None


class DotThuCongNoRowDTO(BaseModel):
    cong_no_id: int
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    khoan_thu_id: int
    ten_khoan_thu: str
    so_tien_phai_nop: int
    so_tien_da_nop: int
    con_lai: int
    trang_thai: str


class DotThuDetailDTO(BaseModel):
    dot_thu: DotThuDTO
    items: list[DotThuItemSnapshotDTO]
    debts: list[DotThuCongNoRowDTO]


class HouseholdDebtLineDTO(BaseModel):
    cong_no_id: int
    dot_thu_id: int
    ten_dot: str
    dot_trang_thai: str
    khoan_thu_id: int
    ten_khoan_thu: str
    so_tien_phai_nop: int
    so_tien_da_nop: int
    con_lai: int
    trang_thai: str


class VoluntaryOptionDTO(BaseModel):
    khoan_thu_id: int
    ten_khoan_thu: str
    don_vi: str | None


class HouseholdDebtSummaryDTO(BaseModel):
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    ten_chu_ho: str | None
    target_dot_thu_id: int | None
    total_remaining: int
    current_debts: list[HouseholdDebtLineDTO]
    previous_debts: list[HouseholdDebtLineDTO]
    voluntary_items: list[VoluntaryOptionDTO]


class VoluntaryContributionRequest(BaseModel):
    khoan_thu_id: int
    so_tien: int = Field(gt=0)


class CreatePhieuThuRequest(BaseModel):
    dot_thu_id: int
    ho_khau_id: int
    so_tien_nop_bat_buoc: int = Field(default=0, ge=0)
    hinh_thuc_nop: str
    voluntary_items: list[VoluntaryContributionRequest] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, max_length=64)


class PhieuThuSummaryDTO(BaseModel):
    id: int
    ma_phieu_thu: str
    dot_thu_id: int
    ten_dot: str
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    tong_tien_nop: int
    hinh_thuc_nop: str
    ngay_nop: datetime
    trang_thai: str
    ly_do_huy: str | None


class PhieuThuListResponse(BaseModel):
    items: list[PhieuThuSummaryDTO]
    total: int
    page: int
    page_size: int


class PhieuThuLineDTO(BaseModel):
    id: int
    cong_no_id: int | None
    khoan_thu_id: int
    ten_khoan_thu: str
    loai: str
    so_tien_phan_bo: int


class PhieuThuDetailDTO(BaseModel):
    id: int
    ma_phieu_thu: str
    dot_thu_id: int
    ten_dot: str
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    ten_chu_ho: str | None
    nguoi_thu_ten: str | None
    tong_tien_nop: int
    hinh_thuc_nop: str
    ngay_nop: datetime
    trang_thai: str
    ly_do_huy: str | None
    chi_tiet: list[PhieuThuLineDTO]


class CancelPhieuThuRequest(BaseModel):
    ly_do_huy: str = Field(min_length=3, max_length=255)


class PhuongTienDTO(BaseModel):
    id: int
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    loai_xe: str
    bien_so: str
    ngay_bat_dau: date
    trang_thai: str


class CreatePhuongTienRequest(BaseModel):
    ho_khau_id: int
    loai_xe: str
    bien_so: str = Field(min_length=4, max_length=20)
    ngay_bat_dau: date


class ChiSoDichVuDTO(BaseModel):
    id: int
    can_ho_id: int
    ma_can_ho: str
    ky_thang: str
    loai_dich_vu: str
    chi_so_cu: int
    chi_so_moi: int
    tieu_thu: int
    ghi_chu_goi: str | None


class UpsertChiSoRequest(BaseModel):
    can_ho_id: int
    ky_thang: str
    loai_dich_vu: str
    chi_so_cu: int = Field(ge=0)
    chi_so_moi: int = Field(ge=0)
    ghi_chu_goi: str | None = None


class BillingImportErrorDTO(BaseModel):
    row_number: int
    field: str
    message: str


class BillingImportResponse(BaseModel):
    dry_run: bool
    committed: bool
    total_rows: int
    imported_count: int
    errors: list[BillingImportErrorDTO]


def _build_use_cases(request: Request) -> BillingUseCases:
    c = get_container(request)
    uow = SQLAlchemyUnitOfWork(c.session_factory)
    return BillingUseCases(
        uow=uow,
        khoan_thu_repo=PostgresKhoanThuRepository(uow),
        dot_thu_repo=PostgresDotThuRepository(uow),
        cong_no_repo=PostgresCongNoRepository(uow),
        phieu_thu_repo=PostgresPhieuThuRepository(uow),
        context_query=PostgresBillingContextQuery(uow),
        audit=PostgresAuditAdapter(uow),
    )


def _to_khoan_thu_dto(kt, tiers) -> KhoanThuDTO:  # type: ignore[no-untyped-def]
    return KhoanThuDTO(
        id=kt.id,
        ten_khoan_thu=kt.ten_khoan_thu,
        loai=kt.loai,
        cach_tinh=kt.cach_tinh,
        loai_dich_vu=kt.loai_dich_vu,
        don_gia_mac_dinh=int(kt.don_gia_mac_dinh),
        don_vi=kt.don_vi,
        is_active=kt.is_active,
        tiers=[
            PriceTierDTO(
                id=t.id,
                doi_tuong=t.doi_tuong,
                bac_tu=t.bac_tu,
                bac_den=t.bac_den,
                don_gia=int(t.don_gia),
            )
            for t in tiers
        ],
    )


def _to_dot_thu_dto(dt) -> DotThuDTO:  # type: ignore[no-untyped-def]
    return DotThuDTO(
        id=dt.id,
        ten_dot=dt.ten_dot,
        ky_thang=dt.ky_thang,
        ngay_bat_dau=dt.ngay_bat_dau,
        han_nop=dt.han_nop,
        trang_thai=dt.trang_thai,
    )


@router.get(
    "/khoan-thu",
    response_model=list[KhoanThuDTO],
    summary="Danh sách khoản thu & bảng giá (UC08)",
)
def list_khoan_thu(
    request: Request,
    is_active: bool | None = Query(default=None),
    _: AuthenticatedUser = Depends(require_permission),
) -> list[KhoanThuDTO]:
    """Liệt kê tất cả khoản thu cùng bảng giá bậc thang / loại xe đi kèm."""
    uc = _build_use_cases(request)
    return [_to_khoan_thu_dto(kt, tiers) for kt, tiers in uc.list_khoan_thu(is_active=is_active)]


@router.post(
    "/khoan-thu",
    response_model=KhoanThuDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo khoản thu mới & bảng giá (UC08)",
)
def create_khoan_thu(
    payload: CreateKhoanThuRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> KhoanThuDTO:
    """Cấu hình khoản thu bắt buộc/tự nguyện (THEO_M2, THEO_XE, THEO_CHI_SO, CO_DINH, TU_NGUYEN)."""
    uc = _build_use_cases(request)
    kt, tiers = uc.create_khoan_thu(
        actor_id=current_user.id,
        ten_khoan_thu=payload.ten_khoan_thu,
        loai=payload.loai,
        cach_tinh=payload.cach_tinh,
        loai_dich_vu=payload.loai_dich_vu,
        don_gia_mac_dinh=payload.don_gia_mac_dinh,
        don_vi=payload.don_vi,
        tiers=[
            TierInput(
                doi_tuong=t.doi_tuong,
                bac_tu=t.bac_tu,
                bac_den=t.bac_den,
                don_gia=t.don_gia,
            )
            for t in payload.tiers
        ],
        client_ip=get_client_ip(request),
    )
    return _to_khoan_thu_dto(kt, tiers)


@router.patch(
    "/khoan-thu/{khoan_thu_id:int}",
    response_model=KhoanThuDTO,
    summary="Cập nhật khoản thu / ngừng sử dụng (UC08, BR04)",
)
def update_khoan_thu(
    khoan_thu_id: int,
    payload: UpdateKhoanThuRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> KhoanThuDTO:
    """Cập nhật đơn giá hoặc ẩn khoản thu (không xóa vật lý theo BR04)."""
    uc = _build_use_cases(request)
    kt, tiers = uc.update_khoan_thu(
        actor_id=current_user.id,
        khoan_thu_id=khoan_thu_id,
        ten_khoan_thu=payload.ten_khoan_thu,
        don_gia_mac_dinh=payload.don_gia_mac_dinh,
        don_vi=payload.don_vi,
        is_active=payload.is_active,
        tiers=(
            [
                TierInput(
                    doi_tuong=t.doi_tuong,
                    bac_tu=t.bac_tu,
                    bac_den=t.bac_den,
                    don_gia=t.don_gia,
                )
                for t in payload.tiers
            ]
            if payload.tiers is not None
            else None
        ),
        client_ip=get_client_ip(request),
    )
    return _to_khoan_thu_dto(kt, tiers)


@router.get(
    "/dot-thu",
    response_model=list[DotThuDTO],
    summary="Danh sách đợt thu phí (UC09)",
)
def list_dot_thu(
    request: Request,
    _: AuthenticatedUser = Depends(require_permission),
) -> list[DotThuDTO]:
    """Lấy danh sách các đợt thu từ mới nhất đến cũ nhất."""
    uc = _build_use_cases(request)
    return [_to_dot_thu_dto(dt) for dt in uc.list_dot_thu()]


@router.post(
    "/dot-thu",
    response_model=DotThuCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Mở đợt thu gộp khoản, chụp snapshot giá & sinh công nợ (UC09, BR03, BR07)",
)
def create_dot_thu(
    payload: CreateDotThuRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> DotThuCreateResponse:
    """Tạo đợt thu gộp khoản, chụp snapshot giá và sinh CONG_NO_HO_KHAU cho khoản bắt buộc."""
    uc = _build_use_cases(request)
    dt, created_debts = uc.create_dot_thu(
        actor_id=current_user.id,
        ten_dot=payload.ten_dot,
        ky_thang=payload.ky_thang,
        ngay_bat_dau=payload.ngay_bat_dau,
        han_nop=payload.han_nop,
        khoan_thu_ids=payload.khoan_thu_ids,
        client_ip=get_client_ip(request),
    )
    return DotThuCreateResponse(dot_thu=_to_dot_thu_dto(dt), created_debts=created_debts)


@router.get(
    "/dot-thu/{dot_thu_id:int}",
    response_model=DotThuDetailDTO,
    summary="Xem chi tiết đợt thu, snapshot giá & công nợ các hộ (UC09)",
)
def get_dot_thu_detail(
    dot_thu_id: int,
    request: Request,
    _: AuthenticatedUser = Depends(require_permission),
) -> DotThuDetailDTO:
    """Trả về thông tin đợt thu, snapshot đơn giá áp dụng và danh sách công nợ từng hộ."""
    uc = _build_use_cases(request)
    dt, items, debts = uc.get_dot_thu_detail(dot_thu_id=dot_thu_id)
    return DotThuDetailDTO(
        dot_thu=_to_dot_thu_dto(dt),
        items=[
            DotThuItemSnapshotDTO(
                khoan_thu_id=kt.id,
                ten_khoan_thu=kt.ten_khoan_thu,
                loai=kt.loai,
                cach_tinh=kt.cach_tinh,
                don_gia_ap_dung=int(snap.don_gia_ap_dung),
                bang_gia_snapshot=snap.bang_gia_snapshot,
            )
            for snap, kt in items
        ],
        debts=[
            DotThuCongNoRowDTO(
                cong_no_id=cn.id,
                ho_khau_id=hk.id,
                ma_ho_khau=hk.ma_ho_khau,
                ma_can_ho=apt.ma_can_ho,
                khoan_thu_id=kt.id,
                ten_khoan_thu=kt.ten_khoan_thu,
                so_tien_phai_nop=int(cn.so_tien_phai_nop),
                so_tien_da_nop=int(cn.so_tien_da_nop),
                con_lai=max(0, int(cn.so_tien_phai_nop) - int(cn.so_tien_da_nop)),
                trang_thai=cn.trang_thai,
            )
            for cn, hk, apt, kt in debts
        ],
    )


@router.post(
    "/dot-thu/{dot_thu_id:int}/khoa",
    response_model=DotThuDTO,
    summary="Khóa sổ đợt thu (BR04)",
)
def lock_dot_thu(
    dot_thu_id: int,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> DotThuDTO:
    """Chuyển trạng thái đợt thu sang DA_KHOA (ngăn thu thêm hoặc hủy phiếu liên quan)."""
    uc = _build_use_cases(request)
    return _to_dot_thu_dto(
        uc.lock_dot_thu(
            actor_id=current_user.id, dot_thu_id=dot_thu_id, client_ip=get_client_ip(request)
        )
    )


@router.get(
    "/cong-no/ho-khau/{ho_khau_id:int}",
    response_model=HouseholdDebtSummaryDTO,
    summary="Tra cứu công nợ đợt hiện tại + nợ cũ tích lũy của hộ khẩu (UC10)",
)
def get_household_debts(
    ho_khau_id: int,
    request: Request,
    dot_thu_id: int | None = Query(default=None),
    _: AuthenticatedUser = Depends(require_permission),
) -> HouseholdDebtSummaryDTO:
    """Tổng hợp nợ bắt buộc của đợt hiện tại, nợ cũ các đợt trước và các khoản tự nguyện."""
    uc = _build_use_cases(request)
    return HouseholdDebtSummaryDTO.model_validate(
        uc.get_household_debts(ho_khau_id=ho_khau_id, dot_thu_id=dot_thu_id)
    )


@router.get(
    "/phieu-thu",
    response_model=PhieuThuListResponse,
    summary="Danh sách phiếu thu đã lập (UC10, UC19)",
)
def list_receipts(
    request: Request,
    ho_khau_id: int | None = Query(default=None),
    dot_thu_id: int | None = Query(default=None),
    trang_thai: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: AuthenticatedUser = Depends(require_permission),
) -> PhieuThuListResponse:
    """Tra cứu danh sách phiếu thu (kèm trạng thái HIEU_LUC / DA_HUY) phân trang."""
    uc = _build_use_cases(request)
    rows, total = uc.list_receipts(
        ho_khau_id=ho_khau_id,
        dot_thu_id=dot_thu_id,
        trang_thai=trang_thai,
        page=page,
        page_size=page_size,
    )
    return PhieuThuListResponse(
        items=[
            PhieuThuSummaryDTO(
                id=pt.id,
                ma_phieu_thu=pt.ma_phieu_thu,
                dot_thu_id=dt.id,
                ten_dot=dt.ten_dot,
                ho_khau_id=hk.id,
                ma_ho_khau=hk.ma_ho_khau,
                ma_can_ho=apt.ma_can_ho,
                tong_tien_nop=int(pt.tong_tien_nop),
                hinh_thuc_nop=pt.hinh_thuc_nop,
                ngay_nop=pt.ngay_nop,
                trang_thai=pt.trang_thai,
                ly_do_huy=pt.ly_do_huy,
            )
            for pt, hk, apt, dt in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/phieu-thu",
    response_model=PhieuThuDetailDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Ghi nhận nộp tiền (đủ hoặc một phần + tự nguyện) có FOR UPDATE & Idempotency (UC10)",
)
def create_receipt(
    payload: CreatePhieuThuRequest,
    request: Request,
    idempotency_key_hdr: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: AuthenticatedUser = Depends(require_permission),
) -> PhieuThuDetailDTO:
    """Lập phiếu thu nhiều lần, khóa hàng công nợ FOR UPDATE, phân bổ nợ cũ trước rồi tới nợ mới."""
    uc = _build_use_cases(request)
    pt = uc.create_receipt(
        actor_id=current_user.id,
        dot_thu_id=payload.dot_thu_id,
        ho_khau_id=payload.ho_khau_id,
        so_tien_nop_bat_buoc=payload.so_tien_nop_bat_buoc,
        hinh_thuc_nop=payload.hinh_thuc_nop,
        voluntary_items=[
            VoluntaryContributionItem(khoan_thu_id=v.khoan_thu_id, so_tien=v.so_tien)
            for v in payload.voluntary_items
        ],
        idempotency_key=idempotency_key_hdr or payload.idempotency_key,
        client_ip=get_client_ip(request),
    )
    return get_receipt_detail(phieu_thu_id=pt.id, request=request, _=current_user)


@router.get(
    "/phieu-thu/{phieu_thu_id:int}",
    response_model=PhieuThuDetailDTO,
    summary="Xem chi tiết phiếu thu để hiển thị và in (UC10)",
)
def get_receipt_detail(
    phieu_thu_id: int,
    request: Request,
    _: AuthenticatedUser = Depends(require_permission),
) -> PhieuThuDetailDTO:
    """Trả về đầy đủ thông tin phiếu thu và phân bổ chi tiết phục vụ in HTML @media print."""
    uc = _build_use_cases(request)
    pt, hk, apt, head_name, dot, collector_name, lines = uc.get_receipt_detail(
        phieu_thu_id=phieu_thu_id
    )
    return PhieuThuDetailDTO(
        id=pt.id,
        ma_phieu_thu=pt.ma_phieu_thu,
        dot_thu_id=dot.id,
        ten_dot=dot.ten_dot,
        ho_khau_id=hk.id,
        ma_ho_khau=hk.ma_ho_khau,
        ma_can_ho=apt.ma_can_ho,
        ten_chu_ho=head_name,
        nguoi_thu_ten=collector_name,
        tong_tien_nop=int(pt.tong_tien_nop),
        hinh_thuc_nop=pt.hinh_thuc_nop,
        ngay_nop=pt.ngay_nop,
        trang_thai=pt.trang_thai,
        ly_do_huy=pt.ly_do_huy,
        chi_tiet=[
            PhieuThuLineDTO(
                id=line.id,
                cong_no_id=line.cong_no_id,
                khoan_thu_id=kt.id,
                ten_khoan_thu=kt.ten_khoan_thu,
                loai=kt.loai,
                so_tien_phan_bo=int(line.so_tien_phan_bo),
            )
            for line, kt in lines
        ],
    )


@router.post(
    "/phieu-thu/{phieu_thu_id:int}/huy",
    response_model=dict,
    summary="Hủy phiếu thu lập sai kèm lý do & hoàn trả công nợ (UC19, BR04)",
)
def cancel_receipt(
    phieu_thu_id: int,
    payload: CancelPhieuThuRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> dict[str, object]:
    """Chuyển phiếu thu sang DA_HUY (không xóa vật lý), hoàn trả số đã nộp về CONG_NO_HO_KHAU."""
    uc = _build_use_cases(request)
    pt = uc.cancel_receipt(
        actor_id=current_user.id,
        phieu_thu_id=phieu_thu_id,
        ly_do_huy=payload.ly_do_huy,
        client_ip=get_client_ip(request),
    )
    return {"id": pt.id, "ma_phieu_thu": pt.ma_phieu_thu, "trang_thai": pt.trang_thai}


# ── Sprint 4: Phương tiện (UC11), Chỉ số (UC12) & Tồn đầu kỳ (UC20) ───────────


@router.get(
    "/phuong-tien",
    response_model=list[PhuongTienDTO],
    summary="Danh sách phương tiện gửi tại chung cư (UC11)",
)
def list_vehicles(
    request: Request,
    ho_khau_id: int | None = Query(default=None),
    loai_xe: str | None = Query(default=None),
    trang_thai: str | None = Query(default=None),
    q: str | None = Query(default=None),
    _: AuthenticatedUser = Depends(require_permission),
) -> list[PhuongTienDTO]:
    """Liệt kê và lọc phương tiện theo hộ khẩu, loại xe, trạng thái hoặc biển số."""
    uc = _build_use_cases(request)
    rows = uc.list_vehicles(ho_khau_id=ho_khau_id, loai_xe=loai_xe, trang_thai=trang_thai, q=q)
    return [
        PhuongTienDTO(
            id=v.id,
            ho_khau_id=hk.id,
            ma_ho_khau=hk.ma_ho_khau,
            ma_can_ho=apt.ma_can_ho,
            loai_xe=v.loai_xe,
            bien_so=v.bien_so,
            ngay_bat_dau=v.ngay_bat_dau,
            trang_thai=v.trang_thai,
        )
        for v, hk, apt in rows
    ]


@router.post(
    "/phuong-tien",
    response_model=PhuongTienDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký phương tiện mới cho hộ khẩu (UC11)",
)
def create_vehicle(
    payload: CreatePhuongTienRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> PhuongTienDTO:
    """Đăng ký xe máy / ô tô / xe điện (biển số DANG_GUI không trùng lặp)."""
    uc = _build_use_cases(request)
    v, hk, apt = uc.create_vehicle(
        actor_id=current_user.id,
        ho_khau_id=payload.ho_khau_id,
        loai_xe=payload.loai_xe,
        bien_so=payload.bien_so,
        ngay_bat_dau=payload.ngay_bat_dau,
        client_ip=get_client_ip(request),
    )
    return PhuongTienDTO(
        id=v.id,
        ho_khau_id=hk.id,
        ma_ho_khau=hk.ma_ho_khau,
        ma_can_ho=apt.ma_can_ho,
        loai_xe=v.loai_xe,
        bien_so=v.bien_so,
        ngay_bat_dau=v.ngay_bat_dau,
        trang_thai=v.trang_thai,
    )


@router.patch(
    "/phuong-tien/{vehicle_id:int}",
    response_model=dict,
    summary="Ngưng gửi / hủy đăng ký phương tiện (UC11)",
)
def cancel_vehicle(
    vehicle_id: int,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> dict[str, object]:
    """Chuyển trạng thái phương tiện sang DA_HUY (không xóa vật lý)."""
    uc = _build_use_cases(request)
    v = uc.cancel_vehicle(
        actor_id=current_user.id, vehicle_id=vehicle_id, client_ip=get_client_ip(request)
    )
    return {"id": v.id, "bien_so": v.bien_so, "trang_thai": v.trang_thai}


@router.post(
    "/phuong-tien/import",
    response_model=BillingImportResponse,
    summary="Import danh sách phương tiện từ Excel (UC11, UC20)",
)
async def import_vehicles_excel(
    request: Request,
    file: UploadFile = File(...),
    dry_run: bool = Query(default=True),
    current_user: AuthenticatedUser = Depends(require_permission),
) -> BillingImportResponse:
    """Đọc tệp 02_PhuongTien.xlsx (dry_run=true/false) để nhập hàng loạt phương tiện."""
    uc = _build_use_cases(request)
    raw_bytes = await read_validated_xlsx(file)
    report = uc.import_vehicles_excel(
        actor_id=current_user.id,
        file_bytes=raw_bytes,
        dry_run=dry_run,
        client_ip=get_client_ip(request),
    )
    return BillingImportResponse.model_validate(report)


@router.get(
    "/chi-so",
    response_model=list[ChiSoDichVuDTO],
    summary="Danh sách chỉ số điện, nước, Internet theo kỳ (UC12)",
)
def list_meter_readings(
    request: Request,
    ky_thang: str | None = Query(default=None),
    loai_dich_vu: str | None = Query(default=None),
    q: str | None = Query(default=None),
    _: AuthenticatedUser = Depends(require_permission),
) -> list[ChiSoDichVuDTO]:
    """Tra cứu chỉ số tiêu thụ điện/nước/gói Internet của từng căn hộ."""
    uc = _build_use_cases(request)
    rows = uc.list_meter_readings(ky_thang=ky_thang, loai_dich_vu=loai_dich_vu, q=q)
    return [
        ChiSoDichVuDTO(
            id=r.id,
            can_ho_id=r.can_ho_id,
            ma_can_ho=apt.ma_can_ho,
            ky_thang=r.ky_thang,
            loai_dich_vu=r.loai_dich_vu,
            chi_so_cu=r.chi_so_cu,
            chi_so_moi=r.chi_so_moi,
            tieu_thu=r.chi_so_moi - r.chi_so_cu,
            ghi_chu_goi=r.ghi_chu_goi,
        )
        for r, apt in rows
    ]


@router.post(
    "/chi-so",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Nhập hoặc cập nhật chỉ số dịch vụ cho 1 căn hộ (UC12)",
)
def upsert_meter_reading(
    payload: UpsertChiSoRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> dict[str, object]:
    """Ghi nhận chỉ số mới / gói Internet theo (căn hộ, kỳ tháng, loại dịch vụ)."""
    uc = _build_use_cases(request)
    r = uc.upsert_meter_reading(
        actor_id=current_user.id,
        can_ho_id=payload.can_ho_id,
        ky_thang=payload.ky_thang,
        loai_dich_vu=payload.loai_dich_vu,
        chi_so_cu=payload.chi_so_cu,
        chi_so_moi=payload.chi_so_moi,
        ghi_chu_goi=payload.ghi_chu_goi,
        client_ip=get_client_ip(request),
    )
    return {"id": r.id, "ky_thang": r.ky_thang, "loai_dich_vu": r.loai_dich_vu}


@router.get(
    "/chi-so/template",
    summary="Tải file Excel mẫu nhập chỉ số Điện / Nước / Internet (UC12)",
)
def download_meter_template(
    request: Request,
    include_samples: bool | None = Query(default=None),
    _: AuthenticatedUser = Depends(require_permission),
) -> Response:
    """Tải tệp Excel mẫu để BQL điền chỉ số điện/nước/Internet theo tháng."""
    c = get_container(request)
    with c.session_factory() as s:
        runtime = get_effective_settings(s, c.settings)
    with_samples = (
        include_samples
        if include_samples is not None
        else runtime.get("include_template_samples", "true").lower() == "true"
    )
    return Response(
        content=build_meter_template_bytes(
            include_samples=with_samples,
            sample_apartment_code=runtime.get("sample_apartment_code", "A-1205"),
            sample_period_hint=runtime.get("sample_period_hint", "2026-11"),
        ),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="Mau_ChiSo_DienNuocInternet.xlsx"'},
    )


@router.post(
    "/chi-so/import",
    response_model=BillingImportResponse,
    summary="Import hàng loạt chỉ số Điện / Nước / Internet từ Excel (UC12)",
)
async def import_meter_readings_excel(
    request: Request,
    file: UploadFile = File(...),
    dry_run: bool = Query(default=True),
    current_user: AuthenticatedUser = Depends(require_permission),
) -> BillingImportResponse:
    """Đọc tệp Excel chỉ số dịch vụ (dry_run=true/false) và cập nhật CHI_SO_DICH_VU."""
    uc = _build_use_cases(request)
    raw_bytes = await read_validated_xlsx(file)
    report = uc.import_meter_readings_excel(
        actor_id=current_user.id,
        file_bytes=raw_bytes,
        dry_run=dry_run,
        client_ip=get_client_ip(request),
    )
    return BillingImportResponse.model_validate(report)


@router.post(
    "/dot-thu/import-ton-dau-ky",
    response_model=BillingImportResponse,
    summary="Import công nợ tồn đầu kỳ trước Go-live (UC20)",
)
async def import_opening_debts_excel(
    request: Request,
    file: UploadFile = File(...),
    dry_run: bool = Query(default=True),
    current_user: AuthenticatedUser = Depends(require_permission),
) -> BillingImportResponse:
    """Nạp tệp 03_CongNo_TonDauKy.xlsx tạo đợt thu chốt số dư đầu kỳ."""
    uc = _build_use_cases(request)
    raw_bytes = await read_validated_xlsx(file)
    report = uc.import_opening_debts_excel(
        actor_id=current_user.id,
        file_bytes=raw_bytes,
        dry_run=dry_run,
        client_ip=get_client_ip(request),
    )
    return BillingImportResponse.model_validate(report)
