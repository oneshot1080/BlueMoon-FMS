from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response
from pydantic import BaseModel

from app.modules.audit.adapters.outbound.pg_audit import PostgresAuditAdapter
from app.modules.identity.adapters.inbound.dependencies import (
    AuthenticatedUser,
    get_client_ip,
    get_container,
    require_permission,
)
from app.modules.reporting.adapters.outbound.pg_repos import (
    PostgresReminderOutboxRepository,
    PostgresReportingQuery,
)
from app.modules.reporting.adapters.outbound.smtp_adapter import SmtpMailAdapter
from app.modules.reporting.application.ports import EmailSenderPort
from app.modules.reporting.application.use_cases import ReportingUseCases, process_outbox_jobs
from app.shared.adapters.persistence.system_settings import get_effective_settings
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork

router = APIRouter(prefix="/api/v1", tags=["Thống kê, Nhắc nợ & Báo cáo"])


class PeriodStatDTO(BaseModel):
    dot_thu_id: int
    ten_dot: str
    trang_thai: str
    phai_thu: int
    da_thu: int
    con_lai: int


class TopDebtorDTO(BaseModel):
    ho_khau_id: int
    ma_ho_khau: str
    ma_can_ho: str
    con_lai: int


class BillingStatsDTO(BaseModel):
    total_due: int
    total_paid: int
    total_remaining: int
    collection_rate_pct: float
    by_period: list[PeriodStatDTO]
    top_debtors: list[TopDebtorDTO]


class ReminderQueueResponse(BaseModel):
    dot_thu_id: int
    queued: int
    skipped_no_email: int
    remaining_quota: int


class ReminderHistoryDTO(BaseModel):
    id: int
    dot_thu_id: int
    ho_khau_id: int
    email_nhan: str
    tong_no_nhac: int
    trang_thai: str
    thoi_diem_gui: datetime


def _resolve_runtime_config(request: Request) -> dict[str, str]:
    c = get_container(request)
    with c.session_factory() as s:
        return get_effective_settings(s, c.settings)


def _build_use_cases(request: Request, runtime: dict[str, str] | None = None) -> ReportingUseCases:
    c = get_container(request)
    cfg = runtime or _resolve_runtime_config(request)
    uow = SQLAlchemyUnitOfWork(c.session_factory)
    return ReportingUseCases(
        uow=uow,
        query=PostgresReportingQuery(uow),
        outbox=PostgresReminderOutboxRepository(uow),
        audit=PostgresAuditAdapter(uow),
        daily_quota=int(cfg.get("smtp_daily_quota", c.settings.smtp_daily_quota)),
        rate_limit_per_sec=c.settings.smtp_rate_limit_per_sec,
        building_name=cfg.get("building_name", c.settings.building_name),
        management_board_name=cfg.get("management_board_name", c.settings.management_board_name),
        reminder_subject_prefix=cfg.get(
            "reminder_subject_prefix", c.settings.reminder_subject_prefix
        ),
    )


def _resolve_email_sender(
    request: Request, runtime: dict[str, str] | None = None
) -> EmailSenderPort:
    override = getattr(request.app.state, "email_sender_override", None)
    if override is not None:
        return override  # type: ignore[return-value]
    c = get_container(request)
    cfg = runtime or _resolve_runtime_config(request)
    try:
        smtp_pw = c.secrets.get_secret("smtp_password")
    except Exception:
        smtp_pw = None
    return SmtpMailAdapter(
        host=cfg.get("smtp_host", c.settings.smtp_host),
        port=int(cfg.get("smtp_port", c.settings.smtp_port)),
        from_email=cfg.get("smtp_from_email", c.settings.smtp_from_email),
        password=smtp_pw,
    )


@router.get(
    "/thong-ke/thu-phi",
    response_model=BillingStatsDTO,
    summary="Thống kê tỷ lệ thu phí & công nợ tồn đọng (UC14)",
)
def get_billing_stats(
    request: Request,
    dot_thu_id: int | None = Query(default=None),
    _: AuthenticatedUser = Depends(require_permission),
) -> BillingStatsDTO:
    """Tổng hợp số phải thu, đã thu, còn nợ và danh sách hộ còn nợ nhiều nhất."""
    uc = _build_use_cases(request)
    return BillingStatsDTO.model_validate(uc.get_billing_stats(dot_thu_id=dot_thu_id))


