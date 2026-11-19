"""Thống kê dạy thay theo người (đã xác nhận với trường 18/11: định mức 19 tiết/tuần x 35 tuần chỉ để thống kê)."""

from tests.test_cases.conftest import TUE

URL = "/api/v1/stats/substitutes"


async def test_stats_count_done_and_pending_substitute_periods_with_the_standard(client, auth, flow, timetable):
    timetable([("u-teacher", "7A", "Toán", 1, 1), ("u-teacher2", "7B", "Toán", 1, 2), ("u-teacher2", "7C", "Toán", 3, 4)])
    case = await flow.to_substitute_assigned(date_from=TUE, date_to=TUE)  # u-teacher nghỉ T3, không có tiết nào T3
    await flow.done(case, "u-teacher2")
    pending = await flow.to_awaiting_substitute(owner="u-teacher-van")
    await flow.assign(pending, "u-teacher2", "u-head-van")
    r = await client.get(URL, params={"year": 2026}, headers=auth("u-principal"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["year_from"], body["year_to"]) == ("2026-08-01", "2027-07-31")
    row = next(x for x in body["rows"] if x["teacher_id"] == "u-teacher2")
    assert (row["substitute_done"], row["substitute_pending"], row["timetable_periods_per_week"]) == (1, 1, 2)
    assert (row["standard_periods_per_week"], row["standard_periods_per_year"]) == (19, 665)
    assert {x["teacher_id"] for x in body["rows"]} >= {"u-teacher", "u-head", "u-teacher-van"}


async def test_dept_head_sees_own_department_and_teachers_are_refused(client, auth):
    rows = (await client.get(URL, headers=auth("u-head"))).json()["rows"]
    assert rows and {x["department"] for x in rows} == {"Toán"}
    assert (await client.get(URL, headers=auth("u-teacher"))).status_code == 403
    other_year = (await client.get(URL, params={"year": 2025}, headers=auth("u-principal"))).json()
    assert other_year["year_from"] == "2025-08-01" and all(x["substitute_done"] == 0 for x in other_year["rows"])
