import os
import secrets
from pathlib import Path

from dotenv import load_dotenv


load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./screen_tracker.db")
SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_urlsafe(32)
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "./uploads")).resolve()
MAX_UPLOAD_SIZE = int(os.getenv("MAX_UPLOAD_SIZE", str(10 * 1024 * 1024)))
ACCESS_TOKEN_EXPIRE_SECONDS = 60 * 60
