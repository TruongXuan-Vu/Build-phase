"""Gợi ý người dạy thay tất định (S-02 lọc cứng, S-03 thứ tự theo tiêu chí tạm của pack, S-04 hệ quả): hàm thuần src/core/ranking.py."""

import random
from datetime import date

import pytest

from src.core import ranking as rk

MON = date(2026, 11, 23)  # thứ Hai
CRITERIA = ("same_subject", "balance_workload", "same_department", "class_continuity")


def teacher(tid, dept="Toán", subjects=("Toán",), classes=()):
    return rk.Teacher(tid, f"Giáo viên {tid}", dept, frozenset(subjects), frozenset(classes))


def need(pid="p1", period=1, day=MON, class_id="7A", subject="Toán"):
    return rk.Need(pid, day, period, class_id, subject)


def world(*teachers, **kw):
    return rk.World(teachers=list(teachers), absent_department="Toán", **kw)


def run(needs, w, *, limits=None, criteria=CRITERIA, top_n=3, rank=True):
    return rk.suggest(needs, w, limits or rk.Limits(), top_n=top_n, soft_preferences=criteria, rank_candidates=rank)


def best(s):
    return s.best.teacher.id if s.best else None


# ---------- S-02: lọc cứng ----------


def test_busy_on_leave_and_excluded_people_are_filtered_out_with_a_reason():
    w = world(
        teacher("a"), teacher("b"), teacher("c"), teacher("d"),
        busy=frozenset({("a", MON, 1)}),
        on_leave=frozenset({("b", MON)}),
        exclude={"p1": frozenset({"c"})},
    )  # fmt: skip
    [s] = run([need()], w)
    assert best(s) == "d"
    assert s.excluded == {"đã có tiết khác cùng lúc": 1, "đang nghỉ vào ngày này": 1, "đã từng được bố trí hoặc xin miễn tiết này": 1}


def test_busy_only_blocks_the_same_period_not_the_whole_day():
    [s] = run([need(period=2)], world(teacher("a"), busy=frozenset({("a", MON, 1)})))
    assert best(s) == "a"


def test_day_and_week_caps_count_own_lessons_and_substitutions_and_exclude_at_the_limit():
    w = world(teacher("a"), teacher("b"), day_load={("a", MON): 5, ("b", MON): 4}, week_load={("a", (2026, 48)): 10, ("b", (2026, 48)): 18})
    [s] = run([need()], w, limits=rk.Limits(max_per_day=5, max_per_week=18))
    assert best(s) is None and s.excluded == {"quá 5 tiết một ngày": 1, "quá 18 tiết một tuần": 1}  # a: 5+1>5; b: 18+1>18
    [ok] = run([need()], world(teacher("b"), day_load={("b", MON): 4}, week_load={("b", (2026, 48)): 17}), limits=rk.Limits(max_per_day=5, max_per_week=18))
    assert best(ok) == "b"  # 4+1 <= 5 và 17+1 <= 18: đúng ngưỡng vẫn được


def test_no_threshold_means_no_cap():
    [s] = run([need()], world(teacher("a"), day_load={("a", MON): 40}, week_load={("a", (2026, 48)): 90}), limits=rk.Limits(None, None))
    assert best(s) == "a"


def test_require_same_subject_is_a_hard_filter_only_when_switched_on():
    w = world(teacher("a", subjects=("Văn",)), teacher("b"))
    assert best(run([need()], w, limits=rk.Limits(require_same_subject=True))[0]) == "b"
    assert run([need()], world(teacher("a", subjects=("Văn",))), limits=rk.Limits(require_same_subject=True))[0].best is None
    assert best(run([need()], world(teacher("a", subjects=("Văn",))), criteria=())[0]) == "a"  # tắt thì chỉ là ưu tiên


def test_timetable_conflict_check_can_be_switched_off_by_the_pack():
    w = world(teacher("a"), busy=frozenset({("a", MON, 1)}))
    assert run([need()], w)[0].best is None
    assert best(run([need()], w, limits=rk.Limits(no_timetable_conflict=False))[0]) == "a"


def test_picks_in_the_same_plan_count_toward_the_caps_and_block_double_booking():
    w = world(teacher("a"), teacher("b"))
    needs = [need("p1", 1), need("p2", 2), need("p3", 3)]
    out = run(needs, w, limits=rk.Limits(max_per_day=2), criteria=("class_continuity",))
    assert [best(s) for s in out] == ["a", "a", "b"]  # a đã nhận 2 tiết trong ngày: tiết 3 sang b
    assert out[2].excluded == {"quá 2 tiết một ngày": 1}


def test_nobody_valid_suggests_a_makeup_a_week_later_and_never_relaxes_a_rule():
    w = world(teacher("a"), teacher("b"), on_leave=frozenset({("a", MON), ("b", MON)}))
    [s] = run([need(period=3)], w)
    assert s.best is None and s.fallbacks == () and s.makeup_date == date(2026, 11, 30)
    assert "đề xuất dạy bù vào 30/11" in s.reason and "2 người đang nghỉ vào ngày này" in s.reason


