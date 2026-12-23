from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status

from app.core.config import MAX_UPLOAD_SIZE, UPLOAD_DIR


ALLOWED_MEDIA_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


async def store_screenshot(file: UploadFile) -> tuple[str, int]:
    extension = ALLOWED_MEDIA_TYPES.get(file.content_type or "")
    if extension is None:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Unsupported image type")
    contents = await file.read(MAX_UPLOAD_SIZE + 1)
    if len(contents) > MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Screenshot exceeds size limit")
    if not contents:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Screenshot file is empty")
    # Check the file signature as well as the client-supplied MIME type.
    valid_signature = {
        "image/jpeg": contents.startswith(b"\xff\xd8\xff"),
        "image/png": contents.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/webp": len(contents) >= 12 and contents[:4] == b"RIFF" and contents[8:12] == b"WEBP",
    }
    if not valid_signature[file.content_type]:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Image content does not match its media type")
    storage_key = f"{uuid4()}{extension}"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    target = Path(UPLOAD_DIR, storage_key)
    target.write_bytes(contents)
    return storage_key, len(contents)
