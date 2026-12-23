from pathlib import Path


def resolve_upload_path(storage_key: str, upload_dir: Path) -> Path | None:
    # Resolve and constrain stored keys to the upload directory before serving a file.
    if Path(storage_key).name != storage_key:
        return None
    root = upload_dir.resolve()
    resolved = (root / storage_key).resolve()
    if resolved.parent != root or not resolved.is_file():
        return None
    return resolved
