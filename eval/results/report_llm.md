# Eval Trợ lý: offline so với LLM thật

> Sinh bởi `python eval/run_eval.py --llm` lúc 2026-11-19 18:39 UTC. LLM thật: generate=kilo-plugin/reflection/beam-free, classify=kilo-plugin/reflection/beam-free, judge=ai-studio/gemini-4-hydrogen.
> Chỉ các bộ ca Trợ lý (dữ liệu tổng hợp). Bộ engine và TKB thật không gọi LLM.

| Bộ | Offline | LLM | Ngưỡng |
|---|---|---|---|
| school_assistant: Trợ lý dưới pack Trường | 23/23 | 23/23 (100%) | 90% |

## Ca có kết quả khác nhau

- (không có)

## Judge

Chưa chấm. Chạy thêm `--judge`, hoặc `python eval/judge.py eval/results/judge_input.jsonl`.

## Chi phí ước tính (eval/cost_benchmark.py)

- chưa có giá cho model đang cấu hình
- Tổng: $0
