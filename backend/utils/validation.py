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
    email = str(data.get("email", "")).strip()
    mobile_number = str(data.get("mobileNumber", "")).strip()
    # Backward-compatible support for the previous single-channel form.
    legacy_contact = str(data.get("contact", "")).strip()
    legacy_channel = str(data.get("channel", "")).strip()
    if legacy_contact and not email and not mobile_number:
        if legacy_channel == "Email":
            email = legacy_contact
        elif legacy_channel == "SMS":
            mobile_number = legacy_contact
    if legacy_channel not in {"", "SMS", "Email"}:
        return None, "Choose either SMS or Gmail for My Ticket delivery."
    if legacy_channel == "SMS" and (not mobile_number or email):
        return None, "Enter a mobile number only for SMS delivery."
    if legacy_channel == "Email" and (not email or mobile_number):
        return None, "Enter a Gmail address only for Gmail delivery."
    if email and not legacy_channel:
        legacy_channel = "Email"
    elif mobile_number and not legacy_channel:
        legacy_channel = "SMS"

    if not first_name or not last_name or not sex or not birth_value or not reason:
        return None, "Please complete all required fields."
    if not email and not mobile_number:
        return None, "Provide at least an email address or a mobile number."
    if any(len(name) > 60 for name in (first_name, middle_name, last_name)):
        return None, "Names must be 60 characters or fewer."
    # Allow Unicode letters with spaces, hyphens, and apostrophes (e.g. Anne-Marie, O'Neil).
    # Digits, underscores, and other symbols are not valid in personal names.
    name_pattern = r"[^\W\d_]+(?:[ '-][^\W\d_]+)*"
    if not re.fullmatch(name_pattern, first_name, flags=re.UNICODE):
        return None, "First name must contain letters only (spaces, hyphens, and apostrophes are allowed)."
    if middle_name and not re.fullmatch(name_pattern, middle_name, flags=re.UNICODE):
        return None, "Middle name must contain letters only (spaces, hyphens, and apostrophes are allowed)."
    if not re.fullmatch(name_pattern, last_name, flags=re.UNICODE):
        return None, "Last name must contain letters only (spaces, hyphens, and apostrophes are allowed)."

    if sex not in {"Female", "Male"}:
        return None, "Please select a valid sex."
    if "isPwd" in data and not isinstance(data.get("isPwd"), bool):
        return None, "Please choose a valid PWD classification."
    if "isPregnant" in data and not isinstance(data.get("isPregnant"), bool):
        return None, "Please choose a valid pregnancy classification."

    try:
        date_of_birth = date.fromisoformat(birth_value)
    except ValueError:
        return None, "Please enter a valid date of birth."
    today = today or date.today()
    if date_of_birth > today:
        return None, "Date of birth cannot be in the future."
    if reason not in VALID_REASONS:
        return None, "Please select a valid reason for visit."

    if email and (len(email) > 254 or not re.fullmatch(r"[^\s@]+@gmail\.com", email, flags=re.IGNORECASE)):
        return None, "Please enter a valid Gmail address ending in @gmail.com."
    if mobile_number:
        digits = re.sub(r"\D", "", mobile_number)
        if not 10 <= len(digits) <= 13:
            return None, "Please enter a valid mobile number."

    is_pwd = data.get("isPwd") is True
    is_pregnant = data.get("isPregnant") is True
    channel = legacy_channel or ("Email" if email else "SMS")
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
        "contact": email or mobile_number,
        "email": email or None,
        "mobile_number": mobile_number or None,
    }, None
