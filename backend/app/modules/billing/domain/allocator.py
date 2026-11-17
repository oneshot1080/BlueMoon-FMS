from dataclasses import dataclass

from app.shared.domain.exceptions import ConflictError, ValidationError


@dataclass(frozen=True)
class OpenDebtItem:
    """Snapshot of an unpaid or partially paid mandatory debt line."""

    cong_no_id: int
    dot_thu_id: int
    khoan_thu_id: int
    so_tien_phai_nop: int
    so_tien_da_nop: int
    is_dot_locked: bool

    @property
    def con_lai(self) -> int:
        return max(0, self.so_tien_phai_nop - self.so_tien_da_nop)


@dataclass(frozen=True)
class VoluntaryContributionItem:
    khoan_thu_id: int
    so_tien: int


@dataclass(frozen=True)
class AllocationLine:
    cong_no_id: int | None
    khoan_thu_id: int
    so_tien_phan_bo: int


@dataclass(frozen=True)
class DebtUpdate:
    cong_no_id: int
    so_tien_da_nop_moi: int
    trang_thai_moi: str


def resolve_debt_status(so_tien_phai_nop: int, so_tien_da_nop: int) -> str:
    if so_tien_da_nop <= 0:
        return "CHUA_NOP"
    if so_tien_da_nop < so_tien_phai_nop:
        return "NOP_MOT_PHAN"
    return "DA_DU"


def allocate_payment(
    *,
    so_tien_nop_bat_buoc: int,
    open_debts: list[OpenDebtItem],
    voluntary_items: list[VoluntaryContributionItem] | None = None,
) -> tuple[list[AllocationLine], list[DebtUpdate]]:
    """Allocate a payment across open mandatory debts (oldest period first) + voluntary items."""
    voluntary = voluntary_items or []
    if so_tien_nop_bat_buoc < 0:
        raise ValidationError("Số tiền nộp bắt buộc không được âm.")

    for d in open_debts:
        if d.is_dot_locked:
            raise ConflictError(
                f"Đợt thu #{d.dot_thu_id} đã khóa sổ (DA_KHOA), không thể thu thêm."
            )

    eligible = sorted(
        [d for d in open_debts if d.con_lai > 0],
        key=lambda x: (x.dot_thu_id, x.cong_no_id),
    )
    total_remaining = sum(d.con_lai for d in eligible)

    if so_tien_nop_bat_buoc > total_remaining:
        raise ValidationError(
            f"Số tiền nộp ({so_tien_nop_bat_buoc:,} VNĐ) vượt quá tổng công nợ còn lại "
            f"({total_remaining:,} VNĐ)."
        )

    voluntary_total = 0
    allocations: list[AllocationLine] = []
    updates: list[DebtUpdate] = []

    remaining_cash = so_tien_nop_bat_buoc
    for debt in eligible:
        if remaining_cash <= 0:
            break
        pay = min(remaining_cash, debt.con_lai)
        new_paid = debt.so_tien_da_nop + pay
        allocations.append(
            AllocationLine(
                cong_no_id=debt.cong_no_id,
                khoan_thu_id=debt.khoan_thu_id,
                so_tien_phan_bo=pay,
            )
        )
        updates.append(
            DebtUpdate(
                cong_no_id=debt.cong_no_id,
                so_tien_da_nop_moi=new_paid,
                trang_thai_moi=resolve_debt_status(debt.so_tien_phai_nop, new_paid),
            )
        )
        remaining_cash -= pay

    for v in voluntary:
        if v.so_tien <= 0:
            raise ValidationError("Số tiền đóng góp tự nguyện phải lớn hơn 0.")
        voluntary_total += v.so_tien
        allocations.append(
            AllocationLine(
                cong_no_id=None,
                khoan_thu_id=v.khoan_thu_id,
                so_tien_phan_bo=v.so_tien,
            )
        )

    if so_tien_nop_bat_buoc + voluntary_total <= 0:
        raise ValidationError("Tổng số tiền nộp của phiếu thu phải lớn hơn 0 VNĐ.")

    return allocations, updates


def reverse_payment_allocations(
    *,
    receipt_lines: list[AllocationLine],
    current_debts: dict[int, OpenDebtItem],
) -> list[DebtUpdate]:
    """Reverse mandatory debt allocations when cancelling a receipt (UC19); skip voluntary lines."""
    updates: list[DebtUpdate] = []
    for line in receipt_lines:
        if line.cong_no_id is None:
            continue
        debt = current_debts[line.cong_no_id]
        if debt.is_dot_locked:
            raise ConflictError(
                f"Đợt thu #{debt.dot_thu_id} đã khóa sổ (DA_KHOA), không thể hủy phiếu trực tiếp."
            )
        if debt.so_tien_da_nop < line.so_tien_phan_bo:
            raise ConflictError("Số tiền hoàn trả vượt quá số đã nộp hiện tại của công nợ.")
        new_paid = debt.so_tien_da_nop - line.so_tien_phan_bo
        updates.append(
            DebtUpdate(
                cong_no_id=debt.cong_no_id,
                so_tien_da_nop_moi=new_paid,
                trang_thai_moi=resolve_debt_status(debt.so_tien_phai_nop, new_paid),
            )
        )
    return updates
