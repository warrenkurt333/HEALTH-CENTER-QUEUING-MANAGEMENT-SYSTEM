import pytest
from datetime import date
from urllib.parse import urlparse, parse_qs

from app import create_app


class FakeResponse:
    def __init__(self, data, count=None):
        self.data = data
        self.count = count


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows
        self.filters = []
        self.update_values = None

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, key, value):
        self.filters.append(("eq", key, value))
        return self

    def lt(self, key, value):
        self.filters.append(("lt", key, value))
        return self

    def limit(self, _value):
        return self

    def update(self, values):
        self.update_values = values
        return self

    def insert(self, values):
        self.insert_values = values
        return self

    def execute(self):
        rows = self.rows
        for op, key, value in self.filters:
            if op == "eq":
                rows = [row for row in rows if row.get(key, 1 if key == "queue_cycle" else None) == value]
            else:
                rows = [row for row in rows if row.get(key, 0) < value]
        if self.update_values is not None:
            for row in rows:
                row.update(self.update_values)
        if getattr(self, "insert_values", None) is not None:
            inserted = self.insert_values if isinstance(self.insert_values, list) else [self.insert_values]
            self.rows.extend(inserted)
            rows = inserted
        return FakeResponse(rows, count=len(rows))


class FakeSupabase:
    def __init__(self):
        self.rows = []
        self.queue_control = {"id": True, "is_open": True, "cycle_number": 1}

    def rpc(self, name, params):
        if name == "close_queue_cycle":
            deleted = [dict(row) for row in self.rows]
            self.rows.clear()
            self.queue_control["is_open"] = False
            return type("Rpc", (), {"execute": lambda inner: FakeResponse({
                "queue_open": False, "deleted_records": deleted
            })})()
        if name == "open_queue_cycle":
            self.rows.clear()
            self.queue_control["cycle_number"] += 1
            self.queue_control["is_open"] = True
            return type("Rpc", (), {"execute": lambda inner: FakeResponse({"queue_open": True, "cycle_number": self.queue_control["cycle_number"]})})()
        assert name == "register_patient"
        cycle = self.queue_control["cycle_number"]
        current_count = sum(1 for row in self.rows if row.get("queue_cycle", 1) == cycle)
        if current_count >= 200:
            raise RuntimeError("QUEUE_CAPACITY_REACHED")
        number = current_count + 1
        row = {
            "id": len(self.rows) + 1,
            "ticket_number": f"C-{number:03d}",
            "queue_date": params["p_queue_date"],
            "queue_cycle": cycle,
            "first_name": params["p_first_name"],
            "middle_name": params["p_middle_name"],
            "last_name": params["p_last_name"],
            "status": "Waiting",
            "priority": params["p_priority"],
            "priority_score": 1,
            "reason_for_visit": params["p_reason_for_visit"],
            "checked_in_at": params["p_checked_in_at"],
        }
        self.rows.append(row)

        class Rpc:
            def execute(inner_self):
                return FakeResponse({
                    "ticket_number": row["ticket_number"],
                    "status": "Waiting",
                    "patients_ahead": number - 1,
                    "checked_in_at": row["checked_in_at"],
                })
        return Rpc()

    def table(self, name):
        return FakeQuery([self.queue_control] if name == "queue_control" else self.rows)


@pytest.fixture()
def supabase():
    return FakeSupabase()


@pytest.fixture()
def client(supabase):
    app = create_app({
        "TESTING": True,
        "SUPABASE_CLIENT": supabase,
        "PUBLIC_BASE_URL": "http://clinic.example.test",
        "SECRET_KEY": "test-session-secret",
        "STAFF_USERNAME": "clinic-staff",
        "STAFF_PASSWORD": "test-only-password",
    })
    with app.test_client() as test_client:
        yield test_client


def valid_patient(**overrides):
    data = {
        "firstName": "Alex",
        "middleName": "Santos",
        "lastName": "Reyes",
        "sex": "Female",
        "dateOfBirth": "1998-04-12",
        "isPwd": False,
        "isPregnant": False,
        "reasonForVisit": "General consultation",
        "channel": "SMS",
        "contact": "09171234567",
    }
    data.update(overrides)
    return data


