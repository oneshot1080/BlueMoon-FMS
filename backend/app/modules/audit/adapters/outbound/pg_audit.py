from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.modules.audit.adapters.outbound.models import NhatKyTruyCapORM
from app.shared.adapters.persistence.uow import SQLAlchemyUnitOfWork
from app.shared.application.ports import AuditPort
from app.shared.domain.pii_masker import sanitize_audit_payload


class PostgresAuditAdapter(AuditPort):
    """Append-only audit adapter writing sanitized JSONB events to NHAT_KY_TRUY_CAP."""

    def __init__(self, uow: SQLAlchemyUnitOfWork) -> None:
        self._uow = uow

    def record(
        self,
        *,
        tai_khoan_id: Any,
        hanh_dong: str,
        doi_tuong: str,
        du_lieu_thay_doi: dict[str, Any] | None = None,
        dia_chi_ip: str | None = None,
    ) -> None:
        clean_payload = (
            sanitize_audit_payload(du_lieu_thay_doi) if du_lieu_thay_doi is not None else None
        )
        entry = NhatKyTruyCapORM(
            tai_khoan_id=tai_khoan_id,
            hanh_dong=hanh_dong,
            doi_tuong=doi_tuong,
            du_lieu_thay_doi=clean_payload,
            dia_chi_ip=dia_chi_ip,
        )
        self._uow.active_session.add(entry)


def query_audit_logs(
    session: Session,
    *,
    hanh_dong: str | None = None,
    doi_tuong: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[NhatKyTruyCapORM], int]:
    stmt = select(NhatKyTruyCapORM)
    count_stmt = select(func.count(NhatKyTruyCapORM.id))
    if hanh_dong:
        stmt = stmt.where(NhatKyTruyCapORM.hanh_dong == hanh_dong)
        count_stmt = count_stmt.where(NhatKyTruyCapORM.hanh_dong == hanh_dong)
    if doi_tuong:
        stmt = stmt.where(NhatKyTruyCapORM.doi_tuong.ilike(f"%{doi_tuong}%"))
        count_stmt = count_stmt.where(NhatKyTruyCapORM.doi_tuong.ilike(f"%{doi_tuong}%"))
    total = int(session.scalar(count_stmt) or 0)
    offset = (page - 1) * page_size
    rows = list(
        session.scalars(
            stmt.order_by(desc(NhatKyTruyCapORM.thoi_diem), desc(NhatKyTruyCapORM.id))
            .offset(offset)
            .limit(page_size)
        )
    )
    return rows, total
