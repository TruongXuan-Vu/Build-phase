"""Ghi chú bàn giao từ FILE giáo án (.docx/.pdf/.txt): trợ lý soạn bản nháp, không ghi gì; người dạy thay chỉ thấy ghi
chú khi đơn đang ở trạng thái đã duyệt. Giáo án đều tổng hợp; LLM là bộ tách giả (không gọi API)."""

import io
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


def _stream(body: bytes, extra: bytes = b"") -> bytes:
    return b"<< /Length %d " % len(body) + extra + b">>\nstream\n" + body + b"\nendstream"


def build_pdf(pages: list[list[bytes]], extra: list[bytes] = ()) -> bytes:
    """PDF hợp lệ: mỗi trang có danh sách luồng nội dung (đã kèm từ điển), `extra` là đối tượng thêm (ví dụ ảnh)."""
    font = b"<< /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >>"
    objs: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    kids = []
    for contents in pages:
        first = len(objs) + 2
        refs = b" ".join(b"%d 0 R" % (first + i) for i in range(len(contents)))
        kids.append(b"%d 0 R" % (len(objs) + 1))
        objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources " + font + b" /Contents [" + refs + b"] >>")
        objs.extend(contents)
    objs.extend(extra)
    objs[1] = b"<< /Type /Pages /Kids [" + b" ".join(kids) + b"] /Count %d >>" % len(pages)
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, xref)
    return bytes(out)


def text_ops(lines: list[str]) -> bytes:
    return ("BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({ln}) Tj T*" for ln in lines) + " ET").encode("latin-1")


def make_pdf(lines: list[str], compress: bool = True) -> bytes:
    ops = text_ops(lines)
    content = _stream(zlib.compress(ops), b"/Filter /FlateDecode ") if compress else _stream(ops)
    return build_pdf([[content]])


# ---------- đọc chữ từ file ----------


def test_docx_text_keeps_paragraph_order():
    text = dt.extract_text("giao-an.docx", make_docx(["Tiết 1 lớp 6A: Bài 5", "Bài tập: bài 1 trang 12"]))
    assert text == "Tiết 1 lớp 6A: Bài 5\nBài tập: bài 1 trang 12"


@pytest.mark.parametrize("compress", [True, False])
def test_pdf_text_is_read(compress):
    data = make_pdf(["Tiet 1 lop 6A: Bai 5 Phuong trinh", "Bai tap: bai 1 trang 12"], compress)
    assert dt.extract_text("giao-an.pdf", data) == "Tiet 1 lop 6A: Bai 5 Phuong trinh\nBai tap: bai 1 trang 12"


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


async def test_uploaded_docx_becomes_a_draft_card_and_nothing_is_saved(client, auth, engine, approved, monkeypatch):  # noqa: F811
    from src.services import llm

    case, a, b, c = approved
    seen = []

    def extract(text, catalog):  # bộ tách giả: nhận đúng chữ của file, trả ghi chú theo khóa tiết
        seen.append(text)
        return hv.LLMHandover(notes=[hv.LLMNote(period_key="p1", lesson_title="Bài 5"), hv.LLMNote(period_key="p2", lesson_title="Bài 7")])

    monkeypatch.setattr(llm, "llm_enabled", lambda: True)
    monkeypatch.setattr(hv, "llm_extract", extract)
    r = await upload(client, auth, case, make_docx(PLAN.split("\n")))
    assert r.status_code == 200, r.text
    card = r.json()
    assert card["type"] == "handover_draft" and seen == [PLAN]
    body = next(x for x in card["actions"] if x["id"] == "confirm_handover")["body_template"]
    by = {n["period_id"]: n for n in body["notes"]}
    assert by[a]["lesson_title"] == "Bài 5" and by[b]["lesson_title"] == "Bài 7" and body["source"] == "llm"
    assert saved_notes(engine) == []  # người nghỉ phải xem lại rồi bấm lưu


