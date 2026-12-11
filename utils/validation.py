"""Validation for patient check-in payloads."""
import re


def validate_payload(data):
    if not isinstance(data, dict):
        return None, "Please submit your registration details."

    first_name = str(data.get("firstName", "")).strip()
    last_name = str(data.get("lastName", "")).strip()
    channel = str(data.get("channel", "")).strip()
    contact = str(data.get("contact", "")).strip()

    if not first_name or not last_name or not contact or not channel:
        return None, "Please complete all required fields."
    if len(first_name) > 60 or len(last_name) > 60:
        return None, "Names must be 60 characters or fewer."
    if not re.fullmatch(r"[\w .'-]+", first_name, flags=re.UNICODE):
        return None, "Please enter a valid first name."
    if not re.fullmatch(r"[\w .'-]+", last_name, flags=re.UNICODE):
        return None, "Please enter a valid last name."

    if channel == "Email":
        if len(contact) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", contact):
            return None, "Please enter a valid email address."
    elif channel == "SMS":
        digits = re.sub(r"\D", "", contact)
        if not 10 <= len(digits) <= 13:
            return None, "Please enter a valid mobile number."
    else:
        return None, "Choose SMS or Email as your notification preference."

    return {
        "first_name": first_name,
        "last_name": last_name,
        "channel": channel,
        "contact": contact,
    }, None
