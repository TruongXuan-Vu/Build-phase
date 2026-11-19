# RAG quy chế: embedding cục bộ, Chroma, trích dẫn có kiểm chứng

Code thắng tài liệu. Các file liên quan:

| File | Nội dung |
|---|---|
| `src/services/policy.py` | Kho đoạn văn, tìm từ khóa, `verify_quote` |
| `src/services/policy_index.py` | Dựng index, tìm lai |
| `src/services/embeddings.py` | Embedder |
| `src/services/vector_store.py` | Chroma hoặc bộ nhớ |

## 1. Model (đã ghim)

| | |
|---|---|
| Model | `intfloat/multilingual-e5-small`, 384 chiều, đa ngôn ngữ, giấy phép MIT |
| Cách chạy | `fastembed==0.9.1` (ONNX Runtime, CPU). Dùng file `onnx/model.onnx` trong repo HF của model, mean pooling, chuẩn hóa L2 |
| Bản đã kiểm tra | Commit HF `614241f622f53c4eeff9890bdc4f31cfecc418b3` (18/11/2026). fastembed không ghim được commit, nên tên model kèm bản fastembed được ghi vào index |
| Tiền tố | Câu hỏi: `query: ...`. Đoạn văn: `passage: ...` |
| Nơi lưu model | `EMBEDDING_CACHE_DIR`, mặc định `data/models` (khoảng 470 MB, đã gitignore). Chỉ cần mạng ở lần tải đầu |
| Vector store | `chromadb==1.5.9` persistent ở `CHROMA_PERSIST_DIR` (mặc định `data/chroma`), khoảng cách cosine |

Văn bản không rời khỏi máy: embedding chạy cục bộ, Chroma là file trên đĩa.

**Đổi sang pgvector:** viết một lớp có 4 hàm của `VectorStore` (`fingerprint`, `replace`, `query`, `count`), rồi truyền vào
`PolicyIndex` thay cho `ChromaStore`. Chỗ gọi không đổi.

## 2. Kho đoạn văn và nguồn

Mỗi đoạn có `id`, `source` (tên văn bản), `title`, `text` (nguyên câu được trích), `kind` và `source_url`.

| `kind` | Lấy từ đâu | Thẻ hiển thị |
|---|---|---|
| `pack` | Sinh từ cấu hình pack đang chạy (`PACK-LEAVE-*`, `PACK-APPROVAL`, `PACK-COORDINATION`, `PACK-SUBSTITUTE-RULES`, `PACK-EXEMPTION`) | đã đối chiếu (câu trích chính là quy tắc hệ thống áp dụng) |
| `verbatim` | File trong `policy_corpus` có `verbatim: true`: nguyên văn văn bản gốc, có `source_url` | đã đối chiếu khi câu trích khớp từng chữ |
| `note` | File có `verbatim: false`: ghi chép, tóm tắt của nhóm | luôn **chưa đối chiếu** |

`verify_quote(pack, id, quote)` chỉ trả true khi đoạn thuộc loại `pack` hoặc `verbatim` **và** câu trích nằm nguyên trong
đoạn (chỉ gộp khoảng trắng). Sửa một chữ là ra false.

Kho của pack Trường có 15 đoạn:

| File | Loại | Đoạn | Nguồn |
|---|---|---|---|
| (pack) | `pack` | 7 | `packs/truong-thcs.yaml` |
| `docs/policies/blld_2019.md` | `verbatim` | `BLLD-113-1` (nghỉ hằng năm, khoản 1), `BLLD-115-1` (nghỉ việc riêng hưởng lương, khoản 1) | Bộ luật Lao động 2019, luatvietnam.vn |
| `docs/policies/tt05_2025.md` | `verbatim` | `TT05-5-1A` (37 tuần, gồm 35 tuần thực dạy), `TT05-7-3A` (định mức 23/19/17 tiết) | Thông tư 05/2025/TT-BGDĐT, luatvietnam.vn |
| `docs/policies/quy-che-truong.md` | `note` | `TRUONG-DUYET`, `TRUONG-DIEU-PHOI`, `TRUONG-GIOI-HAN`, `TRUONG-DINH-MUC` | Quy tắc đã xác nhận với trường ngày 18/11 (ghi chép) |
| `data/policies/noi-bo.md` | `note` | chưa có | Văn bản nội bộ thật của trường. **Gitignore, chỉ để trên máy** |

Lưu ý về nguồn:

- Văn bản pháp luật được trích **nguyên văn**, từ trang luatvietnam.vn đọc ngày 18/11/2026. Không bịa, không diễn giải.
  Văn bản quy phạm pháp luật không thuộc đối tượng bảo hộ quyền tác giả (Luật Sở hữu trí tuệ, Điều 15).
