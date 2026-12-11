"""Clinic timezone helpers."""
from datetime import datetime
from zoneinfo import ZoneInfo


def clinic_now(timezone_name="Asia/Manila"):
    return datetime.now(ZoneInfo(timezone_name))
