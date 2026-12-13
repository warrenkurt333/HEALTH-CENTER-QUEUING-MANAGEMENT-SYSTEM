"""Staff queue management endpoints backed by Supabase and in-memory data structures."""
from flask import Blueprint, current_app, jsonify, request

from backend.services.queue_structures import UndoStack, build_queue_structures
from backend.services.supabase_service import get_supabase_client
from backend.utils.time_utils import clinic_now

staff_bp = Blueprint("staff", __name__)
undo_stack = UndoStack()

ACTIVE_STATUSES = {"Waiting", "Called", "In service"}
ALLOWED_STATUSES = ACTIVE_STATUSES | {"Complete", "Missing"}
STATUS_ALIASES = {"In Queue": "Waiting", "Completed": "Complete"}


def _staff_safe_ticket(ticket):
    return {key: value for key, value in ticket.items() if key not in {"email", "mobile_number", "notification_channel"}}


def _today_records():
    queue_date = clinic_now(current_app.config["CLINIC_TIMEZONE"]).date().isoformat()
    result = (
        get_supabase_client()
        .table("check_ins")
        .select("id,ticket_number,priority,priority_score,status,checked_in_at,reason_for_visit,notification_channel,email,mobile_number")
        .eq("queue_date", queue_date)
        .execute()
    )
    return queue_date, result.data or []


@staff_bp.get("/api/staff/queue")
def get_staff_queue():
    try:
        _queue_date, records = _today_records()
        priority_queue, _tree = build_queue_structures(records)
        waiting_records = priority_queue.to_list()
        waiting_ids = {row["id"] for row in waiting_records}
        other_records = sorted(
            (row for row in records if row["id"] not in waiting_ids),
            key=lambda row: int(row["id"]),
        )
        ordered_records = waiting_records + [
            row for row in other_records
            if row.get("status") in {"Called", "In service"}
        ]
        ordered_records = [_staff_safe_ticket(row) for row in ordered_records]
        return jsonify({
            "queue": ordered_records,
            "total": len(records),
            "waiting_count": sum(1 for row in records if row.get("status") == "Waiting"),
            "service_count": sum(1 for row in records if row.get("status") in {"Called", "In service"}),
            "completed_count": sum(1 for row in records if row.get("status") == "Complete"),
            "missing_count": sum(1 for row in records if row.get("status") == "Missing"),
        })
    except Exception:
        current_app.logger.exception("Staff queue retrieval failed")
        return jsonify({"error": "The staff queue is temporarily unavailable."}), 503


@staff_bp.get("/api/staff/tickets/<ticket_number>")
def search_staff_ticket(ticket_number):
    try:
        _queue_date, records = _today_records()
        _queue, tree = build_queue_structures(records)
        ticket = tree.search(ticket_number.upper())
        if ticket is None:
            return jsonify({"error": "Queue ID was not found for today."}), 404
        return jsonify({"ticket": _staff_safe_ticket(ticket)})
    except Exception:
        current_app.logger.exception("Staff ticket search failed")
        return jsonify({"error": "Ticket search is temporarily unavailable."}), 503


@staff_bp.patch("/api/staff/tickets/<ticket_number>/status")
def update_staff_ticket_status(ticket_number):
    body = request.get_json(silent=True) or {}
    requested_status = str(body.get("status", "")).strip()
    new_status = STATUS_ALIASES.get(requested_status, requested_status)
    if new_status not in ALLOWED_STATUSES:
        return jsonify({"error": "Choose In Queue, Called, In service, Completed, or Missing."}), 400

    try:
        _queue_date, records = _today_records()
        _queue, tree = build_queue_structures(records)
        ticket = tree.search(ticket_number.upper())
        if ticket is None:
            return jsonify({"error": "Queue ID was not found for today."}), 404
        old_status = ticket["status"]
        if old_status == new_status:
            return jsonify({"ticket": _staff_safe_ticket(ticket), "message": "Status is unchanged."})
        (
            get_supabase_client()
            .table("check_ins")
            .update({"status": new_status})
            .eq("id", ticket["id"])
            .execute()
        )
        undo_stack.push({
            "id": ticket["id"],
            "ticket_number": ticket["ticket_number"],
            "old_status": old_status,
            "new_status": new_status,
        })
        ticket["status"] = new_status
        notification = None
        if new_status == "Called" and old_status != "Called":
            from backend.services.notification_service import send_call_notification
            notification = send_call_notification(
                channel=ticket.get("notification_channel"),
                email=ticket.get("email"),
                mobile_number=ticket.get("mobile_number"),
                ticket_number=ticket["ticket_number"],
                config=current_app.config,
            )
        message = "Patient called." if new_status == "Called" else (
            "Service completed. Ticket removed from the active queue."
            if new_status == "Complete" else "Queue status updated."
        )
        return jsonify({"ticket": _staff_safe_ticket(ticket), "message": message, "notification": notification})
    except Exception:
        current_app.logger.exception("Staff ticket status update failed")
        return jsonify({"error": "The status could not be updated."}), 503


@staff_bp.post("/api/staff/undo")
def undo_staff_action():
    action = undo_stack.pop()
    if action is None:
        return jsonify({"error": "There are no recent changes to undo."}), 409
    try:
        (
            get_supabase_client()
            .table("check_ins")
            .update({"status": action["old_status"]})
            .eq("id", action["id"])
            .execute()
        )
        return jsonify({
            "message": "The previous status was restored.",
            "ticket_number": action["ticket_number"],
            "status": action["old_status"],
        })
    except Exception:
        undo_stack.push(action)
        current_app.logger.exception("Staff undo failed")
        return jsonify({"error": "Undo failed. The change remains in the queue."}), 503
