"""Supabase clients.

CRITICAL CONCEPT:
- get_user_client(jwt) uses the ANON key + the user's JWT.
  PostgREST sets auth.uid() from that JWT, so RLS applies. USE THIS IN THE API.
- get_admin_client() uses the SERVICE ROLE key and bypasses RLS.
  Only for migrations, seeding, and background admin jobs.
"""
from supabase import Client, create_client
from app.config import get_settings


def get_user_client(access_token: str) -> Client:
    if not access_token:
        raise ValueError("A Supabase user JWT is required for RLS-protected access")
    s = get_settings()
    client = create_client(s.supabase_url, s.supabase_anon_key)
    # Attach the JWT only to PostgREST (lowercase apikey + Bearer token).
    # Do NOT call client.auth.set_session(): supabase-auth 2.34.x sends an
    # `apiKey` header on /auth/v1/user that GoTrue rejects with 401.
    client.postgrest.auth(access_token)
    return client


def get_admin_client() -> Client:
    s = get_settings()
    if not s.supabase_service_role_key:
        raise ValueError("SUPABASE_SERVICE_ROLE_KEY is not configured")
    return create_client(s.supabase_url, s.supabase_service_role_key)