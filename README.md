# Health Center Queue Management System

Responsive patient kiosk and queue-management frontend with a modular Python Flask backend and Supabase PostgreSQL database.

## Project structure

- `app.py` - WSGI/local development entry point (also used by Render).
- `backend/__init__.py` - Flask application factory and blueprint registration.
- `backend/config.py` - environment and application configuration.
- `backend/extensions.py` - shared Supabase client creation.
- `backend/routes/` - page, health, QR, patient check-in, ticket, and staff endpoints.
- `backend/utils/` - clinic timezone and request validation helpers.
- `backend/services/queue_structures.py` - singly linked priority queue, singly linked undo stack, and Queue ID BST.
- `index.html`, `styles.css`, `app.js` - separate frontend files.
- `supabase/schema.sql` - database schema and ticket registration function.
- `tests/` - automated backend tests.

## Supabase setup

1. Create/open the Supabase project.
2. In the Supabase Dashboard, open SQL Editor.
3. Run the complete SQL script in `supabase/schema.sql`.
4. Configure `SUPABASE_URL` and `SUPABASE_SECRET_KEY` as environment variables.
5. Set `STAFF_API_TOKEN` to a long random value for staff console access.
6. Keep the Supabase secret key and staff token only in local `.env` or Render environment settings. Never put either in `app.js`, HTML, or GitHub.

The SQL creates the `check_ins` table, enables Row Level Security without public policies, and creates the `register_patient` database function. The function allocates daily ticket numbers under a transaction lock.

## Run locally (Windows PowerShell)

Use Python 3.10 or newer.

```powershell
python -m venv .venv
.venv\\Scripts\\Activate.ps1
Copy-Item .env.example .env
pip install -r requirements.txt
```

Edit `.env` and set your Supabase secret key and a private staff token. Generate a token locally with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Do not commit `.env`.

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

Set `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `STAFF_API_TOKEN`, `CLINIC_TIMEZONE=Asia/Manila`, and `PUBLIC_BASE_URL` in Render Environment settings.

## API

- `POST /api/check-ins` - validates a registration and creates a daily ticket in Supabase.
- `GET /api/tickets/<ticket_number>` - returns today's ticket status and live patients-ahead count without patient name/contact.
- `GET /api/public/queue` - returns sanitized now-serving and up-next Queue IDs for public displays.
- `GET /api/health` - backend health check.
- `GET /api/kiosk/qr` - QR code image.
- `GET /api/staff/queue` - staff-only queue sorted by score descending, FIFO by database ID.
- `GET /api/staff/tickets/<ticket_number>` - staff-only BST lookup by Queue ID.
- `PATCH /api/staff/tickets/<ticket_number>/status` - staff-only status update.
- `POST /api/staff/undo` - restore the previous status from the linked-list undo stack.

Staff endpoints require the `X-Staff-Token` request header. Enter the configured `STAFF_API_TOKEN` in the staff console to connect.

## Tests

Run `pytest`. Tests use a fake Supabase client and do not need live Supabase credentials.

## Privacy and deployment

Use fictional test records during development. The service-role key bypasses Row Level Security, so keep it on the server and never expose it in frontend code. Before real clinic use, add staff authentication and authorization, HTTPS, rate limiting, backups, retention rules, audit logging, and a privacy/security review. SMS/email delivery is not implemented; the selected notification channel is stored only.


## Updated patient details form

The check-in form collects first name, optional middle name, last name, sex, date of birth, and contact number. Senior-citizen status is calculated automatically from date of birth using age 60. PWD and Pregnant are optional checkboxes; if neither applies, the patient is treated as Regular Patient.

### Apply the database update

After pulling the latest code, open Supabase Dashboard -> SQL Editor and run the updated `supabase/schema.sql`. It adds the new patient columns and replaces the `register_patient` RPC. The backend and SQL function must be updated together for registration to work.


## Patient priority and reason for visit

The check-in form includes PWD and Pregnant classifications and a required reason-for-visit dropdown. The primary category label follows Senior Citizen (age 60+), PWD, Pregnant, then Regular Patient. The numeric priority score adds 2 for each applicable classification; if none apply, Regular Patient receives 1. The server calculates the score and Supabase independently validates and stores it.

After updating the code, run the complete `supabase/schema.sql` in Supabase Dashboard -> SQL Editor before testing registrations. The reason-for-visit dropdown currently offers General consultation, Follow-up consultation, Maternal health, Child health, Immunization, Medical certificate, Wound care, and Other.


## Queue data structures

- **Priority Queue (singly linked list):** each classification contributes 2 points: Senior Citizen (60+), PWD, and Pregnant. If none apply, Regular Patient receives 1 point. The queue sorts higher scores first; database IDs preserve FIFO order for equal scores.
- **Stack (singly linked list):** records each staff status change and supports LIFO Undo. Undo writes the previous status back to Supabase.
- **Binary Search Tree:** indexes all today's records by Queue ID for staff lookup and status management.
- **Supabase:** remains the persistent source of truth; the queue and BST are rebuilt from database records.

**Important limitation:** the current Undo stack is held in the Flask process memory. It can restore Supabase status while that process is running, but it is cleared by a server restart and is not shared between multiple server workers. Before production use, persist the undo-action history in PostgreSQL and add full staff accounts/role-based authorization. Do not expose the shared staff token to patients.


## Live waitlist and patient notifications

- The waiting-room display loads live data from `/api/public/queue` and refreshes every 5 seconds. Open `/?mode=display` on the clinic smart TV or a mobile browser.
- The public endpoint returns only Queue IDs and statuses. It must never return patient names, contact details, birth dates, or classifications.
- A patient can open `/?ticket=C-001` (replace with their own Queue ID) to view their ticket and refreshed queue position. The ticket page polls every 5 seconds while open.
- Patients can select **Enable browser alerts**. With browser permission granted, the page can show an alert when the patient is up soon (two or fewer patients ahead) or their number is called. Browser alerts require the ticket page to remain open and the browser/device to allow notifications.
- SMS delivery is not yet configured. The registration form stores the SMS/Gmail preference and contact, but actual text/email delivery needs a selected provider, server-side credentials, and delivery tests. Never place provider credentials in frontend files or GitHub.
