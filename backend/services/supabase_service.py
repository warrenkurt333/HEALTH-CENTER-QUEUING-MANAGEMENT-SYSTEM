"""Supabase service access facade.

Routes use backend.extensions.get_supabase_client so test clients can be injected
without opening a network connection.
"""
from backend.extensions import get_supabase_client

__all__ = ["get_supabase_client"]
