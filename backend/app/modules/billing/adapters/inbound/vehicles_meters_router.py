"""HTTP routes for vehicles, utility meter readings, and opening debt migration."""

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile, status

from app.modules.billing.adapters.inbound.schemas import (
    BillingImportResponse,
    ChiSoDichVuDTO,
    CreatePhuongTienRequest,
    PhuongTienDTO,
    UpsertChiSoRequest,
    build_billing_use_cases,
)
from app.modules.billing.adapters.outbound.excel_adapter import build_meter_template_bytes
from app.modules.identity.adapters.inbound.dependencies import (
    AuthenticatedUser,
    get_client_ip,
    get_container,
    require_permission,
)
from app.shared.adapters.files.excel_guard import read_validated_xlsx
from app.shared.adapters.persistence.system_settings import get_effective_settings

router = APIRouter()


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
    uc = build_billing_use_cases(request)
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
    uc = build_billing_use_cases(request)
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
    uc = build_billing_use_cases(request)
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
    uc = build_billing_use_cases(request)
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
    uc = build_billing_use_cases(request)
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
    uc = build_billing_use_cases(request)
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
    uc = build_billing_use_cases(request)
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
    uc = build_billing_use_cases(request)
    raw_bytes = await read_validated_xlsx(file)
    report = uc.import_opening_debts_excel(
        actor_id=current_user.id,
        file_bytes=raw_bytes,
        dry_run=dry_run,
        client_ip=get_client_ip(request),
    )
    return BillingImportResponse.model_validate(report)
