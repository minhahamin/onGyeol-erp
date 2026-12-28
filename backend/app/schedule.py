"""일정. 직접 등록한 일정에 승인된 휴가, 작업지시, 급여일을 자동으로 합쳐 보여준다."""
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .common import get_or_404, month_range
from .db import get_db
from .models import Event, Leave, User, WorkOrder
from .security import current_user

router = APIRouter(prefix="/api/events")


class EventIn(BaseModel):
    title: str = Field(min_length=1, max_length=60)
    start: date
    end: date
    time: str = Field(default="", pattern=r"^$|^([01]\d|2[0-3]):[0-5]\d$")
    category: Literal["meeting", "delivery", "production", "etc"]
    shared: bool = True


def auto(title: str, start: date, end: date, category: str) -> dict:
    return {"id": None, "title": title, "start": start, "end": end, "time": "", "category": category,
            "owner": "자동", "shared": True, "editable": False}


def between(db: Session, user: User, start: date, end: date) -> list[dict]:
    """[start, end) 기간에 걸친 일정. 비공개 일정은 작성자에게만 보인다."""
    mine = select(Event).where(Event.start < end, Event.end >= start,
                               or_(Event.shared, Event.owner_id == user.id))
    found = [{"id": e.id, "title": e.title, "start": e.start, "end": e.end, "time": e.time, "category": e.category,
              "owner": e.owner.name, "shared": e.shared,
              "editable": e.owner_id == user.id or (user.role == "admin" and e.shared)}
             for e in db.scalars(mine)]
    for leave in db.scalars(select(Leave).where(Leave.status == "approved", Leave.start < end, Leave.end >= start)):
        # 휴가 종류와 사유는 일정에 드러내지 않는다.
        found.append(auto(f"{leave.employee.name} 휴가", leave.start, leave.end, "leave"))
    if user.role in ("admin", "scm"):
        for work in db.scalars(select(WorkOrder).where(WorkOrder.status == "planned", WorkOrder.planned_on >= start,
                                                       WorkOrder.planned_on < end)):
            found.append(auto(f"{work.product.name} {work.qty}개 생산", work.planned_on, work.planned_on, "production"))
    month = date(start.year, start.month, 1)
    while month < end:
        payday = month.replace(day=25)
        payday -= timedelta(max(0, payday.weekday() - 4))  # 주말이면 금요일로
        if start <= payday < end:
            found.append(auto("급여 지급일", payday, payday, "pay"))
        month = (month + timedelta(32)).replace(day=1)
    return sorted(found, key=lambda e: (e["start"], e["time"], e["title"]))


@router.get("")
def month_events(month: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"), db: Session = Depends(get_db),
                 user: User = Depends(current_user)):
    return between(db, user, *month_range(month))


@router.post("", status_code=201)
def create(body: EventIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if body.end < body.start or (body.end - body.start).days > 60:
        raise HTTPException(422, "종료일은 시작일 이후 60일 안이어야 합니다.")
    db.add(Event(owner_id=user.id, **body.model_dump()))
    db.commit()
    return {"ok": True}


@router.delete("/{event_id}", status_code=204)
def remove(event_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    event = get_or_404(db, Event, event_id)
    if event.owner_id != user.id and not (user.role == "admin" and event.shared):
        raise HTTPException(404, "대상을 찾을 수 없습니다.")
    db.delete(event)
    db.commit()
