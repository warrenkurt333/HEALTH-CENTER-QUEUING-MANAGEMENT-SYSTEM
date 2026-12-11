import io
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import qrcode
from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_file, send_from_directory

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def clinic_now():
    timezone = ZoneInfo(os.getenv("CLINIC_TIMEZONE", "Asia/Manila"))
    return datetime.now(timezone)


def get_db(db_path):
    connection = sqlite3.connect(db_path, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def init_db(db_path):
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with get_db(db_path) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS check_ins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_number TEXT NOT NULL UNIQUE,
                queue_date TEXT NOT NULL,
                first_name TEXT NOT NULL,
                last_name TEXT NOT NULL,
                notification_channel TEXT NOT NULL,
                contact TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Waiting',
                checked_in_at TEXT NOT NULL
            )
        """)
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_check_ins_queue_date ON check_ins(queue_date, id)"
        )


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
        DATABASE=os.getenv("DATABASE_PATH", str(BASE_DIR / "instance" / "health_center.sqlite3")),
        PUBLIC_BASE_URL=os.getenv("PUBLIC_BASE_URL", "").rstrip("/"),
        MAX_CONTENT_LENGTH=16 * 1024,
        JSON_SORT_KEYS=False,
    )
    if test_config:
        app.config.update(test_config)

    init_db(app.config["DATABASE"])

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
        target_url = f"{base_url}/?mode=qr"
        image = qrcode.make(target_url)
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
        queue_date = now.date().isoformat()
        checked_in_at = now.isoformat(timespec="seconds")

        # BEGIN IMMEDIATE serializes ticket allocation so concurrent check-ins
        # cannot receive the same daily ticket number.
        connection = get_db(app.config["DATABASE"])
        try:
            connection.execute("BEGIN IMMEDIATE")
            count = connection.execute(
                "SELECT COUNT(*) AS total FROM check_ins WHERE queue_date = ?",
                (queue_date,),
            ).fetchone()["total"]
            ticket_number = f"C-{count + 1:03d}"
            cursor = connection.execute(
                """
                INSERT INTO check_ins
                    (ticket_number, queue_date, first_name, last_name,
                     notification_channel, contact, status, checked_in_at)
                VALUES (?, ?, ?, ?, ?, ?, 'Waiting', ?)
                """,
                (
                    ticket_number, queue_date, payload["first_name"],
                    payload["last_name"], payload["channel"],
                    payload["contact"], checked_in_at,
                ),
            )
            patients_ahead = count
            connection.commit()
        except sqlite3.Error:
            connection.rollback()
            app.logger.exception("Patient kiosk registration failed")
            return jsonify({"error": "We couldn't complete check-in. Please try again or visit reception."}), 500
        finally:
            connection.close()

        return jsonify({
            "message": "Check-in successful.",
            "ticket": {
                "ticket_number": ticket_number,
                "status": "Waiting",
                "patients_ahead": patients_ahead,
                "checked_in_at": checked_in_at,
                "notification_channel": payload["channel"],
            },
        }), 201

    @app.get("/api/tickets/<ticket_number>")
    def get_ticket(ticket_number):
        now = clinic_now()
        with get_db(app.config["DATABASE"]) as connection:
            ticket = connection.execute(
                """
                SELECT ticket_number, status, checked_in_at
                FROM check_ins
                WHERE ticket_number = ? AND queue_date = ?
                """,
                (ticket_number.upper(), now.date().isoformat()),
            ).fetchone()
            if ticket is None:
                return jsonify({"error": "Ticket not found for today."}), 404
            ahead = connection.execute(
                """
                SELECT COUNT(*) AS total FROM check_ins
                WHERE queue_date = ? AND id < (
                    SELECT id FROM check_ins WHERE ticket_number = ? AND queue_date = ?
                ) AND status = 'Waiting'
                """,
                (now.date().isoformat(), ticket_number.upper(), now.date().isoformat()),
            ).fetchone()["total"]

        return jsonify({
            "ticket": {
                "ticket_number": ticket["ticket_number"],
                "status": ticket["status"],
                "patients_ahead": ahead,
                "checked_in_at": ticket["checked_in_at"],
            }
        })

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
