from uuid import UUID

from sqlalchemy import select

from app.auth import CurrentUser
from app.db import user_session
from app.models import Item
from app.schemas import BookIn, ItemOut, ItemType, SiteIn


def get_item(user: CurrentUser, item_type: ItemType, item_id: UUID) -> ItemOut | None:
    query = select(Item).where(
        Item.id == item_id, Item.user_id == UUID(user.id), Item.type == item_type)
    with user_session(user) as session:
        item = session.scalar(query)
        return ItemOut.model_validate(item) if item else None


def create_item(user: CurrentUser, item_type: ItemType, data: BookIn | SiteIn) -> ItemOut:
    with user_session(user) as session:
        item = Item(**data.model_dump(), user_id=UUID(user.id), type=item_type)
        session.add(item)
        session.flush()
        return ItemOut.model_validate(item)
