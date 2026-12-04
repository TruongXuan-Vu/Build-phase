# Thời khóa biểu thật và gợi ý người dạy thay (S-02 đến S-04)

**Trạng thái:** bản đầu, tiêu chí và ngưỡng đều là giá trị mẫu chờ trường xác nhận   **Mã:** T-025 (nạp thời khóa biểu), S-02, S-03, S-04   **Liên quan:** `docs/card-schema.md`, `docs/school-pack-s01-s04.md` (đặc tả của M3, nhánh `feature/m3-ui-work`, PR #23), `docs/pack-schema.md`

Khi tài liệu này khác code thì **code thắng**.

## 1. Dữ liệu thật và quy tắc riêng tư

Hai file `.xls` thời khóa biểu của trường (học kỳ 1 lần 2, học kỳ 2 lần 1) là **dữ liệu thật**.

- File gốc **không** vào repo (có test `test_no_xls_file_is_tracked_by_git`); `data/` đã gitignore.
- Tên giáo viên thật **không** vào repo, test, log hay dịch vụ ngoài: script chỉ xuất mã `GV01`, `GV02`...; bảng đối chiếu tên thật với mã nằm trong một file cục bộ do người chạy chỉ định (`--teacher-map`, mặc định `data/teacher_map.local.json`) và chỉ có trong máy người chạy.
- Màn hình và báo cáo của script **chỉ in số đếm**, vị trí ô và mã băm; không bao giờ in nội dung ô lạ (chân trang của file có chữ ký người và địa danh).
- Test dùng file `.xls` **tổng hợp** (tên giả) dựng bằng `xlwt`.

## 2. Mô hình: một tiết nhiều giáo viên, nhiều bản thời khóa biểu (migration 0008)

`timetable_slots` có thêm:

- `valid_from` (không trống, mặc định `1970-01-01`) và `valid_to` (trống = chưa kết thúc): khoảng ngày bản thời khóa biểu áp dụng, gồm cả hai đầu; mỗi học kỳ có bản riêng. Sinh tiết khi duyệt (`periods.generate_for_case`) và kiểm trùng lịch (`periods.find_conflict`) chỉ dùng dòng có hiệu lực vào ngày của tiết.
- Ràng buộc duy nhất `(tenant_id, teacher_id, class_id, weekday, period, valid_from)` và kiểm `valid_to >= valid_from`; hai chỉ mục tra cứu theo lớp và theo thứ-tiết.

**Một tiết cho phép nhiều giáo viên** bằng nhiều dòng cùng lớp, thứ, tiết (mỗi giáo viên một dòng, mỗi dòng mang môn của chính người đó, vd KHTN, LS&ĐL dạy ghép). Ca nghỉ chỉ sinh tiết cho **phần của người nghỉ**; người đồng giảng cùng tiết vẫn bị coi là bận tiết đó khi gợi ý. `weekday` vẫn 1 đến 6 (Thứ 2 = 1, ..., Thứ 7 = 6).

Nếu dữ liệu cũ có hai dòng trùng `(giáo viên, lớp, thứ, tiết)` thì `alembic upgrade` sẽ lỗi ở ràng buộc duy nhất: xóa dòng thừa trước.

## 3. Nạp file `.xls`

```bash
pip install -r requirements-dev.txt     # xlrd (đọc .xls), xlwt (chỉ để test); KHÔNG nằm trong requirements.txt
python scripts/import_timetable_xls.py "TKB hoc ky 2.xls" --valid-from 2026-01-12 [--valid-to 2026-05-31] [--sheet "TKB sáng"]
python scripts/seed_timetable.py data/timetable_2026-01-12.json     # nạp vào DB demo (lệnh riêng, không chạy tự động)
```

Cấu trúc file đã khảo sát: 16 lớp 6A đến 9D; sheet "TKB sáng" tiết 1 đến 5, thứ 2 đến 6; sheet "TH" của học kỳ 1 có thứ 7; mỗi lớp hai cột Môn và GV; cột Thứ chỉ ghi ở dòng đầu mỗi ngày; sheet chiều là hoạt động tự do (không có cột GV nên bỏ qua). Tiêu đề trong file không đáng tin (file học kỳ 2 ghi học kỳ 1) nên script **không đọc tiêu đề**; ngày áp dụng do người nạp truyền bằng `--valid-from`.

Script xử lý: `Thứ N` thành `weekday = N - 1`; ô có hai giáo viên tách bằng xuống dòng hoặc `/`; dòng không có giáo viên (giao ban, ôn tập, chân trang) không phải tiết dạy; "Sinh hoạt dưới cờ" có giáo viên nên vẫn nạp (giáo viên bận tiết đó); tên môn nhiều kiểu gõ chuẩn hóa bằng `config/subject_aliases.yaml` (vd 7 kiểu "nội dung giáo dục địa phương", "Tin" và "Tin học", ba kiểu hoạt động trải nghiệm). Môn chưa có trong bảng vẫn được nạp và báo cáo (vị trí, độ dài, mã băm; không in chữ).

**Tên tắt có thể trùng người.** Hai giáo viên cùng tên gọi sẽ bị gộp thành một người đứng hai lớp cùng thứ và tiết. Script tách các tên có xung đột thành nhiều mã (tô màu đồ thị tham lam theo lớp; dòng của một lớp luôn thuộc cùng một mã) và báo "N tên tắt bị tách thành M người thêm". Đây là **suy đoán**, cần người nạp kiểm lại. Trên hai file thật, mỗi file có khoảng 20 tên bị tách (khoảng 57 đến 59 mã sau khi tách, so với khoảng 33 tên gốc); số giáo viên thật chưa xác nhận.

Seed demo: mỗi mã thành tài khoản `gv01@demo.vn` (vai trò teacher, mật khẩu dev công khai, chỉ chạy khi `APP_ENV` khác production), tổ chuyên môn theo môn dạy chính (`department` trong `config/subject_aliases.yaml`, giả định). Hai học kỳ nạp hai lần với `--valid-from` khác nhau.

**Sáng và chiều chung một sheet.** File có khối buổi chiều nằm dưới khối buổi sáng trong cùng sheet (hàng tên lớp lặp lại, tiết đánh số lại từ 1) thì tiết buổi chiều được đánh số nối tiếp tiết lớn nhất của buổi sáng (sáng 5 tiết thì chiều là 6, 7, 8). Giao diện hiện đúng số này ("Tiết 6"), chưa có nhãn buổi.

### 3b. Dữ liệu thật của một trường cho production

Đường demo ở trên ẩn danh thành mã và tạo tài khoản mẫu, không dùng cho production. Trường chạy thật nạp bằng hai lệnh, dùng thêm **bảng phân công chuyên môn** để biết người thật:

```bash
python scripts/import_school.py "phan-cong.xls" "tkb.xls" --positions "phan-cong.docx" --valid-from 2026-11-30
# soát `report` trong data/school_2026-11-30.json (CHỨA TÊN THẬT, đã gitignore), sửa file gốc nếu cần rồi chạy lại
python scripts/seed_school.py data/school_2026-11-30.json --tenant truong     # DB lấy từ DATABASE_URL, chạy được ở production
```

- **Người** lấy từ bảng phân công `.xls` (mỗi người một nhóm dòng, mỗi dòng một môn, mỗi lớp một cột số tiết, cột "CN lớp"). File `.docx` (tùy chọn) cho cột "Chức vụ": `HT` thành hiệu trưởng, `PHT` thành thành viên BGH, `TT <tổ>` thành tổ trưởng của tổ đó, `TP <tổ>` là giáo viên của tổ đó; chỉ đọc bảng đầu tiên có cột này (các bảng sau trong file là lần phân công cũ). Người chưa có tổ được xếp theo môn dạy chính (`DEPARTMENT_BY_SUBJECT` trong `src/services/staff_import.py`, hai tổ KHTN và KHXH); trường soát lại trong JSON.
- **Tên tắt trong thời khóa biểu** được gắn vào đúng một người bằng cách thu hẹp dần: người được phân công đúng môn và lớp của ô, rồi người dạy môn đó ở lớp khác, rồi cả danh sách. Chữ đứng trước tên gọi là gợi ý họ hoặc tên đệm, chữ cái đứng sau là chữ phân biệt hai người trùng họ tên; một ô có thể là hai người. Ô không gắn được thì **không nạp** và nằm trong `report.unresolved`; không đoán và không tách người ảo như đường demo.
- **Tài khoản**: tên đăng nhập là họ tên viết liền không dấu cộng `@<email-domain>` (mặc định `demo.vn`). Người mới nhận mật khẩu ngẫu nhiên, ghi vào `data/school_credentials.local.csv` (cục bộ) trước khi commit DB; chạy lại không đổi mật khẩu, chỉ cập nhật họ tên, vai trò, tổ. Mỗi người tự đổi mật khẩu ở menu tài khoản; quên thì quản trị cấp lại ở trang Tài khoản.
- **Bản thời khóa biểu mới** (ngày áp dụng mới) tự đóng bản cũ còn mở vào ngày trước đó. Cùng ngày áp dụng mà nội dung khác bản đã nạp thì script từ chối, không xóa dòng cũ.
- `report` còn có: người đứng hai lớp cùng tiết (thường là ô hai giáo viên dạy luân phiên: cả hai đều bị coi là bận), tiết dạy ngoài bảng phân công, tên lệch giữa hai file, người chưa xếp tổ. Màn hình chỉ in số đếm.

## 4. Gợi ý người thay (tất định, không LLM)

Code: `src/core/ranking.py` (hàm thuần), `src/services/suggestions.py` (nạp DB), nối vào `src/services/cards.py`. Chỉ **gợi ý**: không ghi gì; người điều phối chốt bằng nút trên thẻ. Chỉ tính khi mở một luồng hoặc `GET /cases/{id}/cards` cho người điều phối của ca (không tính khi liệt kê sidebar, không tính cho người xin nghỉ hay người thay). Pack không có khối `substitute` (vd `bo07`) thì không có gợi ý.

### S-02: lọc cứng (vi phạm là loại, không nới ngầm)

Một giáo viên bị loại khỏi một tiết nếu:

1. không thuộc `substitute_roles` của pack, khác tenant, hoặc chính là người xin nghỉ;
2. đang nghỉ vào ngày đó (ca nghỉ khác còn "sống");
3. đã có tiết khác đúng ngày và tiết đó (thời khóa biểu có hiệu lực hoặc đã nhận dạy thay; kể cả người đồng giảng cùng tiết);
4. nhận thêm tiết này sẽ vượt `substitute.hard_constraints.max_periods_per_day` hoặc `max_periods_per_week` của pack (**đã xác nhận với trường 18/11: trường không dùng trần**, pack Trường để trống; đơn vị khác vẫn cấu hình được): đếm tiết dạy của mình theo thời khóa biểu cộng tiết dạy thay (đang hiệu lực hoặc đã xong) cộng các tiết đã gợi ý trước đó trong cùng phương án; `null` = không giới hạn;
5. `require_same_subject` bật (mặc định tắt) mà không cùng môn;
6. đã từng được bố trí hoặc đã xin miễn đúng tiết đó (khi lập lại phương án).

Không còn ai: **không nới điều kiện**; đề xuất **dạy bù** vào cùng thứ, cùng tiết ở tuần sau (chưa kiểm lớp có trống tiết đó, nên nêu rõ trong lý do) kèm tóm tắt vì sao loại (vd "2 người đang nghỉ vào ngày này"). Tiết đại diện cả ca (người nghỉ không có thời khóa biểu) thì **không gợi ý** và ghi "chưa có thời khóa biểu của người xin nghỉ" (cảnh báo `timetable_data_missing` của M3).

### S-03: thứ tự theo tiêu chí tạm của pack

Sau khi lọc, các ứng viên được so sánh **lần lượt theo thứ tự các tiêu chí trong `substitute.soft_preferences`** (đầu danh sách ưu tiên hơn). Đây là thứ tự từ điển: **không có điểm số hay trọng số**. Hòa hết thì theo id để kết quả xác định (cùng dữ liệu cho cùng kết quả, không phụ thuộc thứ tự đầu vào). Tiêu chí hiểu được:

| Tiêu chí | Ý nghĩa | Tốt hơn khi |
|---|---|---|
| `rotation` | Xoay vòng (**đã xác nhận với trường 18/11**): số tiết dạy thay từ đầu năm học (1/8, đang hiệu lực hoặc đã xong) **cộng các tiết đã gợi ý trước đó trong cùng phương án** | ít hơn |
| `same_subject` | Cùng môn với tiết cần dạy (môn lấy từ thời khóa biểu của người đó) | có |
| `balance_workload` | Số tiết dạy thay đã nhận trong tháng, tính trước phương án này (giữ cho pack cũ; pack Trường dùng `rotation`) | ít hơn |
| `same_department` | Cùng tổ với người xin nghỉ | có |
| `class_continuity` | Liền tiết cùng lớp với người đã được gợi ý ở tiết kề trong phương án, để lớp ít đổi giáo viên | có |
| `knows_class` | Đã dạy lớp này | có |

Thứ tự mặc định trong `packs/truong-thcs.yaml`: `rotation` (đứng đầu: đã xác nhận với trường 18/11), rồi `same_subject`, `same_department`, `class_continuity` (thứ tự phần sau **tạm**, chờ trường xác nhận). Vì là thứ tự từ điển nên `rotation` đứng đầu làm cùng môn chỉ còn phân định khi hai người có cùng số tiết dạy thay (câu hỏi cho trường). Trước đây (`balance_workload` tính trước phương án) một người có thể nhận 8/17 tiết trong một phương án; `rotation` tính cả tiết đã gợi ý nên chia đều. Tiêu chí lạ bị bỏ qua. `top_n` (mặc định 3) là số ứng viên hiện ra sau khi có thứ tự: một ứng viên chính cộng các **dự phòng** theo cùng tiêu chí; mỗi ứng viên có **lý do bằng chữ** theo từng tiêu chí phù hợp ("Năm học này đã dạy thay 2 tiết, thêm 1 tiết trong phương án này", "Cùng môn Toán", "Liền tiết trước hoặc sau, lớp 7A không phải đổi giáo viên"...).

Cờ `substitute.rank_candidates` (mặc định `true`): đặt `false` thì **tắt xếp hạng**, chỉ lọc điều kiện cứng, ứng viên xếp theo id và `proposal.ranking_note` ghi "Chưa xếp hạng...". Khi bật, mọi đề xuất kèm `ranking_note`: "Thứ tự gợi ý theo tiêu chí tạm của pack (chờ trường xác nhận), không phải điểm số".

### S-04: hệ quả của phương án (khối `impact_notes`)

- số tiết dạy thay của từng người trong phương án;
- số lần mỗi lớp đổi giáo viên (mỗi chuỗi tiết liền nhau trong ngày do cùng một người thay là một lần);
- tiết chưa có người: đề xuất dạy bù, **chưa chốt** (`class_uncovered`, `makeup_scheduled` của M3);
- tiết đại diện cả ca không có thời khóa biểu (`timetable_data_missing`).

Chưa có: cảnh báo tiết trùng lịch kiểm tra (`exam_affected`, `warn_on_exam`): chưa có dữ liệu lịch kiểm tra thật.

### Chỗ lệch với đặc tả của M3 (`docs/school-pack-s01-s04.md`)

| M3 viết | Code làm | Lý do |
|---|---|---|
| "Không gán điểm hoặc khẳng định thứ tự xếp hạng"; API/UI phải thể hiện là gợi ý chưa xếp hạng | Có thứ tự **từ điển** theo `soft_preferences` (không điểm số), luôn kèm `ranking_note` "tiêu chí tạm", và có cờ `rank_candidates` để tắt | Yêu cầu của Lead: gợi ý có thứ tự và lý do để người điều phối chọn nhanh. Cờ tắt đáp ứng ý "chưa xếp hạng cho tới khi trường chốt" |
| Điều kiện cứng: trùng tiết, ngưỡng tải, tenant/vai trò/người xin nghỉ | Thêm "đang nghỉ", "người đồng giảng bận", "người đã từng xin miễn tiết đó" | An toàn nghiệp vụ; quy tắc đã có ở engine (`find_conflict`) |
| Thêm cơ sở khi lọc (mục "Cần review" 2) | **Chưa lọc theo cơ sở** | Chưa rõ người ở cơ sở khác có dạy thay được không (câu hỏi cho trường) |
| Cảnh báo `exam_affected` | Chưa làm | Chưa có lịch kiểm tra thật |
| Dữ liệu mẫu tổng hợp `data/sample_school/t2_sample.json` (tên tiếng Anh, theo ngày cụ thể) | Không dùng; JSON ẩn danh của script mang `weekday`/`period` theo tuần, `valid_from`/`valid_to` | Dữ liệu thật có nhiều học kỳ; định dạng bảng `timetable_slots` |

Không sửa file nào của M3.

## 5. Kiểm tra

- `tests/test_timetable_import.py`: đọc cấu trúc, ô nhiều giáo viên, chuẩn hóa môn, ẩn danh (JSON và màn hình không chứa tên giả hay chữ ký), mã ổn định giữa hai file, tách tên trùng.
- `tests/test_timetable_validity.py`, `tests/test_seed_timetable.py`: hiệu lực theo ngày, nhiều giáo viên một tiết, seed lặp lại an toàn.
- `tests/test_ranking.py`: lọc cứng, thứ tự theo tiêu chí của pack, tất định, hệ quả.
- `tests/test_cards/test_suggestions.py`: gợi ý trong thẻ từ DB, nút "Bố trí cả phương án" áp đúng đề xuất, ngưỡng và cờ đọc từ pack.
- Chạy thử trên dữ liệu thật đã ẩn danh (SQLite tạm): 17 tiết của một giáo viên nhiều tiết nhất đều có đề xuất, khoảng 30 ms; một người nhận nhiều nhất 8 tiết trong tuần (xem câu hỏi về cân bằng tải).

## 6. Câu cần hỏi trường

1. **Thứ 7 có học không?** File học kỳ 1 có thứ 7 (sheet "TH"), file học kỳ 2 thì không; `working_days` hiển thị chỉ tính thứ 2 đến thứ 6 trong khi tiết sinh theo thời khóa biểu thật.
2. **Giờ chuông từng tiết** (tiết 1 đến 5 bắt đầu và kết thúc lúc nào): cần cho nhắc việc và kiểm "đã tới giờ dạy"; hiện chỉ có số tiết.
3. **Ngưỡng giấy khám** (nghỉ ốm bao nhiêu ngày thì cần giấy): chờ xác nhận. (Trần 5 tiết/ngày, 18 tiết/tuần: **đã xác nhận với trường 18/11 là không dùng**; định mức 19 tiết/tuần THCS, 23 tiểu học, 35 tuần chỉ để thống kê, xem `GET /stats/substitutes`.)
4. Sau `rotation` (đã xác nhận 18/11), thứ tự các tiêu chí còn lại (cùng môn, cùng tổ, liền tiết cùng lớp...) và có coi "đúng chuyên môn" là điều kiện cứng không; khi hai yêu cầu xung đột (người ít tiết nhất nhưng khác môn) thì ưu tiên bên nào.
5. Người ở **cơ sở khác** có dạy thay được không; tiết "Sinh hoạt dưới cờ" có cần người dạy thay không.
6. Có tên tắt giáo viên trùng nhau (hai người cùng tên gọi) không: script đoán và tách, cần xác nhận số giáo viên thật.
7. Dạy bù: ngày dạy bù chọn theo quy tắc nào (đề xuất tạm: cùng thứ, tuần sau).
