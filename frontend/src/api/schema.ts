// Sinh bởi npm run gen:api, không sửa tay.
export interface paths {
    "/api/v1/auth/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Login */
        post: operations["login_api_v1_auth_login_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/change-password": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Change Own Password
         * @description Mọi phiên đã mở của người này kết thúc; trình duyệt gọi nhận ngay một phiên mới, cùng vai trò đang dùng.
         */
        post: operations["change_own_password_api_v1_auth_change_password_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/switch-role": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Switch Role
         * @description Đổi vai trò đang dùng mà không nhập lại mật khẩu (token hiện tại phải còn hiệu lực).
         *
         *     Cookie làm mới cũng đổi sang vai trò mới (tải lại trang vẫn ở vai trò vừa chọn). Vẫn là phiên đăng nhập cũ: hạn
         *     tổng giữ nguyên, đăng xuất kết thúc cả token của vai trò mới.
         */
        post: operations["switch_role_api_v1_auth_switch_role_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/refresh": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Refresh
         * @description Cấp access token mới từ cookie làm mới (tải lại trang, hoặc access token hết hạn giữa chừng).
         *
         *     Không có cookie, cookie hết hạn, phiên đã đăng xuất, mật khẩu đã đổi, tài khoản không còn, hoặc vai trò trong cookie không còn là
         *     vai trò của người này: 401 như chưa đăng nhập. Mỗi lần thành công thay cookie bằng token mới (gia hạn trong hạn tổng của phiên).
         */
        post: operations["refresh_api_v1_auth_refresh_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Logout
         * @description Kết thúc phiên đăng nhập của cookie: mọi token làm mới và access token của phiên đó nhận 401 từ đây.
         *
         *     Phiên khác của cùng người vẫn dùng được. Không cần access token; cookie đã hết hạn vẫn kết thúc được phiên của nó.
         */
        post: operations["logout_api_v1_auth_logout_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Me */
        get: operations["me_api_v1_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/accounts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Accounts */
        get: operations["accounts_api_v1_accounts_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/users/{user_id}/reset-password": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reset Password
         * @description Máy chủ tạo mật khẩu và chỉ trả một lần; mọi phiên của người đó kết thúc, các lần nhập sai được xóa.
         */
        post: operations["reset_password_api_v1_users__user_id__reset_password_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Cases */
        get: operations["list_cases_api_v1_cases_get"];
        put?: never;
        /** Create Case */
        post: operations["create_case_api_v1_cases_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Case */
        get: operations["get_case_api_v1_cases__case_id__get"];
        put?: never;
        post?: never;
        /**
         * Cancel Case
         * @description Rút đơn khi chưa duyệt. Đơn đã duyệt thì dùng POST /cases/{id}/cancel-request (xin hủy nghỉ).
         */
        delete: operations["cancel_case_api_v1_cases__case_id__delete"];
        options?: never;
        head?: never;
        /** Patch Case */
        patch: operations["patch_case_api_v1_cases__case_id__patch"];
        trace?: never;
    };
    "/api/v1/cases/{case_id}/audit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Case Audit */
        get: operations["case_audit_api_v1_cases__case_id__audit_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/periods": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Case Periods
         * @description Các tiết của ca (sinh khi gửi duyệt) kèm trạng thái, người thay hiện tại và ngày dạy bù. Ai xem được ca thì xem được.
         *     Người xin nghỉ không thấy `exemption_reason`; người thay thấy `exemptions_left` ở tiết của mình.
         */
        get: operations["case_periods_api_v1_cases__case_id__periods_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/cards": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Case Cards
         * @description Thẻ của ca như người gọi được thấy (docs/card-schema.md). Nút sinh từ trạng thái ca/tiết + vai trò;
         *     không có việc gì với ca (hoặc không xem được ca) thì 404.
         */
        get: operations["case_cards_api_v1_cases__case_id__cards_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/substitutes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Substitutes
         * @description Các lần bố trí người thay của ca. Chưa có xếp hạng (xem src/services/substitutes.py). Người xin nghỉ (dù là tổ
         *     trưởng hay BGH) không thấy `exemption_reason`.
         */
        get: operations["list_substitutes_api_v1_cases__case_id__substitutes_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/submit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Submit Case
         * @description Gửi duyệt: ca vào awaiting_approval, chờ Ban Giám hiệu (hiệu trưởng hoặc phó hiệu trưởng).
         */
        post: operations["submit_case_api_v1_cases__case_id__submit_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/cancel-request": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Request Cancel
         * @description Xin hủy nghỉ khi đơn đã duyệt (kèm lý do); chờ Ban Giám hiệu đồng ý.
         */
        post: operations["request_cancel_api_v1_cases__case_id__cancel_request_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/cancel-request/decision": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Decide Cancel
         * @description Ban Giám hiệu đồng ý (ca -> cancelled) hoặc không đồng ý xin hủy nghỉ; người đến sau nhận 409 kèm tên.
         */
        post: operations["decide_cancel_api_v1_cases__case_id__cancel_request_decision_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/decision": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Decide Case
         * @description Ban Giám hiệu (hiệu trưởng hoặc phó hiệu trưởng). Một người quyết định là đủ; người đến sau nhận 409 kèm tên
         *     người đã quyết định. `hold` = duyệt một phần (tiết ngoại lệ chờ tổ trưởng chốt); `return` trả gói cho tổ trưởng.
         */
        post: operations["decide_case_api_v1_cases__case_id__decision_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/resubmit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Resubmit Case
         * @description Tổ trưởng gửi lại gói đã bị Ban Giám hiệu trả lại; ca về chờ duyệt.
         */
        post: operations["resubmit_case_api_v1_cases__case_id__resubmit_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/plan": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Plan Case
         * @description Tổ trưởng chuẩn bị phương án dạy thay khi đơn đang chờ duyệt hoặc bị trả lại. Người được dự kiến CHƯA được báo;
         *     Ban Giám hiệu duyệt thì phương án của các tiết không bị giữ lại thành phân công.
         */
        post: operations["plan_case_api_v1_cases__case_id__plan_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/assignment": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Assign Substitute
         * @description Bố trí theo từng tiết: tổ trưởng cùng tổ, hoặc Ban Giám hiệu (dự phòng).
         *
         *     `assignments` bố trí (hoặc xếp dạy bù) từng tiết đang open, bố trí một phần được. Dạng cũ `teacher_id` áp cho mọi
         *     tiết đang open. Trạng thái ca được tổng hợp từ các tiết.
         */
        post: operations["assign_substitute_api_v1_cases__case_id__assignment_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/report-done": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Report Done
         * @description Người thay báo hoàn thành các tiết được bố trí cho mình (chỉ tiết có ngày <= hôm nay), hoặc người điều phối xác
         *     nhận các tiết đã dạy bù (cần `makeup_date`). `period_ids` bỏ trống = mọi tiết hợp lệ của người gọi. Ai được làm tùy
         *     trạng thái từng tiết nên do engine kiểm tra, không khai báo ở route.
         */
        post: operations["report_done_api_v1_cases__case_id__report_done_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/exemption": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Request Exemption
         * @description Người được bố trí gửi lý do chính đáng để xin miễn/đổi các tiết của mình (chỉ các tiết đó đổi trạng thái).
         *     Người thay không được từ chối tùy ý.
         */
        post: operations["request_exemption_api_v1_cases__case_id__exemption_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/exemption/resolve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Resolve Exemption
         * @description Xử lý xin miễn các tiết đang chờ: option keep (giữ phân công), replace (kèm teacher_id khác) hoặc makeup
         *     (xếp dạy bù, `makeup_date` tùy chọn). `period_ids` bỏ trống = mọi tiết đang xin miễn.
         */
        post: operations["resolve_exemption_api_v1_cases__case_id__exemption_resolve_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/makeup": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Schedule Makeup
         * @description Không tìm được người thay: chuyển mọi tiết đang open sang dạy bù.
         */
        post: operations["schedule_makeup_api_v1_cases__case_id__makeup_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/handover": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Handover
         * @description Ghi chú bàn giao bài dạy của ca như người gọi được thấy: người xin nghỉ và người điều phối/duyệt thấy mọi tiết,
         *     người thay chỉ thấy tiết của mình. Không xem được ca thì 404.
         */
        get: operations["list_handover_api_v1_cases__case_id__handover_get"];
        put?: never;
        /**
         * Save Handover
         * @description Lưu các ghi chú đã xác nhận (nút của bản nháp). Mỗi ghi chú mang `version`; một mục sai thì không lưu mục nào.
         *     Chỉ người xin nghỉ, chỉ tiết chưa diễn ra. Ghi audit `handover.save` (không chứa nội dung).
         */
        post: operations["save_handover_api_v1_cases__case_id__handover_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/handover/draft": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Draft Handover
         * @description Tách giáo án dán vào thành BẢN NHÁP ghi chú theo tiết (thẻ `handover_draft`). KHÔNG ghi gì. LLM tách;
         *     LLM tắt, lỗi hoặc không tách được thì trả thẻ không có nút lưu để nhập tay. Chỉ người xin nghỉ.
         */
        post: operations["draft_handover_api_v1_cases__case_id__handover_draft_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/handover/{period_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Patch Handover
         * @description Nhập tay hoặc sửa ghi chú của MỘT tiết (nút "Nhập/Sửa ghi chú" trên thẻ; dùng được khi không có LLM).
         */
        patch: operations["patch_handover_api_v1_cases__case_id__handover__period_id__patch"];
        trace?: never;
    };
    "/api/v1/cover/todo": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * My Todo
         * @description "Việc cần trả lời" của giáo viên: tiết được phân công dạy thay (ngày khác: còn hạn xác nhận / từ chối; hôm
         *     nay: báo ngay), tiết chưa hẹn dạy bù, tiết chưa có ghi chú bàn giao.
         */
        get: operations["my_todo_api_v1_cover_todo_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cover/open-periods": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Open Periods
         * @description "Tiết cần người" của tổ trưởng (ca mình điều phối), sắp theo độ gấp.
         */
        get: operations["open_periods_api_v1_cover_open_periods_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cover/today": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Today
         * @description Tiết dạy thay hôm nay (trong phạm vi xem được) với trạng thái theo giờ chuông.
         */
        get: operations["today_api_v1_cover_today_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cover/periods/{period_id}/makeup-options": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Makeup Options
         * @description Giờ dạy bù được cho tiết (giáo viên nghỉ và lớp cùng trống, sau ngày nghỉ, chưa qua).
         */
        get: operations["makeup_options_api_v1_cover_periods__period_id__makeup_options_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cover/periods/{period_id}/confirm": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Confirm
         * @description Người được phân công tiết ngày khác xác nhận sẽ dạy (trước hạn `respond_by`).
         */
        post: operations["confirm_api_v1_cover_periods__period_id__confirm_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cover/periods/{period_id}/decline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Decline
         * @description Người được phân công tiết ngày khác từ chối kèm lý do (trước hạn `respond_by`); tiết quay lại "Tiết cần người",
         *     lý do chỉ người điều phối thấy.
         */
        post: operations["decline_api_v1_cover_periods__period_id__decline_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cover/periods/{period_id}/withdraw": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Withdraw
         * @description Người đã nhận dạy thay xin miễn ("có việc đột xuất") kèm lý do, trước giờ vào tiết; tiết quay lại "Tiết cần
         *     người" của tổ trưởng.
         */
        post: operations["withdraw_api_v1_cover_periods__period_id__withdraw_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cover/periods/{period_id}/no-show": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * No Show
         * @description Tổ trưởng báo người dạy thay vắng (tiết hôm nay): tiết quay lại cần người để phân công gấp.
         */
        post: operations["no_show_api_v1_cover_periods__period_id__no_show_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cover/periods/{period_id}/self-study": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Self Study
         * @description Tiết đã qua mà không có người: ghi nhận lớp tự học, tiết chuyển sang cần dạy bù.
         */
        post: operations["self_study_api_v1_cover_periods__period_id__self_study_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cover/periods/{period_id}/makeup-slot": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Set Makeup Slot
         * @description Người nghỉ (hoặc người điều phối) hẹn hoặc đổi giờ dạy bù; hết giờ đó thì tự ghi đã dạy bù.
         */
        put: operations["set_makeup_slot_api_v1_cover_periods__period_id__makeup_slot_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cover/sweep": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Run Sweep
         * @description Chạy tay việc tự ghi đã dạy / đã dạy bù (việc nền trong src/main.py đã chạy định kỳ; tắt nó thì cron gọi đây).
         */
        post: operations["run_sweep_api_v1_cover_sweep_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/threads": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Threads
         * @description Luồng ở sidebar của người gọi, xếp theo nhóm (cần làm, chờ người khác, đã xong) rồi theo lần thay đổi gần nhất.
         */
        get: operations["list_threads_api_v1_threads_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/threads/{thread_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Thread
         * @description Một luồng cùng các thẻ của nó (`case:<id>`); không xem được thì 404.
         */
        get: operations["get_thread_api_v1_threads__thread_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/campuses": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Campuses
         * @description Mọi người đăng nhập đều xem được tên cơ sở của trường mình.
         */
        get: operations["campuses_api_v1_campuses_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/users": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Users
         * @description `role` khớp cả vai trò phụ; `q` tìm theo tên, không phân biệt dấu và hoa thường.
         */
        get: operations["users_api_v1_users_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/audit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Audit
         * @description Chỉ Ban Giám hiệu và quản trị; chỉ đọc (không có route sửa hay xóa).
         */
        get: operations["audit_api_v1_audit_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/audit/export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Audit Export
         * @description Xuất CSV (UTF-8 có BOM) mọi dòng khớp bộ lọc của GET /audit, không phân trang.
         */
        get: operations["audit_export_api_v1_audit_export_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/stats/substitutes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Substitute Stats
         * @description Chỉ thống kê, không lọc hay xếp hạng người thay. Tổ trưởng chỉ thấy người cùng tổ.
         */
        get: operations["substitute_stats_api_v1_stats_substitutes_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/school": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * School
         * @description Thông tin chung cho mọi màn hình: giờ máy chủ, ngày học, tiết học, lớp, loại nghỉ, vai trò.
         */
        get: operations["school_api_v1_school_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/timetable": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Timetable
         * @description Thời khóa biểu một tuần của một lớp hoặc một giáo viên (đúng một trong hai), kèm thay đổi người gọi được thấy.
         *
         *     Trước khi duyệt, người xin nghỉ chỉ thấy tiết của mình đang chờ; người duyệt và tổ trưởng cùng tổ thấy phương án;
         *     người khác chỉ thấy thay đổi đã có hiệu lực.
         */
        get: operations["timetable_api_v1_timetable_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/assistant/conversation": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Conversation
         * @description Mở lại khung trợ lý: cùng một cuộc trò chuyện, không có "phiên mới".
         */
        get: operations["conversation_api_v1_assistant_conversation_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/assistant/memory": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Memory */
        get: operations["list_memory_api_v1_assistant_memory_get"];
        put?: never;
        post?: never;
        /** Forget All */
        delete: operations["forget_all_api_v1_assistant_memory_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/assistant/memory/{memory_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Forget One */
        delete: operations["forget_one_api_v1_assistant_memory__memory_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cases/{case_id}/handover/draft-file": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Draft Handover From File
         * @description Trợ lý soạn bản nháp ghi chú bàn giao từ FILE giáo án tải lên. Chỉ người xin nghỉ, đơn đã duyệt; không ghi gì.
         */
        post: operations["draft_handover_from_file_api_v1_cases__case_id__handover_draft_file_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-changes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Changes */
        get: operations["list_changes_api_v1_data_changes_get"];
        put?: never;
        /** Propose */
        post: operations["propose_api_v1_data_changes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-changes/notices": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Notices
         * @description Mọi người đăng nhập: chỉ thấy thay đổi đã áp dụng mà mình được báo.
         */
        get: operations["notices_api_v1_data_changes_notices_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-changes/{change_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Change */
        get: operations["get_change_api_v1_data_changes__change_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-changes/{change_id}/apply": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Apply Change */
        post: operations["apply_change_api_v1_data_changes__change_id__apply_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-changes/{change_id}/revert": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Revert Change */
        post: operations["revert_change_api_v1_data_changes__change_id__revert_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-changes/{change_id}/discard": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Discard Change */
        post: operations["discard_change_api_v1_data_changes__change_id__discard_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chat": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Chat
         * @description Chat với AI agent. Nếu agent đang chờ human review, response chứa hướng dẫn resume.
         *
         *     Bỏ trống `session_id` → vào cuộc trò chuyện duy nhất của người gọi. Có `session_id` → phải là thread của chính người gọi, nếu không 404.
         */
        post: operations["chat_api_v1_chat_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chat/stream": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Chat Stream Endpoint
         * @description Như /chat nhưng trả `text/event-stream` (docs/card-schema.md mục 7): meta, status, card, rồi done | interrupt | error.
         *
         *     Lỗi trước khi stream bắt đầu (chưa đăng nhập, session_id không phải của mình, body sai) vẫn là HTTP 401/404/400 như /chat.
         *     Lỗi giữa chừng là sự kiện `error` chung, không lộ chi tiết. Thẻ trong sự kiện `card` dựng từ DB cho đúng người gọi.
         */
        post: operations["chat_stream_endpoint_api_v1_chat_stream_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chat/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Chat Resume
         * @description Resume sau HITL interrupt — phê duyệt hoặc từ chối hành động rủi ro. Chỉ chủ của thread; ngược lại 404.
         *
         *     Thread không còn câu hỏi chờ (đã trả lời rồi, đã có tin mới thay thế, hoặc chưa từng hỏi) thì 409 `nothing_pending`,
         *     không chạy gì và không ghi gì vào cuộc trò chuyện: người dùng không bị báo nhầm là đã gửi.
         */
        post: operations["chat_resume_api_v1_chat_resume_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Agent Status
         * @description Kiểm tra trạng thái agent.
         */
        get: operations["agent_status_api_v1_status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Health
         * @description Không có key hay bí mật nào: chỉ chế độ Trợ lý (llm/disabled), tên model, cách tìm quy chế.
         */
        get: operations["health_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AccountOut */
        AccountOut: {
            /** Id */
            id: string;
            /** Name */
            name: string;
            /** Role Labels */
            role_labels: string[];
            /** Department */
            department: string | null;
            /** Email */
            email: string;
            /** Last Login At */
            last_login_at: string | null;
        };
        /** ActionConfirm */
        ActionConfirm: {
            /** Title */
            title: string;
            /** Consequence */
            consequence: string;
            /** Irreversible */
            irreversible: boolean;
        };
        /** ActionInput */
        ActionInput: {
            /** Name */
            name: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "note" | "date" | "teacher_picker" | "period_selection" | "choice";
            /** Label */
            label: string;
            /**
             * Required
             * @default false
             */
            required: boolean;
            /** Default */
            default?: unknown;
            /** Options */
            options?: components["schemas"]["ActionOption"][] | null;
            /** Min */
            min?: string | null;
            /** Campus Id */
            campus_id?: string | null;
            /** Substitute Roles */
            substitute_roles?: string[] | null;
        };
        /** ActionOption */
        ActionOption: {
            /** Value */
            value: string;
            /** Label */
            label: string;
        };
        /**
         * Alternative
         * @description Một ứng viên dự phòng của đề xuất.
         */
        Alternative: {
            teacher: components["schemas"]["PersonRef"];
            /** Reason */
            reason: string;
        };
        /**
         * AssignBody
         * @description Bố trí theo tiết (`assignments`) hoặc dạng cũ (`teacher_id` = một người cho mọi tiết đang open).
         */
        AssignBody: {
            /** Version */
            version: number;
            /** Teacher Id */
            teacher_id?: string | null;
            /** Assignments */
            assignments?: components["schemas"]["AssignmentItem"][] | null;
            /** Note */
            note?: string | null;
        };
        /**
         * AssignmentItem
         * @description Một tiết trong yêu cầu bố trí: có `teacher_id` thì bố trí người thay, không có thì xếp dạy bù.
         */
        AssignmentItem: {
            /** Period Id */
            period_id: string;
            /** Teacher Id */
            teacher_id?: string | null;
            /** Makeup Date */
            makeup_date?: string | null;
            /** Note */
            note?: string | null;
        };
        /** AssignmentOut */
        AssignmentOut: {
            /** Proposal Id */
            proposal_id: string;
            /** Teacher Id */
            teacher_id: string;
            /** Respond By */
            respond_by: string | null;
            /** Confirmed At */
            confirmed_at: string | null;
            /** Needs Reply */
            needs_reply: boolean;
        };
        /** AuditEntryOut */
        AuditEntryOut: {
            /** Id */
            id: number;
            /**
             * At
             * Format: date-time
             */
            at: string;
            /** Action */
            action: string;
            /** Action Label */
            action_label: string;
            /** Actor Id */
            actor_id: string | null;
            /** Actor Name */
            actor_name: string | null;
            /** Case Id */
            case_id: string | null;
            /** Requester Name */
            requester_name: string | null;
            /** Tool Result */
            tool_result: {
                [key: string]: unknown;
            } | null;
        };
        /** AuditOut */
        AuditOut: {
            /** Id */
            id: number;
            /** Action */
            action: string;
            /** Actor Id */
            actor_id: string | null;
            /** Tool Result */
            tool_result: {
                [key: string]: unknown;
            } | null;
            /** Pack Version */
            pack_version: number | null;
            /**
             * At
             * Format: date-time
             */
            at: string;
        };
        /** AuditPageOut */
        AuditPageOut: {
            /** Items */
            items: components["schemas"]["AuditEntryOut"][];
            /** Next Before Id */
            next_before_id: number | null;
        };
        /** Badge */
        Badge: {
            /** Label */
            label: string;
            /**
             * Tone
             * @enum {string}
             */
            tone: "neutral" | "info" | "success" | "warning" | "danger";
        };
        /** CampusOut */
        CampusOut: {
            /** Id */
            id: string;
            /** Name */
            name: string;
        };
        /** CancelDecisionBody */
        CancelDecisionBody: {
            /** Version */
            version: number;
            /** Action */
            action: string;
            /** Note */
            note?: string | null;
        };
        /** CancelRequestBody */
        CancelRequestBody: {
            /** Version */
            version: number;
            /** Reason */
            reason: string;
        };
        /** Card */
        Card: {
            /** Id */
            id: string;
            /**
             * Type
             * @enum {string}
             */
            type: "own_request" | "pending_approval" | "period_plan" | "replan" | "assigned_to_me" | "makeup_pending" | "delegation_draft" | "leave_draft" | "handover_notes" | "handover_draft";
            /** Thread Id */
            thread_id: string;
            /** Case Id */
            case_id?: string | null;
            /** Delegation Id */
            delegation_id?: string | null;
            /** Version */
            version?: number | null;
            /** Title */
            title: string;
            /** Subtitle */
            subtitle?: string | null;
            badge: components["schemas"]["Badge"];
            /** Blocks */
            blocks: (components["schemas"]["FactsBlock"] | components["schemas"]["PeriodRowsBlock"] | components["schemas"]["ChecksBlock"] | components["schemas"]["CitationBlock"] | components["schemas"]["ImpactNotesBlock"] | components["schemas"]["TimelineBlock"])[];
            /** Actions */
            actions: components["schemas"]["CardAction"][];
            stamp?: components["schemas"]["Stamp"] | null;
        };
        /** CardAction */
        CardAction: {
            /** Id */
            id: string;
            /** Label */
            label: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "primary" | "secondary" | "danger";
            /**
             * Method
             * @enum {string}
             */
            method: "POST" | "PATCH" | "DELETE";
            /** Path */
            path: string;
            /** Headers */
            headers?: {
                [key: string]: string;
            } | null;
            /** Body Template */
            body_template?: {
                [key: string]: unknown;
            } | null;
            /** Inputs */
            inputs?: components["schemas"]["ActionInput"][];
            confirm?: components["schemas"]["ActionConfirm"] | null;
            /** Disabled Reason */
            disabled_reason?: string | null;
        };
        /** CaseCreate */
        CaseCreate: {
            /** Leave Type */
            leave_type: string;
            /**
             * Date From
             * Format: date
             */
            date_from: string;
            /**
             * Date To
             * Format: date
             */
            date_to: string;
            /** Reason */
            reason: string;
            /**
             * Urgent
             * @default false
             */
            urgent: boolean;
        };
        /** CaseDetail */
        CaseDetail: {
            /** Id */
            id: string;
            /** Tenant Id */
            tenant_id: string;
            /** Requester Id */
            requester_id: string;
            /** Campus Id */
            campus_id: string | null;
            /** Leave Type */
            leave_type: string;
            /**
             * Date From
             * Format: date
             */
            date_from: string;
            /**
             * Date To
             * Format: date
             */
            date_to: string;
            /** Working Days */
            working_days: number;
            /** Reason */
            reason: string;
            /** Urgent */
            urgent: boolean;
            /** State */
            state: string;
            /** Version */
            version: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Approver Id */
            approver_id?: string | null;
            /** Cancel Requested At */
            cancel_requested_at?: string | null;
            /** Cancel Reason */
            cancel_reason?: string | null;
            /** Approval Steps */
            approval_steps: components["schemas"]["StepOut"][];
            /**
             * Substitutes
             * @default []
             */
            substitutes: components["schemas"]["SubstituteOut"][];
            /**
             * Periods
             * @default []
             */
            periods: components["schemas"]["PeriodOut"][];
            /** Impact */
            impact?: {
                [key: string]: unknown;
            } | null;
            /**
             * Citations
             * @default []
             */
            citations: unknown[];
        };
        /** CaseOut */
        CaseOut: {
            /** Id */
            id: string;
            /** Tenant Id */
            tenant_id: string;
            /** Requester Id */
            requester_id: string;
            /** Campus Id */
            campus_id: string | null;
            /** Leave Type */
            leave_type: string;
            /**
             * Date From
             * Format: date
             */
            date_from: string;
            /**
             * Date To
             * Format: date
             */
            date_to: string;
            /** Working Days */
            working_days: number;
            /** Reason */
            reason: string;
            /** Urgent */
            urgent: boolean;
            /** State */
            state: string;
            /** Version */
            version: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Approver Id */
            approver_id?: string | null;
            /** Cancel Requested At */
            cancel_requested_at?: string | null;
            /** Cancel Reason */
            cancel_reason?: string | null;
        };
        /** CasePatch */
        CasePatch: {
            /** Version */
            version: number;
            /** Leave Type */
            leave_type?: string | null;
            /** Date From */
            date_from?: string | null;
            /** Date To */
            date_to?: string | null;
            /** Reason */
            reason?: string | null;
            /** Urgent */
            urgent?: boolean | null;
        };
        /**
         * ChangeOut
         * @description Một thay đổi ở ô (`date`, `period`). `teacher_id` là người đứng lớp ở ô đó; trống khi chưa có ai hoặc lớp tự học.
         *
         *     Tiết dạy bù đã hẹn giờ cho hai dòng cùng `period_id`: `self_study` ở ô gốc và `makeup` ở ô dạy bù.
         */
        ChangeOut: {
            /** Case Id */
            case_id: string;
            /** Period Id */
            period_id: string;
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Period */
            period: number;
            /** Class Id */
            class_id: string;
            /** Subject */
            subject: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "leave" | "substitute" | "makeup" | "self_study";
            /**
             * Status
             * @enum {string}
             */
            status: "pending" | "proposed" | "committed";
            /** Absent Teacher Id */
            absent_teacher_id: string;
            /** Absent Teacher Name */
            absent_teacher_name: string;
            /** Teacher Id */
            teacher_id: string | null;
            /** Teacher Name */
            teacher_name: string | null;
            /** Label */
            label: string;
        };
        /** ChangePasswordRequest */
        ChangePasswordRequest: {
            /** Current Password */
            current_password: string;
            /** New Password */
            new_password: string;
        };
        /** ChatRequest */
        ChatRequest: {
            /**
             * Message
             * @description Tin nhắn từ user
             */
            message: string;
            /**
             * Session Id
             * @description Bỏ trống → server mở thread mới và trả session_id trong response. Có → phải là thread của chính người gọi (đã do server cấp), nếu không 404
             */
            session_id?: string | null;
            /**
             * Viewing Thread Id
             * @description Luồng người dùng đang mở khi nhắn (vd "case:<id>"), để Trợ lý hiểu "ca này", "đơn này". Server chỉ dùng khi người gọi xem được luồng đó; sai hoặc ngoài quyền thì bỏ qua (không báo lỗi, không lộ)
             */
            viewing_thread_id?: string | null;
        };
        /** ChatResponse */
        ChatResponse: {
            /**
             * Response
             * @description Phản hồi từ agent (khi chờ xác nhận: chính câu hỏi xác nhận)
             */
            response: string;
            /**
             * Analysis
             * @description Các bước trợ lý đã làm, viết cho người đọc
             * @default
             */
            analysis: string;
            /**
             * Session Id
             * @description Thread ID để gửi lại khi resume / chat tiếp
             * @default
             */
            session_id: string;
            /** @description Có khi trợ lý dừng chờ xác nhận; trả lời bằng POST resume_path */
            confirmation?: components["schemas"]["PendingConfirmation"] | null;
        };
        /** CheckItem */
        CheckItem: {
            /** Title */
            title: string;
            /** Result */
            result: string;
            /**
             * Level
             * @default ok
             * @enum {string}
             */
            level: "ok" | "warn";
        };
        /** ChecksBlock */
        ChecksBlock: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "checks";
            /** Title */
            title?: string | null;
            /** Items */
            items: components["schemas"]["CheckItem"][];
        };
        /** CitationBlock */
        CitationBlock: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "citation";
            /** Source */
            source: string;
            /** Quote */
            quote: string;
            /** Verified */
            verified: boolean;
        };
        /** ConversationOut */
        ConversationOut: {
            /** Session Id */
            session_id: string;
            /** Messages */
            messages: components["schemas"]["MessageOut"][];
            /** Memory Count */
            memory_count: number;
            pending?: components["schemas"]["PendingConfirmation"] | null;
        };
        /**
         * DataChangeIn
         * @description Hoặc `text` (câu nói, vd "Từ 14/12, Toán lớp 6A chuyển cho <tên>"), hoặc `kind` kèm tham số của loại đó.
         */
        DataChangeIn: {
            /** Text */
            text?: string | null;
            /** Reason */
            reason?: string | null;
            /** Kind */
            kind?: ("reassign" | "move_period" | "add_teacher") | null;
            /** Effective From */
            effective_from?: string | null;
            /** Class Id */
            class_id?: string | null;
            /** Subject */
            subject?: string | null;
            /** To Teacher Id */
            to_teacher_id?: string | null;
            /** To Teacher Name */
            to_teacher_name?: string | null;
            /** From Teacher Id */
            from_teacher_id?: string | null;
            /** Weekday */
            weekday?: number | null;
            /** Period */
            period?: number | null;
            /** New Weekday */
            new_weekday?: number | null;
            /** New Period */
            new_period?: number | null;
            /** Name */
            name?: string | null;
            /** Department */
            department?: string | null;
            /** Email */
            email?: string | null;
        };
        /** DataChangeOut */
        DataChangeOut: {
            /** Id */
            id: string;
            /** Kind */
            kind: string;
            /** Status */
            status: string;
            /**
             * Effective From
             * Format: date
             */
            effective_from: string;
            /** Source Text */
            source_text: string | null;
            /** Reason */
            reason: string | null;
            /** Params */
            params: {
                [key: string]: unknown;
            };
            /** Diff */
            diff: {
                [key: string]: string;
            }[];
            /** Checks */
            checks: {
                [key: string]: unknown;
            };
            /** Notified */
            notified: string[];
            /** Can Revert */
            can_revert: boolean;
            /** Version */
            version: number;
            /** Created By */
            created_by: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Applied By */
            applied_by: string | null;
            /** Applied At */
            applied_at: string | null;
            /** Closed By */
            closed_by: string | null;
            /** Closed At */
            closed_at: string | null;
        };
        /** DayOut */
        DayOut: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Holiday */
            holiday: string | null;
        };
        /** DecisionBody */
        DecisionBody: {
            /** Action */
            action: string;
            /** Note */
            note?: string | null;
            /** Version */
            version: number;
            /** Hold */
            hold?: components["schemas"]["HoldItem"][];
            /** Hold Period Ids */
            hold_period_ids?: string[];
            /**
             * Partial
             * @default false
             */
            partial: boolean;
        };
        /** DirectoryUserOut */
        DirectoryUserOut: {
            /** Id */
            id: string;
            /** Name */
            name: string;
            /** Role */
            role: string;
            /** Roles */
            roles: string[];
            /** Role Labels */
            role_labels: string[];
            /** Department */
            department: string | null;
            /** Campus Id */
            campus_id: string | null;
            /** Campus Name */
            campus_name: string | null;
        };
        /** ExemptionBody */
        ExemptionBody: {
            /** Version */
            version: number;
            /** Period Ids */
            period_ids?: string[] | null;
            /** Reason */
            reason: string;
        };
        /** Fact */
        Fact: {
            /** Label */
            label: string;
            /** Value */
            value: string;
        };
        /** FactsBlock */
        FactsBlock: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "facts";
            /** Title */
            title?: string | null;
            /** Rows */
            rows: components["schemas"]["Fact"][];
        };
        /** ForgetAllOut */
        ForgetAllOut: {
            /** Deleted */
            deleted: number;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** HandoverDraftBody */
        HandoverDraftBody: {
            /** Text */
            text: string;
        };
        /**
         * HandoverNoteBody
         * @description Một ghi chú để lưu. `version`: 0 = tiết chưa có ghi chú; khác 0 = version hiện tại của ghi chú (lệch thì 409).
         */
        HandoverNoteBody: {
            /** Period Id */
            period_id: string;
            /** Lesson Title */
            lesson_title?: string | null;
            /** Content */
            content?: string | null;
            /** Homework */
            homework?: string | null;
            /** Remarks */
            remarks?: string | null;
            /**
             * Version
             * @default 0
             */
            version: number;
        };
        /**
         * HandoverOut
         * @description Ghi chú bàn giao của một tiết. Lớp, môn, tiết, ngày lấy từ `case_periods`.
         */
        HandoverOut: {
            /** Id */
            id: string;
            /** Case Id */
            case_id: string;
            /** Period Id */
            period_id: string;
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Period */
            period: number | null;
            /** Class Id */
            class_id: string | null;
            /** Subject */
            subject: string | null;
            /** Lesson Title */
            lesson_title: string | null;
            /** Content */
            content: string | null;
            /** Homework */
            homework: string | null;
            /** Remarks */
            remarks: string | null;
            /** Source */
            source: string;
            /** Version */
            version: number;
            /** Updated By */
            updated_by: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** HandoverPatchBody */
        HandoverPatchBody: {
            /**
             * Version
             * @default 0
             */
            version: number;
            /** Lesson Title */
            lesson_title?: string | null;
            /** Content */
            content?: string | null;
            /** Homework */
            homework?: string | null;
            /** Remarks */
            remarks?: string | null;
        };
        /** HandoverSaveBody */
        HandoverSaveBody: {
            /** Notes */
            notes: components["schemas"]["HandoverNoteBody"][];
            /**
             * Source
             * @default manual
             */
            source: string;
        };
        /**
         * HoldItem
         * @description Một tiết ngoại lệ giữ lại khi duyệt một phần (ngày và số tiết trong thời khóa biểu của người nghỉ).
         */
        HoldItem: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Period */
            period: number;
        };
        /** ImpactNote */
        ImpactNote: {
            /** Text */
            text: string;
            /**
             * Tone
             * @default neutral
             * @enum {string}
             */
            tone: "neutral" | "info" | "success" | "warning" | "danger";
        };
        /** ImpactNotesBlock */
        ImpactNotesBlock: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "impact_notes";
            /** Title */
            title?: string | null;
            /** Items */
            items: components["schemas"]["ImpactNote"][];
        };
        /** LeaveTypeOut */
        LeaveTypeOut: {
            /** Code */
            code: string;
            /** Name */
            name: string;
        };
        /** LoginRequest */
        LoginRequest: {
            /** Email */
            email: string;
            /** Password */
            password: string;
            /** Role */
            role?: string | null;
        };
        /** LoginResponse */
        LoginResponse: {
            /** Access Token */
            access_token: string;
            user: components["schemas"]["UserOut"];
        };
        /** MakeupBody */
        MakeupBody: {
            /** Note */
            note?: string | null;
            /** Makeup Date */
            makeup_date?: string | null;
            /** Version */
            version: number;
        };
        /** MakeupSlotBody */
        MakeupSlotBody: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Period */
            period: number;
        };
        /** MemoryOut */
        MemoryOut: {
            /** Id */
            id: string;
            /** Text */
            text: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** MessageOut */
        MessageOut: {
            /** Id */
            id: string;
            /** Role */
            role: string;
            /** Text */
            text: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** NewPasswordOut */
        NewPasswordOut: {
            /** Password */
            password: string;
        };
        /** NoteBody */
        NoteBody: {
            /** Version */
            version: number;
            /** Note */
            note?: string | null;
        };
        /** OpenPeriodOut */
        OpenPeriodOut: {
            /** Case Id */
            case_id: string;
            /** Case Version */
            case_version: number;
            /** Requester Id */
            requester_id: string;
            period: components["schemas"]["PeriodBrief"];
            /** Phase */
            phase: string;
            /** Urgent */
            urgent: boolean;
            /** Passed */
            passed: boolean;
            /**
             * Starts At
             * Format: date-time
             */
            starts_at: string;
            reopened: components["schemas"]["ReopenedOut"] | null;
        };
        /**
         * PendingConfirmation
         * @description Việc trợ lý đang chờ người dùng xác nhận (Đồng ý / Không). Không chứa tên công cụ hay tham số nội bộ.
         */
        PendingConfirmation: {
            /**
             * Question
             * @description Câu hỏi xác nhận, viết cho người dùng
             */
            question: string;
            /**
             * Action
             * @description Nhãn hành động cho nút, vd "Gửi đơn tới Hiệu trưởng hoặc Thành viên Ban Giám hiệu"
             */
            action: string;
            /**
             * Resume Path
             * @description POST tới đây với session_id và resume='approve' | 'reject'
             */
            resume_path: string;
        };
        /** PeriodBrief */
        PeriodBrief: {
            /** Id */
            id: string;
            /** Case Id */
            case_id: string;
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Period */
            period: number | null;
            /** Class Id */
            class_id: string | null;
            /** Subject */
            subject: string | null;
            /** Status */
            status: string;
            /** Makeup Date */
            makeup_date: string | null;
            /** Makeup Period */
            makeup_period: number | null;
        };
        /** PeriodDef */
        PeriodDef: {
            /** Period */
            period: number;
            /**
             * Session
             * @enum {string}
             */
            session: "morning" | "afternoon";
            /** Label */
            label: string;
            /** Short */
            short: string;
            /** Starts At */
            starts_at: string;
            /** Ends At */
            ends_at: string;
        };
        /**
         * PeriodOut
         * @description Một tiết của ca. `teacher_id` là người thay hiện tại (đang dạy hoặc đã báo xong), trống nếu chưa bố trí hoặc dạy bù.
         */
        PeriodOut: {
            /** Id */
            id: string;
            /** Case Id */
            case_id: string;
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Slot Id */
            slot_id: string | null;
            /** Class Id */
            class_id: string | null;
            /** Subject */
            subject: string | null;
            /** Period */
            period: number | null;
            /** Status */
            status: string;
            /**
             * Held
             * @default false
             */
            held: boolean;
            /** Planned Teacher Id */
            planned_teacher_id?: string | null;
            /** Makeup Date */
            makeup_date: string | null;
            /** Teacher Id */
            teacher_id: string | null;
            /** Proposal Id */
            proposal_id: string | null;
            /** Exemption Reason */
            exemption_reason: string | null;
            /** Exemptions Left */
            exemptions_left?: number | null;
            /** Respond By */
            respond_by?: string | null;
            /** Confirmed At */
            confirmed_at?: string | null;
        };
        /** PeriodRow */
        PeriodRow: {
            /** Period Id */
            period_id: string;
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Period */
            period: number | null;
            /** Class Name */
            class_name: string | null;
            /** Subject */
            subject: string | null;
            status: components["schemas"]["StatusRef"];
            current_teacher: components["schemas"]["PersonRef"] | null;
            proposal?: components["schemas"]["Proposal"] | null;
            /** Makeup Date */
            makeup_date?: string | null;
            /** Exemption Reason */
            exemption_reason?: string | null;
            tag?: components["schemas"]["StatusRef"] | null;
            /**
             * Editable
             * @default false
             */
            editable: boolean;
            /** Done Disabled Reason */
            done_disabled_reason?: string | null;
        };
        /** PeriodRowsBlock */
        PeriodRowsBlock: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "period_rows";
            /** Title */
            title?: string | null;
            /** Rows */
            rows: components["schemas"]["PeriodRow"][];
        };
        /** PersonRef */
        PersonRef: {
            /** Id */
            id: string;
            /** Name */
            name: string;
        };
        /**
         * PlanBody
         * @description Phương án theo tiết (`assignments`) hoặc một người (`teacher_id`) cho `period_ids` (trống = tiết chưa có phương án).
         */
        PlanBody: {
            /** Version */
            version: number;
            /** Assignments */
            assignments?: components["schemas"]["PlanItem"][] | null;
            /** Teacher Id */
            teacher_id?: string | null;
            /** Period Ids */
            period_ids?: string[] | null;
            /** Note */
            note?: string | null;
        };
        /**
         * PlanItem
         * @description Một tiết trong phương án chuẩn bị trước duyệt: có `teacher_id` thì ghi người dự kiến, không có thì bỏ phương án.
         */
        PlanItem: {
            /** Period Id */
            period_id: string;
            /** Teacher Id */
            teacher_id?: string | null;
            /** Note */
            note?: string | null;
        };
        /**
         * Proposal
         * @description Đề xuất cho một tiết (do hệ thống gợi ý TẤT ĐỊNH, không dùng LLM; chỉ là đề xuất, người điều phối chốt bằng nút).
         */
        Proposal: {
            teacher?: components["schemas"]["PersonRef"] | null;
            /** Makeup Date */
            makeup_date?: string | null;
            /** Reason */
            reason: string;
            /** Fallbacks */
            fallbacks?: components["schemas"]["Alternative"][];
            /** Ranking Note */
            ranking_note?: string | null;
            supervisor?: components["schemas"]["PersonRef"] | null;
            /** Warnings */
            warnings?: string[];
        };
        /** ReasonBody */
        ReasonBody: {
            /** Reason */
            reason: string;
        };
        /** ReopenedOut */
        ReopenedOut: {
            /** Kind */
            kind: string;
            /** Reason */
            reason: string | null;
            /** By */
            by: string | null;
            /**
             * At
             * Format: date-time
             */
            at: string;
        };
        /**
         * ReportDoneBody
         * @description Báo hoàn thành. `makeup_date` (ngày đã dạy bù) bắt buộc khi người điều phối xác nhận tiết dạy bù, trừ khi tiết đã có
         *     `makeup_date`; không được sớm hơn ngày của tiết gốc.
         */
        ReportDoneBody: {
            /** Version */
            version: number;
            /** Period Ids */
            period_ids?: string[] | null;
            /** Makeup Date */
            makeup_date?: string | null;
        };
        /** ResolveExemptionBody */
        ResolveExemptionBody: {
            /** Version */
            version: number;
            /** Period Ids */
            period_ids?: string[] | null;
            /** Option */
            option: string;
            /** Teacher Id */
            teacher_id?: string | null;
            /** Note */
            note?: string | null;
            /** Makeup Date */
            makeup_date?: string | null;
        };
        /** ResumeRequest */
        ResumeRequest: {
            /** Session Id */
            session_id: string;
            /**
             * Resume
             * @enum {string}
             */
            resume: "approve" | "reject";
        };
        /** RoleOption */
        RoleOption: {
            /** Role */
            role: string;
            /** Label */
            label: string;
        };
        /** RoleOut */
        RoleOut: {
            /** Code */
            code: string;
            /** Label */
            label: string;
        };
        /**
         * SchoolOut
         * @description `days`, `classes` và số tiết lấy từ thời khóa biểu còn hiệu lực; giờ của `periods` theo mùa của hôm nay.
         */
        SchoolOut: {
            /** Name */
            name: string;
            /**
             * Now
             * Format: date-time
             */
            now: string;
            /**
             * Today
             * Format: date
             */
            today: string;
            /** Days */
            days: number[];
            /** Periods */
            periods: components["schemas"]["PeriodDef"][];
            /** Classes */
            classes: string[];
            /** Leave Types */
            leave_types: components["schemas"]["LeaveTypeOut"][];
            /** Roles */
            roles: components["schemas"]["RoleOut"][];
            /** Assistant Enabled */
            assistant_enabled: boolean;
        };
        /**
         * Stamp
         * @description Dấu "ai làm gì lúc nào", kể cả khi người khác đã xử lý trước (vd "Hiệu trưởng ... đã duyệt lúc 08:05").
         */
        Stamp: {
            /** Text */
            text: string;
            /** At */
            at?: string | null;
            /** Actor Id */
            actor_id?: string | null;
        };
        /** StatusRef */
        StatusRef: {
            /** Code */
            code: string;
            /** Label */
            label: string;
        };
        /** StepOut */
        StepOut: {
            /** Level */
            level: number;
            /** Approver Id */
            approver_id: string;
            /** Decision */
            decision: string;
            /** Note */
            note: string | null;
            /**
             * Decided At
             * Format: date-time
             */
            decided_at: string;
        };
        /** SubstituteOut */
        SubstituteOut: {
            /** Id */
            id: string;
            /** Case Id */
            case_id: string;
            /** Case Period Id */
            case_period_id: string | null;
            /** Teacher Id */
            teacher_id: string;
            /** Rank */
            rank: number;
            /** Reason */
            reason: string | null;
            /** Violations */
            violations: unknown[];
            /** Status */
            status: string;
            /** Exemption Reason */
            exemption_reason: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** SwitchRoleRequest */
        SwitchRoleRequest: {
            /** Role */
            role: string;
        };
        /** ThreadDetail */
        ThreadDetail: {
            thread: components["schemas"]["ThreadSummary"];
            /** Cards */
            cards: components["schemas"]["Card"][];
        };
        /** ThreadSummary */
        ThreadSummary: {
            /** Id */
            id: string;
            /** Case Id */
            case_id?: string | null;
            /** Delegation Id */
            delegation_id?: string | null;
            /** Title */
            title: string;
            /** Subtitle */
            subtitle: string;
            badge: components["schemas"]["Badge"];
            /**
             * Group
             * @enum {string}
             */
            group: "need_action" | "waiting_others" | "done";
            /** Unread */
            unread: boolean;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /**
             * Urgent
             * @default false
             */
            urgent: boolean;
        };
        /** TimelineBlock */
        TimelineBlock: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "timeline";
            /** Title */
            title?: string | null;
            /** Events */
            events: components["schemas"]["TimelineEvent"][];
        };
        /** TimelineEvent */
        TimelineEvent: {
            /** Text */
            text: string;
            /**
             * At
             * Format: date-time
             */
            at: string;
            /** Actor Id */
            actor_id?: string | null;
        };
        /** TodayPeriodOut */
        TodayPeriodOut: {
            /** Case Id */
            case_id: string;
            period: components["schemas"]["PeriodBrief"];
            /** Phase */
            phase: string;
            /** Display */
            display: string;
            /** Teacher Id */
            teacher_id: string | null;
            /**
             * Starts At
             * Format: date-time
             */
            starts_at: string;
            /** Ends At */
            ends_at: string | null;
        };
        /** TodoOut */
        TodoOut: {
            /** Kind */
            kind: string;
            /** Case Id */
            case_id: string;
            period: components["schemas"]["PeriodBrief"];
            assignment?: components["schemas"]["AssignmentOut"] | null;
        };
        /** UserOut */
        UserOut: {
            /** Id */
            id: string;
            /** Tenant Id */
            tenant_id: string;
            /** Email */
            email: string;
            /** Name */
            name: string;
            /** Role */
            role: string;
            /**
             * Roles
             * @default []
             */
            roles: components["schemas"]["RoleOption"][];
            /** Teacher Id */
            teacher_id?: string | null;
            /** Department */
            department?: string | null;
            /** Campus Id */
            campus_id?: string | null;
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
        /** VersionBody */
        VersionBody: {
            /** Version */
            version: number;
        };
        /**
         * WeekOut
         * @description `days` gồm các ngày trường có dạy trong tuần và ngày có thay đổi; ngày lễ không có `slots`.
         */
        WeekOut: {
            /**
             * Week Start
             * Format: date
             */
            week_start: string;
            /** Days */
            days: components["schemas"]["DayOut"][];
            /** Periods */
            periods: components["schemas"]["PeriodDef"][];
            /** Slots */
            slots: components["schemas"]["src__models__timetable__SlotOut"][];
            /** Changes */
            changes: components["schemas"]["ChangeOut"][];
        };
        /** WorkloadRowOut */
        WorkloadRowOut: {
            /** Teacher Id */
            teacher_id: string;
            /** Name */
            name: string;
            /** Department */
            department: string | null;
            /** Substitute Done */
            substitute_done: number;
            /** Substitute Pending */
            substitute_pending: number;
            /** Timetable Periods Per Week */
            timetable_periods_per_week: number;
            /** Standard Periods Per Week */
            standard_periods_per_week: number | null;
            /** Standard Periods Per Year */
            standard_periods_per_year: number | null;
        };
        /** WorkloadStatsOut */
        WorkloadStatsOut: {
            /**
             * Year From
             * Format: date
             */
            year_from: string;
            /**
             * Year To
             * Format: date
             */
            year_to: string;
            /** Rows */
            rows: components["schemas"]["WorkloadRowOut"][];
        };
        /** SlotOut */
        src__api__cover__SlotOut: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Period */
            period: number;
        };
        /** SlotOut */
        src__models__timetable__SlotOut: {
            /** Slot Id */
            slot_id: string;
            /**
             * Date
             * Format: date
             */
            date: string;
            /** Period */
            period: number;
            /** Class Id */
            class_id: string;
            /** Subject */
            subject: string;
            /** Teacher Id */
            teacher_id: string;
            /** Teacher Name */
            teacher_name: string;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    login_api_v1_auth_login_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LoginRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LoginResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    change_own_password_api_v1_auth_change_password_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChangePasswordRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LoginResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    switch_role_api_v1_auth_switch_role_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SwitchRoleRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LoginResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    refresh_api_v1_auth_refresh_post: {
        parameters: {
            query?: never;
            header?: {
                "x-requested-with"?: string | null;
            };
            path?: never;
            cookie?: {
                p069_refresh?: string | null;
            };
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LoginResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    logout_api_v1_auth_logout_post: {
        parameters: {
            query?: never;
            header?: {
                "x-requested-with"?: string | null;
            };
            path?: never;
            cookie?: {
                p069_refresh?: string | null;
            };
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    me_api_v1_me_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserOut"];
                };
            };
        };
    };
    accounts_api_v1_accounts_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AccountOut"][];
                };
            };
        };
    };
    reset_password_api_v1_users__user_id__reset_password_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NewPasswordOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_cases_api_v1_cases_get: {
        parameters: {
            query?: {
                state?: string | null;
                from?: string | null;
                to?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_case_api_v1_cases_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CaseCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_case_api_v1_cases__case_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_case_api_v1_cases__case_id__delete: {
        parameters: {
            query?: never;
            header?: {
                "If-Match"?: string | null;
            };
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_case_api_v1_cases__case_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CasePatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    case_audit_api_v1_cases__case_id__audit_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuditOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    case_periods_api_v1_cases__case_id__periods_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PeriodOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    case_cards_api_v1_cases__case_id__cards_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Card"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_substitutes_api_v1_cases__case_id__substitutes_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SubstituteOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    submit_case_api_v1_cases__case_id__submit_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["VersionBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    request_cancel_api_v1_cases__case_id__cancel_request_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CancelRequestBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    decide_cancel_api_v1_cases__case_id__cancel_request_decision_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CancelDecisionBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    decide_case_api_v1_cases__case_id__decision_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DecisionBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resubmit_case_api_v1_cases__case_id__resubmit_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NoteBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    plan_case_api_v1_cases__case_id__plan_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PlanBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    assign_substitute_api_v1_cases__case_id__assignment_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AssignBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    report_done_api_v1_cases__case_id__report_done_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReportDoneBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    request_exemption_api_v1_cases__case_id__exemption_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExemptionBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resolve_exemption_api_v1_cases__case_id__exemption_resolve_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ResolveExemptionBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    schedule_makeup_api_v1_cases__case_id__makeup_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MakeupBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_handover_api_v1_cases__case_id__handover_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HandoverOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    save_handover_api_v1_cases__case_id__handover_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HandoverSaveBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HandoverOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    draft_handover_api_v1_cases__case_id__handover_draft_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HandoverDraftBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Card"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_handover_api_v1_cases__case_id__handover__period_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                period_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HandoverPatchBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HandoverOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    my_todo_api_v1_cover_todo_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TodoOut"][];
                };
            };
        };
    };
    open_periods_api_v1_cover_open_periods_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OpenPeriodOut"][];
                };
            };
        };
    };
    today_api_v1_cover_today_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TodayPeriodOut"][];
                };
            };
        };
    };
    makeup_options_api_v1_cover_periods__period_id__makeup_options_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                period_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["src__api__cover__SlotOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    confirm_api_v1_cover_periods__period_id__confirm_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                period_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    decline_api_v1_cover_periods__period_id__decline_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                period_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReasonBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    withdraw_api_v1_cover_periods__period_id__withdraw_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                period_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReasonBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    no_show_api_v1_cover_periods__period_id__no_show_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                period_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    self_study_api_v1_cover_periods__period_id__self_study_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                period_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_makeup_slot_api_v1_cover_periods__period_id__makeup_slot_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                period_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MakeupSlotBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PeriodBrief"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_sweep_api_v1_cover_sweep_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    list_threads_api_v1_threads_get: {
        parameters: {
            query?: {
                group?: ("need_action" | "waiting_others" | "done") | null;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ThreadSummary"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_thread_api_v1_threads__thread_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                thread_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ThreadDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    campuses_api_v1_campuses_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CampusOut"][];
                };
            };
        };
    };
    users_api_v1_users_get: {
        parameters: {
            query?: {
                role?: string | null;
                q?: string | null;
                campus_id?: string | null;
                department?: string | null;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DirectoryUserOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    audit_api_v1_audit_get: {
        parameters: {
            query?: {
                case_id?: string | null;
                actor_id?: string | null;
                action?: string | null;
                from?: string | null;
                to?: string | null;
                q?: string | null;
                before_id?: number | null;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuditPageOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    audit_export_api_v1_audit_export_get: {
        parameters: {
            query?: {
                case_id?: string | null;
                actor_id?: string | null;
                action?: string | null;
                from?: string | null;
                to?: string | null;
                q?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    substitute_stats_api_v1_stats_substitutes_get: {
        parameters: {
            query?: {
                /** @description Năm bắt đầu năm học (1/8); trống = năm học hiện tại */
                year?: number | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkloadStatsOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    school_api_v1_school_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SchoolOut"];
                };
            };
        };
    };
    timetable_api_v1_timetable_get: {
        parameters: {
            query: {
                /** @description Một ngày bất kỳ trong tuần */
                week_of: string;
                class_id?: string | null;
                teacher_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WeekOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    conversation_api_v1_assistant_conversation_get: {
        parameters: {
            query?: {
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConversationOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_memory_api_v1_assistant_memory_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MemoryOut"][];
                };
            };
        };
    };
    forget_all_api_v1_assistant_memory_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ForgetAllOut"];
                };
            };
        };
    };
    forget_one_api_v1_assistant_memory__memory_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                memory_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    draft_handover_from_file_api_v1_cases__case_id__handover_draft_file_post: {
        parameters: {
            query: {
                filename: string;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Card"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_changes_api_v1_data_changes_get: {
        parameters: {
            query?: {
                status?: ("proposed" | "applied" | "reverted" | "discarded") | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataChangeOut"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    propose_api_v1_data_changes_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DataChangeIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataChangeOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    notices_api_v1_data_changes_notices_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataChangeOut"][];
                };
            };
        };
    };
    get_change_api_v1_data_changes__change_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                change_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataChangeOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    apply_change_api_v1_data_changes__change_id__apply_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                change_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataChangeOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revert_change_api_v1_data_changes__change_id__revert_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                change_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataChangeOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    discard_change_api_v1_data_changes__change_id__discard_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                change_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DataChangeOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    chat_api_v1_chat_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChatRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChatResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    chat_stream_endpoint_api_v1_chat_stream_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChatRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    chat_resume_api_v1_chat_resume_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ResumeRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChatResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    agent_status_api_v1_status_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    health_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
}
