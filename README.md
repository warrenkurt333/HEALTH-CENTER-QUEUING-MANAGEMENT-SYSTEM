# Health Center Queue Management System

Responsive patient kiosk and queue-management frontend with a Python Flask backend and Supabase PostgreSQL database.

## Supabase setup

1. Create/open the Supabase project.
2. In the Supabase Dashboard, open SQL Editor.
3. Run the complete SQL script in supabase/schema.sql.
4. Open Project Settings -> API Keys and copy the project URL and secret key.
5. Keep the secret key only in the backend .env file. Never put it in app.js, HTML, or GitHub.

The SQL creates the check_ins table, enables Row Level Security without public policies, and creates the register_patient database function. The function allocates daily ticket numbers under a transaction lock.

## Run locally (Windows PowerShell)

Use Python 3.10 or newer.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
pip install -r requirements.txt
```

Edit .env and set SUPABASE_SECRET_KEY to your newly generated Supabase secret key. The project URL is already filled in.

Start the backend:

```powershell
python app.py
```

Open http://127.0.0.1:5000.

## QR code

Open http://127.0.0.1:5000/api/kiosk/qr to display the QR image. For phone scanning, set PUBLIC_BASE_URL to an address reachable from the phone (clinic LAN IP for local testing or deployed HTTPS domain), then restart Flask.

## API

- POST /api/check-ins - validates a registration and creates a daily ticket in Supabase.
- GET /api/tickets/<ticket_number> - returns today's ticket status without patient name/contact.
- GET /api/health - backend health check.
- GET /api/kiosk/qr - QR code image.

## Tests

Run pytest. Tests use a fake Supabase client and do not need live Supabase credentials.

## Privacy and deployment

Use fictional test records during development. The service-role key bypasses Row Level Security, so keep it on the server and never expose it in frontend code. Before real clinic use, add staff authentication and authorization, HTTPS, rate limiting, backups, retention rules, audit logging, and a privacy/security review. SMS/email delivery is not implemented; the selected notification channel is stored only.