def test_a_representative_period_without_a_timetable_gets_no_suggestion_and_no_invented_makeup():
    [s] = run([rk.Need("p1", MON, None, None, None)], world(teacher("a")))
    assert s.best is None and s.makeup_date is None and s.missing_timetable
    assert "Chưa có thời khóa biểu" in s.reason


# ---------- S-03: thứ tự theo tiêu chí tạm ----------


def test_criteria_are_compared_in_the_order_the_pack_lists_them_without_scores():
    a = teacher("a", dept="Văn", subjects=("Toán",))  # cùng môn, khác tổ, ít tiết dạy thay
    b = teacher("b", dept="Toán", subjects=("Văn",))  # khác môn, cùng tổ
    w = world(a, b)
    assert best(run([need()], w, criteria=("same_subject", "same_department"))[0]) == "a"
    assert best(run([need()], w, criteria=("same_department", "same_subject"))[0]) == "b"  # đổi thứ tự trong pack là đổi kết quả


def test_balance_workload_prefers_fewer_substitute_periods_this_month():
    w = world(teacher("a"), teacher("b"), month_substitutes={("a", (2026, 11)): 4, ("b", (2026, 11)): 1})
    [s] = run([need()], w, criteria=("balance_workload",))
    assert best(s) == "b" and "Tháng này đã dạy thay 1 tiết" in s.best.reasons


def test_rotation_prefers_fewest_substitute_periods_this_school_year_and_spreads_a_long_plan():
    # đã xác nhận với trường 18/11: xoay vòng, ai dạy thay ít nhất từ đầu năm học được gợi ý trước
    w = world(teacher("a"), teacher("b"), teacher("c"), year_substitutes={"a": 6, "b": 2, "c": 2})
    [s] = run([need()], w, criteria=("rotation", "same_subject"))
    assert best(s) == "b" and "Năm học này đã dạy thay 2 tiết" in s.best.reasons
    out = run([need(f"p{i}", i) for i in range(1, 6)], w, criteria=("rotation",))
    assert [best(x) for x in out] == ["b", "c", "b", "c", "b"]  # tính cả tiết đã gợi ý trong cùng phương án; a (6) chưa tới lượt
    assert "thêm 1 tiết trong phương án này" in " ".join(out[2].best.reasons)


def test_school_year_starts_on_the_first_of_august():
    assert rk.school_year_start(date(2026, 11, 23)) == date(2026, 8, 1)
    assert rk.school_year_start(date(2027, 3, 2)) == date(2026, 8, 1)
    assert rk.school_year_start(date(2026, 8, 1)) == date(2026, 8, 1)


def test_class_continuity_keeps_the_same_person_for_adjacent_periods_of_a_class():
    w = world(teacher("a"), teacher("b"), busy=frozenset({("a", MON, 1)}))  # a bận tiết 1, rảnh tiết 2
    out = run([need("p1", 1), need("p2", 2)], w, criteria=("class_continuity",))
    assert [best(s) for s in out] == ["b", "b"]  # nếu theo id thì tiết 2 sẽ là a; liền tiết giữ nguyên b
    assert any("không phải đổi giáo viên" in r for r in out[1].best.reasons)


def test_knows_class_and_unknown_criteria():
    w = world(teacher("a"), teacher("b", classes=("7A",)))
    assert best(run([need()], w, criteria=("knows_class",))[0]) == "b"
    assert best(run([need()], w, criteria=("khong_co_tieu_chi_nay",))[0]) == "a"  # tiêu chí lạ bị bỏ qua, hòa thì theo id


def test_top_n_limits_candidates_and_fallbacks_follow_the_same_order():
    w = world(*[teacher(f"t{i}", subjects=("Toán",) if i % 2 else ("Văn",)) for i in range(6)])
    [s] = run([need()], w, top_n=3, criteria=("same_subject",))
    assert [s.best.teacher.id, *[c.teacher.id for c in s.fallbacks]] == ["t1", "t3", "t5"]  # cùng môn trước, rồi theo id
    [one] = run([need()], w, top_n=1, criteria=("same_subject",))
    assert one.fallbacks == ()


def test_the_pack_switch_turns_ranking_off_but_keeps_the_hard_filters():
    w = world(teacher("a", subjects=("Văn",)), teacher("b"), teacher("c", subjects=("Toán",)), on_leave=frozenset({("c", MON)}))
    [ranked] = run([need()], w)
    [unranked] = run([need()], w, rank=False)
    assert best(ranked) == "b" and best(unranked) == "a"  # tắt xếp hạng: theo id, không ưu tiên cùng môn
    assert unranked.best.reasons == ("Tiết này đang trống",)
    assert unranked.excluded == {"đang nghỉ vào ngày này": 1}  # vẫn lọc cứng


