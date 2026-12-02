"""Lấy chữ từ file giáo án tải lên (.docx, .pdf, .txt) để Trợ lý tách ghi chú bàn giao (src/services/handover.py).

.docx là file zip chứa XML (đọc bằng thư viện chuẩn); .pdf dùng `pypdf`. PDF scan (ảnh) hoặc phông mã hóa riêng không
đọc được: báo rõ để người dùng dán nội dung. KHÔNG lưu file, KHÔNG log nội dung.
Chặn file quá lớn và "bom nén": giới hạn kích thước file tải lên, kích thước sau giải nén của mỗi luồng PDF, số trang PDF
và tổng nội dung trang được phân tích (phân tích chậm hơn giải nén nhiều).
"""

from __future__ import annotations

import io
import zipfile
from xml.etree import ElementTree

from pypdf import PdfReader, apply_configuration

from src.core.errors import ValidationFailed

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_UNPACKED_BYTES = 20 * 1024 * 1024
# Đọc tới đây là dừng: hơn hẳn giới hạn giáo án của bàn giao (handover.MAX_TEXT = 20000) để tầng gọi vẫn biết file dài
# quá và báo "chỉ đọc phần đầu"
MAX_EXTRACTED_CHARS = 40_000
MAX_PDF_PAGES = 30
MAX_PDF_CONTENT_BYTES = 4 * 1024 * 1024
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


def _pdf(data: bytes) -> str:
    parts: list[str] = []
    chars = 0
    limits = {
        "zlib_maximum_output_length": MAX_UNPACKED_BYTES,
        "array_based_stream_maximum_output_length": MAX_UNPACKED_BYTES,
    }
    try:
        with apply_configuration(**limits):
            content_left = MAX_PDF_CONTENT_BYTES
            for page in PdfReader(io.BytesIO(data)).pages[:MAX_PDF_PAGES]:
                contents = page.get_contents()
                content_left -= len(contents.get_data()) if contents is not None else 0
                if content_left < 0:
                    break
                parts.append(page.extract_text() or "")
                chars += len(parts[-1]) + 1
                if chars > MAX_EXTRACTED_CHARS:
                    break
    except Exception:  # noqa: BLE001
        pass
    return "\n".join(parts)[:MAX_EXTRACTED_CHARS]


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
