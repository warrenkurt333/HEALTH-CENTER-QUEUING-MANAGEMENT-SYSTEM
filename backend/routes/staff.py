"""Staff queue management endpoints backed by Supabase and in-memory data structures."""
import hmac

from flask import Blueprint, current_app, jsonify, request, session

from backend.services.queue_structures import UndoStack, build_queue_structures
from backend.services.supabase_service import get_supabase_client
from backend.utils.time_utils import clinic_now

staff_bp = Blueprint("staff", __name__)
undo_stack = UndoStack()

ACTIVE_STATUSES = {"Waiting", "Called", "In service"}
ALLOWED_STATUSES = ACTIVE_STATUSES | {"Complete", "Missing"}
STATUS_ALIASES = {"In Queue": "Waiting", "Completed": "Complete"}


@staff_bp.before_request
def require_staff_login():
    public_endpoints = {"staff.staff_login", "staff.staff_session", "staff.staff_logout"}
    if request.endpoint in public_endpoints:
        return None
    if not session.get("staff_authenticated"):
        return jsonify({"error": "Please log in with a staff account to continue."}), 401
    return None


@staff_bp.get("/api/staff/session")
def staff_session():
    username_configured = bool(current_app.config.get("STAFF_USERNAME", "").strip())
    password_configured = bool(current_app.config.get("STAFF_PASSWORD", "").strip())
    return jsonify({
        "authenticated": bool(session.get("staff_authenticated")),
        "staff_username_configured": username_configured,
        "staff_password_configured": password_configured,
        "login_configured": username_configured and password_configured,
    })


@staff_bp.post("/api/staff/login")
def staff_login():
    configured_username = current_app.config.get("STAFF_USERNAME", "")
    configured_password = current_app.config.get("STAFF_PASSWORD", "")
    if not configured_username or not configured_password:
        return jsonify({"error": "Staff login is not configured. Ask the system administrator."}), 503

    body = request.get_json(silent=True) or {}
    username = str(body.get("username", ""))
    password = str(body.get("password", ""))
    username_ok = hmac.compare_digest(username.encode("utf-8"), configured_username.encode("utf-8"))
    password_ok = hmac.compare_digest(password.encode("utf-8"), configured_password.encode("utf-8"))
    if not username_ok or not password_ok:
        return jsonify({"error": "Incorrect username or password."}), 401

    session.clear()
    session["staff_authenticated"] = True
    session.permanent = False
    return jsonify({"authenticated": True, "message": "Login successful."})


@staff_bp.post("/api/staff/logout")
def staff_logout():
    session.clear()
    return jsonify({"authenticated": False, "message": "You have been logged out."})


def _staff_safe_ticket(ticket):
    allowed = ("id", "ticket_number", "priority", "priority_score", "status", "checked_in_at")
    return {key: ticket[key] for key in allowed if key in ticket}


def _queue_state(client=None):
    client = client or get_supabase_client()
    result = client.table("queue_control").select("is_open,cycle_number").eq("id", True).limit(1).execute()
    state = result.data[0] if result.data else {"is_open": True, "cycle_number": 1}
    return {"is_open": bool(state.get("is_open", True)), "cycle_number": int(state.get("cycle_number", 1))}


def _today_records():
    queue_date = clinic_now(current_app.config["CLINIC_TIMEZONE"]).date().isoformat()
    client = get_supabase_client()
    state = _queue_state(client)
    # Scope by cycle, not date: a ticket registered before midnight must remain
    # visible until this cycle closes and its records are deleted.
    result = (
        client.table("check_ins")
        .select("id,ticket_number,queue_date,queue_cycle,first_name,middle_name,last_name,sex,date_of_birth,is_senior,is_pwd,is_pregnant,priority,priority_score,status,checked_in_at,reason_for_visit,notification_channel,contact,email,mobile_number,archived_at")
        .eq("queue_cycle", state["cycle_number"])
        .execute()
    )
    records = []
    for row in (result.data or []):
        if row.get("archived_at"):
            continue
        row["status"] = STATUS_ALIASES.get(row.get("status"), row.get("status"))
        records.append(row)
    return queue_date, records


