"""Environment and application configuration."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def load_app_config():
    return {
        "PUBLIC_BASE_URL": os.getenv("PUBLIC_BASE_URL", "").rstrip("/"),
        "SUPABASE_URL": os.getenv("SUPABASE_URL", ""),
        "SUPABASE_SECRET_KEY": os.getenv("SUPABASE_SECRET_KEY", ""),
        "CLINIC_TIMEZONE": os.getenv("CLINIC_TIMEZONE", "Asia/Manila"),
        "STAFF_API_TOKEN": os.getenv("STAFF_API_TOKEN", ""),
    }
