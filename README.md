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


## API

- `POST /api/check-ins` - validates a registration and creates a daily ticket in Supabase.
- `POST /api/tickets` - returns a patient's ticket status only when a valid private token is provided in the JSON request body.
- `GET /api/public/queue` - returns sanitized now-serving and up-next Queue IDs for public displays.
- `GET /api/health` - backend health check.
- `GET /api/kiosk/qr` - QR code image.
- `GET /api/staff/queue` - staff-only queue sorted by score descending, FIFO by database ID.
- `GET /api/staff/tickets/<ticket_number>` - staff-only BST lookup by Queue ID.
- `PATCH /api/staff/tickets/<ticket_number>/status` - staff-only status update.
- `POST /api/staff/undo` - restore the previous status from the linked-list undo stack.


## Tests

Run `pytest`. Tests use a fake Supabase client and do not need live Supabase credentials.

## Privacy and deployment

Use fictional test records during development. The service-role key bypasses Row Level Security, so keep it on the server and never expose it in frontend code. Before real clinic use, add staff authentication and authorization, HTTPS, rate limiting, backups, retention rules, audit logging, and a privacy/security review. Email notifications use the Gmail API over HTTPS with OAuth credentials; SMS notifications use Twilio. Configure the corresponding environment variables before expecting messages to be delivered. Patients must provide at least one valid email address or mobile number; either or both are accepted. Each ticket receives a random private link token, while only its SHA-256 hash is stored in Supabase. The token is never included in staff queue responses or public queue displays.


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
- Patients open the private link sent to their selected contact method(s) to view their ticket and refreshed queue position. Ticket lookup requires the private random token; a Queue ID alone is not sufficient. The ticket page polls every 5 seconds while open.
- Patients can select **Enable browser alerts**. With browser permission granted, the page can show an alert when the patient is up soon (two or fewer patients ahead) or their number is called. Browser alerts require the ticket page to remain open and the browser/device to allow notifications.
- SMS delivery is not yet configured. The registration form stores the SMS/Gmail preference and contact, but actual text/email delivery needs a selected provider, server-side credentials, and delivery tests. Never place provider credentials in frontend files or GitHub.


## Private patient ticket links and notifications

The check-in form requires at least one valid contact method. Patients may provide an email address, a mobile number, or both. The private My Ticket link is sent to each configured method supplied by the patient.

Configure `PUBLIC_BASE_URL` to the public HTTPS origin of the deployed application. For email, configure the Gmail API OAuth variables described below. For SMS, configure the Twilio account SID, auth token, and SMS-enabled sender number. Keep all credentials in local environment settings or the deployment secret manager; never commit them.

After updating the application, run the complete `supabase/schema.sql` script in Supabase SQL Editor. It adds the email/mobile columns and private ticket-token hash. Patient ticket links use a URL fragment so the raw token is not sent in normal page requests; the browser submits it in the request body to the patient-only ticket endpoint. Staff queue APIs do not return the private token or the My Ticket page data.


## Gmail API setup (patient ticket email)

Email notifications use the Gmail API over HTTPS (port 443), not SMTP. The same authorized Gmail sender is used for private ticket links and queue-call notifications.

Configure these variables in local `.env` or Render service Environment settings:

```dotenv
GMAIL_CLIENT_ID=
GMAIL_CLIENT_SECRET=
GMAIL_REFRESH_TOKEN=
GMAIL_SENDER_EMAIL=your-authorized-sender@gmail.com
PUBLIC_BASE_URL=https://health-center-flask.onrender.com
```

Enable the Gmail API in Google Cloud and authorize the `https://www.googleapis.com/auth/gmail.send` scope with the Gmail account that will send notifications. Use an OAuth 2.0 Web application client. Keep the client ID, client secret, and refresh token in private environment settings only; never commit them to GitHub or paste them into chat.

**Refresh-token limitation:** For an External OAuth app left in Testing, Google refresh tokens expire after seven days when Gmail scopes are requested. Do not rely on Testing-mode credentials for ongoing clinic notifications. Publishing can trigger Google's verification requirements for Gmail permissions. Complete the applicable Google requirements before production use.

The backend exchanges the refresh token for a short-lived access token and submits the MIME email to the Gmail API. It does not log OAuth credentials, recipient addresses, message bodies, or private ticket URLs. A successful API response means Gmail accepted the message; it does not guarantee inbox placement or that the recipient opened it.

### Safe test sequence

1. Use a test sender Gmail account and a test recipient mailbox that you control.
2. Add the four Gmail API settings in local `.env` or Render's private Environment settings.
3. Register using fictional patient details and select Gmail as the only delivery method.
4. Confirm the response reports email delivery as `sent`, then verify the private link opens the matching My Ticket page.
5. In the staff console, mark that test ticket as Called and confirm the queue-call email arrives.
6. Test missing or incorrect OAuth settings; the UI must report that delivery is not configured or failed rather than claiming an email was sent.

Automated tests mock Google's HTTPS endpoints. They do not contact Google or prove live delivery.


## Staff dashboard sign-in

The Staff button opens a dedicated username-and-password sign-in screen. The staff queue, ticket search, status update, and undo API endpoints require an authenticated server-side session. Configure these Render environment variables before enabling staff access:

- `FLASK_SECRET_KEY`: a long, random secret used to sign the session cookie.
- `STAFF_USERNAME`: the staff login username.
- `STAFF_PASSWORD`: a strong staff login password.

Keep these values private and do not commit them to GitHub. Staff sessions expire after 8 hours; the login cookie is HTTP-only and uses SameSite=Lax. This is a single shared staff account for the current implementation; use individual accounts and stronger operational controls before real clinic deployment.


## Queue opening, closing, and patient details

Each queue cycle accepts a maximum of **200 patients**. The limit is enforced inside the Supabase `register_patient` transaction, so concurrent check-ins cannot exceed the cap. The 201st registration receives HTTP 409 with a clear message asking the patient to approach reception. Completed and Missing patients still count toward the 200 registrations for that cycle; opening a new cycle resets the count and starts ticket numbering at C-001. The staff dashboard shows the registered count against the 200-patient limit.\n\nThe staff dashboard includes Open Queue and Close Queue controls. Closing the queue archives the current cycle by setting `archived_at`; it does not permanently erase patient or health information. Archived records are removed from the active staff/public queue. Opening a new cycle increments the cycle number, and the next ticket starts again at `C-001`. Ticket numbers are unique within each date and queue cycle.

Staff can open the selected ticket's Patient details panel to review the submitted registration fields. This endpoint requires an authenticated staff session and is never used by the public waiting-room display.

**Required database update:** after deploying this change, open Supabase Dashboard -> SQL Editor and run the complete updated `supabase/schema.sql`. It creates the queue-control table, adds queue-cycle/archive fields, and installs atomic open/close/registration functions. Registration will be unavailable until this SQL update has completed successfully. Use fictional patient data for feature testing and follow the clinic's approved retention policy for archived records.
