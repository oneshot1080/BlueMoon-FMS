import uuid
from datetime import date
from decimal import Decimal

from app.modules.residence.adapters.outbound.models import (
    CanHoORM,
    HoKhauORM,
    LichSuHoKhauORM,
    NhanKhauORM,
)
from app.modules.residence.application.ports import (
    CanHoRepositoryPort,
    HoKhauRepositoryPort,
    NhanKhauRepositoryPort,
)
from app.modules.residence.domain.rules import (
    ensure_split_target_apartment_available,
    generate_household_code,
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
        crypto: CccdCryptoPort,
        audit: AuditPort,
    ) -> None:
        self._uow = uow
        self._can_ho = can_ho_repo
        self._ho_khau = ho_khau_repo
        self._nhan_khau = nhan_khau_repo
        self._crypto = crypto
        self._audit = audit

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

            enc_cccd, hmac_cccd, last4 = (None, None, None)
            if chu_ho_cccd:
                enc_cccd, hmac_cccd, last4 = self._crypto.encrypt(chu_ho_cccd)
                if self._nhan_khau.exists_active_cccd_hmac(hmac_cccd):
                    raise ConflictError("Số CCCD của chủ hộ đã tồn tại ở hộ khẩu đang hiệu lực.")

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
                        f"Lập hộ khẩu {ma_hk} tại căn hộ {apt.ma_can_ho}, "
                        f"chủ hộ {chu_ho.ho_ten}."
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
