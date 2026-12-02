"""Lấy chữ từ file giáo án tải lên (.docx, .pdf, .txt) để Trợ lý tách ghi chú bàn giao (src/services/handover.py).

Không thêm thư viện: .docx là file zip chứa XML (đọc bằng thư viện chuẩn); .pdf dùng `pypdf` nếu đã cài, không thì bộ
đọc đơn giản cho PDF có chữ (luồng nén Flate, toán tử Tj/TJ). PDF scan (ảnh) hoặc phông mã hóa riêng không đọc được: báo
rõ để người dùng dán nội dung. KHÔNG lưu file, KHÔNG log nội dung.
Chặn file quá lớn và "bom nén": giới hạn kích thước file tải lên và kích thước sau giải nén.
"""

from __future__ import annotations

import io
import re
import zipfile
import zlib
from xml.etree import ElementTree

from src.core.errors import ValidationFailed

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_UNPACKED_BYTES = 20 * 1024 * 1024
# Đọc tới đây là dừng: hơn hẳn giới hạn giáo án của bàn giao (handover.MAX_TEXT = 20000) để tầng gọi vẫn biết file dài
# quá và báo "chỉ đọc phần đầu"
MAX_EXTRACTED_CHARS = 40_000
MIN_TEXT_CHARS = 20
SUPPORTED = (".docx", ".pdf", ".txt")
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _ext(filename: str) -> str:
    name = (filename or "").strip().lower()
    return name[name.rfind(".") :] if "." in name else ""


