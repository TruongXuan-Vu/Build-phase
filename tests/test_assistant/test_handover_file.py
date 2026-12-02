"""Ghi chú bàn giao từ FILE giáo án (.docx/.pdf/.txt): trợ lý soạn bản nháp, không ghi gì; người dạy thay chỉ thấy ghi
chú khi đơn đang ở trạng thái đã duyệt. Giáo án đều tổng hợp; không có LLM (bộ tách bằng luật)."""

import io
import sys
import zipfile
import zlib

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.errors import ValidationFailed
from src.db.models import Case, LessonHandover
from src.services import document_text as dt
from src.services import handover as hv
from tests.test_cases.test_agent_tools import ctx_for
from tests.test_cases.test_handover import PLAN, approved, llm_off  # noqa: F401  (fixture dùng lại)

API = "/api/v1/cases"
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def make_docx(lines: list[str]) -> bytes:
    paras = "".join(f"<w:p><w:r><w:t>{ln}</w:t></w:r></w:p>" for ln in lines)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><w:document {W}><w:body>{paras}</w:body></w:document>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


def make_pdf(lines: list[str], compress: bool = True) -> bytes:
    ops = "BT /F1 12 Tf " + " ".join(f"({ln}) Tj T*" for ln in lines) + " ET"
    body = zlib.compress(ops.encode("latin-1")) if compress else ops.encode("latin-1")
    filt = b"/Filter /FlateDecode " if compress else b""
    return (
        b"%PDF-1.4\n1 0 obj << /Length " + str(len(body)).encode() + b" " + filt + b">>\nstream\n" + body
        + b"\nendstream\nendobj\n%%EOF"
    )  # fmt: skip


# ---------- đọc chữ từ file ----------


def test_docx_text_keeps_paragraph_order():
    text = dt.extract_text("giao-an.docx", make_docx(["Tiết 1 lớp 6A: Bài 5", "Bài tập: bài 1 trang 12"]))
    assert text == "Tiết 1 lớp 6A: Bài 5\nBài tập: bài 1 trang 12"


@pytest.mark.parametrize("compress", [True, False])
def test_simple_pdf_text_is_read_without_extra_libraries(compress):
    data = make_pdf(["Tiet 1 lop 6A: Bai 5 Phuong trinh", "Bai tap: bai 1 trang 12"], compress)
    assert dt._pdf_simple(data) == "Tiet 1 lop 6A: Bai 5 Phuong trinh\nBai tap: bai 1 trang 12"


def test_txt_in_utf8_and_windows_vietnamese():
    assert dt.extract_text("a.txt", "Tiết 1 lớp 6A: ôn tập chương 1".encode()) == "Tiết 1 lớp 6A: ôn tập chương 1"
    legacy = "Bài ôn: đơn, chép bài, Toán 6A"  # chỉ dùng ký tự có sẵn trong bảng mã cp1258
    assert dt.extract_text("a.txt", legacy.encode("cp1258")) == legacy


@pytest.mark.parametrize(
    ("name", "data", "hint"),
    [
        ("giao-an.doc", b"x" * 100, ".docx"),
        ("anh.png", b"x" * 100, ".docx, .pdf"),
        ("a.docx", b"khong phai zip" * 10, "hỏng"),
        ("scan.pdf", b"%PDF-1.4\n%%EOF" * 5, "scan"),
        ("a.txt", b"", "trống"),
        ("a.txt", b"x" * (dt.MAX_UPLOAD_BYTES + 1), "MB"),
    ],
)
def test_unreadable_files_get_a_clear_reason(name, data, hint):
    with pytest.raises(ValidationFailed, match=hint.replace(".", r"\.")):
        dt.extract_text(name, data)


def test_zip_bomb_is_refused(monkeypatch):
    monkeypatch.setattr(dt, "MAX_UNPACKED_BYTES", 100)
    with pytest.raises(ValidationFailed, match="giải nén"):
        dt.extract_text("a.docx", make_docx(["Tiết 1 lớp 6A: " + "Bài 5 " * 50]))


# ---------- endpoint: bản nháp từ file, không ghi gì ----------


async def upload(client, auth, case, data, filename="giao-an.docx", who="u-teacher"):
    return await client.post(
        f"{API}/{case['id']}/handover/draft-file", params={"filename": filename}, content=data, headers=auth(who)
    )


def saved_notes(engine):
    with Session(engine) as s:
        return list(s.scalars(select(LessonHandover)))


async def test_uploaded_docx_becomes_a_draft_card_and_nothing_is_saved(client, auth, engine, approved, llm_off):  # noqa: F811
    case, a, b, c = approved
    r = await upload(client, auth, case, make_docx(PLAN.split("\n")))
    assert r.status_code == 200, r.text
    card = r.json()
    assert card["type"] == "handover_draft"
    body = next(x for x in card["actions"] if x["id"] == "confirm_handover")["body_template"]
    by = {n["period_id"]: n for n in body["notes"]}
    assert by[a]["lesson_title"] == "Bài 5 Phương trình bậc nhất" and by[b]["lesson_title"] == "Bài 7 Tính chất hai tam giác"
    assert saved_notes(engine) == []  # người nghỉ phải xem lại rồi bấm lưu