@router.post(
    "/dot-thu/{dot_thu_id:int}/nhac-no",
    response_model=ReminderQueueResponse,
    summary="Kích hoạt gửi email nhắc nợ qua PostgreSQL Outbox (UC13, BR08)",
)
def trigger_debt_reminders(
    dot_thu_id: int,
    background_tasks: BackgroundTasks,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission),
) -> ReminderQueueResponse:
    """Tạo bản ghi LICH_SU_NHAC_NO (DANG_CHO) cho hộ còn nợ > 0 và gửi nền có rate-limit."""
    c = get_container(request)
    runtime = _resolve_runtime_config(request)
    uc = _build_use_cases(request, runtime)
    summary, jobs = uc.queue_debt_reminders(
        actor_id=current_user.id, dot_thu_id=dot_thu_id, client_ip=get_client_ip(request)
    )
    if jobs:
        sender = _resolve_email_sender(request, runtime)
        background_tasks.add_task(
            process_outbox_jobs,
            uow_factory=lambda: SQLAlchemyUnitOfWork(c.session_factory),
            outbox_repo_factory=PostgresReminderOutboxRepository,
            sender=sender,
            jobs=jobs,
            rate_limit_per_sec=c.settings.smtp_rate_limit_per_sec,
        )
    return ReminderQueueResponse.model_validate(summary)


@router.get(
    "/dot-thu/{dot_thu_id:int}/nhac-no",
    response_model=list[ReminderHistoryDTO],
    summary="Xem lịch sử gửi email nhắc nợ của đợt thu (UC13)",
)
def list_debt_reminders(
    dot_thu_id: int,
    request: Request,
    _: AuthenticatedUser = Depends(require_permission),
) -> list[ReminderHistoryDTO]:
    """Tra cứu trạng thái từng bản ghi outbox nhắc nợ (DANG_CHO/THANH_CONG/LOI_GUI)."""
    uc = _build_use_cases(request)
    return [
        ReminderHistoryDTO(
            id=r.id,
            dot_thu_id=r.dot_thu_id,
            ho_khau_id=r.ho_khau_id,
            email_nhan=r.email_nhan,
            tong_no_nhac=int(r.tong_no_nhac),
            trang_thai=r.trang_thai,
            thoi_diem_gui=r.thoi_diem_gui,
        )
        for r in uc.list_reminders(dot_thu_id=dot_thu_id)
    ]


@router.get(
    "/bao-cao/thu-phi.xlsx",
    summary="Xuất báo cáo công nợ & thu phí ra Excel (UC16)",
)
def export_billing_xlsx(
    request: Request,
    dot_thu_id: int | None = Query(default=None),
    _: AuthenticatedUser = Depends(require_permission),
) -> Response:
    """Xuất danh sách công nợ & tình hình thu phí ra tệp .xlsx định dạng kế toán."""
    runtime = _resolve_runtime_config(request)
    uc = _build_use_cases(request, runtime)
    prefix = runtime.get("report_filename_prefix", "BlueMoon")
    return Response(
        content=uc.export_billing_xlsx(dot_thu_id=dot_thu_id),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="BaoCao_ThuPhi_{prefix}.xlsx"'},
    )


@router.get(
    "/bao-cao/thu-phi.pdf",
    summary="Xuất báo cáo công nợ & thu phí ra PDF (UC16)",
)
def export_billing_pdf(
    request: Request,
    dot_thu_id: int | None = Query(default=None),
    _: AuthenticatedUser = Depends(require_permission),
) -> Response:
    """Xuất báo cáo tổng hợp thu phí ra tệp PDF bằng ReportLab."""
    runtime = _resolve_runtime_config(request)
    uc = _build_use_cases(request, runtime)
    prefix = runtime.get("report_filename_prefix", "BlueMoon")
    return Response(
        content=uc.export_billing_pdf(dot_thu_id=dot_thu_id),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="BaoCao_ThuPhi_{prefix}.pdf"'},
    )


@router.get(
    "/bao-cao/dan-cu.xlsx",
    summary="Xuất danh sách nhân khẩu (che CCCD) ra Excel (UC16)",
)
def export_residents_xlsx(
    request: Request,
    _: AuthenticatedUser = Depends(require_permission),
) -> Response:
    """Xuất danh sách nhân khẩu toàn chung cư ra tệp .xlsx phục vụ đối soát Tổ dân phố."""
    runtime = _resolve_runtime_config(request)
    uc = _build_use_cases(request, runtime)
    prefix = runtime.get("report_filename_prefix", "BlueMoon")
    return Response(
        content=uc.export_residents_xlsx(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="BaoCao_DanCu_{prefix}.xlsx"'},
    )