def _txt(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1258", errors="replace")  # bảng mã tiếng Việt của Windows


def _docx(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > MAX_UNPACKED_BYTES:
                raise ValidationFailed("File giáo án quá lớn sau khi giải nén", fields=["file"])
            xml = z.read(info)
    except (zipfile.BadZipFile, KeyError):
        raise ValidationFailed("File .docx bị hỏng hoặc không phải tài liệu Word", fields=["file"]) from None
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        raise ValidationFailed("File .docx bị hỏng hoặc không phải tài liệu Word", fields=["file"]) from None
    lines: list[str] = []
    for p in root.iter(f"{_W}p"):  # đoạn văn, kể cả đoạn trong bảng, theo thứ tự trong tài liệu
        parts: list[str] = []
        for node in p.iter():
            if node.tag == f"{_W}t" and node.text:
                parts.append(node.text)
            elif node.tag == f"{_W}tab":
                parts.append("\t")
            elif node.tag in (f"{_W}br", f"{_W}cr"):
                parts.append("\n")
        lines.append("".join(parts))
    return "\n".join(lines)


_STREAM = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL)
# Ảnh (XObject /Subtype /Image, hay nén kiểu chỉ dành cho ảnh) không chứa chữ: không giải nén, không tính vào hạn mức
_IMAGE_STREAM = re.compile(rb"/Subtype\s*/Image\b|/(?:DCT|JPX|CCITTFax|JBIG2)Decode\b")
_DICT_LOOKBACK = 4096
_TEXT_BLOCK = re.compile(rb"BT(.*?)ET", re.DOTALL)
_TOKEN = re.compile(rb"\((?:\\.|[^\\)])*\)|\[|\]|T\*|Tj|TJ|'|\"|Td|TD|-?\d+(?:\.\d+)?")
_ESCAPES = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f", b"(": b"(", b")": b")", b"\\": b"\\"}


def _unescape(raw: bytes) -> bytes:
    out, i = bytearray(), 0
    while i < len(raw):
        c = raw[i : i + 1]
        if c == b"\\" and i + 1 < len(raw):
            nxt = raw[i + 1 : i + 2]
            if nxt in _ESCAPES:
                out += _ESCAPES[nxt]
                i += 2
                continue
            if m := re.match(rb"[0-7]{1,3}", raw[i + 1 : i + 4]):
                out.append(int(m.group(0), 8) & 0xFF)
                i += 1 + len(m.group(0))
                continue
            i += 1
            continue
        out += c
        i += 1
    return bytes(out)


def _pdf_string(raw: bytes) -> str:
    b = _unescape(raw)
    if b.startswith(b"\xfe\xff"):
        return b[2:].decode("utf-16-be", errors="replace")
    return b.decode("latin-1")


def _inflate(data: bytes, budget: int | None = None) -> tuple[bytes | None, int]:
    """Giải nén một luồng, tối đa `budget` byte (mặc định MAX_UNPACKED_BYTES).

    Trả (chữ đã giải nén hoặc None nếu vượt hạn mức/không phải Flate, số byte ĐÃ giải nén kể cả khi vượt) để tầng gọi
    trừ cả phần công đã bỏ ra vào hạn mức của cả file."""
    limit = MAX_UNPACKED_BYTES if budget is None else budget
    if limit <= 0:
        return None, 0
    d, out = zlib.decompressobj(), bytearray()
    # Nạp từng mẩu nhỏ để biết đã giải nén bao nhiêu kể cả khi luồng hỏng giữa chừng (zlib.error)
    for i in range(0, len(data), 4096):
        before = d.copy()
        try:
            out += d.decompress(data[i : i + 4096], limit - len(out))
        except zlib.error:  # zlib có thể đã nhả nhiều byte trước chỗ hỏng: nạp lại mẩu này từng byte để tính đủ công
            used = len(out)
            for b in range(i, min(i + 4096, len(data))):
                try:
                    used += len(before.decompress(data[b : b + 1], max(limit - used, 1)))
                except zlib.error:
                    break
                if used >= limit:
                    break
            return None, used
        if d.unconsumed_tail or (len(out) >= limit and i + 4096 < len(data)):
            return None, len(out)  # vượt hạn mức: bỏ luồng này
    return bytes(out), len(out)


def _pdf_simple(data: bytes) -> str:
    """Bộ đọc tối giản: chữ trong (…) của Tj/TJ ở các khối BT…ET, luồng nén Flate hoặc không nén.

    Giới hạn tính trên CẢ file: tổng byte giải nén của mọi luồng (trừ ảnh: bỏ qua, không giải nén) không quá MAX_UNPACKED_BYTES, tổng chữ lấy ra không quá
    MAX_EXTRACTED_CHARS. Hết hạn mức thì dừng, trả phần đã đọc (nhiều luồng nhỏ nén cao không làm phình RAM/CPU)."""
    lines: list[str] = []
    budget, chars = MAX_UNPACKED_BYTES, 0
    for m in _STREAM.finditer(data):
        if budget <= 0 or chars > MAX_EXTRACTED_CHARS:
            break
        lo = max(m.start() - _DICT_LOOKBACK, 0)  # từ điển của luồng: từ "obj" gần nhất tới "stream", có trần
        if _IMAGE_STREAM.search(data, max(data.rfind(b"obj", lo, m.start()), lo), m.start()):
            continue
        inflated, used = _inflate(m.group(1), budget)
        budget -= used  # kể cả luồng bị bỏ vì vượt hạn mức: công giải nén đã tiêu
        if inflated is None and budget <= 0:
            break  # luồng này ăn hết hạn mức còn lại của cả file: dừng, không giải nén luồng nào nữa
        body = inflated or m.group(1)
        for block in _TEXT_BLOCK.finditer(body):
            line: list[str] = []
            for tok in _TOKEN.findall(block.group(1)):
                if tok.startswith(b"("):
                    line.append(_pdf_string(tok[1:-1]))
                elif tok in (b"T*", b"'", b'"', b"Td", b"TD") and line:
                    lines.append("".join(line))
                    chars += len(lines[-1]) + 1
                    line = []
            if line:
                lines.append("".join(line))
                chars += len(lines[-1]) + 1
            if chars > MAX_EXTRACTED_CHARS:
                break
    return "\n".join(lines)[:MAX_EXTRACTED_CHARS]


def _pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader  # tùy chọn: đọc được nhiều loại PDF hơn
    except ImportError:
        return _pdf_simple(data)
    try:
        parts: list[str] = []
        chars = 0
        for page in PdfReader(io.BytesIO(data)).pages:
            parts.append(page.extract_text() or "")
            chars += len(parts[-1]) + 1
            if chars > MAX_EXTRACTED_CHARS:  # đủ chữ: không đọc tiếp các trang sau
                break
        return "\n".join(parts)[:MAX_EXTRACTED_CHARS]
    except Exception:  # noqa: BLE001  PDF lạ: thử bộ đọc đơn giản
        return _pdf_simple(data)


def extract_text(filename: str, data: bytes) -> str:
    """Chữ của file giáo án. Sai định dạng, quá lớn hoặc không có chữ đọc được thì ValidationFailed (400) nói rõ cách làm."""
    if not data:
        raise ValidationFailed("File trống", fields=["file"])
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValidationFailed(f"File lớn quá {MAX_UPLOAD_BYTES // (1024 * 1024)} MB", fields=["file"])
    ext = _ext(filename)
    if ext == ".doc":
        raise ValidationFailed("File .doc (Word cũ) chưa đọc được; hãy lưu thành .docx hoặc PDF", fields=["file"])
    if ext not in SUPPORTED:
        raise ValidationFailed("Chỉ nhận giáo án dạng .docx, .pdf hoặc .txt", fields=["file"])
    text = {".txt": _txt, ".docx": _docx, ".pdf": _pdf}[ext](data)
    text = "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")).strip()
    if len(text) < MIN_TEXT_CHARS:
        hint = " (có thể là bản scan)" if ext == ".pdf" else ""
        raise ValidationFailed(
            f"Không đọc được chữ trong file này{hint}; hãy dán nội dung giáo án vào ô nhập", fields=["file"]
        )
    return text