def test_health_endpoint(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_registration_creates_ticket(client):
    response = client.post("/api/check-ins", json=valid_patient())
    body = response.get_json()
    assert response.status_code == 201
    assert body["ticket"]["ticket_number"] == "C-001"
    assert body["ticket"]["patients_ahead"] == 0


def test_each_registration_gets_a_unique_ticket(client):
    first = client.post("/api/check-ins", json=valid_patient()).get_json()
    second = client.post("/api/check-ins", json=valid_patient(firstName="Jamie")).get_json()
    assert first["ticket"]["ticket_number"] == "C-001"
    assert second["ticket"]["ticket_number"] == "C-002"
    assert second["ticket"]["patients_ahead"] == 1


def test_queue_accepts_200th_patient(client, supabase):
    from backend.utils.time_utils import clinic_now

    queue_date = clinic_now("Asia/Manila").date().isoformat()
    supabase.rows = [
        {"id": index, "ticket_number": f"C-{index:03d}", "queue_date": queue_date,
         "queue_cycle": 1, "status": "Waiting"}
        for index in range(1, 200)
    ]
    response = client.post("/api/check-ins", json=valid_patient())
    assert response.status_code == 201
    assert response.get_json()["ticket"]["ticket_number"] == "C-200"
    assert len(supabase.rows) == 200


def test_queue_rejects_201st_patient_with_clear_message(client, supabase):
    from backend.utils.time_utils import clinic_now

    queue_date = clinic_now("Asia/Manila").date().isoformat()
    supabase.rows = [
        {"id": index, "ticket_number": f"C-{index:03d}", "queue_date": queue_date,
         "queue_cycle": 1, "status": "Waiting"}
        for index in range(1, 201)
    ]
    response = client.post("/api/check-ins", json=valid_patient())
    assert response.status_code == 409
    assert response.get_json()["error"] == (
        "The queue has reached its limit of 200 patients. Please approach reception for assistance."
    )
    assert len(supabase.rows) == 200


def test_missing_fields_are_rejected(client):
    response = client.post("/api/check-ins", json={"firstName": "Alex"})
    assert response.status_code == 400


def test_invalid_email_is_rejected(client):
    response = client.post(
        "/api/check-ins",
        json=valid_patient(channel="Email", contact="not-an-email"),
    )
    assert response.status_code == 400


@pytest.mark.parametrize(("field", "value"), [
    ("firstName", "Alex123"),
    ("firstName", "Alex!"),
    ("middleName", "M1"),
    ("middleName", "Middle_Name"),
    ("lastName", "Santos2"),
    ("lastName", "Reyes@"),
])
def test_patient_names_reject_digits_and_symbols(client, field, value):
    response = client.post("/api/check-ins", json=valid_patient(**{field: value}))
    assert response.status_code == 400
    assert "name must contain letters only" in response.get_json()["error"].lower()


def test_patient_names_allow_unicode_letters_and_common_name_separators(client):
    response = client.post(
        "/api/check-ins",
        json=valid_patient(firstName="José", middleName="Anne-Marie", lastName="O'Neil"),
    )
    assert response.status_code == 201


def test_invalid_birth_date_is_rejected(client):
    response = client.post("/api/check-ins", json=valid_patient(dateOfBirth="not-a-date"))
    assert response.status_code == 400


def test_future_birth_date_is_rejected(client):
    response = client.post("/api/check-ins", json=valid_patient(dateOfBirth="2999-01-01"))
    assert response.status_code == 400


def test_priority_is_automatically_calculated():
    from backend.utils.validation import calculate_priority
    today = date(2026, 12, 12)
    assert calculate_priority(date(1960, 1, 1), today=today) == "Senior Citizen"
    assert calculate_priority(date(1990, 1, 1), is_pwd=True, today=today) == "PWD"
    assert calculate_priority(date(1990, 1, 1), is_pregnant=True, today=today) == "Pregnant"
    assert calculate_priority(date(1990, 1, 1), today=today) == "Regular Patient"


def test_senior_priority_takes_precedence_over_pwd_and_pregnancy():
    from backend.utils.validation import calculate_priority
    assert calculate_priority(date(1960, 1, 1), True, True, today=date(2026, 12, 12)) == "Senior Citizen"


def test_priority_score_adds_all_applicable_classifications():
    from backend.utils.validation import calculate_priority_score

    today = date(2026, 12, 12)
    senior = date(1960, 1, 1)
    adult = date(1990, 1, 1)
    assert calculate_priority_score(senior, today=today) == 2
    assert calculate_priority_score(senior, True, False, today=today) == 4
    assert calculate_priority_score(senior, False, True, today=today) == 4
    assert calculate_priority_score(adult, True, True, today=today) == 4
    assert calculate_priority_score(senior, True, True, today=today) == 6
    assert calculate_priority_score(adult, today=today) == 1


def test_reason_for_visit_is_required_and_validated(client):
    missing = client.post("/api/check-ins", json=valid_patient(reasonForVisit=""))
    invalid = client.post("/api/check-ins", json=valid_patient(reasonForVisit="Unlisted reason"))
    assert missing.status_code == 400
    assert invalid.status_code == 400


def test_ticket_lookup_requires_private_token_and_does_not_return_contact(client, supabase):
    created = client.post("/api/check-ins", json=valid_patient()).get_json()
    ticket_number = created["ticket"]["ticket_number"]
    token = parse_qs(urlparse(created["ticket"]["ticket_url"]).fragment)["ticket"][0]
    assert client.get(f"/api/tickets/{ticket_number}").status_code == 404
    response = client.post("/api/tickets", json={"token": token})
    body = response.get_json()
    assert response.status_code == 200
    assert body["ticket"]["ticket_number"] == ticket_number
    assert body["ticket"]["patient_name"] == "Alex Santos Reyes"
    assert body["ticket"]["checked_in_at"]
    assert "contact" not in body["ticket"]
    assert "first_name" not in body["ticket"]
    assert "ticket_token_hash" not in body["ticket"]



def test_public_queue_returns_live_queue_without_patient_personal_data(client, supabase):
    from backend.utils.time_utils import clinic_now

    queue_date = clinic_now("Asia/Manila").date().isoformat()
    supabase.rows = [
        {
            "id": 1, "ticket_number": "C-001", "queue_date": queue_date,
            "first_name": "Private", "last_name": "Patient",
            "contact": "09170000000", "date_of_birth": "1990-01-01",
            "priority_score": 4, "status": "Waiting",
            "checked_in_at": "2026-12-12T08:00:00+08:00",
        },
        {
            "id": 2, "ticket_number": "C-002", "queue_date": queue_date,
            "first_name": "Another", "last_name": "Patient",
            "contact": "09171111111", "date_of_birth": "1991-01-01",
            "priority_score": 6, "status": "Called",
            "checked_in_at": "2026-12-12T08:01:00+08:00",
        },
    ]

    response = client.get("/api/public/queue")
    body = response.get_json()

    assert response.status_code == 200
    assert body["now_serving"][0]["ticket_number"] == "C-002"
    assert body["up_next"][0]["ticket_number"] == "C-001"
    serialized = response.get_data(as_text=True)
    assert "Private" not in serialized
    assert "09170000000" not in serialized
    assert "date_of_birth" not in serialized


def test_patient_ticket_ahead_count_respects_priority_then_fifo(client, supabase):
    import hashlib
    from backend.utils.time_utils import clinic_now

    queue_date = clinic_now("Asia/Manila").date().isoformat()
    supabase.rows = [
        {"id": 1, "ticket_number": "C-001", "queue_date": queue_date,
         "ticket_token_hash": hashlib.sha256(b"test-private-ticket-token-123456789012345").hexdigest(),
         "priority_score": 2, "status": "Waiting", "checked_in_at": "2026-12-12T08:00:00+08:00"},
        {"id": 2, "ticket_number": "C-002", "queue_date": queue_date,
         "priority_score": 6, "status": "Waiting", "checked_in_at": "2026-12-12T08:01:00+08:00"},
        {"id": 3, "ticket_number": "C-003", "queue_date": queue_date,
         "priority_score": 4, "status": "Waiting", "checked_in_at": "2026-12-12T08:02:00+08:00"},
    ]

    response = client.post("/api/tickets", json={"token": "test-private-ticket-token-123456789012345"})
    assert response.status_code == 200
    assert response.get_json()["ticket"]["patients_ahead"] == 2


def test_qr_endpoint_returns_png(client):
    response = client.get("/api/kiosk/qr")
    assert response.status_code == 200
    assert response.mimetype == "image/png"



def test_staff_api_rejects_unauthenticated_requests(client):
    response = client.get("/api/staff/queue")
    assert response.status_code == 401


def test_staff_login_rejects_invalid_credentials_and_accepts_valid_credentials(client):
    invalid = client.post("/api/staff/login", json={"username": "wrong", "password": "wrong"})
    assert invalid.status_code == 401
    valid = client.post("/api/staff/login", json={"username": "clinic-staff", "password": "test-only-password"})
    assert valid.status_code == 200
    assert valid.get_json()["authenticated"] is True
    assert client.get("/api/staff/session").get_json()["authenticated"] is True
    assert client.get("/api/staff/queue").status_code == 200
    client.post("/api/staff/logout")
    assert client.get("/api/staff/queue").status_code == 401



def test_staff_queue_excludes_records_from_older_cycle_number(client, supabase):
    client.post("/api/staff/login", json={"username": "clinic-staff", "password": "test-only-password"})
    from backend.utils.time_utils import clinic_now

    queue_date = clinic_now("Asia/Manila").date().isoformat()
    supabase.rows = [
        {"id": 21, "ticket_number": "C-021", "queue_date": queue_date,
         "queue_cycle": 0, "priority": "Regular Patient", "priority_score": 1,
         "status": "Waiting", "checked_in_at": "2026-12-13T08:00:00+08:00"}
    ]

    response = client.get("/api/staff/queue")
    body = response.get_json()

    assert response.status_code == 200
    assert body["queue"] == []


def test_staff_queue_includes_active_cycle_records_across_date_boundaries(client, supabase):
    client.post("/api/staff/login", json={"username": "clinic-staff", "password": "test-only-password"})
    supabase.rows = [
        {"id": 31, "ticket_number": "C-031", "queue_date": "2026-12-12",
         "queue_cycle": 1, "priority": "Regular Patient", "priority_score": 1,
         "status": "Waiting", "checked_in_at": "2026-12-12T08:00:00+08:00",
         "archived_at": None}
    ]

    response = client.get("/api/staff/queue")

    assert response.status_code == 200
    assert [row["ticket_number"] for row in response.get_json()["queue"]] == ["C-031"]


def test_staff_queue_sorts_priority_score_then_fifo(client, supabase):
    client.post("/api/staff/login", json={"username": "clinic-staff", "password": "test-only-password"})
    from backend.utils.time_utils import clinic_now

    queue_date = clinic_now("Asia/Manila").date().isoformat()
    supabase.rows = [
        {"id": 11, "ticket_number": "C-011", "queue_date": queue_date, "priority": "PWD",
         "priority_score": 2, "status": "Waiting", "checked_in_at": "2026-12-12T08:00:00+08:00"},
        {"id": 12, "ticket_number": "C-012", "queue_date": queue_date, "priority": "Senior Citizen",
         "priority_score": 4, "status": "Waiting", "checked_in_at": "2026-12-12T08:01:00+08:00"},
        {"id": 13, "ticket_number": "C-013", "queue_date": queue_date, "priority": "PWD",
         "priority_score": 4, "status": "Waiting", "checked_in_at": "2026-12-12T08:02:00+08:00"},
        {"id": 14, "ticket_number": "C-014", "queue_date": queue_date, "priority": "Senior Citizen",
         "priority_score": 6, "status": "Waiting", "checked_in_at": "2026-12-12T08:03:00+08:00"},
    ]
    response = client.get("/api/staff/queue")

    assert response.status_code == 200
    assert [row["ticket_number"] for row in response.get_json()["queue"]] == [
        "C-014", "C-012", "C-013", "C-011"
    ]


def test_missing_patient_remains_visible_in_staff_queue(client, supabase):
    client.post("/api/staff/login", json={"username": "clinic-staff", "password": "test-only-password"})
    created = client.post("/api/check-ins", json=valid_patient()).get_json()
    ticket_number = created["ticket"]["ticket_number"]

    changed = client.patch(
        f"/api/staff/tickets/{ticket_number}/status",
        json={"status": "Missing"},
    )
    assert changed.status_code == 200
    assert supabase.rows[0]["status"] == "Missing"

    refreshed = client.get("/api/staff/queue")
    assert refreshed.status_code == 200
    missing_ticket = next(
        row for row in refreshed.get_json()["queue"]
        if row["ticket_number"] == ticket_number
    )
    assert missing_ticket["status"] == "Missing"
    assert refreshed.get_json()["missing_count"] == 1


def test_staff_bst_search_status_update_and_undo(client, supabase):
    client.post("/api/staff/login", json={"username": "clinic-staff", "password": "test-only-password"})
    created = client.post("/api/check-ins", json=valid_patient()).get_json()
    ticket_number = created["ticket"]["ticket_number"]
    found = client.get(f"/api/staff/tickets/{ticket_number}")
    assert found.status_code == 200
    assert found.get_json()["ticket"]["ticket_number"] == ticket_number

    changed = client.patch(
        f"/api/staff/tickets/{ticket_number}/status",
        json={"status": "Missing"},
    )
    assert changed.status_code == 200
    assert supabase.rows[0]["status"] == "Missing"

    restored = client.post("/api/staff/undo")
    assert restored.status_code == 200
    assert supabase.rows[0]["status"] == "Waiting"



def test_staff_can_close_and_reopen_queue_with_new_ticket_cycle(client, supabase):
    client.post("/api/staff/login", json={"username": "clinic-staff", "password": "test-only-password"})
    first = client.post("/api/check-ins", json=valid_patient()).get_json()
    assert first["ticket"]["ticket_number"] == "C-001"

    closed = client.post("/api/staff/queue/close")
    assert closed.status_code == 200
    assert supabase.queue_control["is_open"] is False
    assert supabase.rows == []
    assert closed.get_json()["deleted_count"] == 1

    blocked = client.post("/api/check-ins", json=valid_patient(firstName="Taylor"))
    assert blocked.status_code == 409

    restored = client.post("/api/staff/undo")
    assert restored.status_code == 200
    assert restored.get_json()["restored_count"] == 1
    assert supabase.rows[0]["first_name"] == "Alex"

    opened = client.post("/api/staff/queue/open")
    assert opened.status_code == 200
    assert supabase.queue_control["cycle_number"] == 2
    assert supabase.rows == []
    second = client.post("/api/check-ins", json=valid_patient(firstName="Taylor")).get_json()
    assert second["ticket"]["ticket_number"] == "C-001"
    assert len(supabase.rows) == 1
    assert supabase.rows[0]["first_name"] == "Taylor"


def test_staff_patient_details_endpoint_returns_submitted_fields_only_to_staff(client, supabase):
    client.post("/api/staff/login", json={"username": "clinic-staff", "password": "test-only-password"})
    created = client.post("/api/check-ins", json=valid_patient()).get_json()
    number = created["ticket"]["ticket_number"]
    supabase.rows[0].update({
        "sex": "Female", "date_of_birth": "1998-04-12", "is_senior": False,
        "is_pwd": False, "is_pregnant": False, "contact": "09171234567",
        "email": None, "mobile_number": "09171234567",
    })
    response = client.get(f"/api/staff/tickets/{number}/details")
    assert response.status_code == 200
    assert response.get_json()["ticket"]["first_name"] == "Alex"
    assert response.get_json()["ticket"]["reason_for_visit"] == "General consultation"


def test_registration_requires_supabase_configuration():
    app = create_app({
        "TESTING": True,
        "SUPABASE_URL": "",
        "SUPABASE_SECRET_KEY": "",
    })
    with app.test_client() as test_client:
        response = test_client.post("/api/check-ins", json=valid_patient())
    assert response.status_code == 503



def test_registration_accepts_email_only(client):
    response = client.post("/api/check-ins", json=valid_patient(channel="", contact="", email="alex@gmail.com"))
    assert response.status_code == 201


def test_registration_rejects_contact_method_not_selected(client):
    response = client.post(
        "/api/check-ins",
        json=valid_patient(channel="SMS", email="alex@example.com", mobileNumber="09171234567"),
    )
    assert response.status_code == 400


def test_registration_rejects_non_gmail_address_for_gmail_channel(client):
    response = client.post(
        "/api/check-ins",
        json=valid_patient(channel="Email", email="alex@example.com", mobileNumber=""),
    )
    assert response.status_code == 400


def test_registration_rejects_missing_contact_methods(client):
    response = client.post("/api/check-ins", json=valid_patient(channel="", contact=""))
    assert response.status_code == 400



def test_gmail_api_sends_private_ticket(monkeypatch):
    import json
    import base64
    from email import message_from_bytes
    from backend.services import notification_service

    calls = []

    class Response:
        status = 200
        def __init__(self, payload):
            self.payload = payload
        def __enter__(self):
            return self
        def __exit__(self, *_args):
            return False
        def read(self):
            return json.dumps(self.payload).encode("utf-8")

    def fake_urlopen(request, timeout):
        calls.append(request)
        if request.full_url == "https://oauth2.googleapis.com/token":
            return Response({"access_token": "test-access-token"})
        return Response({"id": "test-message-id"})

    monkeypatch.setattr(notification_service, "urlopen", fake_urlopen)
    config = {
        "GMAIL_CLIENT_ID": "test-client-id",
        "GMAIL_CLIENT_SECRET": "test-client-secret",
        "GMAIL_REFRESH_TOKEN": "test-refresh-token",
        "GMAIL_SENDER_EMAIL": "clinic.test@gmail.com",
    }
    ticket_url = "https://clinic.example.test/#ticket=fake-private-token"
    result = notification_service.send_ticket_notifications(
        email="patient.test@gmail.com", mobile_number=None,
        ticket_number="C-001", ticket_url=ticket_url, config=config,
    )

    assert result == {"email": "sent", "sms": "not_provided"}
    assert len(calls) == 2
    assert calls[0].full_url == "https://oauth2.googleapis.com/token"
    assert calls[1].full_url.endswith("/users/me/messages/send")
    assert calls[1].headers["Authorization"] == "Bearer test-access-token"
    raw = json.loads(calls[1].data.decode("utf-8"))["raw"]
    decoded = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    message = message_from_bytes(decoded)
    assert message["To"] == "patient.test@gmail.com"
    assert ticket_url in message.get_payload(decode=True).decode("utf-8")


def test_gmail_api_missing_credentials_is_not_configured():
    from backend.services.notification_service import send_ticket_notifications
    result = send_ticket_notifications(
        email="patient.test@gmail.com", mobile_number=None,
        ticket_number="C-002", ticket_url="https://clinic.example.test/ticket",
        config={},
    )
    assert result == {"email": "not_configured", "sms": "not_provided"}


def test_gmail_api_failure_logs_no_secrets_or_patient_data(monkeypatch, caplog):
    import logging
    from urllib.error import HTTPError
    from backend.services import notification_service

    def fail_urlopen(_request, timeout):
        raise HTTPError("https://gmail.googleapis.com", 403, "forbidden", {}, None)

    monkeypatch.setattr(notification_service, "urlopen", fail_urlopen)
    config = {
        "GMAIL_CLIENT_ID": "private-client-id",
        "GMAIL_CLIENT_SECRET": "private-client-secret",
        "GMAIL_REFRESH_TOKEN": "private-refresh-token",
        "GMAIL_SENDER_EMAIL": "clinic-private@gmail.com",
    }
    with caplog.at_level(logging.WARNING, logger=notification_service.__name__):
        result = notification_service.send_ticket_notifications(
            email="patient-private@gmail.com", mobile_number=None,
            ticket_number="C-099",
            ticket_url="https://clinic.example.test/#ticket=private-token",
            config=config,
        )
    assert result == {"email": "failed", "sms": "not_provided"}
    assert "http_status=403" in caplog.text
    for value in ("private-client-id", "private-client-secret", "private-refresh-token",
                  "clinic-private@gmail.com", "patient-private@gmail.com", "private-token"):
        assert value not in caplog.text


def test_gmail_api_call_notification_uses_gmail_api(monkeypatch):
    import json
    from backend.services import notification_service

    requests = []
    class Response:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *_args):
            return False
        def read(self):
            return json.dumps({"access_token": "test-access-token"}).encode()

    def fake_urlopen(request, timeout):
        requests.append(request)
        return Response()

    monkeypatch.setattr(notification_service, "urlopen", fake_urlopen)
    config = {
        "GMAIL_CLIENT_ID": "id", "GMAIL_CLIENT_SECRET": "secret",
        "GMAIL_REFRESH_TOKEN": "refresh", "GMAIL_SENDER_EMAIL": "clinic.test@gmail.com",
    }
    result = notification_service.send_call_notification(
        "Email", "patient.test@gmail.com", None, "C-003", config,
    )
    assert result == "sent"
    assert requests[-1].full_url.endswith("/users/me/messages/send")



