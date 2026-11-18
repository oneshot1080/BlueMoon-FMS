import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal

from app.modules.residence.adapters.outbound.models import (
    CanHoORM,
    HoKhauORM,
    LichSuHoKhauORM,
    NhanKhauORM,
    TamTruTamVangORM,
)
from app.modules.residence.application.ports import (
    CanHoRepositoryPort,
    HoKhauRepositoryPort,
    NhanKhauRepositoryPort,
    ResidenceExcelParserPort,
    TamTruTamVangRepositoryPort,
)
from app.modules.residence.domain.excel_migration import (
    ImportRowError,
    ParsedResidenceRow,
)
from app.modules.residence.domain.rules import (
    VALID_TEMP_STATUSES,
    VALID_TEMP_TYPES,
    compute_resident_demographics,
    ensure_resident_status_transition_allowed,
    ensure_split_target_apartment_available,
    generate_household_code,
    is_expiring_soon,
    validate_cccd_format,
    validate_resident_payload,
    validate_temp_extension,
    validate_temp_residence_dates,
)
from app.shared.application.ports import AuditPort, CccdCryptoPort, UnitOfWorkPort
from app.shared.domain.exceptions import ConflictError, NotFoundError, ValidationError
from app.shared.domain.pii_masker import mask_cccd_from_last4


