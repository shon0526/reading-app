import httpx

from app.config import get_settings


def rest_client(access_token: str) -> httpx.Client:
    s = get_settings()
    return httpx.Client(
        base_url=f"{s.supabase_url.rstrip('/')}/rest/v1",
        headers={"apikey": s.supabase_publishable_key, "Authorization": f"Bearer {access_token}"},
        timeout=10,
    )
