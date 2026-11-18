"""HTTP routes for apartments and households management."""

from fastapi import APIRouter, Depends, Query, Request, status

from app.modules.identity.adapters.inbound.dependencies import (
    AuthenticatedUser,
    get_client_ip,
    require_permission,
)
from app.modules.residence.adapters.inbound.schemas import (
    CanHoDTO,
    ChangeChuHoRequest,
    CreateCanHoRequest,
    CreateHoKhauRequest,
    HoKhauDetailDTO,
    HoKhauListResponse,
    HoKhauSummaryDTO,
    LichSuHoKhauDTO,
    NhanKhauMemberDTO,
    SplitHoKhauRequest,
    UpdateHoKhauRequest,
    build_residence_use_cases,
)

router = APIRouter()


@router.get("/can-ho", response_model=list[CanHoDTO], summary="Danh sách căn hộ")
def list_apartments(
    request: Request,
    trang_thai: str | None = Query(default=None),
    q: str | None = Query(default=None),
    _: AuthenticatedUser = Depends(require_permission),
) -> list[CanHoDTO]:
    """Lấy danh sách căn hộ, hỗ trợ lọc theo trạng thái DANG_O/TRONG và mã căn hộ."""
    uc = build_residence_use_cases(request)
    return [
        CanHoDTO(
            id=a.id,
            ma_can_ho=a.ma_can_ho,
            tang=a.tang,
            dien_tich_m2=float(a.dien_tich_m2),
            trang_thai=a.trang_thai,
        )
        for a in uc.list_apartments(trang_thai=trang_thai, q=q)
    ]


