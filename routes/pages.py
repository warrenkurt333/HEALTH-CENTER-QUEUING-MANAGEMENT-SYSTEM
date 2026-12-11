"""Routes that serve the kiosk frontend."""
from flask import Blueprint, send_from_directory

from backend.config import BASE_DIR

pages_bp = Blueprint("pages", __name__)


@pages_bp.get("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")


@pages_bp.get("/styles.css")
def styles():
    return send_from_directory(BASE_DIR, "styles.css")


@pages_bp.get("/app.js")
def frontend_script():
    return send_from_directory(BASE_DIR, "app.js")
