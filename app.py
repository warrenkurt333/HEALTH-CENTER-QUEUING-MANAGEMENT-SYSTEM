import io
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import qrcode
from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_file, send_from_directory
from supabase import create_client

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def clinic_now():
    return datetime.now(ZoneInfo(os.getenv("CLINIC_TIMEZONE", "Asia/Manila")))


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


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        PUBLIC_BASE_URL=os.getenv("PUBLIC_BASE_URL", "").rstrip("/"),
        SUPABASE_URL=os.getenv("SUPABASE_URL", ""),
        SUPABASE_SECRET_KEY=os.getenv("SUPABASE_SECRET_KEY", ""),
        SUPABASE_CLIENT=None,
        MAX_CONTENT_LENGTH=16 * 1024,
        JSON_SORT_KEYS=False,
    )
    if test_config:
        app.config.update(test_config)

    def get_supabase():
        client = app.config.get("SUPABASE_CLIENT")
        if client is not None:
            return client
        url = app.config["SUPABASE_URL"]
        key = app.config["SUPABASE_SECRET_KEY"]
        if not url or not key:
            raise RuntimeError("Supabase credentials are not configured.")
        return create_client(url, key)

    @app.get("/")
    def home():
        return send_from_directory(BASE_DIR, "index.html")

    @app.get("/styles.css")
    def styles():
        return send_from_directory(BASE_DIR, "styles.css")

    @app.get("/app.js")
    def frontend_script():
        return send_from_directory(BASE_DIR, "app.js")

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok", "service": "patient-kiosk"})

    @app.get("/api/kiosk/qr")
    def kiosk_qr():
        base_url = app.config["PUBLIC_BASE_URL"] or request.host_url.rstrip("/")
        image = qrcode.make(f"{base_url}/?mode=qr")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        buffer.seek(0)
        response = send_file(buffer, mimetype="image/png", max_age=300)
        response.headers["Cache-Control"] = "public, max-age=300"
        return response

    @app.post("/api/check-ins")
    def register_patient():
        payload, error = validate_payload(request.get_json(silent=True))
        if error:
            return jsonify({"error": error}), 400

        now = clinic_now()
        try:
            result = get_supabase().rpc("register_patient", {
                "p_first_name": payload["first_name"],
                "p_last_name": payload["last_name"],
                "p_notification_channel": payload["channel"],
                "p_contact": payload["contact"],
                "p_queue_date": now.date().isoformat(),
                "p_checked_in_at": now.isoformat(timespec="seconds"),
            }).execute()
            ticket = result.data
            if isinstance(ticket, list):
                ticket = ticket[0] if ticket else None
            if not isinstance(ticket, dict) or not ticket.get("ticket_number"):
                raise RuntimeError("Supabase returned no ticket.")
        except Exception:
            app.logger.exception("Supabase patient registration failed")
            return jsonify({"error": "We couldn't complete check-in. Please try again or visit reception."}), 503

        return jsonify({
            "message": "Check-in successful.",
            "ticket": {
                "ticket_number": ticket["ticket_number"],
                "status": ticket.get("status", "Waiting"),
                "patients_ahead": ticket.get("patients_ahead", 0),
                "checked_in_at": ticket.get("checked_in_at", now.isoformat(timespec="seconds")),
                "notification_channel": payload["channel"],
            },
        }), 201

    @app.get("/api/tickets/<ticket_number>")
    def get_ticket(ticket_number):
        queue_date = clinic_now().date().isoformat()
        try:
            client = get_supabase()
            result = (
                client.table("check_ins")
                .select("id,ticket_number,status,checked_in_at")
                .eq("ticket_number", ticket_number.upper())
                .eq("queue_date", queue_date)
                .limit(1)
                .execute()
            )
            ticket = result.data[0] if result.data else None
            if ticket is None:
                return jsonify({"error": "Ticket not found for today."}), 404

            ahead_result = (
                client.table("check_ins")
                .select("id", count="exact")
                .eq("queue_date", queue_date)
                .lt("id", ticket["id"])
                .eq("status", "Waiting")
                .execute()
            )
            patients_ahead = ahead_result.count or 0
        except Exception:
            app.logger.exception("Supabase ticket lookup failed")
            return jsonify({"error": "Ticket status is temporarily unavailable."}), 503

        return jsonify({"ticket": {
            "ticket_number": ticket["ticket_number"],
            "status": ticket["status"],
            "patients_ahead": patients_ahead,
            "checked_in_at": ticket["checked_in_at"],
        }})

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