- Thông tư 05/2025 đã được sửa đổi bởi Thông tư 12/2025/TT-BGDĐT. **Chưa kiểm tra** bản sửa đổi có chạm Điều 5 và Điều 7
  không. Cần đối chiếu bản hợp nhất trước khi dùng làm căn cứ chính thức.
- Muốn thêm văn bản nội bộ của trường: đặt file `## [MÃ] Tiêu đề` vào `data/policies/noi-bo.md` (đánh dấu `verbatim: true` trong
  pack nếu đó là bản gốc đã ban hành), rồi chạy lại script build.

## 3. Dựng index

```bash
python scripts/build_policy_index.py
```

- Chạy lại an toàn. `fingerprint` (băm của tên model, mã, nguồn và nội dung từng đoạn) không đổi thì giữ index cũ. Đổi
  pack, đổi văn bản hay đổi model thì dựng lại.
- `--force`: dựng lại dù nội dung không đổi.
- `--check`: chỉ kiểm tra, mã thoát 1 nếu index cũ.
- Màn hình chỉ in mã đoạn và số đếm, không in nội dung.

## 4. Tìm kiếm

`POLICY_SEARCH` chọn chế độ:

| Giá trị | Hành vi |
|---|---|
| `auto` (mặc định) | Dùng index nếu đã dựng và khớp kho hiện tại, không thì tìm từ khóa |
| `vector` | Như `auto`, có cảnh báo khi phải rơi về từ khóa |
| `keyword` | Luôn tìm từ khóa |

`GET /health` trả về `policy_search` và `embedding_model`.

- **Tìm lai (vector + từ khóa):**
  - Độ giống cosine cộng 0.02 cho mỗi điểm từ khóa.
  - Một đoạn được nhận khi độ giống >= 0.83 (`POLICY_MIN_SIMILARITY`), hoặc khi độ giống >= 0.80 và có ít nhất 2 điểm từ khóa.
  - Ngưỡng đo trên kho này: câu không liên quan cho độ giống từ 0.78 đến 0.81, câu đúng chủ đề thường từ 0.85.
- **Một từ trùng là chưa đủ**, ở cả hai chế độ. Bỏ dấu làm trùng nghĩa: "thời tiết" khớp "tiết dạy", "bò" khớp "bố trí".
- **Index cũ không bao giờ được dùng:** kho đổi mà chưa build lại thì rơi về từ khóa. Model lỗi giữa chừng cũng vậy, Trợ lý
  không gãy.
- **Test:** không tải model. `tests/conftest.py` ép `POLICY_SEARCH=keyword` và `EMBEDDING_BACKEND=hash`. Test RAG dùng
  `HashEmbedder` và `MemoryStore`, còn Chroma thật ghi vào `tmp_path`.

## 5. Nối vào Trợ lý và thẻ

- **Tool `lookup_policy`, `check_leave_balance`, `draft_leave_request`:** mỗi trích dẫn có `id`, `source`, `title`, `text`,
  `verified`, `url`. Sự kiện `done` của `/chat/stream` mang các trường này.
- **Thẻ `pending_approval`:** chỉ cho người có vai trò duyệt, không cho người xin nghỉ, và chỉ khi đơn đang chờ duyệt.
  - **Khối `checks`:** "Số dư phép" (từ đơn trong hệ thống; vượt hạn mức thì `warn`). "Giấy tờ" khi loại nghỉ cần kèm giấy;
    hệ thống chưa nhận file đính kèm nên mức là `warn`.
  - **Khối `citation`:** đoạn `PACK-LEAVE-<loại>`, cộng một đoạn văn bản (không phải pack) tìm theo tên loại nghỉ, ví dụ
    phép năm thì là `BLLD-113-1`. Có cờ `verified`.

## 6. Eval

```bash
python eval/run_eval.py --suite policy
```

19 ca có nhãn nguồn (`eval/datasets/policy_cases.jsonl`), đạt khi một mã đúng có trong top 3. Có 3 ca ngoài phạm vi, phải
không trích đoạn nào. Có index thì báo cáo có thêm mục vector. Kết quả ngày 18/11:

| Chế độ | Đạt | Ca trượt |
|---|---|---|
| Từ khóa | 18/19 | "Đám cưới" không khớp chữ "kết hôn" |
| Vector lai e5-small | 19/19 | |

## 7. Ghi chú môi trường

- Lõi Rust của Chroma 1.x cần ghi vào TEMP. Trên máy mà TEMP không ghi được, lỗi hiện ra là `unable to open database file`.
  `ChromaStore` thử ghi TEMP một lần; ghi không được thì chuyển TEMP của tiến trình sang `data/tmp`.
- Trên một số máy Windows, `pip install chromadb` treo lúc phân giải phụ thuộc. `uv pip install fastembed==0.9.1 chromadb==1.5.9`
  thì cài xong trong khoảng một phút.
