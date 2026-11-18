import uuid
from collections import defaultdict
from datetime import date

from app.modules.residence.application.ports import (
    CanHoRepositoryPort,
    HoKhauRepositoryPort,
    NhanKhauRepositoryPort,
    ResidenceExcelParserPort,
)
from app.modules.residence.domain.entities import (
    Apartment,
    Household,
    HouseholdHistory,
    Resident,
)
from app.modules.residence.domain.excel_migration import ImportRowError, ParsedResidenceRow
from app.modules.residence.domain.rules import (
    ensure_resident_status_transition_allowed,
    generate_household_code,
    validate_cccd_format,
    validate_resident_payload,
)
from app.shared.application.ports import AuditPort, CccdCryptoPort, UnitOfWorkPort
from app.shared.domain.exceptions import ConflictError, NotFoundError
from app.shared.domain.pii_masker import mask_cccd_from_last4


class ResidentService:
    """Single-responsibility application service for residents & Excel import (UC05, UC07, UC20)."""

    def __init__(
        self,
        *,
        uow: UnitOfWorkPort,
        can_ho_repo: CanHoRepositoryPort,
        ho_khau_repo: HoKhauRepositoryPort,
        nhan_khau_repo: NhanKhauRepositoryPort,
        crypto: CccdCryptoPort,
        audit: AuditPort,
        excel_parser: ResidenceExcelParserPort | None = None,
    ) -> None:
        self._uow = uow
        self._can_ho = can_ho_repo
        self._ho_khau = ho_khau_repo
        self._nhan_khau = nhan_khau_repo
        self._crypto = crypto
        self._audit = audit
        self._excel = excel_parser

    def _encrypt_unique_cccd(
        self, raw_cccd: str | None, *, exclude_id: int | None = None
    ) -> tuple[str | None, str | None, str | None]:
        cleaned = validate_cccd_format(raw_cccd)
        if not cleaned:
            return None, None, None
        enc, hmac_val, last4 = self._crypto.encrypt(cleaned)
        if self._nhan_khau.exists_active_cccd_hmac(hmac_val, exclude_id=exclude_id):
            raise ConflictError("Số CCCD đã tồn tại ở nhân khẩu đang cư trú khác.")
        return enc, hmac_val, last4

    def format_cccd_for_role(self, nk: Resident, *, can_view_full: bool) -> str | None:
        if can_view_full and nk.so_cccd_enc:
            return self._crypto.decrypt(nk.so_cccd_enc)
        return mask_cccd_from_last4(nk.so_cccd_last4)

    def list_residents(
        self,
        *,
        q: str | None = None,
        ho_khau_id: int | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Resident, Household, Apartment]], int]:
        with self._uow:
            return self._nhan_khau.list_paginated(
                q=q, ho_khau_id=ho_khau_id, trang_thai=trang_thai, page=page, page_size=page_size
            )

    def get_resident_detail(
        self, *, nhan_khau_id: int
    ) -> tuple[Resident, Household, Apartment, list[HouseholdHistory]]:
        with self._uow:
            nk = self._nhan_khau.get_by_id(nhan_khau_id)
            if nk is None:
                raise NotFoundError("Không tìm thấy nhân khẩu.")
            hk = self._ho_khau.get_by_id(nk.ho_khau_id)
            assert hk is not None
            apt = self._can_ho.get_by_id(hk.can_ho_id)
            assert apt is not None
            history = self._ho_khau.list_history(hk.id)
            return nk, hk, apt, history

    def create_resident(
        self,
        *,
        actor_id: uuid.UUID,
        ho_khau_id: int,
        ho_ten: str,
        ngay_sinh: date,
        gioi_tinh: str,
        so_cccd: str | None,
        quan_he_chu_ho: str | None,
        email_lien_he: str | None,
        trang_thai: str,
        client_ip: str | None,
    ) -> tuple[Resident, Household, Apartment]:
        validate_resident_payload(
            ho_ten=ho_ten, ngay_sinh=ngay_sinh, gioi_tinh=gioi_tinh, trang_thai=trang_thai
        )
        with self._uow:
            hk = self._ho_khau.get_by_id(ho_khau_id)
            if hk is None or hk.trang_thai != "HIEU_LUC":
                raise NotFoundError("Hộ khẩu không tồn tại hoặc đã đóng.")
            apt = self._can_ho.get_by_id(hk.can_ho_id)
            assert apt is not None
            enc_cccd, hmac_cccd, last4 = self._encrypt_unique_cccd(so_cccd)
            nk = self._nhan_khau.create(
                ho_khau_id=hk.id,
                ho_ten=ho_ten.strip(),
                ngay_sinh=ngay_sinh,
                gioi_tinh=gioi_tinh,
                so_cccd_enc=enc_cccd,
                so_cccd_hmac=hmac_cccd,
                so_cccd_last4=last4,
                quan_he_chu_ho=(quan_he_chu_ho or "Thành viên").strip(),
                email_lien_he=email_lien_he.strip() if email_lien_he else None,
                trang_thai=trang_thai,
            )
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CREATE",
                doi_tuong=f"NHAN_KHAU:{nk.id}",
                du_lieu_thay_doi={
                    "ho_khau_id": hk.id,
                    "ho_ten": nk.ho_ten,
                    "trang_thai": nk.trang_thai,
                    "so_cccd": so_cccd,
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return nk, hk, apt

    def update_resident(
        self,
        *,
        actor_id: uuid.UUID,
        nhan_khau_id: int,
        ho_ten: str | None = None,
        ngay_sinh: date | None = None,
        gioi_tinh: str | None = None,
        so_cccd: str | None = None,
        update_cccd: bool = False,
        quan_he_chu_ho: str | None = None,
        email_lien_he: str | None = None,
        trang_thai: str | None = None,
        ly_do: str | None = None,
        client_ip: str | None = None,
    ) -> Resident:
        with self._uow:
            nk = self._nhan_khau.get_by_id(nhan_khau_id)
            if nk is None:
                raise NotFoundError("Không tìm thấy nhân khẩu.")
            hk = self._ho_khau.get_by_id(nk.ho_khau_id)
            assert hk is not None

            target_name = ho_ten.strip() if ho_ten is not None else nk.ho_ten
            target_dob = ngay_sinh if ngay_sinh is not None else nk.ngay_sinh
            target_gender = gioi_tinh if gioi_tinh is not None else nk.gioi_tinh
            target_status = trang_thai if trang_thai is not None else nk.trang_thai
            validate_resident_payload(
                ho_ten=target_name,
                ngay_sinh=target_dob,
                gioi_tinh=target_gender,
                trang_thai=target_status,
            )
            ensure_resident_status_transition_allowed(
                is_current_head=(hk.chu_ho_id == nk.id and hk.trang_thai == "HIEU_LUC"),
                target_status=target_status,
            )

            changes: dict[str, object] = {}
            if ho_ten is not None and target_name != nk.ho_ten:
                changes["ho_ten"] = target_name
                nk.ho_ten = target_name
            if ngay_sinh is not None and ngay_sinh != nk.ngay_sinh:
                changes["ngay_sinh"] = str(ngay_sinh)
                nk.ngay_sinh = ngay_sinh
            if gioi_tinh is not None and gioi_tinh != nk.gioi_tinh:
                changes["gioi_tinh"] = gioi_tinh
                nk.gioi_tinh = gioi_tinh
            if quan_he_chu_ho is not None:
                nk.quan_he_chu_ho = quan_he_chu_ho.strip() or None
                changes["quan_he_chu_ho"] = nk.quan_he_chu_ho
            if email_lien_he is not None:
                nk.email_lien_he = email_lien_he.strip() or None
                changes["email_lien_he"] = nk.email_lien_he
            if update_cccd:
                enc_cccd, hmac_cccd, last4 = self._encrypt_unique_cccd(so_cccd, exclude_id=nk.id)
                nk.so_cccd_enc = enc_cccd
                nk.so_cccd_hmac = hmac_cccd
                nk.so_cccd_last4 = last4
                changes["so_cccd"] = so_cccd
            if trang_thai is not None and trang_thai != nk.trang_thai:
                changes["trang_thai_cu"] = nk.trang_thai
                changes["trang_thai_moi"] = trang_thai
                if ly_do:
                    changes["ly_do"] = ly_do.strip()
                nk.trang_thai = trang_thai

            self._nhan_khau.save(nk)
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="UPDATE",
                doi_tuong=f"NHAN_KHAU:{nk.id}",
                du_lieu_thay_doi=changes,
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return nk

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

        created_apartments = 0
        created_households = 0
        created_residents = 0

        grouped: dict[str, list[ParsedResidenceRow]] = defaultdict(list)
        for row in parsed_rows:
            grouped[row.ma_can_ho].append(row)

        with self._uow:
            prepared_cccds: dict[int, tuple[str | None, str | None, str | None]] = {}
            for row in parsed_rows:
                if row.so_cccd:
                    enc, hmac_val, last4 = self._crypto.encrypt(row.so_cccd)
                    if self._nhan_khau.exists_active_cccd_hmac(hmac_val):
                        errors.append(
                            ImportRowError(
                                row.row_number,
                                "so_cccd",
                                "Số CCCD đã tồn tại trong CSDL đang cư trú.",
                            )
                        )
                    else:
                        prepared_cccds[row.row_number] = (enc, hmac_val, last4)
                else:
                    prepared_cccds[row.row_number] = (None, None, None)

            if dry_run or errors:
                would_create_apts = sum(
                    1 for code in grouped if self._can_ho.get_by_code(code) is None
                )
                would_create_hks = 0
                for code in grouped:
                    apt = self._can_ho.get_by_code(code)
                    if apt is None or self._ho_khau.get_active_by_apartment(apt.id) is None:
                        would_create_hks += 1
                return {
                    "dry_run": dry_run,
                    "committed": False,
                    "total_rows": len(parsed_rows) + len(row_errors),
                    "valid_rows": len(parsed_rows) if not errors else 0,
                    "created_apartments": would_create_apts if not errors else 0,
                    "created_households": would_create_hks if not errors else 0,
                    "created_residents": len(parsed_rows) if not errors else 0,
                    "errors": [
                        {"row_number": e.row_number, "field": e.field, "message": e.message}
                        for e in errors
                    ],
                }

            for code, rows in grouped.items():
                apt = self._can_ho.get_by_code(code)
                if apt is None:
                    first = rows[0]
                    apt = self._can_ho.create(
                        ma_can_ho=code,
                        tang=first.tang,
                        dien_tich_m2=float(first.dien_tich_m2),
                        trang_thai="TRONG",
                    )
                    created_apartments += 1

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
                    created_households += 1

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
                    created_residents += 1
                    if first_member_id is None:
                        first_member_id = nk.id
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
