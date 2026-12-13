"""Patient registration endpoints."""
from datetime import date
import hashlib
import secrets

from flask import Blueprint, current_app, jsonify, request

from backend.services.supabase_service import get_supabase_client
from backend.services.notification_service import send_ticket_notifications
from backend.utils.time_utils import clinic_now
from backend.utils.validation import calculate_priority, calculate_priority_score, validate_payload

checkins_bp = Blueprint("checkins", __name__)


@checkins_bp.post("/api/check-ins")
def register_patient():
    now = clinic_now(current_app.config["CLINIC_TIMEZONE"])
    payload, error = validate_payload(request.get_json(silent=True), today=now.date())
    if error:
        return jsonify({"error": error}), 400
    birth_date = date.fromisoformat(payload["date_of_birth"])
    payload["priority"] = calculate_priority(
        birth_date, payload["is_pwd"], payload["is_pregnant"], today=now.date()
    )
    payload["priority_score"] = calculate_priority_score(
        birth_date, payload["is_pwd"], payload["is_pregnant"], today=now.date()
    )
    ticket_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(ticket_token.encode("utf-8")).hexdigest()
    try:
        client = get_supabase_client()
        queue_state_result = client.table("queue_control").select("is_open,cycle_number").eq("id", True).limit(1).execute()
        queue_state = queue_state_result.data[0] if queue_state_result.data else {"is_open": True, "cycle_number": 1}
        if not queue_state.get("is_open", True):
            return jsonify({"error": "The health center queue is currently closed. Please check with reception."}), 409
        current_cycle = int(queue_state.get("cycle_number", 1))
        result = client.rpc("register_patient", {
            "p_first_name": payload["first_name"],
            "p_middle_name": payload["middle_name"],
            "p_last_name": payload["last_name"],
            "p_sex": payload["sex"],
            "p_date_of_birth": payload["date_of_birth"],
            "p_is_pwd": payload["is_pwd"],
            "p_is_pregnant": payload["is_pregnant"],
            "p_priority": payload["priority"],
            "p_reason_for_visit": payload["reason_for_visit"],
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
        # The RPC creates the row. Stamp the cycle from queue_control here as
        # well so records remain visible even if an older deployed RPC still
        # inserts with the table's default queue_cycle value.
        client.table("check_ins").update({
            "email": payload["email"],
            "mobile_number": payload["mobile_number"],
            "ticket_token_hash": token_hash,
            "queue_cycle": current_cycle,
        }).eq("ticket_number", ticket["ticket_number"]).eq("queue_date", now.date().isoformat()).execute()
    except Exception as exc:
        if "QUEUE_CAPACITY_REACHED" in str(exc):
            return jsonify({
                "error": "The queue has reached its limit of 200 patients. Please approach reception for assistance."
            }), 409
        current_app.logger.exception("Supabase patient registration failed")
        return jsonify({
            "error": "We couldn't complete check-in. Please try again or visit reception."
        }), 503

    ticket_url = f"{current_app.config['PUBLIC_BASE_URL']}/#ticket={ticket_token}"
    delivery = send_ticket_notifications(
        email=payload["email"], mobile_number=payload["mobile_number"],
        ticket_number=ticket["ticket_number"], ticket_url=ticket_url,
        config=current_app.config,
    )

    response = jsonify({
        "message": "Check-in successful.",
        "ticket": {
            "ticket_number": ticket["ticket_number"],
            "status": ticket.get("status", "Waiting"),
            "patients_ahead": ticket.get("patients_ahead", 0),
            "checked_in_at": ticket.get("checked_in_at", now.isoformat(timespec="seconds")),
            "notification_channel": payload["channel"],
            "priority": ticket.get("priority", payload["priority"]),
            "priority_score": ticket.get("priority_score", payload["priority_score"]),
            "reason_for_visit": payload["reason_for_visit"],
            "ticket_url": ticket_url,
            "delivery": delivery,
        },
    })
    response.headers["Cache-Control"] = "no-store"
    return response, 201
