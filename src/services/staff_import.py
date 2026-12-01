"""Dữ liệu THẬT của một trường cho production: danh sách người từ bảng phân công chuyên môn, gắn với thời khóa biểu.

Khác đường nạp demo (`timetable_import.anonymize` -> mã GV01...): ở đây người dùng là người thật, có họ tên, vai trò, tổ.
Ba nguồn, đều do trường cấp và KHÔNG vào repo:
- Bảng phân công (.xls): mỗi người một nhóm dòng, mỗi dòng một môn, mỗi lớp một cột ghi số tiết mỗi tuần; có cột "CN lớp".
- Bảng phân công (.docx, tùy chọn): cột "Chức vụ" cho biết hiệu trưởng, phó hiệu trưởng, tổ trưởng và tổ của họ.
- Thời khóa biểu (.xls): đọc bằng `timetable_import.parse_sheet`; ô giáo viên chỉ ghi TÊN TẮT ("Cường", "H Oanh", "Lan B",
  "Dung Em" là hai người).

Tên tắt được gắn vào đúng một người bằng cách thu hẹp dần: người được phân công đúng môn và lớp của ô, rồi người dạy môn
đó ở lớp bất kỳ, rồi cả danh sách. Ô không gắn được thì KHÔNG nạp và nằm trong báo cáo để trường sửa file; không đoán.

Hàm ở đây thuần (không đụng DB, không in ra màn hình). Kết quả `build_school` CHỨA TÊN THẬT: chỉ ghi vào `data/` (đã
gitignore). Script: scripts/import_school.py (đọc file -> JSON) và scripts/seed_school.py (JSON -> DB).
"""

from __future__ import annotations

import zipfile
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from src.services.timetable_import import CLASS_RE, Aliases, RawSlot, SheetLike, fold, text_of

FORMAT = "school-1"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

# Vai trò hệ thống (mã trong pack `roles`). Tổ phó không có quyền riêng nên là giáo viên.
ROLE_TEACHER, ROLE_DEPT_HEAD, ROLE_VICE, ROLE_PRINCIPAL = "teacher", "dept_head", "bgh", "principal"

# Tổ chuyên môn suy theo môn dạy chính khi file không ghi tổ của từng người (chỉ ghi tổ của tổ trưởng, tổ phó).
# Đây là cách chia hai tổ thường gặp ở trường THCS nhỏ; trường soát lại trong JSON trước khi nạp (GDTC có nơi thuộc KHTN).
DEPARTMENT_BY_SUBJECT: Mapping[str, str] = {
    "Toán": "KHTN",
    "Khoa học tự nhiên": "KHTN",
    "Tin học": "KHTN",
    "Công nghệ": "KHTN",
    "Ngữ văn": "KHXH",
    "Lịch sử và Địa lí": "KHXH",
    "Giáo dục công dân": "KHXH",
    "Tiếng Anh": "KHXH",
    "Nghệ thuật": "KHXH",
    "Giáo dục thể chất": "KHXH",
}


@dataclass
class Staff:
    name: str  # họ tên đầy đủ như trong bảng phân công
    load: dict[tuple[str, str], float] = field(default_factory=dict)  # (môn chuẩn, lớp) -> số tiết mỗi tuần
    homeroom: str | None = None
    role: str = ROLE_TEACHER
    department: str | None = None
    position: str = ""  # nguyên văn cột "Chức vụ" (trống nếu không có file chức vụ)

    @property
    def words(self) -> list[str]:
        return fold(self.name).split()

    @property
    def suffix(self) -> str:
        """Chữ cái phân biệt hai người trùng họ tên ("... Lan A", "... Lan B"); không có thì rỗng."""
        last = self.words[-1]
        return last if len(last) == 1 and len(self.words) > 1 else ""

    @property
    def given(self) -> str:
        """Tên gọi (từ cuối của họ tên, bỏ chữ cái phân biệt): thứ mà thời khóa biểu dùng làm tên tắt."""
        return self.words[-2] if self.suffix else self.words[-1]

    @property
    def main_subject(self) -> str | None:
        """Môn nhiều tiết nhất trong các môn dùng để xếp tổ (hoạt động trải nghiệm, địa phương... không xếp tổ)."""
        totals: Counter[str] = Counter()
        for (subject, _), periods in self.load.items():
            if subject in DEPARTMENT_BY_SUBJECT:
                totals[subject] += periods
        return max(sorted(totals), key=lambda s: totals[s]) if totals else None


# ---------- bảng phân công (.xls) ----------


