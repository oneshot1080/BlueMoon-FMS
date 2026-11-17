import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.modules.audit.adapters.outbound.pg_audit import query_audit_logs
from app.modules.identity.adapters.inbound.dependencies import get_uow, require_permission
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork

router = APIRouter(prefix="/api/v1/admin", tags=["Audit & Giám sát"])


class AuditLogItemDTO(BaseModel):
    id: int
    tai_khoan_id: uuid.UUID
    hanh_dong: str
    doi_tuong: str
    du_lieu_thay_doi: dict | None
    dia_chi_ip: str | None
    thoi_diem: datetime


class AuditLogListResponse(BaseModel):
    items: list[AuditLogItemDTO]
    total: int
    page: int
    page_size: int


@router.get(
    "/audit-logs",
    response_model=AuditLogListResponse,
    summary="Tra cứu nhật ký truy cập hệ thống (UC18)",
)
def list_audit_logs(
    hanh_dong: str | None = Query(default=None),
    doi_tuong: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: object = Depends(require_permission),
    uow: SQLAlchemyUnitOfWork = Depends(get_uow),
) -> AuditLogListResponse:
    """Tra cứu phân trang nhật ký kiểm toán NHAT_KY_TRUY_CAP (đã che PII). Chỉ dành cho ADMIN."""
    with uow:
        assert uow.session is not None
        rows, total = query_audit_logs(
            uow.session,
            hanh_dong=hanh_dong,
            doi_tuong=doi_tuong,
            page=page,
            page_size=page_size,
        )
        return AuditLogListResponse(
            items=[
                AuditLogItemDTO(
                    id=r.id,
                    tai_khoan_id=r.tai_khoan_id,
                    hanh_dong=r.hanh_dong,
                    doi_tuong=r.doi_tuong,
                    du_lieu_thay_doi=r.du_lieu_thay_doi,
                    dia_chi_ip=str(r.dia_chi_ip) if r.dia_chi_ip is not None else None,
                    thoi_diem=r.thoi_diem,
                )
                for r in rows
            ],
            total=total,
            page=page,
            page_size=page_size,
        )
