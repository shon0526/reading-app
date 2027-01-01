import logging
from uuid import UUID

import httpx
from pydantic import TypeAdapter

from app.auth import CurrentUser
from app.schemas import BookIn, ItemOut, ItemType, SiteIn
from app.supabase import rest_client

logger = logging.getLogger(__name__)

_SELECT = ",".join(ItemOut.model_fields)
_ITEMS = TypeAdapter(list[ItemOut])


class DataApiUnavailable(Exception):
    pass


class DataApiError(Exception):
    pass


def _error_code(res: httpx.Response) -> str | None:
    try:
        return res.json().get("code")
    except (ValueError, AttributeError):
        return None


def _request(user: CurrentUser, method: str, **kwargs) -> list[ItemOut]:
    try:
        with rest_client(user.access_token) as client:
            res = client.request(method, "/items", **kwargs)
    except httpx.TransportError as e:
        logger.warning("Data API に接続できません: %s", type(e).__name__)
        raise DataApiUnavailable from None

    if not res.is_success:
        logger.error("Data API error: status=%s code=%s", res.status_code, _error_code(res))
        raise DataApiUnavailable if res.is_server_error else DataApiError

    return _ITEMS.validate_json(res.content)


def get_item(user: CurrentUser, item_type: ItemType, item_id: UUID) -> ItemOut | None:
    params = {
        "id": f"eq.{item_id}",
        "user_id": f"eq.{user.id}",
        "type": f"eq.{item_type}",
        "select": _SELECT,
    }
    items = _request(user, "GET", params=params)
    return items[0] if items else None


def create_item(user: CurrentUser, item_type: ItemType, data: BookIn | SiteIn) -> ItemOut:
    items = _request(
        user,
        "POST",
        params={"select": _SELECT},
        json={**data.model_dump(), "user_id": user.id, "type": item_type},
        headers={"Prefer": "return=representation"},
    )
    return items[0]
