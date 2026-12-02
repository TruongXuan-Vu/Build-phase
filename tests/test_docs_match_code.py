"""Tài liệu chỉ nhắc endpoint và khóa pack mà code đang có.

Bỏ một tính năng (ủy quyền duyệt 02/12/2026) mà quên tài liệu là lỗi lặp lại nhiều lần: router `/delegations` đã xóa
nhưng api-contract.md, card-schema.md vẫn liệt kê; pack-schema.md vẫn mẫu `allow_delegation`, `delegate_role`. Test này
đọc lại tài liệu và so với nguồn sự thật: bảng route của FastAPI và model Pydantic của pack.

Dòng nhắc endpoint chưa có hay đã bỏ thì ghi rõ ngay trên dòng đó ("chưa làm", "chưa có", "đã bỏ", "không còn").
"""

import re
from pathlib import Path

import pytest
import yaml
from pydantic import BaseModel

from src.main import app
from src.packs.loader import parse_pack
from src.packs.models import ApprovalRule

ROOT = Path(__file__).resolve().parents[1]
DOCS = sorted(
    p.relative_to(ROOT)
    for p in [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]
    if p.name not in {"HANDOFF.md"}  # ghi chú bàn giao, không commit
)

ENDPOINT = re.compile(r"\b(GET|POST|PUT|PATCH|DELETE)\b`?(?: *\| *`| +`?)(/[A-Za-z0-9_{}/:.-]*[A-Za-z0-9_}])")
NOT_IN_CODE = re.compile(r"chưa làm|chưa có|đã bỏ|không còn|\|\s*bỏ\s*\|", re.IGNORECASE)


def _shape(path: str) -> str:
    path = re.sub(r"^/api/v1", "", path)
    path = re.sub(r"\{[^}]*\}", "{}", path)
    return re.sub(r"/\w+:\{\}", "/{}", path)  # /threads/case:{id} là /threads/{thread_id}


def _routes() -> set[tuple[str, str]]:
    return {(method.upper(), _shape(path)) for path, ops in app.openapi()["paths"].items() for method in ops}


def test_every_endpoint_named_in_the_docs_exists():
    routes = _routes()
    stale = []
    for doc in DOCS:
        for n, line in enumerate((ROOT / doc).read_text(encoding="utf-8").splitlines(), 1):
            if NOT_IN_CODE.search(line):
                continue
            for m in ENDPOINT.finditer(line):
                if (m.group(1), _shape(m.group(2))) not in routes:
                    stale.append(f"{doc}:{n}: {m.group(1)} {m.group(2)}")
    assert not stale, (
        "Tài liệu nhắc endpoint không có trong app (src/api/*). Sửa tài liệu theo route thật, xóa phần của tính năng đã "
        "bỏ, hoặc ghi 'chưa làm'/'đã bỏ' ngay trên dòng đó:\n  " + "\n  ".join(stale)
    )


def _pack_schema() -> str:
    return (ROOT / "docs" / "pack-schema.md").read_text(encoding="utf-8")


def test_the_pack_example_in_pack_schema_loads():
    example = re.search(r"```yaml\n(.*?)```", _pack_schema(), re.DOTALL)
    assert example, "docs/pack-schema.md phải có khối ```yaml mẫu của pack"
    parse_pack(yaml.safe_load(example.group(1)), "docs/pack-schema.md (khối yaml mẫu)")


def _has_key(model: type[BaseModel], dotted: str) -> bool:
    head, _, rest = dotted.partition(".")
    field = model.model_fields.get(head)
    if field is None:
        return False
    if not rest:
        return True
    sub = field.annotation
    return isinstance(sub, type) and issubclass(sub, BaseModel) and _has_key(sub, rest)


@pytest.mark.parametrize(
    "key",
    re.findall(
        r"^\| `([\w.]+)` \|",
        _pack_schema().split("## Khóa của khối `approval`", 1)[1].split("\n## ", 1)[0],
        re.MULTILINE,
    ),
)
def test_every_approval_key_documented_is_read_by_the_pack_model(key):
    assert _has_key(ApprovalRule, key), (
        f"docs/pack-schema.md ghi khóa approval.{key} nhưng src/packs/models.py::ApprovalRule không có; xóa dòng hoặc "
        "chuyển sang mục 'Khóa đã bỏ'"
    )
