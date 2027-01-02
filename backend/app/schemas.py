import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict
from pydantic_core import PydanticCustomError

ItemType = Literal["book", "site"]
Status = Literal["want_to_read", "reading", "done"]

TITLE_MAX = 200
URL_MAX = 2048
MEMO_MAX = 10000
TAG_MAX_LENGTH = 30
TAG_MAX_COUNT = 10

# JavaScript の trim() が削除する空白文字。フロントと API で前後の空白の扱いをそろえる
_JS_WHITESPACE = (
    "\t\n\v\f\r \u00a0\u1680"
    "\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)
_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


def _strip(value: str) -> str:
    return value.strip(_JS_WHITESPACE)


def _check_chars(value: str) -> None:
    if _UNSTORABLE.search(value):
        raise PydanticCustomError("invalid_characters", "使用できない文字が含まれています")


def _title(value: str) -> str:
    value = _strip(value)
    if not value:
        raise PydanticCustomError("title_required", "タイトルを入力してください")
    _check_chars(value)
    if len(value) > TITLE_MAX:
        raise PydanticCustomError("title_too_long", f"タイトルは{TITLE_MAX}文字以内で入力してください")
    return value


def _check_url(value: str) -> None:
    _check_chars(value)
    if not value.startswith(("http://", "https://")):
        raise PydanticCustomError(
            "url_scheme", "URLは http:// または https:// で始まる形式で入力してください"
        )
    if len(value) > URL_MAX:
        raise PydanticCustomError("url_too_long", f"URLは{URL_MAX}文字以内で入力してください")


def _optional_url(value: str | None) -> str | None:
    value = _strip(value or "")
    if not value:
        return None
    _check_url(value)
    return value


def _required_url(value: str) -> str:
    value = _strip(value)
    if not value:
        raise PydanticCustomError("url_required", "URLを入力してください")
    _check_url(value)
    return value


def _memo(value: str | None) -> str | None:
    value = _strip(value or "")
    if not value:
        return None
    _check_chars(value)
    if len(value) > MEMO_MAX:
        raise PydanticCustomError("memo_too_long", f"メモは{MEMO_MAX:,}文字以内で入力してください")
    return value


def _tags(values: list[str]) -> list[str]:
    tags = list(dict.fromkeys(tag for tag in map(_strip, values) if tag))
    if len(tags) > TAG_MAX_COUNT:
        raise PydanticCustomError("too_many_tags", f"タグは{TAG_MAX_COUNT}個までです")
    for tag in tags:
        _check_chars(tag)
    if any(len(tag) > TAG_MAX_LENGTH for tag in tags):
        raise PydanticCustomError("tag_too_long", f"1つのタグは{TAG_MAX_LENGTH}文字以内で入力してください")
    return tags


class ItemBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, AfterValidator(_title)]
    memo: Annotated[str | None, AfterValidator(_memo)] = None
    status: Status | None = None
    tags: Annotated[list[str], AfterValidator(_tags)] = []


class BookIn(ItemBase):
    url: Annotated[str | None, AfterValidator(_optional_url)] = None


class SiteIn(ItemBase):
    url: Annotated[
        str,
        BeforeValidator(lambda value: "" if value is None else value),
        AfterValidator(_required_url),
    ]


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    url: str | None
    memo: str | None
    status: Status | None
    tags: list[str]
    created_at: datetime
    updated_at: datetime
