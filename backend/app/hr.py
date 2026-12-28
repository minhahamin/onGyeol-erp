"""근태·휴가·급여. 공제율은 데모용 간이 계산이며 실제 급여에 쓸 수 없다."""
from datetime import date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .accounting import post_payroll
from .common import claim, get_or_404, month_range
from .db import get_db
from .models import Attendance, Employee, Leave, Payslip, User
from .security import current_user, require

router = APIRouter(prefix="/api")

HR = ("admin", "hr")
MONTH = r"^\d{4}-(0[1-9]|1[0-2])$"
WORK_HOURS = 209  # 월 소정근로시간
RATES = {"pension": 0.0475, "health": 0.03595, "care_of_health": 0.1314, "employment": 0.009, "tax": 0.03}


class LeaveIn(BaseModel):
    start: date
    end: date
    kind: Literal["annual", "unpaid"]
    reason: str = Field(min_length=2, max_length=100)


def me(db: Session, user: User) -> Employee:
    employee = db.scalar(select(Employee).where(Employee.user_id == user.id))
    if not employee:
        raise HTTPException(404, "직원 정보가 없는 계정입니다.")
    return employee


def overtime_hours(rows: list[Attendance]) -> float:
    """하루 체류 9시간(근무 8 + 휴게 1)을 넘긴 시간의 합."""
    minutes = sum(max(0, (r.clock_out - r.clock_in).total_seconds() / 60 - 540) for r in rows if r.clock_out)
    return round(minutes / 60, 1)


def weekdays(start: date, end: date) -> int:
    return sum((start + timedelta(n)).weekday() < 5 for n in range((end - start).days + 1))


def used_leave(db: Session, employee_id: int, year: int) -> int:
    query = select(func.coalesce(func.sum(Leave.days), 0)).where(
        Leave.employee_id == employee_id, Leave.kind == "annual", Leave.status == "approved",
        Leave.start >= date(year, 1, 1), Leave.start <= date(year, 12, 31))
    return db.scalar(query)


def calculate(db: Session, employee: Employee, month: str) -> Payslip:
    start, end = month_range(month)
    rows = list(db.scalars(select(Attendance).where(
        Attendance.employee_id == employee.id, Attendance.day >= start, Attendance.day < end)))
    unpaid_days = db.scalar(select(func.coalesce(func.sum(Leave.days), 0)).where(
        Leave.employee_id == employee.id, Leave.kind == "unpaid", Leave.status == "approved",
        Leave.start >= start, Leave.start < end))
    hourly = employee.base_salary / WORK_HOURS
    hours = overtime_hours(rows)
    overtime = round(hourly * 1.5 * hours, -1)
    unpaid = round(hourly * 8 * unpaid_days, -1)
    gross = employee.base_salary + overtime - unpaid
    pension, health = round(gross * RATES["pension"], -1), round(gross * RATES["health"], -1)
    care = round(health * RATES["care_of_health"], -1)
    employment, tax = round(gross * RATES["employment"], -1), round(gross * RATES["tax"], -1)
    return Payslip(employee_id=employee.id, month=month, base=employee.base_salary, overtime_hours=hours,
                   overtime_pay=int(overtime), unpaid_deduction=int(unpaid), pension=int(pension),
                   health=int(health), care=int(care), employment=int(employment), tax=int(tax),
                   net=int(gross - pension - health - care - employment - tax))


def payslip_out(p: Payslip) -> dict:
    fields = ("id", "month", "base", "overtime_hours", "overtime_pay", "unpaid_deduction", "pension",
              "health", "care", "employment", "tax", "net", "confirmed")
    return {**{f: getattr(p, f) for f in fields}, "name": p.employee.name, "team": p.employee.team}


def leave_out(l: Leave) -> dict:
    return {"id": l.id, "name": l.employee.name, "team": l.employee.team, "start": l.start, "end": l.end,
            "days": l.days, "kind": l.kind, "reason": l.reason, "status": l.status}


@router.get("/me/hr")
def my_hr(db: Session = Depends(get_db), user: User = Depends(current_user)):
    employee = me(db, user)
    today = date.today()
    record = db.scalar(select(Attendance).where(Attendance.employee_id == employee.id, Attendance.day == today))
    leaves = db.scalars(select(Leave).where(Leave.employee_id == employee.id).order_by(Leave.start.desc()))
    slips = db.scalars(select(Payslip).where(Payslip.employee_id == employee.id, Payslip.confirmed)
                       .order_by(Payslip.month.desc()))
    return {"name": employee.name, "team": employee.team, "position": employee.position,
            "leave_total": employee.annual_leave, "leave_used": used_leave(db, employee.id, today.year),
            "clock_in": record.clock_in if record else None, "clock_out": record.clock_out if record else None,
            "leaves": [leave_out(l) for l in leaves], "payslips": [payslip_out(p) for p in slips]}


