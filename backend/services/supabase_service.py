"""Supabase client factory used by backend routes."""
from flask import current_app
from supabase import create_client


def get_supabase_client():
    """Return an injected test client or create the configured Supabase client."""
    client = current_app.config.get("SUPABASE_CLIENT")
    if client is not None:
        return client

    url = current_app.config["SUPABASE_URL"]
    key = current_app.config["SUPABASE_SECRET_KEY"]
    if not url or not key:
        raise RuntimeError("Supabase credentials are not configured.")

    return create_client(url, key)