def test_the_result_does_not_depend_on_input_order_and_is_repeatable():
    people = [teacher(f"t{i}", dept=("Toán", "Văn")[i % 2], subjects=(("Toán", "Văn")[(i // 2) % 2],)) for i in range(8)]
    needs = [need(f"p{n}", n) for n in range(1, 5)]
    base = [(best(s), s.reason) for s in run(needs, world(*people), top_n=3)]
    for seed in range(5):
        shuffled = people[:]
        random.Random(seed).shuffle(shuffled)
        assert [(best(s), s.reason) for s in run(needs, world(*shuffled), top_n=3)] == base
    assert [(best(s), s.reason) for s in run(needs, world(*people), top_n=3)] == base


# ---------- S-04: hệ quả ----------


def test_class_changes_count_runs_of_the_same_substitute_per_class_and_day():
    def pick(pid, period, tid, day=MON, class_id="7A"):
        n = need(pid, period, day, class_id)
        return rk.Suggestion(n, rk.Choice(teacher(tid), ()), (), {}, None, "")

    aab = [pick("1", 1, "a"), pick("2", 2, "a"), pick("3", 3, "b")]
    assert rk.class_changes(aab) == {"7A": 2}
    gap = [pick("1", 1, "a"), pick("3", 3, "a")]  # không liền tiết: hai lần đổi
    assert rk.class_changes(gap) == {"7A": 2}
    two_days = [pick("1", 1, "a"), pick("2", 1, "a", day=date(2026, 11, 24))]
    assert rk.class_changes(two_days) == {"7A": 2}
    other_class = [pick("1", 1, "a"), pick("2", 2, "a", class_id="7B")]
    assert rk.class_changes(other_class) == {"7A": 1, "7B": 1}


def test_impact_lines_report_load_class_changes_makeup_and_missing_timetable():
    w = world(teacher("a"), on_leave=frozenset({("a", date(2026, 11, 24))}))
    needs = [need("p1", 1), need("p2", 2), need("p3", 3, date(2026, 11, 24), "7B"), rk.Need("p4", MON, None, None, None)]
    lines = rk.impact_lines(run(needs, w))
    texts = [t for t, _ in lines]
    assert "Giáo viên a dạy thay 2 tiết trong phương án này" in texts
    assert "Lớp 7A đổi giáo viên 1 lần" in texts
    assert any("Tiết 3 lớp 7B ngày 24/11 chưa có người: đề xuất dạy bù ngày 01/12, chưa chốt" == t for t in texts)
    assert any("Chưa có thời khóa biểu" in t for t in texts)
    assert {tone for _, tone in lines} <= {"neutral", "info", "warning"}


def test_criteria_in_effect_keeps_pack_order_and_drops_unknown():
    assert rk.criteria_in_effect(["same_department", "la", "same_subject"]) == ("same_department", "same_subject")
    assert rk.criteria_in_effect([]) == ()


@pytest.mark.parametrize("day", [date(2026, 11, 30), date(2026, 12, 31)])
def test_makeup_is_always_the_same_weekday_next_week(day):
    [s] = run([need(day=day)], world(teacher("a"), on_leave=frozenset({("a", day)})))
    assert (s.makeup_date - day).days == 7 and s.makeup_date.weekday() == day.weekday()


# ---------- không ai cùng môn: dạy bù + người trông lớp; lịch kiểm tra ----------


def test_no_same_subject_teacher_free_proposes_makeup_and_a_free_teacher_to_watch_the_class():
    w = world(teacher("van", dept="Văn", subjects=("Văn",)), teacher("toan2"), busy=frozenset({("toan2", MON, 1)}))
    [s] = run([need()], w, limits=rk.Limits(makeup_without_same_subject=True))
    assert s.best is None and s.makeup_date == date(2026, 11, 30)
    assert s.supervisor.teacher.id == "van" and "trông lớp" in s.reason
    assert any("Giáo viên van trông lớp" in t for t, _ in rk.impact_lines([s]))
    [old] = run([need()], w)  # mặc định (other_subject): vẫn gợi ý người khác môn dạy thay
    assert best(old) == "van" and old.supervisor is None


def test_same_subject_teacher_free_is_still_the_substitute_with_makeup_mode():
    w = world(teacher("van", dept="Văn", subjects=("Văn",)), teacher("toan2"))
    [s] = run([need()], w, limits=rk.Limits(makeup_without_same_subject=True))
    assert best(s) == "toan2" and s.makeup_date is None


def test_exam_in_the_affected_slot_is_warned_in_reason_and_impact():
    w = world(teacher("toan2"), exams=frozenset({("7A", MON, 1)}))
    [s, t] = run([need(), need("p2", period=2)], w)
    assert s.has_exam and s.warnings == (rk.EXAM_WARNING,) and "kiểm tra" in s.reason
    assert not t.has_exam
    assert any("có lịch kiểm tra" in text and tone == "warning" for text, tone in rk.impact_lines([s, t]))
