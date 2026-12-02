"""Các kịch bản dựng ca ở từng trạng thái qua API thật, dùng cho test đối chiếu nút trên thẻ với endpoint.

Thời khóa biểu của `u-teacher` (tenant t1): thứ Hai (23/11/2026) tiết 1 và tiết 2 lớp 7A, thứ Ba (24/11) tiết 3 lớp 7B.
Ca nghỉ T2 đến T3 nên có 3 tiết. `u-bgh-a` được ủy quyền cho campus-a; `u-bgh-a2` thì không.
"""

SLOTS = [
    ("u-teacher", "7A", "Toán", 1, 1),
    ("u-teacher", "7A", "Toán", 1, 2),
    ("u-teacher", "7B", "Toán", 2, 3),
]

# Những người xem thử ở mỗi kịch bản
VIEWERS = [
    "u-teacher",  # người xin nghỉ
    "u-principal",
    "u-bgh-a",  # được ủy quyền cho campus-a
    "u-bgh-a2",  # không có ủy quyền
    "u-head",  # tổ trưởng cùng tổ
    "u-head-van",  # tổ trưởng khác tổ
    "u-teacher2",  # người thay (khi được bố trí)
    "u-teacher-van",  # người không liên quan
    "u-admin",
]


async def _period_ids(flow, case, who="u-principal"):
    detail = await flow.get(case, who)
    return [p["id"] for p in detail["periods"]]


async def draft(flow):
    return await flow._create("u-teacher")


async def awaiting_approval(flow):
    return await flow.submit(await draft(flow))


async def changes_requested(flow):
    case = await awaiting_approval(flow)
    return await flow.decide(case, "u-principal", "request_changes", note="Ghi rõ lý do hơn")


async def rejected(flow):
    case = await awaiting_approval(flow)
    return await flow.decide(case, "u-principal", "reject", note="Không đủ điều kiện")


async def awaiting_substitute(flow):
    case = await awaiting_approval(flow)
    return await flow.decide(case, "u-principal")


async def partly_assigned(flow):
    """Tiết 1 và 2 giao cho u-teacher2, tiết 3 còn trống."""
    case = await awaiting_substitute(flow)
    ids = await _period_ids(flow, case)
    return await flow.assign_periods(
        case, [{"period_id": ids[0], "teacher_id": "u-teacher2"}, {"period_id": ids[1], "teacher_id": "u-teacher2"}]
    )


async def exemption(flow):
    """Như partly_assigned, rồi u-teacher2 xin miễn tiết 1."""
    case = await partly_assigned(flow)
    ids = await _period_ids(flow, case)
    return await flow.exempt(case, "u-teacher2", period_ids=[ids[0]])


async def makeup(flow):
    case = await awaiting_substitute(flow)
    return await flow.makeup(case)


async def completed(flow):
    case = await awaiting_substitute(flow)
    case = await flow.assign(case, "u-teacher2")
    return await flow.done(case, "u-teacher2")


async def _plan(flow, case, items, who="u-head"):
    r = await flow.c.post(
        f"{flow.API}/{case['id']}/plan",
        json={"version": case["version"], "assignments": items},
        headers=flow.auth(who),
    )
    assert r.status_code == 200, r.text
    return r.json()


async def planned(flow):
    """Chờ duyệt, tổ trưởng đã chuẩn bị phương án tiết 1 và 2 cho u-teacher2 (tiết 3 chưa có)."""
    case = await awaiting_approval(flow)
    ids = await _period_ids(flow, case)
    note = "Phù hợp theo thực tế của tổ"
    return await _plan(flow, case, [{"period_id": i, "teacher_id": "u-teacher2", "note": note} for i in ids[:2]])


async def returned(flow):
    case = await planned(flow)
    return await flow.decide(case, "u-bgh-a", "return", note="Tiết 3 chưa có người")


async def partial(flow):
    """Duyệt một phần: giữ tiết 2; tiết 1 chốt cho u-teacher2, tiết 3 còn trống."""
    case = await planned(flow)
    ids = await _period_ids(flow, case)
    return await flow._post(case, "/decision", "u-principal", {"action": "approve", "hold_period_ids": [ids[1]]}, 200)


async def cancel_requested(flow):
    case = await partly_assigned(flow)
    return await flow._post(case, "/cancel-request", "u-teacher", {"reason": "Đã khỏi ốm"}, 200)


async def cancel_requested_after_done(flow):
    """Xin hủy rồi người thay báo xong một tiết trong lúc chờ: chỉ còn không đồng ý."""
    case = await cancel_requested(flow)
    ids = await _period_ids(flow, case)
    return await flow.done(case, "u-teacher2", period_ids=[ids[0]])


SCENARIOS = {
    "planned": planned,
    "returned": returned,
    "partial": partial,
    "cancel_requested": cancel_requested,
    "cancel_requested_after_done": cancel_requested_after_done,
    "draft": draft,
    "awaiting_approval": awaiting_approval,
    "changes_requested": changes_requested,
    "rejected": rejected,
    "awaiting_substitute": awaiting_substitute,
    "partly_assigned": partly_assigned,
    "exemption": exemption,
    "makeup": makeup,
    "completed": completed,
}
