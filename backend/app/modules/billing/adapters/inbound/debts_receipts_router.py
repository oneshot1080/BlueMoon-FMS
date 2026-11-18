"""HTTP routes for household debts, payment receipts, and receipt cancellation."""

from fastapi import APIRouter, Depends, Header, Query, Request, status

from app.modules.billing.adapters.inbound.schemas import (
    CancelPhieuThuRequest,
    CreatePhieuThuRequest,
    HouseholdDebtSummaryDTO,
    PhieuThuDetailDTO,
    PhieuThuLineDTO,
    PhieuThuListResponse,
    PhieuThuSummaryDTO,
    build_billing_use_cases,
)
from app.modules.billing.domain.allocator import VoluntaryContributionItem
from app.modules.identity.adapters.inbound.dependencies import (
    AuthenticatedUser,
    get_client_ip,
    require_permission,
)

router = APIRouter()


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
    uc = build_billing_use_cases(request)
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
    uc = build_billing_use_cases(request)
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
                tong_tien_nop=pt.tong_tien_nop,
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
    uc = build_billing_use_cases(request)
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
    uc = build_billing_use_cases(request)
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
        tong_tien_nop=pt.tong_tien_nop,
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
                so_tien_phan_bo=line.so_tien_phan_bo,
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
    uc = build_billing_use_cases(request)
    pt = uc.cancel_receipt(
        actor_id=current_user.id,
        phieu_thu_id=phieu_thu_id,
        ly_do_huy=payload.ly_do_huy,
        client_ip=get_client_ip(request),
    )
    return {"id": pt.id, "ma_phieu_thu": pt.ma_phieu_thu, "trang_thai": pt.trang_thai}