def test_private_ticket_remains_available_after_midnight_within_same_cycle(client, supabase):
    import hashlib

    token = "test-private-ticket-token-123456789012345"
    supabase.rows = [{
        "id": 41, "ticket_number": "C-001", "queue_date": "2026-12-14",
        "queue_cycle": 1, "ticket_token_hash": hashlib.sha256(token.encode()).hexdigest(),
        "first_name": "Alex", "middle_name": "Santos", "last_name": "Reyes",
        "status": "Waiting", "priority_score": 1,
        "checked_in_at": "2026-12-14T23:58:00+08:00",
    }]

    response = client.post("/api/tickets", json={"token": token})

    assert response.status_code == 200
    assert response.get_json()["ticket"]["ticket_number"] == "C-001"


def test_public_queue_includes_previous_date_records_in_active_cycle(client, supabase):
    supabase.rows = [{
        "id": 42, "ticket_number": "C-001", "queue_date": "2026-12-14",
        "queue_cycle": 1, "priority_score": 1, "status": "Waiting",
        "checked_in_at": "2026-12-14T23:58:00+08:00",
    }]

    response = client.get("/api/public/queue")

    assert response.status_code == 200
    assert response.get_json()["up_next"][0]["ticket_number"] == "C-001"


def test_staff_cannot_complete_a_ticket_that_has_not_been_called(client, supabase):
    client.post("/api/staff/login", json={"username": "clinic-staff", "password": "test-only-password"})
    created = client.post("/api/check-ins", json=valid_patient()).get_json()
    number = created["ticket"]["ticket_number"]

    response = client.patch(
        f"/api/staff/tickets/{number}/status",
        json={"status": "Complete"},
    )

    assert response.status_code == 409
    assert supabase.rows[0]["status"] == "Waiting"



def test_registration_allows_middle_name_to_be_blank(client, supabase):
    response = client.post("/api/check-ins", json=valid_patient(middleName=""))

    assert response.status_code == 201
    assert supabase.rows[0]["middle_name"] is None


def test_registration_rejects_non_boolean_patient_classification(client):
    response = client.post("/api/check-ins", json=valid_patient(isPwd="yes"))

    assert response.status_code == 400
    assert "PWD classification" in response.get_json()["error"]


def test_staff_login_uses_a_browser_session_cookie(client):
    response = client.post(
        "/api/staff/login",
        json={"username": "clinic-staff", "password": "test-only-password"},
    )

    assert response.status_code == 200
    cookie = response.headers.get("Set-Cookie", "")
    assert "health_center_staff_session=" in cookie
    assert "Max-Age=" not in cookie
    assert "Expires=" not in cookie
