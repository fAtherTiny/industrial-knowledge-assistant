import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env", override=False)
except ImportError:
    pass

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-this-before-deployment")
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'data' / 'ika.sqlite'}")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    DATA_FOLDER = os.getenv("DATA_FOLDER", str(BASE_DIR / "data"))
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(BASE_DIR / "data" / "documents"))
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_UPLOAD_MB", "20")) * 1024 * 1024
    ANSWER_PROVIDER = os.getenv("ANSWER_PROVIDER", "extractive").strip().lower()
    if ANSWER_PROVIDER == "deterministic":  # Backward compatibility with older .env files.
        ANSWER_PROVIDER = "extractive"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("COOKIE_SECURE", "0") == "1"
    WTF_CSRF_TIME_LIMIT = 3600
