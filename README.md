# Health Center Queue Management System

Responsive patient kiosk and queue-management frontend with a modular Python Flask backend and Supabase PostgreSQL database.

## Project structure

- `app.py` - WSGI/local development entry point (also used by Render).
- `backend/__init__.py` - Flask application factory and blueprint registration.
- `backend/config.py` - environment and application configuration.
- `backend/extensions.py` - shared Supabase client creation.
- `backend/routes/` - page, health, QR, patient check-in, and ticket endpoints.
- `backend/utils/` - clinic timezone and request validation helpers.
- `backend/services/` - business-service integration layer.
- `index.html`, `styles.css`, `app.js` - separate frontend files.
- `supabase/schema.sql` - database schema and ticket registration function.
- `tests/` - automated backend tests.

## Supabase setup

1. Create/open the Supabase project.
2. In the Supabase Dashboard, open SQL Editor.
3. Run the complete SQL script in `supabase/schema.sql`.
4. Configure `SUPABASE_URL` and `SUPABASE_SECRET_KEY` as environment variables.
5. Keep the secret key only in the backend environment. Never put it in `app.js`, HTML, or GitHub.

The SQL creates the `check_ins` table, enables Row Level Security without public policies, and creates the `register_patient` database function. The function allocates daily ticket numbers under a transaction lock.

## Run locally (Windows PowerShell)

Use Python 3.10 or newer.

```powershell
python -m venv .venv
.venv\\Scripts\\Activate.ps1
Copy-Item .env.example .env
pip install -r requirements.txt
```

Edit `.env` and set your Supabase secret key. Do not commit `.env`.

Start the backend:

```powershell
python app.py
```

Open http://127.0.0.1:5000.

## Render deployment

Keep the Render start command:

```bash
gunicorn app:app --bind 0.0.0.0:$PORT
```

Set `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `CLINIC_TIMEZONE=Asia/Manila`, and `PUBLIC_BASE_URL` in Render Environment settings.

## API

- `POST /api/check-ins` - validates a registration and creates a daily ticket in Supabase.
- `GET /api/tickets/<ticket_number>` - returns today's ticket status without patient name/contact.
- `GET /api/health` - backend health check.
- `GET /api/kiosk/qr` - QR code image.

## Tests

Run `pytest`. Tests use a fake Supabase client and do not need live Supabase credentials.

## Privacy and deployment

Use fictional test records during development. The service-role key bypasses Row Level Security, so keep it on the server and never expose it in frontend code. Before real clinic use, add staff authentication and authorization, HTTPS, rate limiting, backups, retention rules, audit logging, and a privacy/security review. SMS/email delivery is not implemented; the selected notification channel is stored only.


## Updated patient details form

The check-in form collects first name, optional middle name, last name, sex, date of birth, and contact number. Senior-citizen status is calculated automatically from date of birth using age 60; PWD, pregnant, and regular-patient classifications are optional checkboxes.

### Apply the database update

After pulling the latest code, open Supabase Dashboard -> SQL Editor and run the updated `supabase/schema.sql`. It adds the new patient columns and replaces the `register_patient` RPC. The backend and SQL function must be updated together for registration to work.


## Patient priority and reason for visit

The check-in form includes PWD and Pregnant classifications and a required reason-for-visit dropdown. Priority is calculated by the server and revalidated by the Supabase registration function. Precedence is Senior Citizen (age 60+), PWD, Pregnant, then Regular Patient. The priority is stored with each check-in and returned with the ticket.

After updating the code, run the complete `supabase/schema.sql` in Supabase Dashboard -> SQL Editor before testing registrations. The reason-for-visit dropdown currently offers General consultation, Follow-up consultation, Maternal health, Child health, Immunization, Medical certificate, Wound care, and Other.
