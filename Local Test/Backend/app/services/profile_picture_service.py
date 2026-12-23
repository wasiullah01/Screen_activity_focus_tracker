from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from PIL import Image

from app.core.config import UPLOAD_DIR


_MAX_PROFILE_PICTURE_SIZE = 5 * 1024 * 1024
_ALLOWED_TYPES = {
    "image/jpeg": (".jpg", b"\xff\xd8\xff"),
    "image/png": (".png", b"\x89PNG\r\n\x1a\n"),
    "image/webp": (".webp", b"RIFF"),
}


async def store_profile_picture(file: UploadFile) -> tuple[str, int]:
    media_type = file.content_type or ""
    image_type = _ALLOWED_TYPES.get(media_type)
    if image_type is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Use a JPEG, PNG, or WebP profile picture.",
        )

    contents = await file.read(_MAX_PROFILE_PICTURE_SIZE + 1)
    if len(contents) > _MAX_PROFILE_PICTURE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Profile picture exceeds the 5 MiB size limit.",
        )
    extension, signature = image_type
    is_valid_signature = (
        contents.startswith(signature)
        if media_type != "image/webp"
        else len(contents) >= 12 and contents.startswith(signature) and contents[8:12] == b"WEBP"
    )
    if not is_valid_signature:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Image content does not match its media type.",
        )
    # Verify the image can be decoded and bound its pixel count to limit oversized inputs.
    try:
        with Image.open(BytesIO(contents)) as image:
            if image.width * image.height > 25_000_000:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="Profile picture dimensions are too large.",
                )
            image.verify()
    except (Image.DecompressionBombError, OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Profile picture is not a valid image.",
        ) from exc

    storage_key = f"profile-{uuid4()}{extension}"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    Path(UPLOAD_DIR, storage_key).write_bytes(contents)
    return storage_key, len(contents)
