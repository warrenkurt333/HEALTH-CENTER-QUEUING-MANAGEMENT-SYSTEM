import pytest

from app import create_app


@pytest.fixture()
def client(tmp_path):
    app = create_app({
        "TESTING": True,
        "DATABASE": str(tmp_path / "test.sqlite3"),
        "PUBLIC_BASE_URL": "http://clinic.example.test",
    })
    with app.test_client() as test_client:
        yield test_client


def valid_patient(**overrides):
    data = {
        "firstName": "Alex",
        "lastName": "Reyes",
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
    assert body["ticket"]["status"] == "Waiting"
    assert body["ticket"]["patients_ahead"] == 0


def test_each_registration_gets_a_unique_ticket(client):
    first = client.post("/api/check-ins", json=valid_patient()).get_json()
    second = client.post(
        "/api/check-ins",
        json=valid_patient(firstName="Jamie"),
    ).get_json()

    assert first["ticket"]["ticket_number"] == "C-001"
    assert second["ticket"]["ticket_number"] == "C-002"
    assert second["ticket"]["patients_ahead"] == 1


def test_missing_fields_are_rejected(client):
    response = client.post("/api/check-ins", json={"firstName": "Alex"})
    assert response.status_code == 400
    assert "error" in response.get_json()


def test_invalid_email_is_rejected(client):
    response = client.post(
        "/api/check-ins",
        json=valid_patient(channel="Email", contact="not-an-email"),
    )
    assert response.status_code == 400


def test_ticket_lookup_does_not_return_patient_contact(client):
    created = client.post("/api/check-ins", json=valid_patient()).get_json()
    ticket_number = created["ticket"]["ticket_number"]

    response = client.get(f"/api/tickets/{ticket_number}")
    body = response.get_json()

    assert response.status_code == 200
    assert body["ticket"]["ticket_number"] == ticket_number
    assert "contact" not in body["ticket"]
    assert "first_name" not in body["ticket"]


def test_qr_endpoint_returns_png(client):
    response = client.get("/api/kiosk/qr")
    assert response.status_code == 200
    assert response.mimetype == "image/png"
