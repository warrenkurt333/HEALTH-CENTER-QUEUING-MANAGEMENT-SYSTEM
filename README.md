# Health Center Queue Management System

A responsive, Figma-inspired patient kiosk and queue-management frontend with a Python Flask backend.

## Patient kiosk workflow

1. A patient scans the clinic QR code. It opens the registration form on the patient's phone.
2. A patient without a phone uses the clinic computer and selects **Start check-in**.
3. Both methods submit to the same Flask registration endpoint.
4. The backend validates the registration, stores it in SQLite, and returns a unique daily queue ticket.

## Technology

- HTML, CSS, and vanilla JavaScript frontend
- Python Flask backend
- SQLite database for local development
- QR code image endpoint for the clinic's printed check-in QR
- pytest for backend tests

## Run locally

Use Python 3.10 or newer.

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
Copy-Item .env.example .env
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Edit `.env` to set the clinic QR destination when needed, then open http://127.0.0.1:5000.

## Clinic QR code

Open **http://127.0.0.1:5000/api/kiosk/qr** to display/download the QR image. For phones to scan it, configure `PUBLIC_BASE_URL` to an address reachable by those phones (the clinic's LAN address during local testing, or the deployed HTTPS domain). Then restart Flask and print the QR image.

The QR opens `/?mode=qr`, which automatically displays the patient registration form. The clinic computer can use **Start check-in**; both paths use the same backend endpoint.

## API

### `POST /api/check-ins`

Request JSON:

```json
{
  "firstName": "Alex",
  "lastName": "Reyes",
  "channel": "SMS",
  "contact": "09171234567"
}
```

Use `channel: "Email"` and an email address when email is selected.

Successful response (HTTP 201) includes `ticket.ticket_number`, `ticket.status`, and `ticket.patients_ahead`. Ticket numbers start at `C-001` each clinic day and are allocated in a database transaction to avoid duplicate numbers during simultaneous check-ins.

### Other endpoints

- `GET /api/health` — backend health check
- `GET /api/kiosk/qr` — QR code image for the registration page
- `GET /api/tickets/<ticket_number>` — public ticket status without patient name or contact details

## Run tests

```bash
pytest
```

## Development and privacy notes

- SQLite data is stored in `instance/health_center.sqlite3`, which is excluded from Git.
- Use fictional test data during development. Do not commit patient records, database files, or `.env` files.
- The current backend is a local-development foundation. Before real clinic use, add staff authentication and authorization, HTTPS, rate limiting/abuse protection, backups, retention rules, and a privacy/security review. SMS/email delivery is not implemented yet; the selected channel is recorded only.
- Queue ticket numbers are public-facing identifiers. Do not include patient names or contact details in public queue displays.
