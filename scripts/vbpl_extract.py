"""Trích toàn văn từ trang chi tiết vbpl.vn (Cơ sở dữ liệu quốc gia về văn bản pháp luật), mỗi đoạn <p> một dòng.

Trang chi tiết (vd https://vbpl.vn/van-ban/chi-tiet/bo-luat-lao-dong-so-45-2019-qh14--139264) do Next.js render sẵn:
toàn văn nằm trong các chuỗi self.__next_f.push. Tải HTML bằng curl rồi chạy:

    python -I scripts/vbpl_extract.py <file.html> <out.txt>

Chỉ dùng thư viện chuẩn, chỉ đọc chuỗi (không chạy gì từ nội dung tải về). Chuẩn hóa: NFC, bỏ soft hyphen (U+00AD) và
khoảng trắng thừa; chữ không đổi.
"""

import html
import json
import re
import sys
import unicodedata
from html.parser import HTMLParser


class Text(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)


def main(src: str, out: str) -> None:
    raw = open(src, encoding="utf-8").read()
    chunks = re.findall(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', raw)
    payload = "".join(json.loads(c) for c in chunks)
    # Đoạn HTML của văn bản: lấy các chuỗi JSON có thẻ <p ... class="prov-..."> hoặc nhiều <p>
    # Phần toàn văn: từ thẻ <p đầu tiên có class prov-/id đến thẻ </p> cuối cùng trong payload đã giải mã
    start = payload.find('<p id="')
    if start < 0:
        start = payload.find("<p")
    end = payload.rfind("</p>")
    best = payload[start : end + 4]
    p = Text()
    p.feed(best)
    text = html.unescape("".join(p.parts)).replace("\xa0", " ").replace("\xad", "")
    text = unicodedata.normalize("NFC", text)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n")]
    text = "\n".join(ln for ln in lines if ln)
    open(out, "w", encoding="utf-8").write(text)
    sys.stdout.reconfigure(encoding="utf-8")
    print(out, len(text), "ký tự,", len(re.findall(r"^Điều \d+\.", text, re.M)), "điều")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
