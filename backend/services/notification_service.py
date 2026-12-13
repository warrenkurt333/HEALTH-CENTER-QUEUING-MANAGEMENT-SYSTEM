"""Server-side email/SMS delivery for private patient ticket links."""
import base64
import json
import logging
from email.message import EmailMessage
from urllib.parse import urlencode
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)


def _log_delivery_failure(channel, error):
    """Log diagnostic metadata only; never log message content or credentials."""
    status_code = getattr(error, "code", None)
    logger.warning(
        "%s notification delivery failed (error_type=%s, http_status=%s)",
        channel, type(error).__name__, status_code,
    )


def _to_e164_ph(number):
    digits = "".join(ch for ch in number if ch.isdigit())
    if digits.startswith("0") and len(digits) == 11:
        return "+63" + digits[1:]
    if digits.startswith("63") and len(digits) == 12:
        return "+" + digits
    if number.startswith("+"):
        return number
    raise ValueError("Use a valid Philippine mobile number.")


def _gmail_configured(config):
    return all(config.get(key) for key in (
        "GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET",
        "GMAIL_REFRESH_TOKEN", "GMAIL_SENDER_EMAIL",
    ))


def _send_gmail_api_message(message, config):
    """Refresh an OAuth access token and send a MIME message using Gmail API."""
    if not _gmail_configured(config):
        return False

    token_request = Request(
        "https://oauth2.googleapis.com/token",
        data=urlencode({
            "client_id": config["GMAIL_CLIENT_ID"],
            "client_secret": config["GMAIL_CLIENT_SECRET"],
            "refresh_token": config["GMAIL_REFRESH_TOKEN"],
            "grant_type": "refresh_token",
        }).encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urlopen(token_request, timeout=20) as response:
        token_data = json.loads(response.read().decode("utf-8"))

    access_token = token_data.get("access_token")
    if not access_token:
        raise RuntimeError("Google OAuth response did not include an access token.")

    raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii").rstrip("=")
    gmail_request = Request(
        "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
        data=json.dumps({"raw": raw_message}).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urlopen(gmail_request, timeout=20) as response:
        return 200 <= response.status < 300


def _send_email(to_email, ticket_number, ticket_url, config):
    if not _gmail_configured(config):
        return False
    message = EmailMessage()
    message["Subject"] = f"Your Health Center ticket {ticket_number}"
    message["From"] = config["GMAIL_SENDER_EMAIL"]
    message["To"] = to_email
    message.set_content(
        f"Your walk-in ticket is {ticket_number}.\n"
        "Use this private link to view your ticket and queue status:\n"
        f"{ticket_url}\n\n"
        "Do not share this private link with anyone."
    )
    return _send_gmail_api_message(message, config)


def _send_sms(number, ticket_number, ticket_url, config):
    sid = config.get("TWILIO_ACCOUNT_SID")
    token = config.get("TWILIO_AUTH_TOKEN")
    sender = config.get("TWILIO_FROM_NUMBER")
    if not all((sid, token, sender)):
        return False
    destination = _to_e164_ph(number)
    data = urlencode({
        "To": destination,
        "From": sender,
        "Body": f"Health Center ticket {ticket_number}. View your private ticket: {ticket_url}",
    }).encode()
    credentials = base64.b64encode(f"{sid}:{token}".encode()).decode()
    request = Request(
        f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
        data=data,
        headers={"Authorization": f"Basic {credentials}", "Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urlopen(request, timeout=15) as response:
        return 200 <= response.status < 300


def send_ticket_notifications(email, mobile_number, ticket_number, ticket_url, config):
    """Attempt delivery only through the contact methods the patient provided."""
    result = {"email": "not_provided", "sms": "not_provided"}
    if email:
        try:
            result["email"] = "sent" if _send_email(email, ticket_number, ticket_url, config) else "not_configured"
        except Exception as error:
            _log_delivery_failure("Gmail ticket", error)
            result["email"] = "failed"
    if mobile_number:
        try:
            result["sms"] = "sent" if _send_sms(mobile_number, ticket_number, ticket_url, config) else "not_configured"
        except Exception as error:
            _log_delivery_failure("SMS ticket", error)
            result["sms"] = "failed"
    return result


def send_call_notification(channel, email, mobile_number, ticket_number, config):
    """Notify the patient through the single channel selected at check-in."""
    if channel == "SMS" and mobile_number:
        try:
            sid = config.get("TWILIO_ACCOUNT_SID")
            token = config.get("TWILIO_AUTH_TOKEN")
            sender = config.get("TWILIO_FROM_NUMBER")
            if not all((sid, token, sender)):
                return "not_configured"
            destination = _to_e164_ph(mobile_number)
            data = urlencode({
                "To": destination,
                "From": sender,
                "Body": f"Health Center: Queue {ticket_number} is now being called. Please proceed to the designated area.",
            }).encode()
            credentials = base64.b64encode(f"{sid}:{token}".encode()).decode()
            request = Request(
                f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                data=data,
                headers={"Authorization": f"Basic {credentials}", "Content-Type": "application/x-www-form-urlencoded"},
                method="POST",
            )
            with urlopen(request, timeout=15) as response:
                return "sent" if 200 <= response.status < 300 else "failed"
        except Exception as error:
            _log_delivery_failure("SMS call", error)
            return "failed"

    if channel == "Email" and email:
        if not _gmail_configured(config):
            return "not_configured"
        try:
            message = EmailMessage()
            message["Subject"] = f"Your turn: Health Center queue {ticket_number}"
            message["From"] = config["GMAIL_SENDER_EMAIL"]
            message["To"] = email
            message.set_content(
                f"Your Health Center queue number {ticket_number} is now being called. "
                "Please proceed to the designated area."
            )
            return "sent" if _send_gmail_api_message(message, config) else "not_configured"
        except Exception as error:
            _log_delivery_failure("Gmail call", error)
            return "failed"
    return "not_available"