async def test_only_the_requester_can_upload_and_the_file_is_checked(client, auth, approved, llm_off):  # noqa: F811
    case, *_ = approved
    assert (await upload(client, auth, case, make_docx(PLAN.split("\n")), who="u-teacher2")).status_code in (403, 404)
    bad = await upload(client, auth, case, b"x" * 100, filename="giao-an.doc")
    assert bad.status_code == 400 and bad.json()["error"]["fields"] == ["file"]
    too_big = await upload(client, auth, case, b"x" * (dt.MAX_UPLOAD_BYTES + 1), filename="a.txt")
    assert too_big.status_code == 400


def test_many_small_flate_streams_cannot_inflate_past_the_whole_file_limit(monkeypatch):
    """Giới hạn giải nén tính trên CẢ file, không phải từng luồng: nhiều luồng nhỏ nén cao không làm phình RAM/CPU."""
    monkeypatch.setattr(dt, "MAX_UNPACKED_BYTES", 200_000)
    ops = b"BT (" + b"A" * 50_000 + b") Tj ET"  # mỗi luồng ~50 KB sau giải nén, dưới giới hạn của một luồng
    body = zlib.compress(ops)
    one = b"1 0 obj << /Length " + str(len(body)).encode() + b" /Filter /FlateDecode >>\nstream\n" + body + b"\nendstream\nendobj\n"
    data = b"%PDF-1.4\n" + one * 40 + b"%%EOF"  # 40 luồng: ~2 MB nếu giải nén hết
    inflated: list[int] = []
    real = dt._inflate

    def counting(raw, budget=None):
        out, used = real(raw, budget) if budget is not None else real(raw)
        inflated.append(used)
        return out, used

    monkeypatch.setattr(dt, "_inflate", counting)
    monkeypatch.setattr(dt, "MAX_EXTRACTED_CHARS", 10**9)  # chỉ hạn mức giải nén (tính cả file) chặn được
    text = dt._pdf_simple(data)
    assert sum(inflated) <= dt.MAX_UNPACKED_BYTES and len(text) <= dt.MAX_UNPACKED_BYTES
    monkeypatch.setattr(dt, "MAX_EXTRACTED_CHARS", 60_000)  # và tổng chữ lấy ra cũng có trần
    assert len(dt._pdf_simple(data)) <= 60_000


class _CountingDecompress:
    """Bọc zlib.decompressobj: đếm MỌI byte zlib thật sự giải nén, kể cả luồng bị bỏ vì vượt hạn mức."""

    def __init__(self, real, total: list[int]):
        self._d, self._total = real(), total

    def decompress(self, data, max_length=0):
        before = self._d.copy()
        try:
            out = self._d.decompress(data, max_length)
        except zlib.error:  # zlib đã nhả byte rồi mới gặp chỗ hỏng: đo lại phần đó bằng bản sao, nạp từng mẩu nhỏ
            done = 0
            for i in range(0, len(data), 256):
                try:
                    done += len(before.decompress(data[i : i + 256], max(max_length - done, 0) if max_length else 0))
                except zlib.error:
                    break
            self._total[0] += done
            raise
        self._total[0] += len(out)
        return out

    def __getattr__(self, name):
        return getattr(self._d, name)


def _corrupt_after(payload: bytes) -> bytes:
    """Luồng Flate nhả hết `payload` rồi mới hỏng (zlib.error ở phần đuôi)."""
    c = zlib.compressobj(9)
    return c.compress(payload) + c.flush(zlib.Z_SYNC_FLUSH) + b"\xff" * 64


@pytest.mark.parametrize("corrupt_tail", [False, True])
def test_streams_bigger_than_the_remaining_budget_still_use_it_up(monkeypatch, corrupt_tail):
    """Luồng to hơn phần hạn mức còn lại: phần đã giải nén vẫn trừ vào hạn mức của cả file, nên luồng sau không được
    giải nén thêm tới trần nữa (trước đây 243 luồng × 20 MB = ~5 GB giải nén cho một request). Luồng hỏng giữa chừng
    (zlib.error sau khi đã nhả nhiều byte) cũng bị tính."""
    monkeypatch.setattr(dt, "MAX_UNPACKED_BYTES", 1_000_000)
    if corrupt_tail:
        body = _corrupt_after(b"BT (A) Tj ET" + b"0" * 600_000)  # mỗi luồng nhả ~600 KB rồi hỏng
    else:
        body = zlib.compress(b"BT (A) Tj ET" + b"0" * 1_100_000, 9)  # mỗi luồng to hơn cả hạn mức của file
    one = b"1 0 obj << /Filter /FlateDecode >>\nstream\n" + body + b"\nendstream\nendobj\n"
    data = b"%PDF-1.4\n" + one * 30 + b"%%EOF"
    total = [0]
    real = zlib.decompressobj
    monkeypatch.setattr(dt.zlib, "decompressobj", lambda *a, **k: _CountingDecompress(real, total))
    dt._pdf_simple(data)
    assert total[0] <= dt.MAX_UNPACKED_BYTES


