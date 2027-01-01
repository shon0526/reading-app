from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.auth import CurrentUser, get_current_user
from app.repository import create_item, get_item
from app.schemas import BookIn, ItemOut, ItemType, SiteIn

NOT_FOUND_MESSAGE = "データが見つかりません"


def create_items_router(item_type: ItemType) -> APIRouter:
    router = APIRouter()
    input_model = {"book": BookIn, "site": SiteIn}[item_type]

    @router.post("", status_code=201)
    def create(
        data: input_model, user: Annotated[CurrentUser, Depends(get_current_user)]
    ) -> ItemOut:
        return create_item(user, item_type, data)

    @router.get("/{item_id}")
    def read(item_id: UUID, user: Annotated[CurrentUser, Depends(get_current_user)]) -> ItemOut:
        item = get_item(user, item_type, item_id)
        if item is None:
            raise HTTPException(404, NOT_FOUND_MESSAGE)
        return item

    return router
