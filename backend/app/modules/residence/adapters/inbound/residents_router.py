"""HTTP routes for resident profiles and Excel resident migration."""

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile, status

from app.modules.identity.adapters.inbound.dependencies import (
    AuthenticatedUser,
    get_client_ip,
    get_container,
    require_permission,
)
from app.modules.residence.adapters.inbound.schemas import (
    CreateNhanKhauRequest,
    ImportResidentsResponse,
    NhanKhauListResponse,
    NhanKhauSummaryDTO,
    UpdateNhanKhauRequest,
    build_residence_use_cases,
)
from app.modules.residence.adapters.outbound.excel_adapter import build_migration_template_bytes
from app.modules.residence.domain.excel_migration import TEMPLATE_FILENAMES
from app.shared.adapters.files.excel_guard import read_validated_xlsx
from app.shared.adapters.persistence.system_settings import get_effective_settings

router = APIRouter()


@router.get(
    "/nhan-khau",
    response_model=NhanKhauListResponse,
    summary="Tra cứu nhân khẩu toàn chung cư (UC05, UC07)",
)
def list_residents(
    request: Request,
    q: str | None = Query(default=None),
    ho_khau_id: int | None = Query(default=None),
    trang_thai: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(require_permission),
) -> NhanKhauListResponse:
    """Tìm kiếm nhân khẩu theo họ tên, 4 số cuối CCCD, mã hộ hoặc mã căn hộ."""
    uc = build_residence_use_cases(request)
    can_view_full = current_user.vai_tro == "TO_TRUONG"
    rows, total = uc.list_residents(
        q=q, ho_khau_id=ho_khau_id, trang_thai=trang_thai, page=page, page_size=page_size
    )
    return NhanKhauListResponse(
        items=[
            NhanKhauSummaryDTO(
                id=nk.id,
                ho_khau_id=hk.id,
                ma_ho_khau=hk.ma_ho_khau,
                ma_can_ho=apt.ma_can_ho,
                ho_ten=nk.ho_ten,
                ngay_sinh=nk.ngay_sinh,
                gioi_tinh=nk.gioi_tinh,
                so_cccd=uc.format_cccd_for_role(nk, can_view_full=can_view_full),
                quan_he_chu_ho=nk.quan_he_chu_ho,
                email_lien_he=nk.email_lien_he,
                trang_thai=nk.trang_thai,
                is_chu_ho=(hk.chu_ho_id == nk.id),
            )
            for nk, hk, apt in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/nhan-khau",
    response_model=NhanKhauSummaryDTO,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm nhân khẩu vào hộ khẩu (UC05)",
)
def create_resident(
    payload: CreateNhanKhauRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> NhanKhauSummaryDTO:
    """Thêm nhân khẩu mới, mã hóa AES-256-GCM + HMAC-SHA256 CCCD và ghi nhật ký."""
    uc = build_residence_use_cases(request)
    nk, hk, apt = uc.create_resident(
        actor_id=current_user.id,
        ho_khau_id=payload.ho_khau_id,
        ho_ten=payload.ho_ten,
        ngay_sinh=payload.ngay_sinh,
        gioi_tinh=payload.gioi_tinh,
        so_cccd=payload.so_cccd,
        quan_he_chu_ho=payload.quan_he_chu_ho,
        email_lien_he=payload.email_lien_he,
        trang_thai=payload.trang_thai,
        client_ip=get_client_ip(request),
    )
    return NhanKhauSummaryDTO(
        id=nk.id,
        ho_khau_id=hk.id,
        ma_ho_khau=hk.ma_ho_khau,
        ma_can_ho=apt.ma_can_ho,
        ho_ten=nk.ho_ten,
        ngay_sinh=nk.ngay_sinh,
        gioi_tinh=nk.gioi_tinh,
        so_cccd=uc.format_cccd_for_role(nk, can_view_full=(current_user.vai_tro == "TO_TRUONG")),
        quan_he_chu_ho=nk.quan_he_chu_ho,
        email_lien_he=nk.email_lien_he,
        trang_thai=nk.trang_thai,
        is_chu_ho=(hk.chu_ho_id == nk.id),
    )


@router.get(
    "/nhan-khau/import/template",
    summary="Tải file Excel mẫu chuẩn hóa Data Migration (UC20)",
)
def download_migration_template(
    request: Request,
    kind: str = Query(default="residence"),
    include_samples: bool | None = Query(default=None),
    _: AuthenticatedUser = Depends(require_permission),
) -> Response:
    """Xuất bộ 3 tệp Excel mẫu chuẩn (residence, vehicle, opening_debt) có sẵn DataValidation."""
    c = get_container(request)
    with c.session_factory() as s:
        runtime = get_effective_settings(s, c.settings)
    with_samples = (
        include_samples
        if include_samples is not None
        else runtime.get("include_template_samples", "true").lower() == "true"
    )
    content = build_migration_template_bytes(
        kind,
        include_samples=with_samples,
        sample_apartment_code=runtime.get("sample_apartment_code", "A-1205"),
    )
    filename = TEMPLATE_FILENAMES.get(kind, "template.xlsx")
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/nhan-khau/import",
    response_model=ImportResidentsResponse,
    summary="Import danh sách căn hộ, hộ khẩu, nhân khẩu từ Excel (UC05, UC20)",
)
async def import_residents_excel(
    request: Request,
    file: UploadFile = File(...),
    dry_run: bool = Query(default=True),
    current_user: AuthenticatedUser = Depends(require_permission),
) -> ImportResidentsResponse:
    """Đọc tệp Excel .xlsx, kiểm tra hợp lệ từng dòng (dry_run=true) hoặc ghi giao dịch vào DB."""
    uc = build_residence_use_cases(request)
    raw_bytes = await read_validated_xlsx(file)
    report = uc.import_residents_excel(
        actor_id=current_user.id,
        file_bytes=raw_bytes,
        dry_run=dry_run,
        client_ip=get_client_ip(request),
    )
    return ImportResidentsResponse.model_validate(report)


@router.patch(
    "/nhan-khau/{nhan_khau_id:int}",
    response_model=dict,
    summary="Cập nhật nhân khẩu hoặc chuyển trạng thái rời đi/qua đời (UC05, BR05)",
)
def update_resident(
    nhan_khau_id: int,
    payload: UpdateNhanKhauRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> dict[str, object]:
    """Cập nhật nhân khẩu hoặc chuyển trạng thái DA_CHUYEN_DI / DA_MAT (không xóa vật lý)."""
    uc = build_residence_use_cases(request)
    nk = uc.update_resident(
        actor_id=current_user.id,
        nhan_khau_id=nhan_khau_id,
        ho_ten=payload.ho_ten,
        ngay_sinh=payload.ngay_sinh,
        gioi_tinh=payload.gioi_tinh,
        so_cccd=payload.so_cccd,
        update_cccd=payload.update_cccd,
        quan_he_chu_ho=payload.quan_he_chu_ho,
        email_lien_he=payload.email_lien_he,
        trang_thai=payload.trang_thai,
        ly_do=payload.ly_do,
        client_ip=get_client_ip(request),
    )
    return {"id": nk.id, "ho_ten": nk.ho_ten, "trang_thai": nk.trang_thai}
