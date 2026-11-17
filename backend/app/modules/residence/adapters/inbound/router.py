from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile, status
from pydantic import BaseModel, Field

from app.modules.audit.adapters.outbound.pg_audit import PostgresAuditAdapter
from app.modules.identity.adapters.inbound.dependencies import (
    AuthenticatedUser,
    get_client_ip,
    get_container,
    require_permission,
)
from app.modules.residence.adapters.outbound.pg_repos import (
    PostgresCanHoRepository,
    PostgresHoKhauRepository,
    PostgresNhanKhauRepository,
    PostgresTamTruTamVangRepository,
)
from app.modules.residence.application.use_cases import ResidenceUseCases
from app.modules.residence.domain.excel_migration import (
    TEMPLATE_FILENAMES,
    build_migration_template_bytes,
)
from app.shared.adapters.persistence.system_settings import get_effective_settings
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork
from app.shared.domain.upload_guard import read_validated_xlsx

router = APIRouter(prefix="/api/v1", tags=["Căn hộ & Hộ khẩu"])


class CanHoDTO(BaseModel):
    id: int
    ma_can_ho: str
    tang: int
    dien_tich_m2: float
    trang_thai: str


class CreateCanHoRequest(BaseModel):
    ma_can_ho: str = Field(min_length=2, max_length=20)
    tang: int = Field(gt=0)
    dien_tich_m2: Decimal = Field(gt=0)


class ChuHoCreateInput(BaseModel):
    ho_ten: str = Field(min_length=2, max_length=100)
    ngay_sinh: date
    gioi_tinh: str
    so_cccd: str | None = None
    email_lien_he: str | None = None


class CreateHoKhauRequest(BaseModel):
    can_ho_id: int
    ngay_lap: date
    ghi_chu: str | None = None
    chu_ho: ChuHoCreateInput


class UpdateHoKhauRequest(BaseModel):
    ghi_chu: str | None = None


class ChangeChuHoRequest(BaseModel):
    new_chu_ho_id: int
    ly_do: str | None = None


class SplitHoKhauRequest(BaseModel):
    target_can_ho_id: int
    member_ids: list[int]
    new_chu_ho_id: int
    ngay_lap: date


class HoKhauSummaryDTO(BaseModel):
    id: int
    ma_ho_khau: str
    can_ho_id: int
    ma_can_ho: str
    dien_tich_m2: float
    chu_ho_id: int | None
    ten_chu_ho: str | None
    ngay_lap: date
    trang_thai: str
    ghi_chu: str | None


class HoKhauListResponse(BaseModel):
    items: list[HoKhauSummaryDTO]
    total: int
    page: int
    page_size: int


class NhanKhauMemberDTO(BaseModel):
    id: int
    ho_ten: str
    ngay_sinh: date
    gioi_tinh: str
    so_cccd: str | None
    quan_he_chu_ho: str | None
    email_lien_he: str | None
    trang_thai: str


class LichSuHoKhauDTO(BaseModel):
    id: int
    loai_bien_dong: str
    noi_dung: str
    thoi_diem: datetime


class HoKhauDetailDTO(BaseModel):
    id: int
    ma_ho_khau: str
    can_ho: CanHoDTO
    chu_ho_id: int | None
    ngay_lap: date
    trang_thai: str
    ghi_chu: str | None
    nhan_khau: list[NhanKhauMemberDTO]
    lich_su: list[LichSuHoKhauDTO]


class NhanKhauSummaryDTO(BaseModel):
    id: int
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    ho_ten: str
    ngay_sinh: date
    gioi_tinh: str
    so_cccd: str | None
    quan_he_chu_ho: str | None
    email_lien_he: str | None
    trang_thai: str
    is_chu_ho: bool


class NhanKhauListResponse(BaseModel):
    items: list[NhanKhauSummaryDTO]
    total: int
    page: int
    page_size: int


class CreateNhanKhauRequest(BaseModel):
    ho_khau_id: int
    ho_ten: str = Field(min_length=2, max_length=100)
    ngay_sinh: date
    gioi_tinh: str
    so_cccd: str | None = None
    quan_he_chu_ho: str | None = "Thành viên"
    email_lien_he: str | None = None
    trang_thai: str = "THUONG_TRU"


