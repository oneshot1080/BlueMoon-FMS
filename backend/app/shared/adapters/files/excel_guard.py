import zipfile
from io import BytesIO

from fastapi import UploadFile
from openpyxl import load_workbook

from app.shared.domain.exceptions import ValidationError
from app.shared.domain.upload_rules import (
    MAX_XLSX_ROWS,
    MAX_XLSX_UNCOMPRESSED_BYTES,
    MAX_XLSX_UPLOAD_BYTES,
    assert_no_formula_cell,
    validate_xlsx_upload_bytes,
    validate_xlsx_upload_metadata,
)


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
        assert_no_formula_cell(1, tuple(raw_headers))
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
            assert_no_formula_cell(row_num, vals_tuple)
            rows.append((row_num, vals_tuple))
        return headers, {h: headers.index(h) for h in required_headers}, rows
    finally:
        wb.close()


async def read_validated_xlsx(file: UploadFile) -> bytes:
    """Read an uploaded .xlsx file while enforcing extension, size, and ZIP magic-byte limits."""
    validate_xlsx_upload_metadata(file.filename or "")
    raw = await file.read(MAX_XLSX_UPLOAD_BYTES + 1)
    return validate_xlsx_upload_bytes(raw)
