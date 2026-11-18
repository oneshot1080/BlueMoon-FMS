"""Application service for household debt queries, receipts, and cancellations (UC10, UC19)."""

import uuid
from datetime import date

from app.modules.billing.application.ports import (
    CongNoRepositoryPort,
    DotThuRepositoryPort,
    HouseholdContextQueryPort,
    KhoanThuRepositoryPort,
    PhieuThuRepositoryPort,
)
from app.modules.billing.domain.allocator import (
    AllocationLine,
    OpenDebtItem,
    VoluntaryContributionItem,
    allocate_payment,
    reverse_payment_allocations,
)
from app.modules.billing.domain.entities import (
    ApartmentRef,
    BillingPeriod,
    FeeType,
    HouseholdRef,
    Receipt,
    ReceiptLine,
)
from app.shared.application.ports import AuditPort, UnitOfWorkPort
from app.shared.domain.exceptions import ConflictError, NotFoundError, ValidationError

VALID_PAYMENT_METHODS = frozenset({"TIEN_MAT", "CHUYEN_KHOAN"})


class PaymentReceiptService:
    """Query household debts and record or cancel payment receipts atomically."""

    def __init__(
        self,
        *,
        uow: UnitOfWorkPort,
        khoan_thu_repo: KhoanThuRepositoryPort,
        dot_thu_repo: DotThuRepositoryPort,
        cong_no_repo: CongNoRepositoryPort,
        phieu_thu_repo: PhieuThuRepositoryPort,
        household_ctx: HouseholdContextQueryPort,
        audit: AuditPort,
    ) -> None:
        self._uow = uow
        self._khoan_thu = khoan_thu_repo
        self._dot_thu = dot_thu_repo
        self._cong_no = cong_no_repo
        self._phieu_thu = phieu_thu_repo
        self._households = household_ctx
        self._audit = audit

    def get_household_debts(
        self, *, ho_khau_id: int, dot_thu_id: int | None = None
    ) -> dict[str, object]:
        with self._uow:
            hk_info = self._households.get_household_detail(ho_khau_id)
            if hk_info is None:
                raise NotFoundError("Không tìm thấy hộ khẩu.")
            hk, apt, head_name = hk_info
            rows = self._cong_no.list_by_household_readonly(ho_khau_id)

            target_dot_id = dot_thu_id
            if target_dot_id is None and rows:
                target_dot_id = max(dt.id for _cn, dt, _kt in rows)

            current_debts = []
            previous_debts = []
            total_remaining = 0

            for cn, dt, kt in rows:
                con_lai = max(0, cn.so_tien_phai_nop - cn.so_tien_da_nop)
                item = {
                    "cong_no_id": cn.id,
                    "dot_thu_id": dt.id,
                    "ten_dot": dt.ten_dot,
                    "dot_trang_thai": dt.trang_thai,
                    "khoan_thu_id": kt.id,
                    "ten_khoan_thu": kt.ten_khoan_thu,
                    "so_tien_phai_nop": cn.so_tien_phai_nop,
                    "so_tien_da_nop": cn.so_tien_da_nop,
                    "con_lai": con_lai,
                    "trang_thai": cn.trang_thai,
                }
                if con_lai > 0 and dt.trang_thai == "DANG_THU":
                    total_remaining += con_lai
                if target_dot_id is not None and dt.id == target_dot_id:
                    current_debts.append(item)
                elif con_lai > 0:
                    previous_debts.append(item)

            voluntary_items = [
                {
                    "khoan_thu_id": kt.id,
                    "ten_khoan_thu": kt.ten_khoan_thu,
                    "don_vi": kt.don_vi,
                }
                for kt in self._khoan_thu.list_all(is_active=True)
                if kt.loai == "TU_NGUYEN"
            ]

            return {
                "ho_khau_id": hk.id,
                "ma_ho_khau": hk.ma_ho_khau,
                "ma_can_ho": apt.ma_can_ho,
                "ten_chu_ho": head_name,
                "target_dot_thu_id": target_dot_id,
                "total_remaining": total_remaining,
                "current_debts": current_debts,
                "previous_debts": previous_debts,
                "voluntary_items": voluntary_items,
            }

    def list_receipts(
        self,
        *,
        ho_khau_id: int | None = None,
        dot_thu_id: int | None = None,
        trang_thai: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Receipt, HouseholdRef, ApartmentRef, BillingPeriod]], int]:
        with self._uow:
            return self._phieu_thu.list_paginated(
                ho_khau_id=ho_khau_id,
                dot_thu_id=dot_thu_id,
                trang_thai=trang_thai,
                page=page,
                page_size=page_size,
            )

    def get_receipt_detail(
        self, *, phieu_thu_id: int
    ) -> tuple[
        Receipt,
        HouseholdRef,
        ApartmentRef,
        str | None,
        BillingPeriod,
        str | None,
        list[tuple[ReceiptLine, FeeType]],
    ]:
        with self._uow:
            pt = self._phieu_thu.get_by_id(phieu_thu_id)
            if pt is None:
                raise NotFoundError("Không tìm thấy phiếu thu.")
            hk_info = self._households.get_household_detail(pt.ho_khau_id)
            assert hk_info is not None
            hk, apt, head_name = hk_info
            dot = self._dot_thu.get_by_id(pt.dot_thu_id)
            assert dot is not None
            collector_name = self._households.get_collector_name(pt.nguoi_thu_id)
            lines = self._phieu_thu.list_lines(pt.id)
            return pt, hk, apt, head_name, dot, collector_name, lines

    def _validate_receipt_inputs(
        self, *, hinh_thuc_nop: str, idempotency_key: str | None
    ) -> str | None:
        if hinh_thuc_nop not in VALID_PAYMENT_METHODS:
            raise ValidationError("Hình thức nộp phải là TIEN_MAT hoặc CHUYEN_KHOAN.")
        clean_idem = idempotency_key.strip() if idempotency_key else None
        if clean_idem == "":
            clean_idem = None
        if clean_idem and len(clean_idem) > 64:
            raise ValidationError("Idempotency-Key không được vượt quá 64 ký tự.")
        return clean_idem

    def _validate_receipt_context(
        self,
        *,
        dot_thu_id: int,
        ho_khau_id: int,
        voluntary_items: list[VoluntaryContributionItem],
    ) -> None:
        dot = self._dot_thu.get_by_id(dot_thu_id)
        if dot is None:
            raise NotFoundError("Không tìm thấy đợt thu.")
        if dot.trang_thai == "DA_KHOA":
            raise ConflictError("Đợt thu đã khóa sổ (DA_KHOA), không thể thu thêm.")
        if self._households.get_household_detail(ho_khau_id) is None:
            raise NotFoundError("Không tìm thấy hộ khẩu.")
        for v in voluntary_items:
            kt = self._khoan_thu.get_by_id(v.khoan_thu_id)
            if kt is None or not kt.is_active or kt.loai != "TU_NGUYEN":
                raise ValidationError(
                    f"Khoản đóng góp tự nguyện #{v.khoan_thu_id} không hợp lệ."
                )

    def create_receipt(
        self,
        *,
        actor_id: uuid.UUID,
        dot_thu_id: int,
        ho_khau_id: int,
        so_tien_nop_bat_buoc: int,
        hinh_thuc_nop: str,
        voluntary_items: list[VoluntaryContributionItem],
        idempotency_key: str | None,
        client_ip: str | None,
    ) -> Receipt:
        clean_idem = self._validate_receipt_inputs(
            hinh_thuc_nop=hinh_thuc_nop, idempotency_key=idempotency_key
        )

        with self._uow:
            if clean_idem:
                existing = self._phieu_thu.get_by_idempotency_key(clean_idem)
                if existing is not None:
                    if existing.ho_khau_id != ho_khau_id or existing.dot_thu_id != dot_thu_id:
                        raise ConflictError(
                            "Idempotency-Key đã được sử dụng cho giao dịch/hộ khẩu khác."
                        )
                    return existing

            self._validate_receipt_context(
                dot_thu_id=dot_thu_id, ho_khau_id=ho_khau_id, voluntary_items=voluntary_items
            )

            # Row-level pessimistic lock on all debt rows of this household (FOR UPDATE)
            locked_rows = self._cong_no.list_by_household_for_update(ho_khau_id)
            open_debts = [
                OpenDebtItem(
                    cong_no_id=cn.id,
                    dot_thu_id=dt.id,
                    khoan_thu_id=cn.khoan_thu_id,
                    so_tien_phai_nop=cn.so_tien_phai_nop,
                    so_tien_da_nop=cn.so_tien_da_nop,
                    is_dot_locked=(dt.trang_thai == "DA_KHOA"),
                )
                for cn, dt, _kt in locked_rows
                if dt.id <= dot_thu_id
                and (cn.so_tien_phai_nop - cn.so_tien_da_nop) > 0
                and dt.trang_thai == "DANG_THU"
            ]

            allocations, updates = allocate_payment(
                so_tien_nop_bat_buoc=so_tien_nop_bat_buoc,
                open_debts=open_debts,
                voluntary_items=voluntary_items,
            )

            total_amount = sum(a.so_tien_phan_bo for a in allocations)
            pt = self._phieu_thu.create(
                ma_phieu_thu=f"PT-TMP-{uuid.uuid4().hex[:12].upper()}",
                dot_thu_id=dot_thu_id,
                ho_khau_id=ho_khau_id,
                tong_tien_nop=total_amount,
                hinh_thuc_nop=hinh_thuc_nop,
                nguoi_thu_id=actor_id,
                trang_thai="HIEU_LUC",
                idempotency_key=clean_idem,
            )
            pt.ma_phieu_thu = f"PT-{date.today().strftime('%Y%m%d')}-{pt.id:05d}"
            pt = self._phieu_thu.save(pt)

            for a in allocations:
                self._phieu_thu.create_line(
                    phieu_thu_id=pt.id,
                    cong_no_id=a.cong_no_id,
                    khoan_thu_id=a.khoan_thu_id,
                    so_tien_phan_bo=a.so_tien_phan_bo,
                )
            for u in updates:
                self._cong_no.update_payment(
                    cong_no_id=u.cong_no_id,
                    so_tien_da_nop=u.so_tien_da_nop_moi,
                    trang_thai=u.trang_thai_moi,
                )

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CREATE",
                doi_tuong=f"PHIEU_THU:{pt.id}",
                du_lieu_thay_doi={
                    "ma_phieu_thu": pt.ma_phieu_thu,
                    "ho_khau_id": ho_khau_id,
                    "dot_thu_id": dot_thu_id,
                    "tong_tien_nop": total_amount,
                    "hinh_thuc_nop": hinh_thuc_nop,
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return pt

    def cancel_receipt(
        self,
        *,
        actor_id: uuid.UUID,
        phieu_thu_id: int,
        ly_do_huy: str,
        client_ip: str | None,
    ) -> Receipt:
        reason = ly_do_huy.strip()
        if len(reason) < 3:
            raise ValidationError("Vui lòng nhập lý do hủy phiếu thu (tối thiểu 3 ký tự).")

        with self._uow:
            pt = self._phieu_thu.get_by_id(phieu_thu_id)
            if pt is None:
                raise NotFoundError("Không tìm thấy phiếu thu.")
            if pt.trang_thai == "DA_HUY":
                raise ConflictError("Phiếu thu này đã bị hủy trước đó (BR04).")

            line_pairs = self._phieu_thu.list_lines(pt.id)
            receipt_lines = [
                AllocationLine(
                    cong_no_id=line.cong_no_id,
                    khoan_thu_id=line.khoan_thu_id,
                    so_tien_phan_bo=line.so_tien_phan_bo,
                )
                for line, _kt in line_pairs
            ]
            cong_no_ids = [line.cong_no_id for line in receipt_lines if line.cong_no_id is not None]
            locked_debts = self._cong_no.get_by_ids_for_update(cong_no_ids)

            current_debt_items = {
                cid: OpenDebtItem(
                    cong_no_id=cn.id,
                    dot_thu_id=cn.dot_thu_id,
                    khoan_thu_id=cn.khoan_thu_id,
                    so_tien_phai_nop=cn.so_tien_phai_nop,
                    so_tien_da_nop=cn.so_tien_da_nop,
                    is_dot_locked=(dt.trang_thai == "DA_KHOA"),
                )
                for cid, (cn, dt) in locked_debts.items()
            }

            updates = reverse_payment_allocations(
                receipt_lines=receipt_lines, current_debts=current_debt_items
            )
            for u in updates:
                self._cong_no.update_payment(
                    cong_no_id=u.cong_no_id,
                    so_tien_da_nop=u.so_tien_da_nop_moi,
                    trang_thai=u.trang_thai_moi,
                )

            pt.trang_thai = "DA_HUY"
            pt.ly_do_huy = reason
            pt = self._phieu_thu.save(pt)

            self._audit.record(
                tai_khoan_id=actor_id,
                hanh_dong="CANCEL",
                doi_tuong=f"PHIEU_THU:{pt.id}",
                du_lieu_thay_doi={
                    "ma_phieu_thu": pt.ma_phieu_thu,
                    "ly_do_huy": reason,
                    "reversed_debt_ids": cong_no_ids,
                },
                dia_chi_ip=client_ip,
            )
            self._uow.commit()
            return pt
