"""Environment and application configuration."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def load_app_config():
    smtp_username = os.getenv("SMTP_USERNAME", "")
    return {
        "PUBLIC_BASE_URL": os.getenv("PUBLIC_BASE_URL", "").rstrip("/"),
        "SUPABASE_URL": os.getenv("SUPABASE_URL", ""),
        "SUPABASE_SECRET_KEY": os.getenv("SUPABASE_SECRET_KEY", ""),
        "CLINIC_TIMEZONE": os.getenv("CLINIC_TIMEZONE", "Asia/Manila"),
        "SMTP_HOST": os.getenv("SMTP_HOST", "smtp.gmail.com"),
        "SMTP_PORT": int(os.getenv("SMTP_PORT", "587")),
        "SMTP_USERNAME": smtp_username,
        "SMTP_PASSWORD": os.getenv("SMTP_PASSWORD", ""),
        "SMTP_FROM_EMAIL": os.getenv("SMTP_FROM_EMAIL", smtp_username),
        "SMTP_USE_TLS": os.getenv("SMTP_USE_TLS", "true").lower() == "true",
        "TWILIO_ACCOUNT_SID": os.getenv("TWILIO_ACCOUNT_SID", ""),
        "TWILIO_AUTH_TOKEN": os.getenv("TWILIO_AUTH_TOKEN", ""),
        "TWILIO_FROM_NUMBER": os.getenv("TWILIO_FROM_NUMBER", ""),
    }