def _call_next_waiting(records):
    """Automatically call the highest-priority waiting patient when nobody is being served."""
    if any(row.get("status") in {"Called", "In service"} for row in records):
        return None
    priority_queue, _tree = build_queue_structures(records)
    ordered = priority_queue.to_list()
    next_ticket = ordered[0] if ordered else None
    if next_ticket is None:
        return None
    updated = (
        get_supabase_client()
        .table("check_ins")
        .update({"status": "Called"})
        .eq("id", next_ticket["id"])
        .eq("status", "Waiting")
        .select("id")
        .execute()
    )
    if not updated.data:
        return None
    next_ticket["status"] = "Called"
    from backend.services.notification_service import send_call_notification
    notification = send_call_notification(
        channel=next_ticket.get("notification_channel"),
        email=next_ticket.get("email"),
        mobile_number=next_ticket.get("mobile_number"),
        ticket_number=next_ticket["ticket_number"],
        config=current_app.config,
    )
    return {"ticket_number": next_ticket["ticket_number"], "notification": notification}


@staff_bp.get("/api/staff/queue")
def get_staff_queue():
    try:
        state = _queue_state()
        _queue_date, records = _today_records()
        if state["is_open"]:
            _call_next_waiting(records)
        _queue_date, records = _today_records()
        active_records = [
            {**row, "status": "Waiting"}
            for row in records if row.get("status") in ACTIVE_STATUSES
        ]
        priority_queue, _tree = build_queue_structures(active_records)
        ordered_records = [
            next(row for row in records if row["id"] == queued["id"])
            for queued in priority_queue.to_list()
        ]
        # Keep Missing records visible in the staff list, but place them after
        # patients who are still active in the service queue. They are never
        # inserted into the priority queue or automatically called again.
        missing_records = sorted(
            (row for row in records if row.get("status") == "Missing"),
            key=lambda row: int(row.get("id", 0)),
        )
        ordered_records.extend(missing_records)
        ordered_records = [_staff_safe_ticket(row) for row in ordered_records]
        return jsonify({
            "queue": ordered_records,
            "total": len(records),
            "waiting_count": sum(1 for row in records if row.get("status") == "Waiting"),
            "service_count": sum(1 for row in records if row.get("status") in {"Called", "In service"}),
            "completed_count": sum(1 for row in records if row.get("status") == "Complete"),
            "missing_count": sum(1 for row in records if row.get("status") == "Missing"),
            "queue_open": state["is_open"],
            "queue_cycle": state["cycle_number"],
            "max_capacity": current_app.config["MAX_QUEUE_CAPACITY"],
        })
    except Exception:
        current_app.logger.exception("Staff queue retrieval failed")
        return jsonify({"error": "The staff queue is temporarily unavailable."}), 503


@staff_bp.post("/api/staff/queue/close")
def close_staff_queue():
    try:
        client = get_supabase_client()
        state = _queue_state(client)
        if not state["is_open"]:
            return jsonify({"error": "The queue is already closed."}), 409
        queue_date = clinic_now(current_app.config["CLINIC_TIMEZONE"]).date().isoformat()
        closed_at = clinic_now(current_app.config["CLINIC_TIMEZONE"]).isoformat(timespec="seconds")
        closed = client.rpc("close_queue_cycle", {"p_queue_date": queue_date, "p_closed_at": closed_at}).execute()
        result = closed.data if isinstance(closed.data, dict) else {}
        deleted_records = result.get("deleted_records") or []
        globals()["undo_stack"] = UndoStack()
        if deleted_records:
            undo_stack.push({"action_type": "restore_queue", "records": deleted_records})
        return jsonify({
            "queue_open": False,
            "deleted_count": len(deleted_records),
            "message": "Queue closed. Patient records were deleted from the database.",
            "undo_available": bool(deleted_records),
        })
    except Exception:
        current_app.logger.exception("Queue close failed")
        return jsonify({"error": "The queue could not be closed."}), 503


@staff_bp.post("/api/staff/queue/open")
def open_staff_queue():
    try:
        client = get_supabase_client()
        state = _queue_state(client)
        if state["is_open"]:
            return jsonify({"error": "The queue is already open."}), 409
        opened = client.rpc("open_queue_cycle", {}).execute()
        result = opened.data
        if isinstance(result, list):
            result = result[0] if result else {}
        cycle = int((result or {}).get("cycle_number", state["cycle_number"] + 1))
        globals()["undo_stack"] = UndoStack()
        return jsonify({"queue_open": True, "queue_cycle": cycle, "message": "Queue opened. New tickets will start at C-001."})
    except Exception:
        current_app.logger.exception("Queue open failed")
        return jsonify({"error": "The queue could not be opened."}), 503


