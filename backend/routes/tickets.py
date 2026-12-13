"""Patient ticket lookup endpoints."""
import hashlib

from flask import Blueprint, current_app, jsonify, request

from backend.services.supabase_service import get_supabase_client
from backend.services.queue_structures import build_queue_structures
from backend.utils.time_utils import clinic_now

tickets_bp = Blueprint("tickets", __name__)


@tickets_bp.post("/api/tickets")
def get_ticket():
    token = str((request.get_json(silent=True) or {}).get("token", "")).strip()
    if len(token) < 40:
        return jsonify({"error": "A valid private ticket link is required."}), 404
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    queue_date = clinic_now(current_app.config["CLINIC_TIMEZONE"]).date().isoformat()

    try:
        client = get_supabase_client()
        result = (
            client.table("check_ins")
            .select("id,ticket_number,queue_cycle,archived_at,first_name,middle_name,last_name,status,checked_in_at,priority_score,priority")
            .eq("ticket_token_hash", token_hash)
            .eq("queue_date", queue_date)
            .limit(1)
            .execute()
        )
        ticket = result.data[0] if result.data else None
        if ticket is None:
            return jsonify({"error": "Ticket not found for today."}), 404

        active_result = (
            client.table("check_ins")
            .select("id,priority_score,status,archived_at")
            .eq("queue_date", queue_date)
            .eq("queue_cycle", int(ticket.get("queue_cycle", 1)))
            .execute()
        )
        patients_ahead = sum(
            1 for row in (active_result.data or [])
            if not row.get("archived_at")
            and row.get("status") in {"Waiting", "Called", "In service"}
            and (
                int(row.get("priority_score", 1)) > int(ticket.get("priority_score", 1))
                or (
                    int(row.get("priority_score", 1)) == int(ticket.get("priority_score", 1))
                    and int(row.get("id", 0)) < int(ticket["id"])
                )
            )
        )
    except Exception:
        current_app.logger.exception("Supabase ticket lookup failed")
        return jsonify({"error": "Ticket status is temporarily unavailable."}), 503

    response = jsonify({
        "ticket": {
            "ticket_number": ticket["ticket_number"],
            "patient_name": " ".join(part for part in [ticket.get("first_name"), ticket.get("middle_name"), ticket.get("last_name")] if part),
            "status": "Queue closed" if ticket.get("archived_at") else ticket["status"],
            "patients_ahead": patients_ahead,
            "checked_in_at": ticket["checked_in_at"],
            "priority": ticket.get("priority"),
            "priority_score": ticket.get("priority_score", 1),
        }
    })
    response.headers["Cache-Control"] = "no-store"
    return response



@tickets_bp.get("/api/public/queue")
def get_public_queue():
    """Return only queue IDs and statuses for public mobile/TV displays."""
    queue_date = clinic_now(current_app.config["CLINIC_TIMEZONE"]).date().isoformat()
    try:
        client = get_supabase_client()
        state_result = client.table("queue_control").select("is_open,cycle_number").eq("id", True).limit(1).execute()
        state = state_result.data[0] if state_result.data else {"is_open": True, "cycle_number": 1}
        if not state.get("is_open", True):
            return jsonify({"now_serving": [], "up_next": [], "waiting_count": 0,
                            "queue_open": False,
                            "updated_at": clinic_now(current_app.config["CLINIC_TIMEZONE"]).isoformat(timespec="seconds")})
        result = (
            client
            .table("check_ins")
            .select("id,ticket_number,priority_score,status,checked_in_at,archived_at")
            .eq("queue_date", queue_date)
            .eq("queue_cycle", int(state.get("cycle_number", 1)))
            .execute()
        )
        records = [row for row in (result.data or []) if not row.get("archived_at")]
        waiting_queue, _tree = build_queue_structures(records)
        waiting = waiting_queue.to_list()
        serving = sorted(
            (row for row in records if row.get("status") in {"Called", "In service"}),
            key=lambda row: int(row.get("id", 0)),
        )
        return jsonify({
            "now_serving": [
                {"ticket_number": row["ticket_number"], "status": row["status"]}
                for row in serving[-1:]
            ],
            "up_next": [
                {"ticket_number": row["ticket_number"], "status": "Waiting"}
                for row in waiting[:5]
            ],
            "waiting_count": len(waiting),
            "queue_open": True,
            "updated_at": clinic_now(current_app.config["CLINIC_TIMEZONE"]).isoformat(timespec="seconds"),
        })
    except Exception:
        current_app.logger.exception("Public queue retrieval failed")
        return jsonify({"error": "The live queue is temporarily unavailable."}), 503
