# Health Center Queue Management System

A responsive, Figma-inspired frontend prototype for a barangay health center queue workflow.

## Frontend screens

- Patient kiosk welcome and check-in form
- Digital ticket confirmation
- Patient mobile ticket and queue progress
- Public waiting-room queue display
- Staff queue console with demo ticket actions

## Technology

- HTML for page structure
- CSS for layout, styling, and responsive behavior
- Vanilla JavaScript for screen switching and in-browser demo interactions

## Run locally

No Python backend is connected yet. To preview the frontend, open `index.html` in a browser, or run a local static server from this directory:

```bash
python -m http.server 8000
```

Then visit http://localhost:8000.

## Important

This is a frontend-only demonstration. Queue changes are held in browser memory and are reset when the page is refreshed. The sample tickets and contact details are fictional demo data. No real patient information should be entered.

The next phase can connect the screens to a Python backend and database, including authentication, queue persistence, and secure access controls.
