"""HTTP routes for temporary residence/absence records and resident demographics."""

from fastapi import APIRouter, Depends, Query, Request, status

from app.modules.identity.adapters.inbound.dependencies import (
    AuthenticatedUser,
    get_client_ip,
    require_permission,
)
from app.modules.residence.adapters.inbound.schemas import (
    CreateTamTruTamVangRequest,
    ResidentDemographicsDTO,
    TamTruTamVangDTO,
    TamTruTamVangListResponse,
    UpdateTamTruTamVangRequest,
    build_residence_use_cases,
)

router = APIRouter()


@router.get(
    "/tam-tru-vang",
    response_model=TamTruTamVangListResponse,
    summary="Danh sách tạm trú / tạm vắng (UC06)",
)
def list_temp_residence(
    request: Request,
    q: str | None = Query(default=None),
    loai: str | None = Query(default=None),
    trang_thai: str | None = Query(default=None),
    expiring_days: int | None = Query(default=None, ge=0, le=90),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(require_permission),
) -> TamTruTamVangListResponse:
    """Liệt kê và lọc hồ sơ tạm trú (gồm khách thuê) và tạm vắng, hỗ trợ lọc sắp hết hạn."""
    uc = build_residence_use_cases(request)
    can_view_full = current_user.vai_tro == "TO_TRUONG"
    rows, total = uc.list_temp_residence(
        q=q,
        loai=loai,
        trang_thai=trang_thai,
        expiring_within_days=expiring_days,
        page=page,
        page_size=page_size,
    )
    return TamTruTamVangListResponse(
        items=[
            TamTruTamVangDTO(
                id=rec.id,
                nhan_khau_id=rec.nhan_khau_id,
                can_ho_id=rec.can_ho_id,
                ma_can_ho=apt.ma_can_ho,
                ho_ten_khach=rec.ho_ten_khach,
                so_cccd_khach=uc.format_temp_cccd_for_role(rec, can_view_full=can_view_full),
                loai=rec.loai,
                tu_ngay=rec.tu_ngay,
                den_ngay=rec.den_ngay,
                ly_do=rec.ly_do,
                trang_thai=rec.trang_thai,
            )
            for rec, apt, _nk in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/tam-tru-vang",
    response_model=TamTruTamVangDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký tạm trú hoặc tạm vắng (UC06)",
)
def create_temp_residence(
    payload: CreateTamTruTamVangRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> TamTruTamVangDTO:
    """Tạo hồ sơ tạm trú/tạm vắng; hỗ trợ gắn NHAN_KHAU TAM_TRU cho người thuê dài hạn."""
    uc = build_residence_use_cases(request)
    rec, apt, _nk = uc.create_temp_residence(
        actor_id=current_user.id,
        loai=payload.loai,
        can_ho_id=payload.can_ho_id,
        nhan_khau_id=payload.nhan_khau_id,
        ho_ten_khach=payload.ho_ten_khach,
        so_cccd_khach=payload.so_cccd_khach,
        tu_ngay=payload.tu_ngay,
        den_ngay=payload.den_ngay,
        ly_do=payload.ly_do,
        create_nhan_khau=payload.create_nhan_khau,
        ngay_sinh_khach=payload.ngay_sinh_khach,
        gioi_tinh_khach=payload.gioi_tinh_khach,
        client_ip=get_client_ip(request),
    )
    return TamTruTamVangDTO(
        id=rec.id,
        nhan_khau_id=rec.nhan_khau_id,
        can_ho_id=rec.can_ho_id,
        ma_can_ho=apt.ma_can_ho,
        ho_ten_khach=rec.ho_ten_khach,
        so_cccd_khach=uc.format_temp_cccd_for_role(
            rec, can_view_full=(current_user.vai_tro == "TO_TRUONG")
        ),
        loai=rec.loai,
        tu_ngay=rec.tu_ngay,
        den_ngay=rec.den_ngay,
        ly_do=rec.ly_do,
        trang_thai=rec.trang_thai,
    )


@router.patch(
    "/tam-tru-vang/{record_id:int}",
    response_model=dict,
    summary="Gia hạn hoặc kết thúc tạm trú / tạm vắng (UC06)",
)
def update_temp_residence(
    record_id: int,
    payload: UpdateTamTruTamVangRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> dict[str, object]:
    """Gia hạn đến ngày mới hoặc chuyển trạng thái HET_HAN / DA_HUY (tự khôi phục TAM_VANG)."""
    uc = build_residence_use_cases(request)
    rec = uc.update_temp_residence(
        actor_id=current_user.id,
        record_id=record_id,
        den_ngay=payload.den_ngay,
        ly_do=payload.ly_do,
        trang_thai=payload.trang_thai,
        client_ip=get_client_ip(request),
    )
    return {
        "id": rec.id,
        "den_ngay": rec.den_ngay,
        "trang_thai": rec.trang_thai,
    }


@router.get(
    "/thong-ke/dan-cu",
    response_model=ResidentDemographicsDTO,
    summary="Thống kê dân cư theo trạng thái, giới tính và độ tuổi (UC15)",
)
def get_resident_demographics(
    request: Request,
    _: AuthenticatedUser = Depends(require_permission),
) -> ResidentDemographicsDTO:
    """Tổng hợp thống kê dân cư đang cư trú phục vụ Tổ trưởng và báo cáo BQT."""
    uc = build_residence_use_cases(request)
    return ResidentDemographicsDTO.model_validate(uc.get_demographics_stats())
