"""Application service for importing pre-go-live opening household debts (UC20)."""

import uuid
from datetime import date

from app.modules.billing.application.fee_catalog import build_import_report
from app.modules.billing.application.ports import (
    BillingExcelParserPort,
    CongNoRepositoryPort,
    DotThuRepositoryPort,
    HouseholdContextQueryPort,
    KhoanThuRepositoryPort,
)
from app.modules.billing.domain.excel_imports import BillingImportError
from app.shared.application.ports import AuditPort, UnitOfWorkPort


class OpeningDebtImportService:
    """Import opening household debt balances into a dedicated pre-go-live billing cycle."""

    def __init__(
        self,
        *,
        uow: UnitOfWorkPort,
        khoan_thu_repo: KhoanThuRepositoryPort,
        dot_thu_repo: DotThuRepositoryPort,
        cong_no_repo: CongNoRepositoryPort,
        household_ctx: HouseholdContextQueryPort,
        audit: AuditPort,
        excel_parser: BillingExcelParserPort,
    ) -> None:
        self._uow = uow
        self._khoan_thu = khoan_thu_repo
        self._dot_thu = dot_thu_repo
        self._cong_no = cong_no_repo
        self._households = household_ctx
        self._audit = audit
        self._excel = excel_parser

    def import_opening_debts_excel(
        self,
        *,
        actor_id: uuid.UUID,
        file_bytes: bytes,
        dry_run: bool,
        client_ip: str | None,
    ) -> dict[str, object]:
        parsed, row_errors = self._excel.parse_opening_debts(file_bytes)
        errors: list[BillingImportError] = list(row_errors)
        resolved: list[tuple[int, int, date]] = []

        with self._uow:
            for row in parsed:
                hk = self._households.get_household_by_code(row.ma_ho_khau)
                if hk is None:
                    errors.append(
                        BillingImportError(
                            row.row_number, "ma_ho_khau", f"Không thấy hộ khẩu {row.ma_ho_khau}."
                        )
                    )
                    continue
                resolved.append((hk.id, row.so_tien_ton_no_vnd, row.ngay_chot_so))

            if dry_run or errors or not resolved:
                return build_import_report(
                    dry_run=dry_run,
                    committed=False,
                    total_rows=len(parsed) + len(row_errors),
                    imported_count=len(resolved) if not errors else 0,
                    errors=errors,
                )

            kt = next(
                (k for k in self._khoan_thu.list_all() if k.ten_khoan_thu == "Công nợ tồn đầu kỳ"),
                None,
            )
            if kt is None:
                kt = self._khoan_thu.create(
                    ten_khoan_thu="Công nợ tồn đầu kỳ",
                    loai="BAT_BUOC",
                    cach_tinh="CO_DINH",
                    loai_dich_vu=None,
                    don_gia_mac_dinh=0,
                    don_vi="VNĐ",
                    is_active=True,
                )

            cutoff_date = resolved[0][2]
            dot = self._dot_thu.create(
                ten_dot="Công nợ tồn đầu kỳ trước Go-live",
                ky_thang=cutoff_date.strftime("%Y-%m"),
                ngay_bat_dau=cutoff_date,
                han_nop=cutoff_date,
                trang_thai="DANG_THU",
            )
            self._dot_thu.add_dot_item(
                dot_thu_id=dot.id,
                khoan_thu_id=kt.id,
                don_gia_ap_dung=0,
            )

            for hk_id, amt, _d in resolved:
                self._cong_no.create(
                    dot_thu_id=dot.id,
                    ho_khau_id=hk_id,
                    khoan_thu_id=kt.id,
                    so_tien_phai_nop=amt,
                    so_tien_da_nop=0,
                    trang_thai="CHUA_NOP",
                )

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="IMPORT",
                doi_tuong=f"DOT_THU:{dot.id}",
                du_lieu_thay_doi={"opening_debts": len(resolved)},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return build_import_report(
                dry_run=False,
                committed=True,
                total_rows=len(parsed),
                imported_count=len(resolved),
                errors=[],
            )
