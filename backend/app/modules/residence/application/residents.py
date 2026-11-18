"""Application service for resident profiles & status updates (UC05, UC07, BR05)."""

import uuid
from datetime import date

from app.modules.residence.application.ports import (
    CanHoRepositoryPort,
    HoKhauRepositoryPort,
    NhanKhauRepositoryPort,
    ResidenceExcelParserPort,
)
from app.modules.residence.application.resident_import import ResidentImportService
from app.modules.residence.domain.entities import (
    Apartment,
    Household,
    HouseholdHistory,
    Resident,
)
from app.modules.residence.domain.rules import (
    ensure_resident_status_transition_allowed,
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
        self._importer = ResidentImportService(
            uow=uow,
            can_ho_repo=can_ho_repo,
            ho_khau_repo=ho_khau_repo,
            nhan_khau_repo=nhan_khau_repo,
            crypto=crypto,
            audit=audit,
            excel_parser=excel_parser,
        )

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

    def _apply_profile_changes(
        self,
        nk: Resident,
        *,
        ho_ten: str | None,
        ngay_sinh: date | None,
        gioi_tinh: str | None,
        quan_he_chu_ho: str | None,
        email_lien_he: str | None,
    ) -> dict[str, object]:
        changes: dict[str, object] = {}
        if ho_ten is not None and (clean_name := ho_ten.strip()) != nk.ho_ten:
            changes["ho_ten"] = clean_name
            nk.ho_ten = clean_name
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
        return changes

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

            target_status = trang_thai if trang_thai is not None else nk.trang_thai
            validate_resident_payload(
                ho_ten=ho_ten.strip() if ho_ten is not None else nk.ho_ten,
                ngay_sinh=ngay_sinh if ngay_sinh is not None else nk.ngay_sinh,
                gioi_tinh=gioi_tinh if gioi_tinh is not None else nk.gioi_tinh,
                trang_thai=target_status,
            )
            ensure_resident_status_transition_allowed(
                is_current_head=(hk.chu_ho_id == nk.id and hk.trang_thai == "HIEU_LUC"),
                target_status=target_status,
            )
            changes = self._apply_profile_changes(
                nk,
                ho_ten=ho_ten,
                ngay_sinh=ngay_sinh,
                gioi_tinh=gioi_tinh,
                quan_he_chu_ho=quan_he_chu_ho,
                email_lien_he=email_lien_he,
            )
            if update_cccd:
                enc_cccd, hmac_cccd, last4 = self._encrypt_unique_cccd(so_cccd, exclude_id=nk.id)
                nk.so_cccd_enc, nk.so_cccd_hmac, nk.so_cccd_last4 = enc_cccd, hmac_cccd, last4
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
        return self._importer.import_residents_excel(
            actor_id=actor_id, file_bytes=file_bytes, dry_run=dry_run, client_ip=client_ip
        )
