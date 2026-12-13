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
        "MAX_QUEUE_CAPACITY": 200,
        "SECRET_KEY": os.getenv("FLASK_SECRET_KEY") or os.urandom(32),
        "STAFF_USERNAME": os.getenv("STAFF_USERNAME", ""),
        "STAFF_PASSWORD": os.getenv("STAFF_PASSWORD", ""),
        "GMAIL_CLIENT_ID": os.getenv("GMAIL_CLIENT_ID", ""),
        "GMAIL_CLIENT_SECRET": os.getenv("GMAIL_CLIENT_SECRET", ""),
        "GMAIL_REFRESH_TOKEN": os.getenv("GMAIL_REFRESH_TOKEN", ""),
        "GMAIL_SENDER_EMAIL": os.getenv("GMAIL_SENDER_EMAIL", ""),
        "TWILIO_ACCOUNT_SID": os.getenv("TWILIO_ACCOUNT_SID", ""),
        "TWILIO_AUTH_TOKEN": os.getenv("TWILIO_AUTH_TOKEN", ""),
        "TWILIO_FROM_NUMBER": os.getenv("TWILIO_FROM_NUMBER", ""),
    }
