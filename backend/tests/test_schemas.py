from datetime import datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.schemas import BookIn, ItemOut, SiteIn

URL = "https://example.com/"
INVALID_CHARS = "使用できない文字が含まれています"
JS_WHITESPACE = (
    "\t\n\v\f\r \u00a0\u1680"
    "\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)


def book(**values):
    return BookIn.model_validate({"title": "本", **values})


def site(**values):
    return SiteIn.model_validate({"title": "サイト", "url": URL, **values})


def errors(model, data):
    with pytest.raises(ValidationError) as e:
        model.model_validate(data)
    return {err["loc"][0]: err["msg"] for err in e.value.errors()}


def url_of(length):
    return URL + "a" * (length - len(URL))


def tags_of(count):
    return [f"t{i}" for i in range(count)]


def test_defaults():
    assert book().model_dump() == {
        "title": "本", "url": None, "memo": None, "status": None, "tags": [],
    }


def test_strips_the_same_characters_as_js_trim():
    def pad(value):
        return JS_WHITESPACE + value + JS_WHITESPACE

    item = book(title=pad("本"), url=pad(URL), memo=pad("メモ"), tags=[pad("a")])
    assert (item.title, item.url, item.memo, item.tags) == ("本", URL, "メモ", ["a"])


@pytest.mark.parametrize("title", ["", "   ", "\ufeff"])
def test_title_is_required(title):
    assert errors(BookIn, {"title": title}) == {"title": "タイトルを入力してください"}


@pytest.mark.parametrize("title", ["a", "a" * 200, "😀" * 200, "\u001c", "\u0085"])
def test_title_accepted(title):
    assert book(title=title).title == title


def test_title_too_long():
    assert errors(BookIn, {"title": "a" * 201}) == {
        "title": "タイトルは200文字以内で入力してください"
    }


@pytest.mark.parametrize("url", [None, "", "  "])
def test_book_blank_url_becomes_null(url):
    assert book(url=url).url is None


def test_site_url_is_required_in_schema():
    assert "url" in SiteIn.model_json_schema()["required"]
    with pytest.raises(ValidationError) as e:
        SiteIn.model_validate({"title": "サイト"})
    assert [(err["type"], err["loc"]) for err in e.value.errors()] == [("missing", ("url",))]


@pytest.mark.parametrize("data", [{"url": None}, {"url": ""}, {"url": "  "}])
def test_site_rejects_blank_url(data):
    assert errors(SiteIn, {"title": "サイト", **data}) == {"url": "URLを入力してください"}


@pytest.mark.parametrize("model", [BookIn, SiteIn])
@pytest.mark.parametrize("url", ["HTTP://example.com", "javascript:alert(1)", "example.com"])
def test_url_must_start_with_http(model, url):
    assert errors(model, {"title": "t", "url": url}) == {
        "url": "URLは http:// または https:// で始まる形式で入力してください"
    }


@pytest.mark.parametrize("model", [BookIn, SiteIn])
def test_url_length(model):
    assert model(title="t", url=url_of(2048)).url == url_of(2048)
    assert errors(model, {"title": "t", "url": url_of(2049)}) == {
        "url": "URLは2048文字以内で入力してください"
    }


@pytest.mark.parametrize("memo", [None, "", " \n "])
def test_blank_memo_becomes_null(memo):
    assert book(memo=memo).memo is None


def test_memo_length():
    assert book(memo="a" * 10000).memo == "a" * 10000
    assert errors(BookIn, {"title": "t", "memo": "a" * 10001}) == {
        "memo": "メモは10,000文字以内で入力してください"
    }


def test_tags_are_stripped_and_deduplicated_in_order():
    assert book(tags=[" b ", "", "a", "b", "  "]).tags == ["b", "a"]


def test_tags_are_counted_after_deduplication():
    assert book(tags=[*tags_of(10), "t0", " t1", ""]).tags == tags_of(10)


def test_tag_count_and_length():
    assert book(tags=tags_of(10)).tags == tags_of(10)
    assert book(tags=["a" * 30]).tags == ["a" * 30]
    assert errors(BookIn, {"title": "t", "tags": tags_of(11)}) == {"tags": "タグは10個までです"}
    assert errors(BookIn, {"title": "t", "tags": ["a" * 31]}) == {
        "tags": "1つのタグは30文字以内で入力してください"
    }


@pytest.mark.parametrize("model", [BookIn, SiteIn])
@pytest.mark.parametrize("bad", ["\x00", "\ud800", "\udfff"])
@pytest.mark.parametrize("field", ["title", "url", "memo", "tags"])
def test_rejects_unstorable_characters(model, bad, field):
    value = URL + bad if field == "url" else [f"a{bad}"] if field == "tags" else f"a{bad}"
    data = {"title": "t", "url": URL, field: value}
    assert errors(model, data) == {field: INVALID_CHARS}


def test_emoji_is_accepted_in_every_field():
    item = book(title="😀", url=URL + "😀", memo="👨‍👩‍👧", tags=["🎉"])
    assert (item.title, item.url, item.memo, item.tags) == ("😀", URL + "😀", "👨‍👩‍👧", ["🎉"])


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"title": "\x00" * 201}, {"title": INVALID_CHARS}),
        ({"url": "ftp://\x00"}, {"url": INVALID_CHARS}),
        ({"url": "a" * 2049}, {"url": "URLは http:// または https:// で始まる形式で入力してください"}),
        ({"memo": "\x00" * 10001}, {"memo": INVALID_CHARS}),
        ({"tags": ["\x00", *tags_of(10)]}, {"tags": "タグは10個までです"}),
        ({"tags": ["a" * 31, "\x00"]}, {"tags": INVALID_CHARS}),
    ],
)
def test_error_priority(data, expected):
    assert errors(BookIn, {"title": "t", **data}) == expected


@pytest.mark.parametrize("model", [BookIn, SiteIn])
@pytest.mark.parametrize("field", ["id", "user_id", "type", "created_at", "updated_at"])
def test_rejects_extra_fields(model, field):
    data = {"title": "t", "url": URL, field: "x"}
    assert errors(model, data) == {field: "Extra inputs are not permitted"}


def test_status():
    for status in [None, "want_to_read", "reading", "done"]:
        assert book(status=status).status == status
        assert site(status=status).status == status
    for status in ["", "unread"]:
        assert "status" in errors(BookIn, {"title": "t", "status": status})


def test_item_out_has_exactly_the_public_fields():
    row = {
        "id": "00000000-0000-0000-0000-000000000001",
        "user_id": "00000000-0000-0000-0000-00000000000a",
        "type": "book",
        "title": "本",
        "url": None,
        "memo": None,
        "status": None,
        "tags": [],
        "created_at": "2027-01-01T00:00:00.123456+00:00",
        "updated_at": "2027-01-01T00:00:00+00:00",
    }
    item = ItemOut.model_validate(row)
    assert set(item.model_dump()) == {
        "id", "title", "url", "memo", "status", "tags", "created_at", "updated_at",
    }
    assert isinstance(item.id, UUID)
    assert isinstance(item.created_at, datetime)
    assert isinstance(item.updated_at, datetime)
