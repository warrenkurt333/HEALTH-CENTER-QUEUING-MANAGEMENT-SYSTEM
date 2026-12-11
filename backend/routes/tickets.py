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
            .select("id,ticket_number,status,checked_in_at,priority_score,priority")
            .eq("ticket_number", ticket_number.upper())
            .eq("queue_date", queue_date)
            .limit(1)
            .execute()
        )
        ticket = result.data[0] if result.data else None
        if ticket is None:
            return jsonify({"error": "Ticket not found for today."}), 404

        active_result = (
            client.table("check_ins")
            .select("id,priority_score,status")
            .eq("queue_date", queue_date)
            .execute()
        )
        patients_ahead = sum(
            1 for row in (active_result.data or [])
            if row.get("status") not in {"Complete", "Completed", "Missing"}
            and int(row.get("id", 0)) < int(ticket["id"])
            and int(row.get("priority_score", 1)) >= int(ticket.get("priority_score", 1))
        )
    except Exception:
        current_app.logger.exception("Supabase ticket lookup failed")
        return jsonify({"error": "Ticket status is temporarily unavailable."}), 503

    return jsonify({
        "ticket": {
            "ticket_number": ticket["ticket_number"],
            "status": ticket["status"],
            "patients_ahead": patients_ahead,
            "checked_in_at": ticket["checked_in_at"],
            "priority": ticket.get("priority"),
            "priority_score": ticket.get("priority_score", 1),
        }
    })
