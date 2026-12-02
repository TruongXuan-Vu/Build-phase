"""`ToolContext.read_only_session` chặn mọi đường ghi, kể cả khi tool nuốt lỗi rồi commit.

SQLite luôn chạy; Postgres chỉ chạy khi có P069_TEST_PG_URL (test tạo bảng rồi xóa đi, nên chỉ trỏ vào DB thử)."""

import os

import pytest
from sqlalchemy import create_engine, text, update
from sqlalchemy.orm import Session

from src.agents.tools.context import ReadOnlyToolError, ToolContext
from src.core.approval_config import get_approval_config
from src.core.auth import CurrentUser
from src.db.base import Base
from src.db.models import User
from src.packs.loader import get_pack

PG_URL = os.environ.get("P069_TEST_PG_URL")
OWNER = CurrentUser(id="u1", tenant_id="t1", email="u1@x.vn", name="Tên gốc", role="teacher", teacher_id=None)


def _add_row(s):
    s.add(User(id="u2", tenant_id="t1", email="u2@x.vn", name="Thêm lén", role="teacher", password_hash="x"))
    s.flush()


def _edit_row(s):
    s.get(User, "u1").name = "Sửa lén"
    s.flush()


def _raw_cursor(s):
    s.connection().connection.cursor().execute("UPDATE users SET name = 'Sửa lén'")


def _sql(*statements):
    def run(s):
        errors = []
        for statement in statements:
            try:
                s.execute(text(statement))
            except Exception as exc:
                errors.append(exc)
                s.rollback()
        if errors:
            raise errors[0]

    return run


EDIT = "UPDATE users SET name = 'Sửa lén'"
WRITES = {
    "orm_insert": _add_row,
    "orm_update": _edit_row,
    "bulk_update": lambda s: s.execute(update(User).values(name="Sửa lén")),
    "core_update": lambda s: s.connection().execute(update(User.__table__).values(name="Sửa lén")),
    "query_delete": lambda s: s.query(User).delete(),
    "text_update": _sql(EDIT),
    "text_update_returning": _sql(f"{EDIT} RETURNING id"),
    "text_ddl": _sql("CREATE TABLE lén (id int)"),
    "raw_cursor": _raw_cursor,
}
PG_WRITES = {
    "writing_cte": _sql(f"WITH x AS ({EDIT} RETURNING id) SELECT * FROM x"),
    "select_into": _sql("SELECT * INTO users_copy FROM users"),
    "turn_read_write": _sql("SET TRANSACTION READ WRITE", EDIT),
    "set_config": _sql("SELECT set_config('transaction_read_only', 'off', false)", EDIT),
    "begin_read_write": _sql("BEGIN READ WRITE", EDIT),
    "several_statements": _sql(f"SELECT 1; COMMIT; BEGIN READ WRITE; {EDIT}; COMMIT"),
}
SQLITE_WRITES = {
    "writing_cte": _sql("WITH x AS (SELECT 1) UPDATE users SET name = 'Sửa lén'"),
    "pragma_off": _sql("PRAGMA query_only = OFF", EDIT),
}

ROUTES = [pytest.param("sqlite", w, id=f"sqlite-{n}") for n, w in {**WRITES, **SQLITE_WRITES}.items()] + [
    pytest.param(
        "postgres", w, id=f"postgres-{n}",
        marks=pytest.mark.skipif(not PG_URL, reason="cần P069_TEST_PG_URL trỏ tới Postgres thử"),
    )
    for n, w in {**WRITES, **PG_WRITES}.items()
]  # fmt: skip


@pytest.fixture
def make_engine(tmp_path):
    engines = []

    def make(kind):
        url = PG_URL if kind == "postgres" else f"sqlite:///{tmp_path / 'db.sqlite'}"
        engine = create_engine(url, pool_size=1, max_overflow=0, pool_timeout=5)
        engines.append(engine)
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        with Session(engine) as s:
            s.add(User(id="u1", tenant_id="t1", email="u1@x.vn", name="Tên gốc", role="teacher", password_hash="x"))
            s.commit()
        return engine

    yield make
    for engine in engines:
        Base.metadata.drop_all(engine)
        engine.dispose()


def _ctx(engine) -> ToolContext:
    return ToolContext(user=OWNER, cfg=get_approval_config(), pack=get_pack(), session_factory=lambda: Session(bind=engine))


def _names(engine) -> list[str]:
    with engine.connect() as conn:
        return list(conn.execute(text("SELECT name FROM users ORDER BY id")).scalars())


@pytest.mark.parametrize(("kind", "write"), ROUTES)
def test_no_route_through_the_tool_session_can_write(make_engine, kind, write):
    engine = make_engine(kind)
    errors = []
    with _ctx(engine).read_only_session() as s:
        for _ in range(2):
            try:
                write(s)
                s.commit()
            except Exception as exc:
                errors.append(exc)
                s.rollback()
    assert _names(engine) == ["Tên gốc"]
    assert len(errors) == 2


@pytest.mark.parametrize(
    "kind",
    [
        "sqlite",
        pytest.param("postgres", marks=pytest.mark.skipif(not PG_URL, reason="cần P069_TEST_PG_URL trỏ tới Postgres thử")),
    ],
)
def test_reads_work_and_the_pooled_connection_is_writable_again_afterwards(make_engine, kind):
    engine = make_engine(kind)
    with _ctx(engine).read_only_session() as s:
        assert s.get(User, "u1").name == "Tên gốc"
        with pytest.raises(ReadOnlyToolError):
            s.execute(update(User).values(name="Sửa lén"))
    with Session(engine) as s:
        s.get(User, "u1").name = "Tên mới"
        s.commit()
    assert _names(engine) == ["Tên mới"]
