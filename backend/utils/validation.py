"""Validation for patient check-in payloads."""
import re
from datetime import date


def calculate_senior_status(date_of_birth, today=None):
    """Determine senior-citizen status using age 60 as of the clinic date."""
    today = today or date.today()
    age = today.year - date_of_birth.year - (
        (today.month, today.day) < (date_of_birth.month, date_of_birth.day)
    )
    return age >= 60


def validate_payload(data):
    if not isinstance(data, dict):
        return None, "Please submit your registration details."

    first_name = str(data.get("firstName", "")).strip()
    middle_name = str(data.get("middleName", "")).strip()
    last_name = str(data.get("lastName", "")).strip()
    sex = str(data.get("sex", "")).strip()
    birth_value = str(data.get("dateOfBirth", "")).strip()
    channel = str(data.get("channel", "")).strip()
    contact = str(data.get("contact", "")).strip()

    if not first_name or not last_name or not sex or not birth_value or not contact or not channel:
        return None, "Please complete all required fields."
    if any(len(name) > 60 for name in (first_name, middle_name, last_name)):
        return None, "Names must be 60 characters or fewer."
    name_pattern = r"[\w .'-]+"
    if not re.fullmatch(name_pattern, first_name, flags=re.UNICODE):
        return None, "Please enter a valid first name."
    if middle_name and not re.fullmatch(name_pattern, middle_name, flags=re.UNICODE):
        return None, "Please enter a valid middle name."
    if not re.fullmatch(name_pattern, last_name, flags=re.UNICODE):
        return None, "Please enter a valid last name."
    if sex not in {"Female", "Male"}:
        return None, "Please select a valid sex."

    try:
        date_of_birth = date.fromisoformat(birth_value)
    except ValueError:
        return None, "Please enter a valid date of birth."
    if date_of_birth > date.today():
        return None, "Date of birth cannot be in the future."

    if channel == "Email":
        if len(contact) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", contact):
            return None, "Please enter a valid email address."
    elif channel == "SMS":
        digits = re.sub(r"\D", "", contact)
        if not 10 <= len(digits) <= 13:
            return None, "Please enter a valid contact number."
    else:
        return None, "Choose SMS or Email as your notification preference."

    return {
        "first_name": first_name,
        "middle_name": middle_name or None,
        "last_name": last_name,
        "sex": sex,
        "date_of_birth": date_of_birth.isoformat(),
        "is_senior": calculate_senior_status(date_of_birth),
        "is_pwd": bool(data.get("isPwd", False)),
        "is_pregnant": bool(data.get("isPregnant", False)),
        "is_regular_patient": bool(data.get("isRegularPatient", False)),
        "channel": channel,
        "contact": contact,
    }, None
