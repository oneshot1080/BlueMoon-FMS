from fastapi import UploadFile

from app.shared.domain.exceptions import ValidationError

MAX_XLSX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MiB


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
