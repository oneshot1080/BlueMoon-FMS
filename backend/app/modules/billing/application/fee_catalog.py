"""Application service for fee catalog and tiered pricing configuration (UC08)."""

import re
import uuid
from dataclasses import dataclass

from app.modules.billing.application.ports import KhoanThuRepositoryPort
from app.modules.billing.domain.entities import FeeType, PriceTierRecord
from app.modules.billing.domain.excel_imports import BillingImportError
from app.shared.application.ports import AuditPort, UnitOfWorkPort
from app.shared.domain.exceptions import NotFoundError, ValidationError

VALID_FEE_TYPES = frozenset({"BAT_BUOC", "TU_NGUYEN"})
VALID_CALC_METHODS = frozenset({"THEO_M2", "THEO_XE", "THEO_CHI_SO", "CO_DINH", "TU_NGUYEN"})
VALID_SERVICE_TYPES = frozenset({"DIEN", "NUOC", "INTERNET"})
KY_THANG_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


@dataclass(frozen=True)
class TierInput:
    doi_tuong: str | None
    bac_tu: int
    bac_den: int | None
    don_gia: int


def build_import_report(
    *,
    dry_run: bool,
    committed: bool,
    total_rows: int,
    imported_count: int,
    errors: list[BillingImportError],
) -> dict[str, object]:
    """Build a uniform dry-run/commit report payload for Excel billing imports."""
    return {
        "dry_run": dry_run,
        "committed": committed,
        "total_rows": total_rows,
        "imported_count": imported_count,
        "errors": [
            {"row_number": e.row_number, "field": e.field, "message": e.message}
            for e in errors
        ],
    }


def _validate_tiers(tiers: list[TierInput]) -> None:
    for t in tiers:
        if t.bac_tu < 0 or t.don_gia < 0:
            raise ValidationError("Bậc giá và đơn giá không được âm.")
        if t.bac_den is not None and t.bac_den < t.bac_tu:
            raise ValidationError("Bậc đến (bac_den) phải lớn hơn hoặc bằng bậc từ (bac_tu).")


def _validate_fee_config(
    *, loai: str, cach_tinh: str, loai_dich_vu: str | None, don_gia_mac_dinh: int
) -> None:
    if loai not in VALID_FEE_TYPES:
        raise ValidationError("Loại khoản thu phải là BAT_BUOC hoặc TU_NGUYEN.")
    if cach_tinh not in VALID_CALC_METHODS:
        raise ValidationError("Cách tính khoản thu không hợp lệ.")
    if loai == "TU_NGUYEN" and cach_tinh != "TU_NGUYEN":
        raise ValidationError("Khoản thu tự nguyện phải có cách tính là TU_NGUYEN.")
    if loai == "BAT_BUOC" and cach_tinh == "TU_NGUYEN":
        raise ValidationError("Khoản thu bắt buộc không thể dùng cách tính TU_NGUYEN.")
    if cach_tinh == "THEO_CHI_SO":
        if loai_dich_vu not in VALID_SERVICE_TYPES:
            raise ValidationError(
                "Khoản tính THEO_CHI_SO phải chọn loại dịch vụ (DIEN/NUOC/INTERNET)."
            )
    elif loai_dich_vu is not None:
        raise ValidationError("Chỉ khoản tính THEO_CHI_SO mới gắn loại dịch vụ.")
    if don_gia_mac_dinh < 0:
        raise ValidationError("Đơn giá mặc định không được âm.")


def _to_tier_records(khoan_thu_id: int, tiers: list[TierInput]) -> list[PriceTierRecord]:
    return [
        PriceTierRecord(
            id=0,
            khoan_thu_id=khoan_thu_id,
            doi_tuong=t.doi_tuong.strip() if t.doi_tuong else None,
            bac_tu=t.bac_tu,
            bac_den=t.bac_den,
            don_gia=t.don_gia,
        )
        for t in tiers
    ]


