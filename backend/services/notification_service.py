"""Server-side email/SMS delivery for private patient ticket links."""
import base64
import logging
import smtplib
from email.message import EmailMessage
from urllib.parse import urlencode
from urllib.request import Request, urlopen


logger = logging.getLogger(__name__)


def _log_delivery_failure(channel, error):
    """Log diagnostic metadata only; never log message content or credentials."""
    smtp_code = getattr(error, "smtp_code", None)
    logger.warning(
        "%s notification delivery failed (error_type=%s, smtp_code=%s)",
        channel,
        type(error).__name__,
        smtp_code,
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


def _send_smtp_message(message, config):
    """Send through authenticated SMTP only after upgrading the connection to TLS."""
    required = ("SMTP_HOST", "SMTP_USERNAME", "SMTP_PASSWORD")
    if not all(config.get(key) for key in required):
        return False
    if not config.get("SMTP_USE_TLS", True):
        raise RuntimeError("SMTP TLS is required; refusing an unencrypted login.")

    with smtplib.SMTP(config["SMTP_HOST"], config.get("SMTP_PORT", 587), timeout=15) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()
        smtp.login(config["SMTP_USERNAME"], config["SMTP_PASSWORD"])
        smtp.send_message(message)
    return True


def _send_email(to_email, ticket_number, ticket_url, config):
    if not config.get("SMTP_FROM_EMAIL"):
        return False
    message = EmailMessage()
    message["Subject"] = f"Your Health Center ticket {ticket_number}"
    message["From"] = config["SMTP_FROM_EMAIL"]
    message["To"] = to_email
    message.set_content(
        f"Your walk-in ticket is {ticket_number}.\n"
        "Use this private link to view your ticket and queue status:\n"
        f"{ticket_url}\n\n"
        "Do not share this private link with anyone."
    )
    return _send_smtp_message(message, config)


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
            req = Request(
                f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                data=data,
                headers={"Authorization": f"Basic {credentials}", "Content-Type": "application/x-www-form-urlencoded"},
                method="POST",
            )
            with urlopen(req, timeout=15) as response:
                return "sent" if 200 <= response.status < 300 else "failed"
        except Exception as error:
            _log_delivery_failure("SMS call", error)
            return "failed"
    if channel == "Email" and email:
        if not config.get("SMTP_FROM_EMAIL"):
            return "not_configured"
        try:
            message = EmailMessage()
            message["Subject"] = f"Your turn: Health Center queue {ticket_number}"
            message["From"] = config["SMTP_FROM_EMAIL"]
            message["To"] = email
            message.set_content(
                f"Your Health Center queue number {ticket_number} is now being called. "
                "Please proceed to the designated area."
            )
            return "sent" if _send_smtp_message(message, config) else "not_configured"
        except Exception as error:
            _log_delivery_failure("Gmail call", error)
            return "failed"
    return "not_available"