def read_assignment(sheet: SheetLike, aliases: Aliases) -> list[Staff]:
    """Danh sách người và số tiết theo (môn, lớp) từ sheet phân công. Môn chưa có trong bảng chuẩn hóa giữ nguyên tên."""
    header = next(
        (r for r in range(min(sheet.nrows, 20)) if "ho va ten" in [fold(text_of(v)) for v in sheet.row_values(r)]), None
    )
    if header is None:
        raise ValueError(f"Sheet '{sheet.name}' không có cột 'Họ và tên': không phải bảng phân công chuyên môn")
    labels = [fold(text_of(v)) for v in sheet.row_values(header)]
    name_col = labels.index("ho va ten")
    if "day mon" not in labels:
        raise ValueError(f"Sheet '{sheet.name}' không có cột 'Dạy môn'")
    subject_col = labels.index("day mon")
    homeroom_col = labels.index("cn lop") if "cn lop" in labels else None
    classes = [
        (m.group(1).upper(), c) for c, v in enumerate(sheet.row_values(header)) if (m := CLASS_RE.match(text_of(v)))
    ]
    if not classes:
        raise ValueError(f"Sheet '{sheet.name}' không có cột lớp nào (6A, 6B...)")

    staff: list[Staff] = []
    for r in range(header + 1, sheet.nrows):
        row = sheet.row_values(r)
        if fold(text_of(row[0])) == "cong":  # dòng tổng: hết bảng, phía dưới là chữ ký
            break
        name = " ".join(text_of(row[name_col]).split())
        if name:
            staff.append(Staff(name=name))
        subject = text_of(row[subject_col])
        if not staff or not subject:
            continue
        person = staff[-1]
        if homeroom_col is not None and (m := CLASS_RE.match(text_of(row[homeroom_col]))):
            person.homeroom = m.group(1).upper()
        canonical = aliases.canonical.get(fold(subject), " ".join(subject.split()))
        for class_id, c in classes:
            value = row[c] if c < len(row) else ""
            if isinstance(value, (int, float)) and value > 0:
                person.load[(canonical, class_id)] = person.load.get((canonical, class_id), 0) + float(value)
    seen = Counter(fold(p.name) for p in staff)
    if dupes := [n for n, k in seen.items() if k > 1]:
        raise ValueError(f"Bảng phân công có {len(dupes)} họ tên lặp lại; thêm chữ phân biệt (A, B) vào file rồi chạy lại")
    return staff


# ---------- chức vụ (.docx) ----------


def read_positions(path: Path) -> dict[str, str]:
    """{họ tên đã fold: nguyên văn chức vụ} từ bảng ĐẦU TIÊN có cột "Họ và tên" và "Chức vụ" trong file Word.

    File của trường thường còn các bảng của lần phân công trước ở phía sau: chỉ bảng đầu là bản đang áp dụng.
    Đọc thẳng XML trong file .docx (thư viện chuẩn), không cần python-docx."""
    with zipfile.ZipFile(path) as z:
        root = ElementTree.fromstring(z.read("word/document.xml"))
    for table in root.iter(f"{W}tbl"):
        rows = [
            [" ".join("".join(t.text or "" for t in p.iter(f"{W}t")) for p in cell.iter(f"{W}p")) for cell in tr.iter(f"{W}tc")]
            for tr in table.iter(f"{W}tr")
        ]
        if not rows:
            continue
        labels = [fold(c) for c in rows[0]]
        if "ho va ten" in labels and "chuc vu" in labels:
            n, p = labels.index("ho va ten"), labels.index("chuc vu")
            return {fold(row[n]): " ".join(row[p].split()) for row in rows[1:] if len(row) > max(n, p) and fold(row[n])}
    raise ValueError(f"{path.name} không có bảng nào có cột 'Họ và tên' và 'Chức vụ'")


def apply_positions(staff: list[Staff], positions: Mapping[str, str]) -> dict[str, list[str]]:
    """Gán vai trò và tổ theo chức vụ: HT -> hiệu trưởng, PHT -> thành viên BGH, "TT <tổ>" -> tổ trưởng của tổ đó,
    "TP <tổ>" -> giáo viên của tổ đó. Trả về tên chỉ có ở một trong hai file (lệch tên: trường cần sửa cho khớp)."""
    by_name = {fold(p.name): p for p in staff}
    for key, raw in positions.items():
        person = by_name.get(key)
        if person is None:
            continue
        person.position = raw
        f = fold(raw)
        tokens = f.split()
        if "pht" in tokens or "pho hieu truong" in f or "p hieu truong" in f:
            person.role = ROLE_VICE
        elif "ht" in tokens or "hieu truong" in f:
            person.role = ROLE_PRINCIPAL
        for marker, role in (("tt", ROLE_DEPT_HEAD), ("tp", None)):
            if marker in tokens[:-1]:
                person.department = tokens[tokens.index(marker) + 1].upper()
                if role and person.role == ROLE_TEACHER:
                    person.role = role
    return {
        "only_in_assignment": sorted(p.name for k, p in by_name.items() if k not in positions),
        "only_in_positions": sorted(k for k in positions if k not in by_name),
    }