@router.post(
    "/can-ho",
    response_model=CanHoDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm căn hộ mới",
)
def create_apartment(
    payload: CreateCanHoRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> CanHoDTO:
    """Tạo căn hộ mới ở trạng thái TRONG. Chỉ dành cho TO_TRUONG."""
    uc = build_residence_use_cases(request)
    a = uc.create_apartment(
        actor_id=current_user.id,
        ma_can_ho=payload.ma_can_ho,
        tang=payload.tang,
        dien_tich_m2=payload.dien_tich_m2,
        client_ip=get_client_ip(request),
    )
    return CanHoDTO(
        id=a.id,
        ma_can_ho=a.ma_can_ho,
        tang=a.tang,
        dien_tich_m2=float(a.dien_tich_m2),
        trang_thai=a.trang_thai,
    )


@router.get("/ho-khau", response_model=HoKhauListResponse, summary="Tra cứu hộ khẩu (UC04)")
def list_households(
    request: Request,
    q: str | None = Query(default=None),
    trang_thai: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: AuthenticatedUser = Depends(require_permission),
) -> HoKhauListResponse:
    """Tìm kiếm phân trang hộ khẩu theo số căn hộ, mã hộ khẩu hoặc tên chủ hộ."""
    uc = build_residence_use_cases(request)
    rows, total = uc.list_households(q=q, trang_thai=trang_thai, page=page, page_size=page_size)
    return HoKhauListResponse(
        items=[
            HoKhauSummaryDTO(
                id=hk.id,
                ma_ho_khau=hk.ma_ho_khau,
                can_ho_id=apt.id,
                ma_can_ho=apt.ma_can_ho,
                dien_tich_m2=float(apt.dien_tich_m2),
                chu_ho_id=hk.chu_ho_id,
                ten_chu_ho=chu_ho.ho_ten if chu_ho else None,
                ngay_lap=hk.ngay_lap,
                trang_thai=hk.trang_thai,
                ghi_chu=hk.ghi_chu,
            )
            for hk, apt, chu_ho in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/ho-khau",
    response_model=HoKhauSummaryDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Lập hộ khẩu mới kèm chủ hộ (UC04)",
)
def create_household(
    payload: CreateHoKhauRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> HoKhauSummaryDTO:
    """Tạo hộ khẩu mới (mã HK-<ma_can_ho>) và chủ hộ đầu tiên trong 1 ACID transaction."""
    uc = build_residence_use_cases(request)
    hk, apt, chu_ho = uc.create_household(
        actor_id=current_user.id,
        can_ho_id=payload.can_ho_id,
        ngay_lap=payload.ngay_lap,
        ghi_chu=payload.ghi_chu,
        chu_ho_ten=payload.chu_ho.ho_ten,
        chu_ho_ngay_sinh=payload.chu_ho.ngay_sinh,
        chu_ho_gioi_tinh=payload.chu_ho.gioi_tinh,
        chu_ho_cccd=payload.chu_ho.so_cccd,
        chu_ho_email=payload.chu_ho.email_lien_he,
        client_ip=get_client_ip(request),
    )
    return HoKhauSummaryDTO(
        id=hk.id,
        ma_ho_khau=hk.ma_ho_khau,
        can_ho_id=apt.id,
        ma_can_ho=apt.ma_can_ho,
        dien_tich_m2=float(apt.dien_tich_m2),
        chu_ho_id=hk.chu_ho_id,
        ten_chu_ho=chu_ho.ho_ten,
        ngay_lap=hk.ngay_lap,
        trang_thai=hk.trang_thai,
        ghi_chu=hk.ghi_chu,
    )


@router.get(
    "/ho-khau/{ho_khau_id}",
    response_model=HoKhauDetailDTO,
    summary="Xem chi tiết hộ khẩu & lịch sử biến động (UC04)",
)
def get_household_detail(
    ho_khau_id: int,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> HoKhauDetailDTO:
    """Trả về thông tin hộ, danh sách nhân khẩu (che CCCD theo vai trò) và lịch sử."""
    uc = build_residence_use_cases(request)
    hk, apt, members, history = uc.get_household_detail(ho_khau_id=ho_khau_id)
    can_view_full = current_user.vai_tro == "TO_TRUONG"
    return HoKhauDetailDTO(
        id=hk.id,
        ma_ho_khau=hk.ma_ho_khau,
        can_ho=CanHoDTO(
            id=apt.id,
            ma_can_ho=apt.ma_can_ho,
            tang=apt.tang,
            dien_tich_m2=float(apt.dien_tich_m2),
            trang_thai=apt.trang_thai,
        ),
        chu_ho_id=hk.chu_ho_id,
        ngay_lap=hk.ngay_lap,
        trang_thai=hk.trang_thai,
        ghi_chu=hk.ghi_chu,
        nhan_khau=[
            NhanKhauMemberDTO(
                id=m.id,
                ho_ten=m.ho_ten,
                ngay_sinh=m.ngay_sinh,
                gioi_tinh=m.gioi_tinh,
                so_cccd=uc.format_cccd_for_role(m, can_view_full=can_view_full),
                quan_he_chu_ho=m.quan_he_chu_ho,
                email_lien_he=m.email_lien_he,
                trang_thai=m.trang_thai,
            )
            for m in members
        ],
        lich_su=[
            LichSuHoKhauDTO(
                id=h.id,
                loai_bien_dong=h.loai_bien_dong,
                noi_dung=h.noi_dung,
                thoi_diem=h.thoi_diem,
            )
            for h in history
        ],
    )


@router.patch(
    "/ho-khau/{ho_khau_id}",
    response_model=dict,
    summary="Cập nhật ghi chú hộ khẩu (UC04)",
)
def update_household(
    ho_khau_id: int,
    payload: UpdateHoKhauRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> dict[str, object]:
    """Cập nhật thông tin bổ sung của hộ khẩu và lưu nhật ký kiểm toán."""
    uc = build_residence_use_cases(request)
    hk = uc.update_household(
        actor_id=current_user.id,
        ho_khau_id=ho_khau_id,
        ghi_chu=payload.ghi_chu,
        client_ip=get_client_ip(request),
    )
    return {"id": hk.id, "ma_ho_khau": hk.ma_ho_khau, "ghi_chu": hk.ghi_chu}


@router.post(
    "/ho-khau/{ho_khau_id}/doi-chu-ho",
    response_model=dict,
    summary="Đổi chủ hộ khẩu (UC04)",
)
def change_head_of_household(
    ho_khau_id: int,
    payload: ChangeChuHoRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> dict[str, object]:
    """Chuyển quyền chủ hộ sang nhân khẩu đang cư trú trong cùng hộ khẩu."""
    uc = build_residence_use_cases(request)
    hk = uc.change_head_of_household(
        actor_id=current_user.id,
        ho_khau_id=ho_khau_id,
        new_chu_ho_id=payload.new_chu_ho_id,
        ly_do=payload.ly_do,
        client_ip=get_client_ip(request),
    )
    return {"id": hk.id, "chu_ho_id": hk.chu_ho_id}


@router.post(
    "/ho-khau/{ho_khau_id}/tach-ho",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Tách hộ khẩu sang căn hộ trống (UC04)",
)
def split_household(
    ho_khau_id: int,
    payload: SplitHoKhauRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> dict[str, object]:
    """Tách các nhân khẩu được chọn sang một căn hộ đang TRONG (tuân thủ BR01/BR02)."""
    uc = build_residence_use_cases(request)
    new_hk, target_apt = uc.split_household(
        actor_id=current_user.id,
        source_ho_khau_id=ho_khau_id,
        target_can_ho_id=payload.target_can_ho_id,
        member_ids=payload.member_ids,
        new_chu_ho_id=payload.new_chu_ho_id,
        ngay_lap=payload.ngay_lap,
        client_ip=get_client_ip(request),
    )
    return {"id": new_hk.id, "ma_ho_khau": new_hk.ma_ho_khau, "ma_can_ho": target_apt.ma_can_ho}
