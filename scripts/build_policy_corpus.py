"""Tạo các mục `## [MÃ] Tiêu đề` (một khoản một mục) từ toàn văn vbpl.vn đã trích bằng vbpl_extract.py.

python -I scripts/build_policy_corpus.py <crawl_dir> .   (crawl_dir chứa blld.txt, tt05.txt, tt32.txt, bhxh.txt của vbpl_extract.py)
Ghi thêm mục mới vào docs/policies/*.md; không sửa mục đã có (mã trùng hoặc nội dung đã nằm trong mục cũ thì bỏ qua).
"""

import re
import sys
from pathlib import Path

CRAWL, REPO = Path(sys.argv[1]), Path(sys.argv[2])
POL = REPO / "docs" / "policies"

DOCS = {
    "blld": dict(file="blld_2019.md", prefix="BLLD", arts=[105, 111, 112, 113, 114, 115, 139], part=0,
                 url="https://vbpl.vn/van-ban/chi-tiet/bo-luat-lao-dong-so-45-2019-qh14--139264",
                 title="Bộ luật Lao động 2019 (trích)", name="Bộ luật Lao động 2019, Luật số 45/2019/QH14"),
    "tt05": dict(file="tt05_2025.md", prefix="TT05", arts=[4, 5, 6, 7, 9, 12, 13], part=0,
                 url="https://vbpl.vn/van-ban/chi-tiet/thong-tu-so-05-2025-tt-bgddt-quy-dinh-che-do-lam-viec-doi-voi-giao-vien-pho-thong-du-bi-dai-hoc--176070",
                 title="Thông tư 05/2025/TT-BGDĐT (trích)", name="Thông tư 05/2025/TT-BGDĐT quy định chế độ làm việc đối với giáo viên phổ thông, dự bị đại học"),
    # Điều lệ ban hành kèm Thông tư 32: số điều đánh lại từ 1 sau 3 điều của Thông tư, nên lấy lần xuất hiện thứ 2 (part=1)
    "tt32": dict(file="dieu_le_truong_2020.md", prefix="DLTH", arts=[11, 14, 27, 29], part=1,
                 url="https://vbpl.vn/van-ban/chi-tiet/thong-tu-so-32-2020-tt-bgddt-ban-hanh-dieu-le-truong-trung-hoc-co-so-truong-trung-hoc-pho-thong-va-truong-pho-thong-co-nhieu-cap-hoc--144125",
                 title="Điều lệ trường trung học (ban hành kèm Thông tư 32/2020/TT-BGDĐT) (trích)", name="Điều lệ trường trung học cơ sở, trường trung học phổ thông và trường phổ thông có nhiều cấp học (Thông tư 32/2020/TT-BGDĐT)"),
    "bhxh": dict(file="bhxh_2024.md", prefix="BHXH", arts=[42, 43, 44, 47, 53], part=0,
                 url="https://vbpl.vn/van-ban/chi-tiet/luat-bao-hiem-xa-hoi-so-41-2024-qh15--175027",
                 title="Luật Bảo hiểm xã hội 2024 (trích)", name="Luật Bảo hiểm xã hội 2024, Luật số 41/2024/QH15"),
}

HEADER = """<!--
Trích nguyên văn (không diễn giải) {name}.
Nguồn: Cơ sở dữ liệu quốc gia về văn bản pháp luật, {url} (tải ngày 25/11/2026).
Mỗi mục `## [MÃ] Tiêu đề` là một đoạn được index (một khoản một mục); phần chữ dưới tiêu đề khớp từng ký tự với toàn văn
trên vbpl.vn (đã chuẩn hóa NFC, bỏ soft hyphen). Văn bản có thể đã được sửa đổi, bổ sung: đối chiếu bản hợp nhất trước khi dùng làm căn cứ chính thức.
Văn bản quy phạm pháp luật không thuộc đối tượng bảo hộ quyền tác giả (Luật Sở hữu trí tuệ, Điều 15).
-->
# {title}
"""


def articles(text: str, part: int) -> dict[int, tuple[str, list[str]]]:
    lines = text.split("\n")
    heads = [i for i, ln in enumerate(lines) if re.match(r"^Điều \d+\. ", ln)]
    # chia thành các "phần" mỗi khi số điều quay về 1
    parts: list[list[int]] = [[]]
    last = 0
    for i in heads:
        n = int(re.match(r"^Điều (\d+)\.", lines[i]).group(1))
        if n <= last and n == 1:
            parts.append([])
        parts[-1].append(i)
        last = n
    idx = parts[part] if part < len(parts) else []
    out = {}
    for j, i in enumerate(idx):
        end = idx[j + 1] if j + 1 < len(idx) else len(lines)
        body = lines[i + 1 : end]
        # dừng ở tiêu đề Chương/Mục kế tiếp
        cut = next((k for k, ln in enumerate(body) if re.match(r"^(Chương|Mục) [IVXLC\d]+", ln)), len(body))
        n = int(re.match(r"^Điều (\d+)\.", lines[i]).group(1))
        out[n] = (lines[i].split(". ", 1)[1].strip(), [b for b in body[:cut] if b.strip()])
    return out


def clauses(body: list[str]) -> list[tuple[str | None, list[str]]]:
    res: list[tuple[str | None, list[str]]] = []
    for ln in body:
        m = re.match(r"^(\d+)\. ", ln)
        if m:
            res.append((m.group(1), [ln]))
        elif res:
            res[-1][1].append(ln)
        else:
            res.append((None, [ln]))
    return res


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


for key, d in DOCS.items():
    text = (CRAWL / f"{key}.txt").read_text(encoding="utf-8")
    arts = articles(text, d["part"])
    path = POL / d["file"]
    existing = path.read_text(encoding="utf-8") if path.exists() else HEADER.format(**d)
    have_codes = set(re.findall(r"^## \[([^\]]+)\]", existing, re.M))
    have_text = norm(re.sub(r"<!--.*?-->", "", existing, flags=re.S))
    added = []
    chunks = []
    for n in d["arts"]:
        if n not in arts:
            print(f"!! {key}: thiếu Điều {n}")
            continue
        title, body = arts[n]
        cls = clauses(body)
        numbered = [c for c in cls if c[0]]
        groups = numbered if numbered else [(None, body)]
        for k, ls in groups:
            code = f"{d['prefix']}-{n}" + (f"-{k}" if k else "")
            body_txt = "\n".join(ls)
            if code in have_codes or norm(body_txt) in have_text:
                continue
            head = f"Điều {n}" + (f" khoản {k}" if k else "") + f". {title}"
            chunks.append(f"\n## [{code}] {head}\n\n{body_txt}\n")
            added.append(code)
    path.write_text(existing.rstrip("\n") + "\n" + "".join(chunks), encoding="utf-8")
    print(f"{d['file']}: thêm {len(added)} mục: {', '.join(added)}")
