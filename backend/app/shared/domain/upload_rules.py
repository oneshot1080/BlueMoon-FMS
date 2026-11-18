from app.shared.domain.exceptions import ValidationError

MAX_XLSX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MiB
MAX_XLSX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024  # 50 MiB
MAX_XLSX_ROWS = 20_000
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def validate_xlsx_upload_metadata(filename: str) -> None:
    """Validate uploaded Excel filename extension using pure domain rules."""
    cleaned = filename.strip().lower()
    if cleaned and not cleaned.endswith(".xlsx"):
        raise ValidationError("Chỉ chấp nhận tệp định dạng .xlsx.")


def validate_xlsx_upload_bytes(raw: bytes) -> bytes:
    """Validate Excel payload non-empty, size cap, and ZIP magic bytes."""
    if not raw:
        raise ValidationError("Tệp tải lên rỗng.")
    if len(raw) > MAX_XLSX_UPLOAD_BYTES:
        raise ValidationError("Kích thước tệp Excel vượt quá giới hạn 10 MiB.")
    if not raw.startswith(b"PK"):
        raise ValidationError("Tệp tải lên không phải định dạng Excel (.xlsx) hợp lệ.")
    return raw


def assert_no_formula_cell(row_num: int, values: tuple[object, ...]) -> None:
    """Reject Excel formulas (<f> under data_only=False) and CWE-1236 triggers."""
    for val in values:
        if not isinstance(val, str):
            continue
        stripped = val.lstrip()
        if val.startswith(FORMULA_PREFIXES) or stripped.startswith(FORMULA_PREFIXES):
            raise ValidationError(
                f"Dòng {row_num}: Không cho phép công thức hoặc ký tự điều khiển bắt đầu bảng tính."
            )
