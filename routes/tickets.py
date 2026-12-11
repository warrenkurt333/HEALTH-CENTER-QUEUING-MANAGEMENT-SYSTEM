"""Patient ticket lookup endpoints."""
from flask import Blueprint, current_app, jsonify

from backend.services.supabase_service import get_supabase_client
from backend.utils.time_utils import clinic_now

tickets_bp = Blueprint("tickets", __name__)


@tickets_bp.get("/api/tickets/<ticket_number>")
def get_ticket(ticket_number):
    queue_date = clinic_now(current_app.config["CLINIC_TIMEZONE"]).date().isoformat()

    try:
        client = get_supabase_client()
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
        current_app.logger.exception("Supabase ticket lookup failed")
        return jsonify({"error": "Ticket status is temporarily unavailable."}), 503

    return jsonify({
        "ticket": {
            "ticket_number": ticket["ticket_number"],
            "status": ticket["status"],
            "patients_ahead": patients_ahead,
            "checked_in_at": ticket["checked_in_at"],
        }
    })
