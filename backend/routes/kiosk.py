"""Patient kiosk utility endpoints."""
import io

import qrcode
from flask import Blueprint, current_app, request, send_file

kiosk_bp = Blueprint("kiosk", __name__)


@kiosk_bp.get("/api/kiosk/qr")
def kiosk_qr():
    base_url = current_app.config["PUBLIC_BASE_URL"] or request.host_url.rstrip("/")
    image = qrcode.make(f"{base_url}/?mode=qr")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)

    response = send_file(buffer, mimetype="image/png", max_age=300)
    response.headers["Cache-Control"] = "public, max-age=300"
    return response