@router.post("/me/clock")
def clock(db: Session = Depends(get_db), user: User = Depends(current_user)):
    employee = me(db, user)
    now = datetime.now().replace(microsecond=0)
    record = db.scalar(select(Attendance).where(Attendance.employee_id == employee.id,
                                                Attendance.day == now.date()))
    if not record:
        db.add(Attendance(employee_id=employee.id, day=now.date(), clock_in=now))
    else:
        claim(db, Attendance, record.id, Attendance.clock_out.is_(None), clock_out=now)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "이미 출근 처리됐습니다.")
    return {"ok": True}


@router.post("/me/leaves", status_code=201)
def request_leave(body: LeaveIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    employee = me(db, user)
    if body.end < body.start or body.start.year != body.end.year:
        raise HTTPException(422, "기간은 같은 해 안에서 시작일 이후로 끝나야 합니다.")
    days = weekdays(body.start, body.end)
    if not days:
        raise HTTPException(422, "평일이 포함된 기간을 골라 주세요.")
    overlap = db.scalar(select(Leave.id).where(Leave.employee_id == employee.id, Leave.status != "rejected",
                                               Leave.start <= body.end, Leave.end >= body.start))
    if overlap:
        raise HTTPException(409, "이미 신청한 기간과 겹칩니다.")
    pending = db.scalar(select(func.coalesce(func.sum(Leave.days), 0)).where(
        Leave.employee_id == employee.id, Leave.kind == "annual", Leave.status == "pending",
        Leave.start >= date(body.start.year, 1, 1), Leave.start <= date(body.start.year, 12, 31)))
    if body.kind == "annual" and used_leave(db, employee.id, body.start.year) + pending + days > employee.annual_leave:
        raise HTTPException(409, "남은 연차가 부족합니다.")
    db.add(Leave(employee_id=employee.id, days=days, **body.model_dump()))
    db.commit()
    return {"days": days}


@router.get("/employees")
def employees(db: Session = Depends(get_db), _: User = Depends(require(*HR))):
    today = date.today()
    start, end = month_range(f"{today:%Y-%m}")
    result = []
    for e in db.scalars(select(Employee).order_by(Employee.team, Employee.name)):
        rows = list(db.scalars(select(Attendance).where(
            Attendance.employee_id == e.id, Attendance.day >= start, Attendance.day < end)))
        record = next((r for r in rows if r.day == today), None)
        result.append({"id": e.id, "name": e.name, "team": e.team, "position": e.position,
                       "joined_on": e.joined_on, "base_salary": e.base_salary,
                       "leave_left": e.annual_leave - used_leave(db, e.id, today.year),
                       "overtime": overtime_hours(rows),
                       "today": "퇴근" if record and record.clock_out else "근무 중" if record else "-"})
    return result


@router.get("/leaves")
def leaves(db: Session = Depends(get_db), _: User = Depends(require(*HR))):
    query = select(Leave).order_by((Leave.status == "pending").desc(), Leave.start.desc()).limit(100)
    return [leave_out(l) for l in db.scalars(query)]


@router.post("/leaves/{leave_id}/{action}")
def decide_leave(leave_id: int, action: Literal["approve", "reject"], db: Session = Depends(get_db),
                 user: User = Depends(require(*HR))):
    leave = get_or_404(db, Leave, leave_id)
    if leave.employee.user_id == user.id:
        raise HTTPException(403, "본인의 휴가는 직접 결재할 수 없습니다.")
    claim(db, Leave, leave.id, Leave.status == "pending",
          status="approved" if action == "approve" else "rejected")
    db.commit()
    return {"ok": True}


@router.get("/payroll")
def payroll(month: str = Query(pattern=MONTH), db: Session = Depends(get_db), _: User = Depends(require(*HR))):
    query = select(Payslip).join(Employee).where(Payslip.month == month).order_by(Employee.team, Employee.name)
    return [payslip_out(p) for p in db.scalars(query)]


@router.post("/payroll/{action}")
def run_payroll(action: Literal["calculate", "confirm"], month: str = Query(pattern=MONTH),
                db: Session = Depends(get_db), user: User = Depends(require(*HR))):
    if month > f"{date.today():%Y-%m}":
        raise HTTPException(422, "아직 오지 않은 달은 계산할 수 없습니다.")
    confirmed = db.scalar(select(Payslip.id).where(Payslip.month == month, Payslip.confirmed).limit(1))
    if confirmed:
        raise HTTPException(409, "확정된 급여는 다시 계산하거나 확정할 수 없습니다.")
    if action == "calculate":
        db.execute(delete(Payslip).where(Payslip.month == month))
        joined_before = month_range(month)[1]
        for employee in db.scalars(select(Employee).where(Employee.joined_on < joined_before)):
            db.add(calculate(db, employee, month))
    else:
        if not db.execute(update(Payslip).where(Payslip.month == month).values(confirmed=True)).rowcount:
            raise HTTPException(409, "먼저 급여를 계산해 주세요.")
        post_payroll(db, month, list(db.scalars(select(Payslip).where(Payslip.month == month))), user.name)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "다른 요청이 처리 중입니다. 다시 시도해 주세요.")
    return payroll(month, db, user)
