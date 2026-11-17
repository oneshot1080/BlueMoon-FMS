import zipfile
from io import BytesIO

from fastapi import UploadFile
from openpyxl import load_workbook

from app.shared.domain.exceptions import ValidationError

MAX_XLSX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MiB
MAX_XLSX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024  # 50 MiB
MAX_XLSX_ROWS = 20_000
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _assert_safe_xlsx_archive(file_bytes: bytes) -> None:
    """Guard against zip bombs and XML entity declarations before opening with openpyxl."""
    try:
        with zipfile.ZipFile(BytesIO(file_bytes)) as zf:
            total_uncompressed = 0
            for info in zf.infolist():
                total_uncompressed += info.file_size
                if total_uncompressed > MAX_XLSX_UNCOMPRESSED_BYTES:
                    raise ValidationError("Tệp Excel giải nén vượt quá giới hạn an toàn 50 MiB.")
                if info.filename.lower().endswith(".xml"):
                    xml_head = zf.read(info.filename)[:4096].upper()
                    if b"<!ENTITY" in xml_head or b"<!DOCTYPE" in xml_head:
                        raise ValidationError("Tệp Excel chứa khai báo XML không hợp lệ.")
    except ValidationError:
        raise
    except Exception as exc:
        raise ValidationError(f"Không thể đọc tệp Excel (.xlsx): {exc}") from exc


def _assert_no_formula_cell(row_num: int, values: tuple[object, ...]) -> None:
    """Reject Excel formulas (<f> under data_only=False) and CWE-1236 triggers."""
    for val in values:
        if not isinstance(val, str):
            continue
        stripped = val.lstrip()
        if val.startswith(_FORMULA_PREFIXES) or stripped.startswith(_FORMULA_PREFIXES):
            raise ValidationError(
                f"Dòng {row_num}: Không cho phép công thức hoặc ký tự điều khiển bắt đầu bảng tính."
            )


def open_safe_excel_sheet(
    file_bytes: bytes, required_headers: list[str]
) -> tuple[list[str], dict[str, int], list[tuple[int, tuple[object, ...]]]]:
    """Safely open an .xlsx sheet without evaluating formulas and reject CWE-1236 cells."""
    _assert_safe_xlsx_archive(file_bytes)
    try:
        wb = load_workbook(filename=BytesIO(file_bytes), read_only=True, data_only=False)
    except Exception as exc:
        raise ValidationError(f"Không thể đọc tệp Excel (.xlsx): {exc}") from exc

    try:
        ws = wb["Du_lieu"] if "Du_lieu" in wb.sheetnames else wb.active
        if ws is None:
            raise ValidationError("Tệp Excel không có sheet dữ liệu hợp lệ.")

        row_iter = ws.iter_rows(values_only=True)
        raw_headers = next(row_iter, None)
        if raw_headers is None:
            raise ValidationError("Tệp Excel không có dòng tiêu đề hợp lệ.")
        _assert_no_formula_cell(1, tuple(raw_headers))
        headers = [str(c or "").strip() for c in raw_headers]
        missing = [h for h in required_headers if h not in headers]
        if missing:
            raise ValidationError(f"Thiếu cột bắt buộc trong Excel: {', '.join(missing)}.")

        rows: list[tuple[int, tuple[object, ...]]] = []
        for row_num, vals in enumerate(row_iter, start=2):
            if row_num > MAX_XLSX_ROWS:
                raise ValidationError(f"Tệp Excel vượt quá giới hạn {MAX_XLSX_ROWS} dòng.")
            if not vals or all(v is None or str(v).strip() == "" for v in vals):
                continue
            vals_tuple = tuple(vals)
            _assert_no_formula_cell(row_num, vals_tuple)
            rows.append((row_num, vals_tuple))
        return headers, {h: headers.index(h) for h in required_headers}, rows
    finally:
        wb.close()


async def read_validated_xlsx(file: UploadFile) -> bytes:
    """Read an uploaded .xlsx file while enforcing extension, size, and ZIP magic-byte limits."""
    filename = (file.filename or "").strip().lower()
    if filename and not filename.endswith(".xlsx"):
        raise ValidationError("Chỉ chấp nhận tệp định dạng .xlsx.")

    # Read 1 byte over limit to reject oversized uploads before loading large payloads into memory.
    raw = await file.read(MAX_XLSX_UPLOAD_BYTES + 1)
    if not raw:
        raise ValidationError("Tệp tải lên rỗng.")
    if len(raw) > MAX_XLSX_UPLOAD_BYTES:
        raise ValidationError("Kích thước tệp Excel vượt quá giới hạn 10 MiB.")
    if not raw.startswith(b"PK"):
        raise ValidationError("Tệp tải lên không phải định dạng Excel (.xlsx) hợp lệ.")
    return raw
