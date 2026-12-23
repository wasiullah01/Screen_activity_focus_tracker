from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from uuid import UUID

from app.core.config import UPLOAD_DIR
from app.core.security import get_current_user
from app.database.connection import get_db
from app.models.user import Role, User
from app.schemas.user import UserRead
from app.services.file_storage import resolve_upload_path
from app.services.profile_picture_service import store_profile_picture


router = APIRouter(prefix="/users", tags=["users"])


@router.post("/me/profile-picture", response_model=UserRead)
async def upload_profile_picture(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    storage_key, _ = await store_profile_picture(file)
    previous_path = user.profile_picture_path
    user.profile_picture_path = storage_key
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        (UPLOAD_DIR / storage_key).unlink(missing_ok=True)
        raise
    db.refresh(user)
    # Delete the old file only after the new database reference has committed.
    _remove_previous_picture(previous_path)
    return user


@router.delete("/me/profile-picture", response_model=UserRead)
def delete_profile_picture(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    previous_path = user.profile_picture_path
    user.profile_picture_path = None
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise
    _remove_previous_picture(previous_path)
    return user


@router.get("/{user_id}/profile-picture")
def get_profile_picture(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    user = db.scalar(select(User).where(User.id == str(user_id)))
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if current_user.id != user.id and current_user.role is not Role.ADMIN:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile picture not found")
    if user.profile_picture_path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile picture not found")
    image_path = resolve_upload_path(user.profile_picture_path, UPLOAD_DIR)
    if image_path is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile picture file not found")
    return FileResponse(image_path)


def _remove_previous_picture(storage_key: str | None) -> None:
    if storage_key is None:
        return
    old_path = resolve_upload_path(storage_key, UPLOAD_DIR)
    if old_path is not None:
        old_path.unlink(missing_ok=True)