@staff_bp.get("/api/staff/tickets/<ticket_number>/details")
def get_staff_ticket_details(ticket_number):
    try:
        _queue_date, records = _today_records()
        _queue, tree = build_queue_structures(records)
        ticket = tree.search(ticket_number.upper())
        if ticket is None:
            return jsonify({"error": "Queue ID was not found for the current queue."}), 404
        details = {key: ticket.get(key) for key in (
            "ticket_number", "first_name", "middle_name", "last_name", "sex",
            "date_of_birth", "is_senior", "is_pwd", "is_pregnant", "priority",
            "priority_score", "reason_for_visit", "notification_channel",
            "contact", "email", "mobile_number", "checked_in_at", "status"
        )}
        response = jsonify({"ticket": details})
        response.headers["Cache-Control"] = "no-store"
        return response
    except Exception:
        current_app.logger.exception("Staff patient detail lookup failed")
        return jsonify({"error": "Patient details are temporarily unavailable."}), 503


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
        if not _queue_state()["is_open"]:
            return jsonify({"error": "The queue is closed. Reopen it before changing ticket status."}), 409
        _queue_date, records = _today_records()
        _queue, tree = build_queue_structures(records)
        ticket = tree.search(ticket_number.upper())
        if ticket is None:
            return jsonify({"error": "Queue ID was not found for the current queue."}), 404
        old_status = ticket["status"]
        valid_transitions = {
            "Waiting": {"Called", "Missing"},
            "Called": {"In service", "Complete", "Missing"},
            "In service": {"Complete", "Missing"},
            "Complete": set(),
            "Missing": {"Complete"},
        }
        if new_status != old_status and new_status not in valid_transitions.get(old_status, set()):
            return jsonify({"error": f"Cannot change a {old_status} ticket to {new_status}."}), 409
        if old_status == new_status:
            return jsonify({"ticket": _staff_safe_ticket(ticket), "message": "Status is unchanged."})
        status_update = (
            get_supabase_client()
            .table("check_ins")
            .update({"status": new_status})
            .eq("id", ticket["id"])
            .eq("status", old_status)
            .select("id")
            .execute()
        )
        if not status_update.data:
            return jsonify({"error": "This ticket was changed by another staff action. Refresh the queue and try again."}), 409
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
        next_patient = None
        if new_status in {"Complete", "Missing"}:
            _queue_date, refreshed_records = _today_records()
            next_patient = _call_next_waiting(refreshed_records)
        message = "Patient called." if new_status == "Called" else (
            "Patient marked missing. The next patient has been called."
            if new_status == "Missing" and next_patient else
            "Patient marked missing. No other patients are waiting."
            if new_status == "Missing" else
            "Service completed. The next patient has been called."
            if new_status == "Complete" and next_patient else
            "Service completed. No other patients are waiting."
            if new_status == "Complete" else "Queue status updated."
        )
        return jsonify({"ticket": _staff_safe_ticket(ticket), "message": message,
                        "notification": notification,
                        "next_patient": next_patient})
    except Exception:
        current_app.logger.exception("Staff ticket status update failed")
        return jsonify({"error": "The status could not be updated."}), 503


@staff_bp.post("/api/staff/undo")
def undo_staff_action():
    action = undo_stack.pop()
    if action is None:
        return jsonify({"error": "There are no recent changes to undo."}), 409
    try:
        client = get_supabase_client()
        if action.get("action_type") == "restore_queue":
            if _queue_state(client)["is_open"]:
                undo_stack.push(action)
                return jsonify({"error": "Queue-deletion undo is available only before reopening the queue."}), 409
            records = [
                {key: value for key, value in row.items() if key != "id"}
                for row in action.get("records", [])
            ]
            if records:
                client.table("check_ins").insert(records).execute()
            return jsonify({
                "message": "The deleted queue records were restored temporarily.",
                "restored_count": len(records),
            })

        (
            client.table("check_ins")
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