class UpdateNhanKhauRequest(BaseModel):
    ho_ten: str | None = Field(default=None, min_length=2, max_length=100)
    ngay_sinh: date | None = None
    gioi_tinh: str | None = None
    so_cccd: str | None = None
    update_cccd: bool = False
    quan_he_chu_ho: str | None = None
    email_lien_he: str | None = None
    trang_thai: str | None = None
    ly_do: str | None = None


class ImportRowErrorDTO(BaseModel):
    row_number: int
    field: str
    message: str


class ImportResidentsResponse(BaseModel):
    dry_run: bool
    committed: bool
    total_rows: int
    valid_rows: int
    created_apartments: int
    created_households: int
    created_residents: int
    errors: list[ImportRowErrorDTO]


class TamTruTamVangDTO(BaseModel):
    id: int
    nhan_khau_id: int | None
    can_ho_id: int
    ma_can_ho: str
    ho_ten_khach: str
    so_cccd_khach: str | None
    loai: str
    tu_ngay: date
    den_ngay: date
    ly_do: str | None
    trang_thai: str


class TamTruTamVangListResponse(BaseModel):
    items: list[TamTruTamVangDTO]
    total: int
    page: int
    page_size: int


class CreateTamTruTamVangRequest(BaseModel):
    loai: str
    can_ho_id: int | None = None
    nhan_khau_id: int | None = None
    ho_ten_khach: str | None = None
    so_cccd_khach: str | None = None
    tu_ngay: date
    den_ngay: date
    ly_do: str | None = None
    create_nhan_khau: bool = False
    ngay_sinh_khach: date | None = None
    gioi_tinh_khach: str | None = None


class UpdateTamTruTamVangRequest(BaseModel):
    den_ngay: date | None = None
    ly_do: str | None = None
    trang_thai: str | None = None


class ResidentDemographicsDTO(BaseModel):
    active_total: int
    by_status: dict[str, int]
    by_gender: dict[str, int]
    by_age_group: dict[str, int]
    total_apartments: int
    occupied_apartments: int
    active_households: int
    active_temp_residence: int
    active_temp_absence: int
    expiring_soon_temp: int


def _build_use_cases(request: Request) -> ResidenceUseCases:
    c = get_container(request)
    uow = SQLAlchemyUnitOfWork(c.session_factory)
    return ResidenceUseCases(
        uow=uow,
        can_ho_repo=PostgresCanHoRepository(uow),
        ho_khau_repo=PostgresHoKhauRepository(uow),
        nhan_khau_repo=PostgresNhanKhauRepository(uow),
        tam_tru_repo=PostgresTamTruTamVangRepository(uow),
        crypto=c.cccd_crypto,
        audit=PostgresAuditAdapter(uow),
    )


@router.get("/can-ho", response_model=list[CanHoDTO], summary="Danh sách căn hộ")
def list_apartments(
    request: Request,
    trang_thai: str | None = Query(default=None),
    q: str | None = Query(default=None),
    _: AuthenticatedUser = Depends(require_permission),
) -> list[CanHoDTO]:
    """Lấy danh sách căn hộ, hỗ trợ lọc theo trạng thái DANG_O/TRONG và mã căn hộ."""
    uc = _build_use_cases(request)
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
    uc = _build_use_cases(request)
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
    uc = _build_use_cases(request)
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
    uc = _build_use_cases(request)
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
    uc = _build_use_cases(request)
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
    uc = _build_use_cases(request)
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
    uc = _build_use_cases(request)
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
    uc = _build_use_cases(request)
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


# ── Sprint 2: Nhân khẩu, Import Excel, Tạm trú/vắng & Thống kê dân cư ──────────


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
    uc = _build_use_cases(request)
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
    uc = _build_use_cases(request)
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
    uc = _build_use_cases(request)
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
    uc = _build_use_cases(request)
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
    uc = _build_use_cases(request)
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
    uc = _build_use_cases(request)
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
    uc = _build_use_cases(request)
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
    uc = _build_use_cases(request)
    return ResidentDemographicsDTO.model_validate(uc.get_demographics_stats())
