from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.core.approval_config import ApprovalConfig, get_approval_config
from src.core.auth import CurrentUser, get_current_user
from src.db.base import get_session
from src.models.timetable import SchoolOut, WeekOut
from src.packs import get_pack
from src.services import timetable_view

router = APIRouter(tags=["timetable"])


@router.get("/school", response_model=SchoolOut)
def school(
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
) -> SchoolOut:
    """Thông tin chung cho mọi màn hình: giờ máy chủ, ngày học, tiết học, lớp, loại nghỉ, vai trò."""
    return timetable_view.school(session, user, cfg, get_pack())


@router.get("/timetable", response_model=WeekOut)
def timetable(
    week_of: date = Query(ge=date(2000, 1, 1), le=date(2100, 12, 31), description="Một ngày bất kỳ trong tuần"),
    class_id: str | None = Query(default=None, min_length=1, max_length=32),
    teacher_id: str | None = Query(default=None, min_length=1, max_length=64),
    user: CurrentUser = Depends(get_current_user),
    session: Session = Depends(get_session),
    cfg: ApprovalConfig = Depends(get_approval_config),
) -> WeekOut:
    """Thời khóa biểu một tuần của một lớp hoặc một giáo viên (đúng một trong hai), kèm thay đổi người gọi được thấy.

    Trước khi duyệt, người xin nghỉ chỉ thấy tiết của mình đang chờ; người duyệt và tổ trưởng cùng tổ thấy phương án;
    người khác chỉ thấy thay đổi đã có hiệu lực."""
    return timetable_view.week(session, user, cfg, week_of=week_of, class_id=class_id, teacher_id=teacher_id)