def infer_departments(staff: list[Staff]) -> list[str]:
    """Xếp tổ theo môn dạy chính cho người chưa có tổ. Ban giám hiệu không thuộc tổ. Trả tên người chưa xếp được tổ."""
    missing = []
    for p in staff:
        if p.role in (ROLE_PRINCIPAL, ROLE_VICE):
            p.department = None
        elif p.department is None:
            p.department = DEPARTMENT_BY_SUBJECT.get(p.main_subject or "")
            if p.department is None:
                missing.append(p.name)
    return missing


# ---------- gắn tên tắt của thời khóa biểu vào người ----------


def _tokens(teacher_key: str, staff: Sequence[Staff]) -> list[str]:
    """Tách ô giáo viên thành từ; "lanb" (viết liền chữ phân biệt) thành "lan", "b"."""
    suffixes = defaultdict(set)
    for p in staff:
        if p.suffix:
            suffixes[p.given].add(p.suffix)
    out: list[str] = []
    for tok in fold(teacher_key).split():
        if tok[:-1] in suffixes and tok[-1] in suffixes[tok[:-1]]:
            out += [tok[:-1], tok[-1]]
        else:
            out.append(tok)
    return out


def _match(tokens: list[str], candidates: list[Staff]) -> tuple[list[Staff], list[str]]:
    """Người ứng với từng tên gọi trong `tokens`, chỉ xét trong `candidates`; và các từ không gắn được.

    Từ đứng trước tên gọi là gợi ý họ hoặc tên đệm ("H Oanh", "Tr Oanh", "N.Em"); chữ cái sau tên gọi là chữ phân biệt
    ("Lan B"). Một tên gọi ứng với nhiều người mà gợi ý không tách được thì KHÔNG chọn bừa: tính là không gắn được."""
    givens = {p.given for p in candidates}
    hits: list[Staff] = []
    misses: list[str] = []
    hint = ""
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok not in givens:
            if i + 1 < len(tokens) and tokens[i + 1] in givens:
                hint = tok
            elif len(tok) > 1:
                misses.append(tok)
            i += 1
            continue
        named = [p for p in candidates if p.given == tok]
        if i + 1 < len(tokens) and any(p.suffix == tokens[i + 1] for p in named):
            named = [p for p in named if p.suffix == tokens[i + 1]]
            i += 1
        if len(named) > 1 and hint:
            family = [p for p in named if p.words[0].startswith(hint)]
            anywhere = [p for p in named if any(w.startswith(hint) for w in p.words[:-1])]
            named = family if len(family) == 1 else (anywhere or named)
        if len(named) == 1:
            if named[0] not in hits:
                hits.append(named[0])
        else:
            misses.append(tok)
        hint = ""
        i += 1
    return hits, misses


TIERS = ("assigned", "subject", "roster")


@dataclass(frozen=True)
class Resolved:
    staff: Staff
    slot: RawSlot
    tier: str  # "assigned": đúng môn và lớp trong bảng phân công | "subject": dạy môn đó ở lớp khác | "roster": chỉ khớp tên


def resolve(slots: Sequence[RawSlot], staff: Sequence[Staff]) -> tuple[list[Resolved], list[dict[str, Any]]]:
    """Gắn từng ô thời khóa biểu vào người thật. Trả (dòng đã gắn, ô chưa gắn được kèm lý do).

    Thử lần lượt ba phạm vi (xem `TIERS`) và dừng ở phạm vi đầu tiên gắn được MỌI tên trong ô. Một ô có thể ra nhiều
    người (hai giáo viên viết liền bằng dấu cách hoặc gạch nối). Không phạm vi nào gắn đủ thì cả ô nằm trong danh sách
    chưa gắn: thà thiếu một dòng có báo cáo còn hơn gắn nhầm người (người đó sẽ bị coi là bận, hoặc bị giao dạy thay)."""
    resolved: list[Resolved] = []
    unresolved: list[dict[str, Any]] = []
    for slot in slots:
        tokens = _tokens(slot.teacher_key, staff)
        scopes = (
            [p for p in staff if (slot.subject, slot.class_id) in p.load],
            [p for p in staff if any(s == slot.subject for s, _ in p.load)],
            list(staff),
        )
        missed: list[str] = tokens
        for tier, scope in zip(TIERS, scopes, strict=True):
            hits, missed = _match(tokens, scope)
            if hits and not missed:
                resolved += [Resolved(p, slot, tier) for p in hits]
                break
        else:
            unresolved.append(
                {"cell": slot.cell, "class_id": slot.class_id, "subject": slot.subject, "teacher": slot.teacher_key,
                 "unmatched": missed}  # fmt: skip
            )
    return resolved, unresolved