class ResidenceUseCases:
    def __init__(
        self,
        *,
        uow: UnitOfWorkPort,
        can_ho_repo: CanHoRepositoryPort,
        ho_khau_repo: HoKhauRepositoryPort,
        nhan_khau_repo: NhanKhauRepositoryPort,
        tam_tru_repo: TamTruTamVangRepositoryPort | None = None,
        crypto: CccdCryptoPort,
        audit: AuditPort,
        excel_parser: ResidenceExcelParserPort | None = None,
    ) -> None:
        self._uow = uow
        self._can_ho = can_ho_repo
        self._ho_khau = ho_khau_repo
        self._nhan_khau = nhan_khau_repo
        self._tam_tru = tam_tru_repo
        self._crypto = crypto
        self._audit = audit
        self._excel = excel_parser

    def _require_tam_tru_repo(self) -> TamTruTamVangRepositoryPort:
        if self._tam_tru is None:
            raise RuntimeError("TamTruTamVangRepositoryPort is not configured.")
        return self._tam_tru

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

    def list_apartments(
        self, *, trang_thai: str | None = None, q: str | None = None
    ) -> list[CanHoORM]:
        with self._uow:
            return self._can_ho.list_all(trang_thai=trang_thai, q=q)

    def create_apartment(
        self,
        *,
        actor_id: uuid.UUID,
        ma_can_ho: str,
        tang: int,
        dien_tich_m2: Decimal,
        client_ip: str | None,
    ) -> CanHoORM:
        code = ma_can_ho.strip().upper()
        if tang <= 0:
            raise ValidationError("Số tầng phải lớn hơn 0.")
        if dien_tich_m2 <= 0:
            raise ValidationError("Diện tích căn hộ phải lớn hơn 0 m2.")

        with self._uow:
            if self._can_ho.get_by_code(code) is not None:
                raise ConflictError(f"Mã căn hộ '{code}' đã tồn tại.")
            apt = CanHoORM(
                ma_can_ho=code, tang=tang, dien_tich_m2=float(dien_tich_m2), trang_thai="TRONG"
            )
            self._can_ho.add(apt)
            self._ho_khau.flush()
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CREATE",
                doi_tuong=f"CAN_HO:{apt.id}",
                du_lieu_thay_doi={
                    "ma_can_ho": code,
                    "tang": tang,
                    "dien_tich_m2": str(dien_tich_m2),
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return apt

    def list_households(
        self,
        *,
        q: str | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[HoKhauORM, CanHoORM, NhanKhauORM | None]], int]:
        with self._uow:
            return self._ho_khau.list_paginated(
                q=q, trang_thai=trang_thai, page=page, page_size=page_size
            )

    def format_cccd_for_role(self, nk: NhanKhauORM, *, can_view_full: bool) -> str | None:
        if can_view_full and nk.so_cccd_enc:
            return self._crypto.decrypt(nk.so_cccd_enc)
        return mask_cccd_from_last4(nk.so_cccd_last4)

    def get_household_detail(
        self, *, ho_khau_id: int
    ) -> tuple[HoKhauORM, CanHoORM, list[NhanKhauORM], list[LichSuHoKhauORM]]:
        with self._uow:
            hk = self._ho_khau.get_by_id(ho_khau_id)
            if hk is None:
                raise NotFoundError("Không tìm thấy hộ khẩu.")
            apt = self._can_ho.get_by_id(hk.can_ho_id)
            assert apt is not None
            members = self._nhan_khau.list_by_household(hk.id)
            history = self._ho_khau.list_history(hk.id)
            return hk, apt, members, history

    def create_household(
        self,
        *,
        actor_id: uuid.UUID,
        can_ho_id: int,
        ngay_lap: date,
        ghi_chu: str | None,
        chu_ho_ten: str,
        chu_ho_ngay_sinh: date,
        chu_ho_gioi_tinh: str,
        chu_ho_cccd: str | None,
        chu_ho_email: str | None,
        client_ip: str | None,
    ) -> tuple[HoKhauORM, CanHoORM, NhanKhauORM]:
        if chu_ho_gioi_tinh not in {"NAM", "NU", "KHAC"}:
            raise ValidationError("Giới tính không hợp lệ (NAM, NU, KHAC).")

        with self._uow:
            apt = self._can_ho.get_by_id(can_ho_id)
            if apt is None:
                raise NotFoundError("Không tìm thấy căn hộ.")
            if self._ho_khau.get_active_by_apartment(can_ho_id) is not None:
                raise ConflictError(f"Căn hộ {apt.ma_can_ho} đã có hộ khẩu đang hiệu lực (BR01).")

            enc_cccd, hmac_cccd, last4 = self._encrypt_unique_cccd(chu_ho_cccd)

            prev_count = self._ho_khau.count_by_apartment(can_ho_id)
            ma_hk = generate_household_code(apt.ma_can_ho, prev_count)

            hk = HoKhauORM(
                ma_ho_khau=ma_hk,
                can_ho_id=can_ho_id,
                chu_ho_id=None,
                ngay_lap=ngay_lap,
                trang_thai="HIEU_LUC",
                ghi_chu=ghi_chu,
            )
            self._ho_khau.add(hk)
            self._ho_khau.flush()

            chu_ho = NhanKhauORM(
                ho_khau_id=hk.id,
                ho_ten=chu_ho_ten.strip(),
                ngay_sinh=chu_ho_ngay_sinh,
                gioi_tinh=chu_ho_gioi_tinh,
                so_cccd_enc=enc_cccd,
                so_cccd_hmac=hmac_cccd,
                so_cccd_last4=last4,
                quan_he_chu_ho="Chủ hộ",
                email_lien_he=chu_ho_email.strip() if chu_ho_email else None,
                trang_thai="THUONG_TRU",
            )
            self._nhan_khau.add(chu_ho)
            self._ho_khau.flush()

            hk.chu_ho_id = chu_ho.id
            apt.trang_thai = "DANG_O"
            self._ho_khau.add_history(
                LichSuHoKhauORM(
                    ho_khau_id=hk.id,
                    loai_bien_dong="LAP_MOI",
                    noi_dung=(
                        f"Lập hộ khẩu {ma_hk} tại căn hộ {apt.ma_can_ho}, chủ hộ {chu_ho.ho_ten}."
                    ),
                    nguoi_thuc_hien_id=actor_id,
                )
            )
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CREATE",
                doi_tuong=f"HO_KHAU:{hk.id}",
                du_lieu_thay_doi={
                    "ma_ho_khau": ma_hk,
                    "can_ho": apt.ma_can_ho,
                    "so_cccd": chu_ho_cccd,
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return hk, apt, chu_ho

    def update_household(
        self,
        *,
        actor_id: uuid.UUID,
        ho_khau_id: int,
        ghi_chu: str | None,
        client_ip: str | None,
    ) -> HoKhauORM:
        with self._uow:
            hk = self._ho_khau.get_by_id(ho_khau_id)
            if hk is None:
                raise NotFoundError("Không tìm thấy hộ khẩu.")
            old_note = hk.ghi_chu
            hk.ghi_chu = ghi_chu
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="UPDATE",
                doi_tuong=f"HO_KHAU:{hk.id}",
                du_lieu_thay_doi={"ghi_chu_cu": old_note, "ghi_chu_moi": ghi_chu},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return hk

    def change_head_of_household(
        self,
        *,
        actor_id: uuid.UUID,
        ho_khau_id: int,
        new_chu_ho_id: int,
        ly_do: str | None,
        client_ip: str | None,
    ) -> HoKhauORM:
        with self._uow:
            hk = self._ho_khau.get_by_id(ho_khau_id)
            if hk is None or hk.trang_thai != "HIEU_LUC":
                raise NotFoundError("Hộ khẩu không tồn tại hoặc đã đóng.")
            new_head = self._nhan_khau.get_by_id(new_chu_ho_id)
            if new_head is None or new_head.ho_khau_id != hk.id:
                raise ValidationError("Nhân khẩu được chọn không thuộc hộ khẩu này.")
            if new_head.trang_thai not in {"THUONG_TRU", "TAM_TRU"}:
                raise ValidationError("Nhân khẩu không còn cư trú tại hộ.")

            if hk.chu_ho_id is not None and hk.chu_ho_id != new_head.id:
                old_head = self._nhan_khau.get_by_id(hk.chu_ho_id)
                if old_head is not None:
                    old_head.quan_he_chu_ho = "Thành viên"

            hk.chu_ho_id = new_head.id
            new_head.quan_he_chu_ho = "Chủ hộ"
            self._ho_khau.add_history(
                LichSuHoKhauORM(
                    ho_khau_id=hk.id,
                    loai_bien_dong="DOI_CHU_HO",
                    noi_dung=f"Đổi chủ hộ sang {new_head.ho_ten}. {ly_do or ''}".strip(),
                    nguoi_thuc_hien_id=actor_id,
                )
            )
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="UPDATE",
                doi_tuong=f"HO_KHAU:{hk.id}",
                du_lieu_thay_doi={"action": "DOI_CHU_HO", "new_chu_ho_id": new_head.id},
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return hk

    def split_household(
        self,
        *,
        actor_id: uuid.UUID,
        source_ho_khau_id: int,
        target_can_ho_id: int,
        member_ids: list[int],
        new_chu_ho_id: int,
        ngay_lap: date,
        client_ip: str | None,
    ) -> tuple[HoKhauORM, CanHoORM]:
        if not member_ids or new_chu_ho_id not in member_ids:
            raise ValidationError("Danh sách nhân khẩu tách hộ phải bao gồm chủ hộ mới.")

        with self._uow:
            src_hk = self._ho_khau.get_by_id(source_ho_khau_id)
            if src_hk is None or src_hk.trang_thai != "HIEU_LUC":
                raise NotFoundError("Hộ khẩu nguồn không tồn tại hoặc đã đóng.")
            if src_hk.chu_ho_id in member_ids:
                raise ValidationError(
                    "Không thể tách chủ hộ hiện tại sang hộ mới "
                    "(cần đổi chủ hộ nguồn trước theo BR02)."
                )

            target_apt = self._can_ho.get_by_id(target_can_ho_id)
            if target_apt is None:
                raise NotFoundError("Không tìm thấy căn hộ đích.")
            ensure_split_target_apartment_available(
                self._ho_khau.get_active_by_apartment(target_can_ho_id) is not None
            )

            members: list[NhanKhauORM] = []
            for mid in member_ids:
                m = self._nhan_khau.get_by_id(mid)
                if m is None or m.ho_khau_id != src_hk.id:
                    raise ValidationError(f"Nhân khẩu #{mid} không thuộc hộ khẩu nguồn.")
                members.append(m)

            ma_hk_moi = generate_household_code(
                target_apt.ma_can_ho, self._ho_khau.count_by_apartment(target_can_ho_id)
            )
            new_hk = HoKhauORM(
                ma_ho_khau=ma_hk_moi,
                can_ho_id=target_can_ho_id,
                chu_ho_id=None,
                ngay_lap=ngay_lap,
                trang_thai="HIEU_LUC",
                ghi_chu=f"Tách từ hộ {src_hk.ma_ho_khau}",
            )
            self._ho_khau.add(new_hk)
            self._ho_khau.flush()

            for m in members:
                m.ho_khau_id = new_hk.id
                m.quan_he_chu_ho = "Chủ hộ" if m.id == new_chu_ho_id else "Thành viên"

            new_hk.chu_ho_id = new_chu_ho_id
            target_apt.trang_thai = "DANG_O"

            self._ho_khau.add_history(
                LichSuHoKhauORM(
                    ho_khau_id=src_hk.id,
                    loai_bien_dong="TACH_HO",
                    noi_dung=(
                        f"Tách {len(members)} nhân khẩu sang hộ mới "
                        f"{ma_hk_moi} ({target_apt.ma_can_ho})."
                    ),
                    nguoi_thuc_hien_id=actor_id,
                )
            )
            self._ho_khau.add_history(
                LichSuHoKhauORM(
                    ho_khau_id=new_hk.id,
                    loai_bien_dong="LAP_MOI",
                    noi_dung=f"Lập hộ khẩu {ma_hk_moi} (tách từ {src_hk.ma_ho_khau}).",
                    nguoi_thuc_hien_id=actor_id,
                )
            )
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CREATE",
                doi_tuong=f"HO_KHAU:{new_hk.id}",
                du_lieu_thay_doi={
                    "action": "TACH_HO",
                    "source_ho_khau": src_hk.ma_ho_khau,
                    "new_ho_khau": ma_hk_moi,
                    "member_ids": member_ids,
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return new_hk, target_apt

    # ── Sprint 2: Nhân khẩu (UC05, UC07) ───────────────────────────────────────────

    def list_residents(
        self,
        *,
        q: str | None = None,
        ho_khau_id: int | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[NhanKhauORM, HoKhauORM, CanHoORM]], int]:
        with self._uow:
            return self._nhan_khau.list_paginated(
                q=q, ho_khau_id=ho_khau_id, trang_thai=trang_thai, page=page, page_size=page_size
            )

    def get_resident_detail(
        self, *, nhan_khau_id: int
    ) -> tuple[NhanKhauORM, HoKhauORM, CanHoORM, list[LichSuHoKhauORM]]:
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
    ) -> tuple[NhanKhauORM, HoKhauORM, CanHoORM]:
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
            nk = NhanKhauORM(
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
            self._nhan_khau.add(nk)
            self._ho_khau.flush()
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
    ) -> NhanKhauORM:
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

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="UPDATE",
                doi_tuong=f"NHAN_KHAU:{nk.id}",
                du_lieu_thay_doi=changes,
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return nk

    # ── Sprint 2: Tạm trú / Tạm vắng (UC06) ────────────────────────────────────────

    def list_temp_residence(
        self,
        *,
        q: str | None = None,
        loai: str | None = None,
        trang_thai: str | None = None,
        expiring_within_days: int | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[TamTruTamVangORM, CanHoORM, NhanKhauORM | None]], int]:
        repo = self._require_tam_tru_repo()
        with self._uow:
            return repo.list_paginated(
                q=q,
                loai=loai,
                trang_thai=trang_thai,
                expiring_within_days=expiring_within_days,
                page=page,
                page_size=page_size,
            )

    def create_temp_residence(
        self,
        *,
        actor_id: uuid.UUID,
        loai: str,
        can_ho_id: int | None,
        nhan_khau_id: int | None,
        ho_ten_khach: str | None,
        so_cccd_khach: str | None,
        tu_ngay: date,
        den_ngay: date,
        ly_do: str | None,
        create_nhan_khau: bool = False,
        ngay_sinh_khach: date | None = None,
        gioi_tinh_khach: str | None = None,
        client_ip: str | None = None,
    ) -> tuple[TamTruTamVangORM, CanHoORM, NhanKhauORM | None]:
        if loai not in VALID_TEMP_TYPES:
            raise ValidationError("Loại hồ sơ phải là TAM_TRU hoặc TAM_VANG.")
        validate_temp_residence_dates(tu_ngay, den_ngay)
        repo = self._require_tam_tru_repo()

        with self._uow:
            linked_nk: NhanKhauORM | None = None
            resolved_can_ho_id = can_ho_id
            resolved_name = (ho_ten_khach or "").strip()
            enc_cccd: str | None = None
            last4: str | None = None

            if loai == "TAM_VANG":
                if nhan_khau_id is None:
                    raise ValidationError("Đăng ký tạm vắng phải chọn nhân khẩu đang cư trú.")
                linked_nk = self._nhan_khau.get_by_id(nhan_khau_id)
                if linked_nk is None or linked_nk.trang_thai not in {"THUONG_TRU", "TAM_TRU"}:
                    raise NotFoundError("Nhân khẩu không tồn tại hoặc không còn cư trú.")
                hk = self._ho_khau.get_by_id(linked_nk.ho_khau_id)
                assert hk is not None
                resolved_can_ho_id = hk.can_ho_id
                if not resolved_name:
                    resolved_name = linked_nk.ho_ten
                enc_cccd = linked_nk.so_cccd_enc
                last4 = linked_nk.so_cccd_last4
                linked_nk.trang_thai = "TAM_VANG"
            else:
                if resolved_can_ho_id is None:
                    raise ValidationError("Đăng ký tạm trú phải chọn căn hộ liên quan.")
                if len(resolved_name) < 2:
                    raise ValidationError("Họ tên người tạm trú phải có ít nhất 2 ký tự.")
                cleaned_cccd = validate_cccd_format(so_cccd_khach)
                if cleaned_cccd:
                    enc_cccd, hmac_cccd, last4 = self._crypto.encrypt(cleaned_cccd)
                else:
                    hmac_cccd = None

                if create_nhan_khau:
                    if ngay_sinh_khach is None or gioi_tinh_khach is None:
                        raise ValidationError(
                            "Tạo bản ghi nhân khẩu tạm trú dài hạn yêu cầu ngày sinh và giới tính."
                        )
                    validate_resident_payload(
                        ho_ten=resolved_name,
                        ngay_sinh=ngay_sinh_khach,
                        gioi_tinh=gioi_tinh_khach,
                        trang_thai="TAM_TRU",
                    )
                    active_hk = self._ho_khau.get_active_by_apartment(resolved_can_ho_id)
                    if active_hk is None:
                        raise ValidationError(
                            "Căn hộ chưa có hộ khẩu hiệu lực để gắn nhân khẩu tạm trú dài hạn."
                        )
                    if hmac_cccd and self._nhan_khau.exists_active_cccd_hmac(hmac_cccd):
                        raise ConflictError(
                            "Số CCCD người tạm trú đã tồn tại trong danh sách cư trú."
                        )
                    linked_nk = NhanKhauORM(
                        ho_khau_id=active_hk.id,
                        ho_ten=resolved_name,
                        ngay_sinh=ngay_sinh_khach,
                        gioi_tinh=gioi_tinh_khach,
                        so_cccd_enc=enc_cccd,
                        so_cccd_hmac=hmac_cccd,
                        so_cccd_last4=last4,
                        quan_he_chu_ho="Thuê/Tạm trú",
                        trang_thai="TAM_TRU",
                    )
                    self._nhan_khau.add(linked_nk)
                    self._ho_khau.flush()

            apt = self._can_ho.get_by_id(resolved_can_ho_id)
            if apt is None:
                raise NotFoundError("Không tìm thấy căn hộ.")

            rec = TamTruTamVangORM(
                nhan_khau_id=linked_nk.id if linked_nk else None,
                can_ho_id=apt.id,
                ho_ten_khach=resolved_name,
                so_cccd_khach_enc=enc_cccd,
                so_cccd_khach_last4=last4,
                loai=loai,
                tu_ngay=tu_ngay,
                den_ngay=den_ngay,
                ly_do=ly_do.strip() if ly_do else None,
                trang_thai="HIEU_LUC",
            )
            repo.add(rec)
            self._ho_khau.flush()
            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CREATE",
                doi_tuong=f"TAM_TRU_TAM_VANG:{rec.id}",
                du_lieu_thay_doi={
                    "loai": loai,
                    "can_ho": apt.ma_can_ho,
                    "ho_ten_khach": resolved_name,
                    "so_cccd": so_cccd_khach,
                    "tu_ngay": str(tu_ngay),
                    "den_ngay": str(den_ngay),
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return rec, apt, linked_nk

    def update_temp_residence(
        self,
        *,
        actor_id: uuid.UUID,
        record_id: int,
        den_ngay: date | None = None,
        ly_do: str | None = None,
        trang_thai: str | None = None,
        client_ip: str | None = None,
    ) -> TamTruTamVangORM:
        repo = self._require_tam_tru_repo()
        if trang_thai is not None and trang_thai not in VALID_TEMP_STATUSES:
            raise ValidationError("Trạng thái tạm trú/tạm vắng không hợp lệ.")

        with self._uow:
            rec = repo.get_by_id(record_id)
            if rec is None:
                raise NotFoundError("Không tìm thấy hồ sơ tạm trú/tạm vắng.")

            changes: dict[str, object] = {}
            if den_ngay is not None:
                validate_temp_extension(rec.trang_thai, rec.tu_ngay, den_ngay)
                changes["den_ngay_cu"] = str(rec.den_ngay)
                changes["den_ngay_moi"] = str(den_ngay)
                rec.den_ngay = den_ngay
            if ly_do is not None:
                rec.ly_do = ly_do.strip() or None
                changes["ly_do"] = rec.ly_do
            if trang_thai is not None and trang_thai != rec.trang_thai:
                changes["trang_thai_cu"] = rec.trang_thai
                changes["trang_thai_moi"] = trang_thai
                rec.trang_thai = trang_thai
                if trang_thai in {"HET_HAN", "DA_HUY"} and rec.nhan_khau_id is not None:
                    linked = self._nhan_khau.get_by_id(rec.nhan_khau_id)
                    if (
                        linked is not None
                        and rec.loai == "TAM_VANG"
                        and linked.trang_thai == "TAM_VANG"
                    ):
                        linked.trang_thai = "THUONG_TRU"

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="UPDATE",
                doi_tuong=f"TAM_TRU_TAM_VANG:{rec.id}",
                du_lieu_thay_doi=changes,
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return rec

    def format_temp_cccd_for_role(
        self, rec: TamTruTamVangORM, *, can_view_full: bool
    ) -> str | None:
        if can_view_full and rec.so_cccd_khach_enc:
            return self._crypto.decrypt(rec.so_cccd_khach_enc)
        return mask_cccd_from_last4(rec.so_cccd_khach_last4)

    # ── Sprint 2: Thống kê dân cư (UC15) ───────────────────────────────────────────

    def get_demographics_stats(self, *, as_of: date | None = None) -> dict[str, object]:
        ref_day = as_of or date.today()
        repo = self._require_tam_tru_repo()
        with self._uow:
            residents = self._nhan_khau.list_all()
            demo = compute_resident_demographics(
                [(r.ngay_sinh, r.gioi_tinh, r.trang_thai) for r in residents], as_of=ref_day
            )
            apartments = self._can_ho.list_all()
            active_households = self._ho_khau.count_active()
            active_temps = repo.list_active()

        active_temp_tru = sum(1 for t in active_temps if t.loai == "TAM_TRU")
        active_temp_vang = sum(1 for t in active_temps if t.loai == "TAM_VANG")
        expiring_soon = sum(
            1 for t in active_temps if is_expiring_soon(t.den_ngay, as_of=ref_day, within_days=7)
        )
        return {
            **demo,
            "total_apartments": len(apartments),
            "occupied_apartments": sum(1 for a in apartments if a.trang_thai == "DANG_O"),
            "active_households": active_households,
            "active_temp_residence": active_temp_tru,
            "active_temp_absence": active_temp_vang,
            "expiring_soon_temp": expiring_soon,
        }

    # ── Sprint 2: Import Excel (UC05, UC20) ────────────────────────────────────────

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
                    apt = CanHoORM(
                        ma_can_ho=code,
                        tang=first.tang,
                        dien_tich_m2=float(first.dien_tich_m2),
                        trang_thai="TRONG",
                    )
                    self._can_ho.add(apt)
                    self._ho_khau.flush()
                    created_apartments += 1

                hk = self._ho_khau.get_active_by_apartment(apt.id)
                if hk is None:
                    ma_hk = generate_household_code(
                        apt.ma_can_ho, self._ho_khau.count_by_apartment(apt.id)
                    )
                    hk = HoKhauORM(
                        ma_ho_khau=ma_hk,
                        can_ho_id=apt.id,
                        chu_ho_id=None,
                        ngay_lap=rows[0].ngay_lap,
                        trang_thai="HIEU_LUC",
                        ghi_chu="Import đầu kỳ từ Excel (UC05/UC20)",
                    )
                    self._ho_khau.add(hk)
                    self._ho_khau.flush()
                    created_households += 1

                first_member_id: int | None = None
                chosen_head_id: int | None = hk.chu_ho_id
                for row in rows:
                    enc, hmac_val, last4 = prepared_cccds[row.row_number]
                    nk = NhanKhauORM(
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
                    self._nhan_khau.add(nk)
                    self._ho_khau.flush()
                    created_residents += 1
                    if first_member_id is None:
                        first_member_id = nk.id
                    if row.quan_he_chu_ho.lower() == "chủ hộ":
                        chosen_head_id = nk.id

                if hk.chu_ho_id is None:
                    hk.chu_ho_id = chosen_head_id or first_member_id
                apt.trang_thai = "DANG_O"
                self._ho_khau.add_history(
                    LichSuHoKhauORM(
                        ho_khau_id=hk.id,
                        loai_bien_dong="LAP_MOI",
                        noi_dung=f"Import {len(rows)} nhân khẩu từ Excel cho {hk.ma_ho_khau}.",
                        nguoi_thuc_hien_id=actor_id,
                    )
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
