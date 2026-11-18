"""Ước tính chi phí một lượt eval Trợ lý bằng LLM thật (C3). Chỉ tính toán, không gọi API.

    python eval/cost_benchmark.py              # theo số ca hiện có và model trong cấu hình (.env / biến môi trường)
    python eval/cost_benchmark.py --cases 43 --judge

Mỗi ca Trợ lý gọi LLM theo graph `src/agents/graph.py`:
- `reason` (MODEL_CLASSIFY, structured output) khoảng 2 lần: chọn tool, rồi quyết định trả lời.
- `finalize` (MODEL_GENERATE) 1 lần.
- `judge` (MODEL_JUDGE) 1 lần nếu chạy `--judge`.

Số token là ƯỚC LƯỢNG: prompt hệ thống và quy tắc (`prompts/*.md`, khoảng 4 nghìn ký tự), mô tả 8 tool, câu hỏi, kết quả tool.
Tiếng Việt tốn token hơn tiếng Anh (khoảng 2,5 ký tự một token), nên con số đã làm tròn lên. Giá là giá niêm yết theo 1 triệu
token, cần kiểm tra lại trên trang của nhà cung cấp trước khi chạy.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# USD / 1 triệu token (giá niêm yết tham khảo, cập nhật theo nhà cung cấp)
PRICE_PROFILE = {
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gemini-2.5-flash": {"input": 0.075, "output": 0.30},
}

# (số lần gọi mỗi ca, token vào mỗi lần, token ra mỗi lần) theo vai trò
CALLS = {
    "classify": (2, 3000, 150),
    "generate": (1, 2500, 300),
    "judge": (1, 1200, 120),
}
# Giữ tên cũ cho chỗ gọi cũ: ước lượng cho một lần gọi đơn
EST_TOKENS = {"input": 1500, "output": 200}
N_CASES = 10

DATASETS = Path(__file__).resolve().parent / "datasets"
ASSISTANT_DATASETS = ("school_assistant_cases.jsonl", "bo07_assistant_cases.jsonl")


def estimate(model: str, n_cases: int = N_CASES) -> float:
    """Chi phí cho `n_cases` lần gọi đơn (giữ để tương thích)."""
    p = PRICE_PROFILE[model]
    cost_in = EST_TOKENS["input"] * n_cases * p["input"] / 1_000_000
    cost_out = EST_TOKENS["output"] * n_cases * p["output"] / 1_000_000
    return round(cost_in + cost_out, 4)


def assistant_case_count() -> int:
    n = 0
    for name in ASSISTANT_DATASETS:
        path = DATASETS / name
        if path.is_file():
            n += sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    return n


def estimate_eval(models: dict[str, str], n_cases: int, *, judge: bool) -> dict[str, float]:
    """{vai trò: USD} cho một lượt eval; vai trò không có giá trong PRICE_PROFILE thì bỏ qua (in cảnh báo ở CLI)."""
    out: dict[str, float] = {}
    for role, (calls, tok_in, tok_out) in CALLS.items():
        if role == "judge" and not judge:
            continue
        p = PRICE_PROFILE.get(models.get(role, ""))
        if p is None:
            continue
        out[role] = round(n_cases * calls * (tok_in * p["input"] + tok_out * p["output"]) / 1_000_000, 4)
    return out


def configured_models() -> dict[str, str]:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from src.config import get_settings

    s = get_settings()
    return {"classify": s.model_classify, "generate": s.model_generate, "judge": s.model_judge}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ước tính chi phí eval LLM (không gọi API)")
    parser.add_argument("--cases", type=int, default=None, help="số ca Trợ lý (mặc định: đếm trong eval/datasets)")
    parser.add_argument("--judge", action="store_true", help="tính cả lượt chấm bằng judge")
    parser.add_argument("--json", action="store_true", help="in JSON")
    args = parser.parse_args(argv)
    n = args.cases if args.cases is not None else assistant_case_count()
    models = configured_models()
    cost = estimate_eval(models, n, judge=args.judge)
    total = round(sum(cost.values()), 4)
    if args.json:
        print(json.dumps({"cases": n, "models": models, "cost_usd": cost, "total_usd": total}, ensure_ascii=False))
        return 0
    print(f"{n} ca Trợ lý, judge: {'có' if args.judge else 'không'}")
    for role, (calls, tok_in, tok_out) in CALLS.items():
        if role == "judge" and not args.judge:
            continue
        price = f"${cost[role]}" if role in cost else "chưa có giá trong PRICE_PROFILE"
        print(f"  {role:<9} {models[role]:<18} {calls} lần/ca x ~{tok_in}+{tok_out} token: {price}")
    print(f"Tổng ước tính một lượt: ${total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
