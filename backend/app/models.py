from datetime import datetime
from uuid import UUID

from sqlalchemy import TIMESTAMP, FetchedValue, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {
        str: Text,
        list[str]: ARRAY(Text),
        datetime: TIMESTAMP(timezone=True),
    }


# 表の定義は Alembic で手書きする。FetchedValue の列は DB の既定値を使い、insert の後に読み込む
class Item(Base):
    __tablename__ = "items"
    __table_args__ = {"schema": "public"}

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=FetchedValue())
    user_id: Mapped[UUID]
    type: Mapped[str]
    title: Mapped[str]
    url: Mapped[str | None]
    memo: Mapped[str | None]
    status: Mapped[str | None]
    tags: Mapped[list[str]]
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    updated_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
