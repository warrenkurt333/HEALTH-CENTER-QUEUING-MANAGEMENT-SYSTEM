"""Application factory for the Health Center Queue Management System."""
from datetime import timedelta

from flask import Flask

from backend.config import load_app_config
from backend.routes.checkins import checkins_bp
from backend.routes.health import health_bp
from backend.routes.pages import pages_bp
from backend.routes.kiosk import kiosk_bp
from backend.routes.tickets import tickets_bp
from backend.routes.staff import staff_bp


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(load_app_config())
    app.config.update(
        SUPABASE_CLIENT=None,
        MAX_CONTENT_LENGTH=16 * 1024,
        JSON_SORT_KEYS=False,
    )

    if test_config:
        app.config.update(test_config)

    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=not app.config.get("TESTING", False),
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )

    app.register_blueprint(pages_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(kiosk_bp)
    app.register_blueprint(checkins_bp)
    app.register_blueprint(tickets_bp)
    app.register_blueprint(staff_bp)

    return app
