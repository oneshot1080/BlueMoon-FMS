import uuid
from datetime import date

from app.modules.residence.application.ports import (
    CanHoRepositoryPort,
    HoKhauRepositoryPort,
    NhanKhauRepositoryPort,
    TamTruTamVangRepositoryPort,
)
from app.modules.residence.domain.entities import Apartment, Resident, TempResidenceRecord
from app.modules.residence.domain.rules import (
    VALID_TEMP_STATUSES,
    VALID_TEMP_TYPES,
    compute_resident_demographics,
    is_expiring_soon,
    validate_cccd_format,
    validate_resident_payload,
    validate_temp_extension,
    validate_temp_residence_dates,
)
from app.shared.application.ports import AuditPort, CccdCryptoPort, UnitOfWorkPort
from app.shared.domain.exceptions import ConflictError, NotFoundError, ValidationError
from app.shared.domain.pii_masker import mask_cccd_from_last4


class TempResidenceService:
    """Single-responsibility service for temp residence/absence (UC06) & demographics (UC15)."""

    def __init__(
        self,
        *,
        uow: UnitOfWorkPort,
        can_ho_repo: CanHoRepositoryPort,
        ho_khau_repo: HoKhauRepositoryPort,
        nhan_khau_repo: NhanKhauRepositoryPort,
        tam_tru_repo: TamTruTamVangRepositoryPort | None,
        crypto: CccdCryptoPort,
        audit: AuditPort,
    ) -> None:
        self._uow = uow
        self._can_ho = can_ho_repo
        self._ho_khau = ho_khau_repo
        self._nhan_khau = nhan_khau_repo
        self._tam_tru = tam_tru_repo
        self._crypto = crypto
        self._audit = audit

    def _require_repo(self) -> TamTruTamVangRepositoryPort:
        if self._tam_tru is None:
            raise RuntimeError("TamTruTamVangRepositoryPort is not configured.")
        return self._tam_tru

    def list_temp_residence(
        self,
        *,
        q: str | None = None,
        loai: str | None = None,
        trang_thai: str | None = None,
        expiring_within_days: int | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[TempResidenceRecord, Apartment, Resident | None]], int]:
        repo = self._require_repo()
        with self._uow:
            return repo.list_paginated(
                q=q,
                loai=loai,
                trang_thai=trang_thai,
                expiring_within_days=expiring_within_days,
                page=page,
                page_size=page_size,
            )

    def _prepare_temp_absence(
        self, *, nhan_khau_id: int | None, ho_ten_khach: str | None
    ) -> tuple[int, str, str | None, str | None, Resident]:
        if nhan_khau_id is None:
            raise ValidationError("Đăng ký tạm vắng phải chọn nhân khẩu đang cư trú.")
        linked_nk = self._nhan_khau.get_by_id(nhan_khau_id)
        if linked_nk is None or linked_nk.trang_thai not in {"THUONG_TRU", "TAM_TRU"}:
            raise NotFoundError("Nhân khẩu không tồn tại hoặc không còn cư trú.")
        hk = self._ho_khau.get_by_id(linked_nk.ho_khau_id)
        assert hk is not None
        linked_nk.trang_thai = "TAM_VANG"
        self._nhan_khau.save(linked_nk)
        resolved_name = (ho_ten_khach or "").strip() or linked_nk.ho_ten
        return (
            hk.can_ho_id,
            resolved_name,
            linked_nk.so_cccd_enc,
            linked_nk.so_cccd_last4,
            linked_nk,
        )

    def _prepare_temp_residence(
        self,
        *,
        can_ho_id: int | None,
        ho_ten_khach: str | None,
        so_cccd_khach: str | None,
        create_nhan_khau: bool,
        ngay_sinh_khach: date | None,
        gioi_tinh_khach: str | None,
    ) -> tuple[int, str, str | None, str | None, Resident | None]:
        if can_ho_id is None:
            raise ValidationError("Đăng ký tạm trú phải chọn căn hộ liên quan.")
        resolved_name = (ho_ten_khach or "").strip()
        if len(resolved_name) < 2:
            raise ValidationError("Họ tên người tạm trú phải có ít nhất 2 ký tự.")
        cleaned_cccd = validate_cccd_format(so_cccd_khach)
        enc_cccd, hmac_cccd, last4 = (
            self._crypto.encrypt(cleaned_cccd) if cleaned_cccd else (None, None, None)
        )
        linked_nk: Resident | None = None
        if create_nhan_khau:
            linked_nk = self._create_linked_temp_resident(
                can_ho_id=can_ho_id,
                ho_ten=resolved_name,
                ngay_sinh=ngay_sinh_khach,
                gioi_tinh=gioi_tinh_khach,
                enc_cccd=enc_cccd,
                hmac_cccd=hmac_cccd,
                last4=last4,
            )
        return can_ho_id, resolved_name, enc_cccd, last4, linked_nk

    def _create_linked_temp_resident(
        self,
        *,
        can_ho_id: int,
        ho_ten: str,
        ngay_sinh: date | None,
        gioi_tinh: str | None,
        enc_cccd: str | None,
        hmac_cccd: str | None,
        last4: str | None,
    ) -> Resident:
        if ngay_sinh is None or gioi_tinh is None:
            raise ValidationError(
                "Tạo bản ghi nhân khẩu tạm trú dài hạn yêu cầu ngày sinh và giới tính."
            )
        validate_resident_payload(
            ho_ten=ho_ten, ngay_sinh=ngay_sinh, gioi_tinh=gioi_tinh, trang_thai="TAM_TRU"
        )
        active_hk = self._ho_khau.get_active_by_apartment(can_ho_id)
        if active_hk is None:
            raise ValidationError(
                "Căn hộ chưa có hộ khẩu hiệu lực để gắn nhân khẩu tạm trú dài hạn."
            )
        if hmac_cccd and self._nhan_khau.exists_active_cccd_hmac(hmac_cccd):
            raise ConflictError("Số CCCD người tạm trú đã tồn tại trong danh sách cư trú.")
        return self._nhan_khau.create(
            ho_khau_id=active_hk.id,
            ho_ten=ho_ten,
            ngay_sinh=ngay_sinh,
            gioi_tinh=gioi_tinh,
            so_cccd_enc=enc_cccd,
            so_cccd_hmac=hmac_cccd,
            so_cccd_last4=last4,
            quan_he_chu_ho="Thuê/Tạm trú",
            email_lien_he=None,
            trang_thai="TAM_TRU",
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
    ) -> tuple[TempResidenceRecord, Apartment, Resident | None]:
        if loai not in VALID_TEMP_TYPES:
            raise ValidationError("Loại hồ sơ phải là TAM_TRU hoặc TAM_VANG.")
        validate_temp_residence_dates(tu_ngay, den_ngay)
        repo = self._require_repo()

        with self._uow:
            if loai == "TAM_VANG":
                resolved_can_ho_id, resolved_name, enc_cccd, last4, linked_nk = (
                    self._prepare_temp_absence(
                        nhan_khau_id=nhan_khau_id, ho_ten_khach=ho_ten_khach
                    )
                )
            else:
                resolved_can_ho_id, resolved_name, enc_cccd, last4, linked_nk = (
                    self._prepare_temp_residence(
                        can_ho_id=can_ho_id,
                        ho_ten_khach=ho_ten_khach,
                        so_cccd_khach=so_cccd_khach,
                        create_nhan_khau=create_nhan_khau,
                        ngay_sinh_khach=ngay_sinh_khach,
                        gioi_tinh_khach=gioi_tinh_khach,
                    )
                )

            apt = self._can_ho.get_by_id(resolved_can_ho_id)
            if apt is None:
                raise NotFoundError("Không tìm thấy căn hộ.")

            rec = repo.create(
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

    def _restore_linked_resident_if_closing(
        self, rec: TempResidenceRecord, new_status: str
    ) -> None:
        if new_status not in {"HET_HAN", "DA_HUY"} or rec.nhan_khau_id is None:
            return
        if rec.loai != "TAM_VANG":
            return
        linked = self._nhan_khau.get_by_id(rec.nhan_khau_id)
        if linked is not None and linked.trang_thai == "TAM_VANG":
            linked.trang_thai = "THUONG_TRU"
            self._nhan_khau.save(linked)

    def update_temp_residence(
        self,
        *,
        actor_id: uuid.UUID,
        record_id: int,
        den_ngay: date | None = None,
        ly_do: str | None = None,
        trang_thai: str | None = None,
        client_ip: str | None = None,
    ) -> TempResidenceRecord:
        repo = self._require_repo()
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
                self._restore_linked_resident_if_closing(rec, trang_thai)

            repo.save(rec)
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
        self, rec: TempResidenceRecord, *, can_view_full: bool
    ) -> str | None:
        if can_view_full and rec.so_cccd_khach_enc:
            return self._crypto.decrypt(rec.so_cccd_khach_enc)
        return mask_cccd_from_last4(rec.so_cccd_khach_last4)

    def get_demographics_stats(self, *, as_of: date | None = None) -> dict[str, object]:
        ref_day = as_of or date.today()
        repo = self._require_repo()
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