class FeeCatalogService:
    """Manage fee definitions and tiered pricing schedules."""

    def __init__(
        self,
        *,
        uow: UnitOfWorkPort,
        khoan_thu_repo: KhoanThuRepositoryPort,
        audit: AuditPort,
    ) -> None:
        self._uow = uow
        self._khoan_thu = khoan_thu_repo
        self._audit = audit

    def list_khoan_thu(
        self, *, is_active: bool | None = None
    ) -> list[tuple[FeeType, list[PriceTierRecord]]]:
        with self._uow:
            items = self._khoan_thu.list_all(is_active=is_active)
            return [(kt, self._khoan_thu.list_tiers(kt.id)) for kt in items]

    def create_khoan_thu(
        self,
        *,
        actor_id: uuid.UUID,
        ten_khoan_thu: str,
        loai: str,
        cach_tinh: str,
        loai_dich_vu: str | None,
        don_gia_mac_dinh: int,
        don_vi: str | None,
        tiers: list[TierInput],
        client_ip: str | None,
    ) -> tuple[FeeType, list[PriceTierRecord]]:
        _validate_fee_config(
            loai=loai,
            cach_tinh=cach_tinh,
            loai_dich_vu=loai_dich_vu,
            don_gia_mac_dinh=don_gia_mac_dinh,
        )
        _validate_tiers(tiers)

        with self._uow:
            kt = self._khoan_thu.create(
                ten_khoan_thu=ten_khoan_thu.strip(),
                loai=loai,
                cach_tinh=cach_tinh,
                loai_dich_vu=loai_dich_vu,
                don_gia_mac_dinh=don_gia_mac_dinh,
                don_vi=don_vi.strip() if don_vi else None,
                is_active=True,
            )
            tier_records = _to_tier_records(kt.id, tiers)
            saved_tiers = (
                self._khoan_thu.replace_tiers(kt.id, tier_records) if tier_records else []
            )

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CREATE",
                doi_tuong=f"KHOAN_THU:{kt.id}",
                du_lieu_thay_doi={
                    "ten_khoan_thu": kt.ten_khoan_thu,
                    "loai": loai,
                    "cach_tinh": cach_tinh,
                    "don_gia_mac_dinh": don_gia_mac_dinh,
                    "tier_count": len(saved_tiers),
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return kt, saved_tiers

    def update_khoan_thu(
        self,
        *,
        actor_id: uuid.UUID,
        khoan_thu_id: int,
        ten_khoan_thu: str | None = None,
        don_gia_mac_dinh: int | None = None,
        don_vi: str | None = None,
        is_active: bool | None = None,
        tiers: list[TierInput] | None = None,
        client_ip: str | None = None,
    ) -> tuple[FeeType, list[PriceTierRecord]]:
        if don_gia_mac_dinh is not None and don_gia_mac_dinh < 0:
            raise ValidationError("Đơn giá mặc định không được âm.")
        if tiers is not None:
            _validate_tiers(tiers)

        with self._uow:
            kt = self._khoan_thu.get_by_id(khoan_thu_id)
            if kt is None:
                raise NotFoundError("Không tìm thấy khoản thu.")

            changes: dict[str, object] = {}
            if ten_khoan_thu is not None:
                kt.ten_khoan_thu = ten_khoan_thu.strip()
                changes["ten_khoan_thu"] = kt.ten_khoan_thu
            if don_gia_mac_dinh is not None:
                changes["don_gia_cu"] = kt.don_gia_mac_dinh
                kt.don_gia_mac_dinh = don_gia_mac_dinh
                changes["don_gia_moi"] = don_gia_mac_dinh
            if don_vi is not None:
                kt.don_vi = don_vi.strip() or None
                changes["don_vi"] = kt.don_vi
            if is_active is not None:
                kt.is_active = is_active
                changes["is_active"] = is_active

            kt = self._khoan_thu.save(kt)
            if tiers is not None:
                saved_tiers = self._khoan_thu.replace_tiers(
                    kt.id, _to_tier_records(kt.id, tiers)
                )
                changes["tier_count"] = len(saved_tiers)
            else:
                saved_tiers = self._khoan_thu.list_tiers(kt.id)

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="UPDATE",
                doi_tuong=f"KHOAN_THU:{kt.id}",
                du_lieu_thay_doi=changes,
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return kt, saved_tiers
