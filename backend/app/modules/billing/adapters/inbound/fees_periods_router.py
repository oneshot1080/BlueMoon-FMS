"""HTTP routes for fee catalog configuration and billing cycles."""

from fastapi import APIRouter, Depends, Query, Request, status

from app.modules.billing.adapters.inbound.schemas import (
    CreateDotThuRequest,
    CreateKhoanThuRequest,
    DotThuCongNoRowDTO,
    DotThuCreateResponse,
    DotThuDetailDTO,
    DotThuDTO,
    DotThuItemSnapshotDTO,
    KhoanThuDTO,
    UpdateKhoanThuRequest,
    build_billing_use_cases,
    to_dot_thu_dto,
    to_khoan_thu_dto,
)
from app.modules.billing.application.use_cases import TierInput
from app.modules.identity.adapters.inbound.dependencies import (
    AuthenticatedUser,
    get_client_ip,
    require_permission,
)

router = APIRouter()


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
    uc = build_billing_use_cases(request)
    return [to_khoan_thu_dto(kt, tiers) for kt, tiers in uc.list_khoan_thu(is_active=is_active)]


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
    uc = build_billing_use_cases(request)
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
    return to_khoan_thu_dto(kt, tiers)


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
    uc = build_billing_use_cases(request)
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
    return to_khoan_thu_dto(kt, tiers)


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
    uc = build_billing_use_cases(request)
    return [to_dot_thu_dto(dt) for dt in uc.list_dot_thu()]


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
    uc = build_billing_use_cases(request)
    dt, created_debts = uc.create_dot_thu(
        actor_id=current_user.id,
        ten_dot=payload.ten_dot,
        ky_thang=payload.ky_thang,
        ngay_bat_dau=payload.ngay_bat_dau,
        han_nop=payload.han_nop,
        khoan_thu_ids=payload.khoan_thu_ids,
        client_ip=get_client_ip(request),
    )
    return DotThuCreateResponse(dot_thu=to_dot_thu_dto(dt), created_debts=created_debts)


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
    uc = build_billing_use_cases(request)
    dt, items, debts = uc.get_dot_thu_detail(dot_thu_id=dot_thu_id)
    return DotThuDetailDTO(
        dot_thu=to_dot_thu_dto(dt),
        items=[
            DotThuItemSnapshotDTO(
                khoan_thu_id=kt.id,
                ten_khoan_thu=kt.ten_khoan_thu,
                loai=kt.loai,
                cach_tinh=kt.cach_tinh,
                don_gia_ap_dung=snap.don_gia_ap_dung,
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
                so_tien_phai_nop=cn.so_tien_phai_nop,
                so_tien_da_nop=cn.so_tien_da_nop,
                con_lai=max(0, cn.so_tien_phai_nop - cn.so_tien_da_nop),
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
    uc = build_billing_use_cases(request)
    return to_dot_thu_dto(
        uc.lock_dot_thu(
            actor_id=current_user.id, dot_thu_id=dot_thu_id, client_ip=get_client_ip(request)
        )
    )