# ---------- kết quả ----------


def account_slug(name: str) -> str:
    """Tên đăng nhập suy từ họ tên: viết liền, không dấu, chữ thường ("Phạm Văn Cường" -> "phamvancuong")."""
    return fold(name).replace(" ", "")


def build_school(
    staff: Sequence[Staff],
    resolved: Sequence[Resolved],
    unresolved: Sequence[dict[str, Any]],
    *,
    valid_from: date,
    valid_to: date | None,
    email_domain: str,
    name_mismatch: Mapping[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Dữ liệu trường để nạp vào DB (CHỨA TÊN THẬT). `report` để người nạp và trường soát trước khi nạp."""
    slug = {p.name: account_slug(p.name) for p in staff}
    clash = [s for s, n in Counter(slug.values()).items() if n > 1]
    if clash:
        raise ValueError(f"{len(clash)} tên đăng nhập bị trùng sau khi bỏ dấu; thêm chữ phân biệt vào họ tên trong file")

    seen: set[tuple[str, str, int, int]] = set()
    slots = []
    for r in resolved:
        key = (slug[r.staff.name], r.slot.class_id, r.slot.weekday, r.slot.period)
        if key not in seen:
            seen.add(key)
            slots.append(
                {"staff": key[0], "class_id": key[1], "subject": r.slot.subject, "weekday": key[2], "period": key[3]}
            )
    slots.sort(key=lambda s: (s["weekday"], s["period"], s["class_id"], s["staff"]))

    where: dict[tuple[str, int, int], set[str]] = defaultdict(set)
    for s in slots:
        where[(s["staff"], s["weekday"], s["period"])].add(s["class_id"])
    conflicts = [
        {"staff": who, "weekday": d, "period": p, "classes": sorted(classes)}
        for (who, d, p), classes in sorted(where.items())
        if len(classes) > 1
    ]
    off_plan = [
        {"cell": r.slot.cell, "staff": slug[r.staff.name], "class_id": r.slot.class_id, "subject": r.slot.subject, "tier": r.tier}
        for r in resolved
        if r.tier != "assigned"
    ]
    teaching = {s["staff"] for s in slots}
    return {
        "format": FORMAT,
        "valid_from": valid_from.isoformat(),
        "valid_to": valid_to.isoformat() if valid_to else None,
        "staff": [
            {
                "id": slug[p.name],
                "name": p.name,
                "email": f"{slug[p.name]}@{email_domain}",
                "role": p.role,
                "department": p.department,
                "homeroom": p.homeroom,
                "position": p.position,
            }
            for p in staff
        ],
        "slots": slots,
        "report": {
            "staff": len(staff),
            "roles": dict(Counter(p.role for p in staff)),
            "departments": dict(Counter(p.department or "(không thuộc tổ)" for p in staff)),
            "slots": len(slots),
            "classes": len({s["class_id"] for s in slots}),
            "max_period": max((s["period"] for s in slots), default=0),
            "cells_by_tier": dict(Counter(r.tier for r in resolved)),
            # Ô không gắn được vào ai: KHÔNG được nạp. Sửa tên tắt hoặc bảng phân công trong file gốc rồi chạy lại.
            "unresolved": list(unresolved),
            # Giáo viên đứng lớp mà bảng phân công không ghi môn và lớp đó (dạy thay dài hạn, hoặc hai file lệch phiên bản)
            "not_in_assignment": off_plan,
            # Một người đứng hai lớp cùng thứ và tiết: dạy ghép, hoặc ô hai giáo viên luân phiên theo tuần
            "conflicts": conflicts,
            "without_timetable": sorted(slug[p.name] for p in staff if slug[p.name] not in teaching),
            "name_mismatch": dict(name_mismatch or {}),
        },
    }