@pytest.mark.parametrize("image_filter", [b"/FlateDecode", b"/DCTDecode"])
def test_big_embedded_image_does_not_reject_a_pdf_with_text_without_pypdf(monkeypatch, image_filter):
    """Máy chủ không có pypdf: ảnh trong PDF (nén Flate to hơn hạn mức giải nén, hay JPEG) không phải luồng chữ nên không
    bị giải nén và không ăn hạn mức; chữ ở luồng sau vẫn đọc được."""
    monkeypatch.setitem(sys.modules, "pypdf", None)  # import pypdf -> ImportError
    if image_filter == b"/FlateDecode":
        img = zlib.compress(b"\0" * (dt.MAX_UNPACKED_BYTES + 1024 * 1024), 9)  # ~21 MB sau giải nén
    else:
        img = b"\xff\xd8\xff\xe0" + bytes(range(256)) * 64 + b"BT (rac) Tj ET\xff\xd9"
    image = (
        b"1 0 obj\n<< /Type /XObject /Subtype /Image /Width 4096 /Height 5376 /ColorSpace /DeviceGray "
        b"/BitsPerComponent 8 /Filter " + image_filter + b" /Length " + str(len(img)).encode() + b" >>\nstream\n"
        + img + b"\nendstream\nendobj\n"
    )  # fmt: skip
    text = make_pdf(["Tiet 1 lop 6A: Bai 5 Phuong trinh", "Bai tap: bai 1 trang 12"])
    data = text.replace(b"%PDF-1.4\n", b"%PDF-1.4\n" + image).replace(b"1 0 obj <<", b"2 0 obj <<")
    assert len(data) <= dt.MAX_UPLOAD_BYTES
    assert dt.extract_text("giao-an.pdf", data) == "Tiet 1 lop 6A: Bai 5 Phuong trinh\nBai tap: bai 1 trang 12"


def test_a_text_stream_past_the_inflate_limit_is_still_refused(monkeypatch):
    """Bỏ qua ảnh không nới chặn bom nén: luồng chữ vượt hạn mức vẫn không được giải nén."""
    monkeypatch.setitem(sys.modules, "pypdf", None)
    monkeypatch.setattr(dt, "MAX_UNPACKED_BYTES", 1000)
    data = make_pdf(["Tiet 1 lop 6A: Bai 5 " + "x" * 2000])
    with pytest.raises(ValidationFailed, match="Không đọc được chữ"):
        dt.extract_text("giao-an.pdf", data)


async def test_no_permission_means_the_file_body_is_not_read(client, auth, approved, llm_off):  # noqa: F811
    case, *_ = approved
    read = []

    async def body():
        read.append(True)
        yield make_docx(PLAN.split("\n"))

    r = await client.post(
        f"{API}/{case['id']}/handover/draft-file",
        params={"filename": "giao-an.docx"},
        content=body(),
        headers=auth("u-teacher2"),
    )
    assert r.status_code in (403, 404) and read == []


async def test_upload_before_approval_is_refused(client, auth, new_case):
    case = await new_case()
    r = await upload(client, auth, case, PLAN.encode(), filename="giao-an.txt")
    assert r.status_code == 409


# ---------- người dạy thay chỉ thấy khi đơn đang ở trạng thái đã duyệt ----------


async def test_substitute_sees_notes_only_while_the_case_is_approved(client, auth, engine, approved):  # noqa: F811
    case, a, *_ = approved
    note = {"period_id": a, "lesson_title": "Bài 5", "version": 0}
    r = await client.post(f"{API}/{case['id']}/handover", json={"notes": [note]}, headers=auth("u-teacher"))
    assert r.status_code == 200, r.text
    sub = ctx_for(engine, "u-teacher3").user
    owner = ctx_for(engine, "u-teacher").user
    cfg = ctx_for(engine, "u-teacher").cfg
    with Session(engine) as s:
        row = s.get(Case, case["id"])
        assert [n.case_period_id for n in hv.visible_notes(s, sub, row, cfg)] == [a]
        row.state = "cancelled"  # vd đơn được duyệt xin hủy nghỉ: người thay không còn thấy giáo án
        assert hv.visible_notes(s, sub, row, cfg) == []
        assert [n.case_period_id for n in hv.visible_notes(s, owner, row, cfg)] == [a]  # người nghỉ vẫn thấy
        s.rollback()
