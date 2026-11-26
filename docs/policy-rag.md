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

Kho của pack Trường có 105 đoạn (cập nhật 25/11/2026): 8 đoạn `pack`, 90 đoạn `verbatim`, 7 đoạn `note`.

| File | Loại | Đoạn | Nguồn |
|---|---|---|---|
| (pack) | `pack` | 8 (`PACK-LEAVE-*`, `PACK-APPROVAL`, `PACK-COORDINATION`, `PACK-SUBSTITUTE-*`, `PACK-EXEMPTION`) | `packs/truong-thcs.yaml` |
| `docs/policies/blld_2019.md` | `verbatim` | 25: Điều 105, 111, 112, 113, 114, 115, 139 (một khoản một đoạn, mã `BLLD-<điều>-<khoản>`) | Bộ luật Lao động 2019, vbpl.vn |
| `docs/policies/tt05_2025.md` | `verbatim` | 28: Điều 4, 5, 6, 7, 9, 12, 13 (`TT05-<điều>-<khoản>`) | Thông tư 05/2025/TT-BGDĐT, vbpl.vn |
| `docs/policies/dieu_le_truong_2020.md` | `verbatim` | 16: Điều 11 (bỏ khoản 4, xem dưới), 14, 27, 29 của Điều lệ (`DLTH-<điều>-<khoản>`) | Điều lệ trường trung học, Thông tư 32/2020/TT-BGDĐT, vbpl.vn |
| `docs/policies/bhxh_2024.md` | `verbatim` | 21: Điều 42, 43, 44, 47, 53 (`BHXH-<điều>-<khoản>`) | Luật Bảo hiểm xã hội 2024, vbpl.vn |
| `docs/policies/pham-vi-ap-dung.md` | `note` | `PHAMVI-GV-NGHI`, `PHAMVI-BLLD`, `PHAMVI-CAP-HUYEN` | Ghi chú của nhóm: văn bản nào áp dụng cho giáo viên viên chức |
| `docs/policies/quy-che-truong.md` | `note` | `TRUONG-DUYET`, `TRUONG-DIEU-PHOI`, `TRUONG-GIOI-HAN`, `TRUONG-DINH-MUC` | Quy tắc đã xác nhận với trường ngày 18/11 (ghi chép) |
| `data/policies/noi-bo.md` | `note` | chưa có | Văn bản nội bộ thật của trường. **Gitignore, chỉ để trên máy** |

Cách thu thập (25/11/2026):

1. Tìm số hiệu văn bản trên https://vbpl.vn (Cơ sở dữ liệu quốc gia về văn bản pháp luật) để lấy địa chỉ trang chi tiết.
   luatvietnam.vn và thuvienphapluat.vn trả 403 với client tự động; bản PDF trên datafiles.chinhphu.vn là ảnh scan.
2. Tải HTML trang chi tiết bằng curl, trích chữ bằng `scripts/vbpl_extract.py` (toàn văn nằm trong dữ liệu Next.js của trang;
   chuẩn hóa NFC, bỏ soft hyphen).
3. Tách một khoản một đoạn bằng `scripts/build_policy_corpus.py` (không sửa mục đã có, không thêm mục trùng nội dung).
4. Dựng lại index: `python scripts/build_policy_index.py`.

Lưu ý về nguồn và phạm vi áp dụng:

- Văn bản pháp luật được trích **nguyên văn**. Văn bản quy phạm pháp luật không thuộc đối tượng bảo hộ quyền tác giả
  (Luật Sở hữu trí tuệ, Điều 15).
- **Giáo viên trường công lập là viên chức:** chế độ làm việc và nghỉ hằng năm theo Thông tư 05/2025 (nghỉ hè), không theo
  12 ngày nghỉ hằng năm và 8 giờ/ngày của Bộ luật Lao động. Bộ luật Lao động được đánh dấu là luật chung trong pack; đoạn
  `PHAMVI-*` nói rõ phạm vi; prompt trả lời ưu tiên Thông tư 05/2025 cho câu hỏi về giáo viên.
- **Đã bỏ Điều lệ Điều 11 khoản 4** (Chủ tịch UBND cấp huyện bổ nhiệm hiệu trưởng): cấp huyện kết thúc hoạt động từ
  01/07/2025. `effective_from` hiện không dùng trong tìm kiếm, nên chưa có cách đánh dấu một đoạn đã bị sửa đổi.
- **Chưa kiểm tra văn bản sửa đổi:** Thông tư 05/2025 được sửa bởi Thông tư 12/2025/TT-BGDĐT; các văn bản hướng dẫn Luật Nhà
  giáo (nếu đã có hiệu lực) có thể thay thế một phần. Cần đối chiếu bản hợp nhất trước khi dùng làm căn cứ chính thức.
- Kiểm tra trích dẫn trong eval (`c-<mã>`) so đoạn với chính nó: chứng minh `verify_quote` hoạt động, **không** chứng minh khớp
  văn bản gốc. Độ khớp với bản gốc đã được đối chiếu một lần bằng tay ngày 25/11 (review độc lập, cả 93 đoạn).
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
