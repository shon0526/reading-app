from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

from app.models import Item


def sql_type(column_type):
    return column_type.compile(dialect=postgresql.dialect())


def test_item_matches_table(admin_engine):
    table = inspect(admin_engine)
    columns = table.get_columns("items", schema="public")
    model = Item.__table__

    assert {c.name: (sql_type(c.type), c.nullable) for c in model.columns} == {
        c["name"]: (sql_type(c["type"]), c["nullable"]) for c in columns}
    assert [c.name for c in model.primary_key] == (
        table.get_pk_constraint("items", schema="public")["constrained_columns"])

    with_default = {c["name"] for c in columns if c["default"]}
    assert {c.name for c in model.columns if c.server_default} <= with_default
