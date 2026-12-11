"""Validation and server-side patient priority calculation."""
import re
from datetime import date

VALID_REASONS = {
    "General consultation",
    "Follow-up consultation",
    "Maternal health",
    "Child health",
    "Immunization",
    "Medical certificate",
    "Wound care",
    "Other",
}


def calculate_age(date_of_birth, today=None):
    today = today or date.today()
    return today.year - date_of_birth.year - (
        (today.month, today.day) < (date_of_birth.month, date_of_birth.day)
    )


def calculate_priority(date_of_birth, is_pwd=False, is_pregnant=False, today=None):
    """Return the primary classification label for display."""
    if calculate_age(date_of_birth, today) >= 60:
        return "Senior Citizen"
    if is_pwd:
        return "PWD"
    if is_pregnant:
        return "Pregnant"
    return "Regular Patient"


def calculate_priority_score(date_of_birth, is_pwd=False, is_pregnant=False, today=None):
    """Add two points per applicable priority classification; otherwise one."""
    is_senior = calculate_age(date_of_birth, today) >= 60
    score = 2 * (int(is_senior) + int(bool(is_pwd)) + int(bool(is_pregnant)))
    return score if score else 1


def validate_payload(data, today=None):
    if not isinstance(data, dict):
        return None, "Please submit your registration details."

    first_name = str(data.get("firstName", "")).strip()
    middle_name = str(data.get("middleName", "")).strip()
    last_name = str(data.get("lastName", "")).strip()
    sex = str(data.get("sex", "")).strip()
    birth_value = str(data.get("dateOfBirth", "")).strip()
    reason = str(data.get("reasonForVisit", "")).strip()
    channel = str(data.get("channel", "")).strip()
    contact = str(data.get("contact", "")).strip()

    if not first_name or not last_name or not sex or not birth_value or not contact or not channel or not reason:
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
    today = today or date.today()
    if date_of_birth > today:
        return None, "Date of birth cannot be in the future."
    if reason not in VALID_REASONS:
        return None, "Please select a valid reason for visit."

    if channel == "Email":
        if len(contact) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", contact):
            return None, "Please enter a valid email address."
    elif channel == "SMS":
        digits = re.sub(r"\D", "", contact)
        if not 10 <= len(digits) <= 13:
            return None, "Please enter a valid contact number."
    else:
        return None, "Choose SMS or Email as your notification preference."

    is_pwd = data.get("isPwd") is True
    is_pregnant = data.get("isPregnant") is True
    return {
        "first_name": first_name,
        "middle_name": middle_name or None,
        "last_name": last_name,
        "sex": sex,
        "date_of_birth": date_of_birth.isoformat(),
        "is_pwd": is_pwd,
        "is_pregnant": is_pregnant,
        "priority": calculate_priority(date_of_birth, is_pwd, is_pregnant, today=today),
        "priority_score": calculate_priority_score(date_of_birth, is_pwd, is_pregnant, today=today),
        "reason_for_visit": reason,
        "channel": channel,
        "contact": contact,
    }, None
