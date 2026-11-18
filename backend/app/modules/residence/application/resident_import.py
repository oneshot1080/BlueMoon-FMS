"""Application service for bulk Excel resident/household migration (UC05, UC20)."""

import uuid
from collections import defaultdict

from app.modules.residence.application.ports import (
    CanHoRepositoryPort,
    HoKhauRepositoryPort,
    NhanKhauRepositoryPort,
    ResidenceExcelParserPort,
)
from app.modules.residence.domain.excel_migration import ImportRowError, ParsedResidenceRow
from app.modules.residence.domain.rules import generate_household_code
from app.shared.application.ports import AuditPort, CccdCryptoPort, UnitOfWorkPort


class ResidentImportService:
    """Validate and atomically import apartments, households, and residents from Excel."""

    def __init__(
        self,
        *,
        uow: UnitOfWorkPort,
        can_ho_repo: CanHoRepositoryPort,
        ho_khau_repo: HoKhauRepositoryPort,
        nhan_khau_repo: NhanKhauRepositoryPort,
        crypto: CccdCryptoPort,
        audit: AuditPort,
        excel_parser: ResidenceExcelParserPort | None,
    ) -> None:
        self._uow = uow
        self._can_ho = can_ho_repo
        self._ho_khau = ho_khau_repo
        self._nhan_khau = nhan_khau_repo
        self._crypto = crypto
        self._audit = audit
        self._excel = excel_parser

    def _prepare_import_cccds(
        self, parsed_rows: list[ParsedResidenceRow]
    ) -> tuple[dict[int, tuple[str | None, str | None, str | None]], list[ImportRowError]]:
        prepared: dict[int, tuple[str | None, str | None, str | None]] = {}
        cccd_errors: list[ImportRowError] = []
        for row in parsed_rows:
            if not row.so_cccd:
                prepared[row.row_number] = (None, None, None)
                continue
            enc, hmac_val, last4 = self._crypto.encrypt(row.so_cccd)
            if self._nhan_khau.exists_active_cccd_hmac(hmac_val):
                cccd_errors.append(
                    ImportRowError(
                        row.row_number,
                        "so_cccd",
                        "Số CCCD đã tồn tại trong CSDL đang cư trú.",
                    )
                )
            else:
                prepared[row.row_number] = (enc, hmac_val, last4)
        return prepared, cccd_errors

    def _build_dry_run_report(
        self,
        *,
        dry_run: bool,
        parsed_rows: list[ParsedResidenceRow],
        grouped: dict[str, list[ParsedResidenceRow]],
        row_errors_count: int,
        errors: list[ImportRowError],
    ) -> dict[str, object]:
        would_create_apts = sum(1 for code in grouped if self._can_ho.get_by_code(code) is None)
        would_create_hks = sum(
            1
            for code in grouped
            if (apt := self._can_ho.get_by_code(code)) is None
            or self._ho_khau.get_active_by_apartment(apt.id) is None
        )
        ok = not errors
        return {
            "dry_run": dry_run,
            "committed": False,
            "total_rows": len(parsed_rows) + row_errors_count,
            "valid_rows": len(parsed_rows) if ok else 0,
            "created_apartments": would_create_apts if ok else 0,
            "created_households": would_create_hks if ok else 0,
            "created_residents": len(parsed_rows) if ok else 0,
            "errors": [
                {"row_number": e.row_number, "field": e.field, "message": e.message}
                for e in errors
            ],
        }

    def _commit_apartment_group(
        self,
        *,
        actor_id: uuid.UUID,
        code: str,
        rows: list[ParsedResidenceRow],
        prepared_cccds: dict[int, tuple[str | None, str | None, str | None]],
    ) -> tuple[int, int, int]:
        created_apt = 0
        created_hk = 0
        apt = self._can_ho.get_by_code(code)
        if apt is None:
            first = rows[0]
            apt = self._can_ho.create(
                ma_can_ho=code,
                tang=first.tang,
                dien_tich_m2=float(first.dien_tich_m2),
                trang_thai="TRONG",
            )
            created_apt = 1

        hk = self._ho_khau.get_active_by_apartment(apt.id)
        if hk is None:
            ma_hk = generate_household_code(
                apt.ma_can_ho, self._ho_khau.count_by_apartment(apt.id)
            )
            hk = self._ho_khau.create(
                ma_ho_khau=ma_hk,
                can_ho_id=apt.id,
                chu_ho_id=None,
                ngay_lap=rows[0].ngay_lap,
                trang_thai="HIEU_LUC",
                ghi_chu="Import đầu kỳ từ Excel (UC05/UC20)",
            )
            created_hk = 1

        first_member_id: int | None = None
        chosen_head_id: int | None = hk.chu_ho_id
        for row in rows:
            enc, hmac_val, last4 = prepared_cccds[row.row_number]
            nk = self._nhan_khau.create(
                ho_khau_id=hk.id,
                ho_ten=row.ho_ten,
                ngay_sinh=row.ngay_sinh,
                gioi_tinh=row.gioi_tinh,
                so_cccd_enc=enc,
                so_cccd_hmac=hmac_val,
                so_cccd_last4=last4,
                quan_he_chu_ho=row.quan_he_chu_ho,
                email_lien_he=row.email_lien_he,
                trang_thai=row.trang_thai,
            )
            first_member_id = first_member_id or nk.id
            if row.quan_he_chu_ho.lower() == "chủ hộ":
                chosen_head_id = nk.id

        if hk.chu_ho_id is None:
            hk.chu_ho_id = chosen_head_id or first_member_id
            self._ho_khau.save(hk)
        apt.trang_thai = "DANG_O"
        self._can_ho.save(apt)
        self._ho_khau.add_history(
            ho_khau_id=hk.id,
            loai_bien_dong="LAP_MOI",
            noi_dung=f"Import {len(rows)} nhân khẩu từ Excel cho {hk.ma_ho_khau}.",
            nguoi_thuc_hien_id=actor_id,
        )
        return created_apt, created_hk, len(rows)

    def import_residents_excel(
        self,
        *,
        actor_id: uuid.UUID,
        file_bytes: bytes,
        dry_run: bool,
        client_ip: str | None,
    ) -> dict[str, object]:
        if self._excel is None:
            raise RuntimeError("ResidenceExcelParserPort is not configured.")
        parsed_rows, row_errors = self._excel.parse_residence(file_bytes)
        errors: list[ImportRowError] = list(row_errors)

        grouped: dict[str, list[ParsedResidenceRow]] = defaultdict(list)
        for row in parsed_rows:
            grouped[row.ma_can_ho].append(row)

        with self._uow:
            prepared_cccds, cccd_errors = self._prepare_import_cccds(parsed_rows)
            errors.extend(cccd_errors)
            if dry_run or errors:
                return self._build_dry_run_report(
                    dry_run=dry_run,
                    parsed_rows=parsed_rows,
                    grouped=grouped,
                    row_errors_count=len(row_errors),
                    errors=errors,
                )

            created_apartments = 0
            created_households = 0
            created_residents = 0
            for code, rows in grouped.items():
                ca, ch, cr = self._commit_apartment_group(
                    actor_id=actor_id, code=code, rows=rows, prepared_cccds=prepared_cccds
                )
                created_apartments += ca
                created_households += ch
                created_residents += cr

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="IMPORT",
                doi_tuong="NHAN_KHAU:EXCEL",
                du_lieu_thay_doi={
                    "created_apartments": created_apartments,
                    "created_households": created_households,
                    "created_residents": created_residents,
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()

        return {
            "dry_run": False,
            "committed": True,
            "total_rows": len(parsed_rows),
            "valid_rows": len(parsed_rows),
            "created_apartments": created_apartments,
            "created_households": created_households,
            "created_residents": created_residents,
            "errors": [],
        }