async def test_upload_when_the_llm_fails_returns_the_manual_entry_reminder(client, auth, engine, approved, monkeypatch):  # noqa: F811
    from src.services import llm

    def boom(text, catalog):
        raise RuntimeError("LLM hết hạn mức")

    monkeypatch.setattr(llm, "llm_enabled", lambda: True)
    monkeypatch.setattr(hv, "llm_extract", boom)
    case, *_ = approved
    r = await upload(client, auth, case, make_docx(PLAN.split("\n")))
    assert r.status_code == 200, r.text
    card = r.json()
    texts = [i["text"] for blk in card["blocks"] if blk["type"] == "impact_notes" for i in blk["items"]]
    assert hv.MANUAL_LLM_FAILED in texts and card["actions"] == []
    assert saved_notes(engine) == []


async def test_only_the_requester_can_upload_and_the_file_is_checked(client, auth, approved, llm_off):  # noqa: F811
    case, *_ = approved
    assert (await upload(client, auth, case, make_docx(PLAN.split("\n")), who="u-teacher2")).status_code in (403, 404)
    bad = await upload(client, auth, case, b"x" * 100, filename="giao-an.doc")
    assert bad.status_code == 400 and bad.json()["error"]["fields"] == ["file"]
    too_big = await upload(client, auth, case, b"x" * (dt.MAX_UPLOAD_BYTES + 1), filename="a.txt")
    assert too_big.status_code == 400


@pytest.mark.parametrize(("streams", "padding"), [(1, 1_200_000), (3, 400_000)])
def test_a_page_whose_content_inflates_past_the_limit_is_not_read(monkeypatch, streams, padding):
    monkeypatch.setattr(dt, "MAX_UNPACKED_BYTES", 1_000_000)
    ops = text_ops(["Tiet 1 lop 6A: Bai 5 Phuong trinh"]) + b" " * padding
    bomb = _stream(zlib.compress(ops, 9), b"/Filter /FlateDecode ")
    with pytest.raises(ValidationFailed, match="Không đọc được chữ"):
        dt.extract_text("giao-an.pdf", build_pdf([[bomb] * streams]))


def test_pages_past_the_content_budget_are_not_parsed(monkeypatch):
    monkeypatch.setattr(dt, "MAX_PDF_CONTENT_BYTES", 100)
    pages = [[_stream(text_ops([f"Trang {i} co noi dung giao an"]))] for i in (1, 2, 3)]
    text = dt.extract_text("giao-an.pdf", build_pdf(pages))
    assert "Trang 1 " in text and "Trang 3 " not in text


def test_only_the_first_pages_are_read():
    pages = [[_stream(text_ops([f"Trang {i} co noi dung giao an"]))] for i in range(1, dt.MAX_PDF_PAGES + 3)]
    text = dt.extract_text("giao-an.pdf", build_pdf(pages))
    assert f"Trang {dt.MAX_PDF_PAGES} " in text and f"Trang {dt.MAX_PDF_PAGES + 1} " not in text


@pytest.mark.parametrize("image_filter", [b"/FlateDecode", b"/DCTDecode"])
def test_big_embedded_image_does_not_reject_a_pdf_with_text(image_filter):
    if image_filter == b"/FlateDecode":
        img = zlib.compress(b"\0" * (dt.MAX_UNPACKED_BYTES + 1024 * 1024), 9)
    else:
        img = b"\xff\xd8\xff\xe0" + bytes(range(256)) * 64 + b"BT (rac) Tj ET\xff\xd9"
    image = _stream(
        img,
        b"/Type /XObject /Subtype /Image /Width 4096 /Height 5376 /ColorSpace /DeviceGray /BitsPerComponent 8 "
        b"/Filter " + image_filter + b" ",
    )
    content = _stream(zlib.compress(text_ops(["Tiet 1 lop 6A: Bai 5 Phuong trinh", "Bai tap: bai 1 trang 12"])), b"/Filter /FlateDecode ")
    data = build_pdf([[content]], extra=[image])
    assert len(data) <= dt.MAX_UPLOAD_BYTES
    assert dt.extract_text("giao-an.pdf", data) == "Tiet 1 lop 6A: Bai 5 Phuong trinh\nBai tap: bai 1 trang 12"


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
