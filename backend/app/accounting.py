"""복식부기 전표와 재무제표. 부가세와 감가상각은 다루지 않는 데모다."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .common import month_range
from .db import get_db
from .models import BomLine, ClosedMonth, Item, Journal, JournalLine, Order, Payslip, User
from .security import require

router = APIRouter(prefix="/api/accounting")
ROLES = ("admin", "acct")
MONTH = r"^\d{4}-(0[1-9]|1[0-2])$"

CASH, AR, STOCK, AP, WITHHOLD, CAPITAL = "101", "108", "146", "251", "254", "331"
SALES, COGS, SALARY, ADJUST = "401", "451", "801", "931"
ACCOUNTS = {
    CASH: ("현금및예금", "asset"), AR: ("외상매출금", "asset"), STOCK: ("재고자산", "asset"),
    AP: ("외상매입금", "liability"), WITHHOLD: ("예수금", "liability"),
    CAPITAL: ("자본금", "equity"),
    SALES: ("제품매출", "revenue"),
    COGS: ("매출원가", "expense"), SALARY: ("급여", "expense"), "811": ("복리후생비", "expense"),
    "812": ("여비교통비", "expense"), "815": ("수도광열비", "expense"), "819": ("임차료", "expense"),
    "830": ("소모품비", "expense"), "833": ("광고선전비", "expense"), ADJUST: ("재고조정손익", "expense"),
}
# 수기 전표로 처리할 수 있는 계정. 나머지는 업무 처리에서 자동으로만 생긴다.
MANUAL = (WITHHOLD, "811", "812", "815", "819", "830", "833")


class ExpenseIn(BaseModel):
    day: date
    account: str
    amount: int = Field(gt=0, le=1_000_000_000)
    memo: str = Field(min_length=2, max_length=100)


def post(db: Session, day: date, memo: str, lines: list[tuple[str, int, int]], by: str, source: str | None = None):
    """(계정, 차변, 대변) 목록을 전표로 남긴다. commit은 호출한 쪽에서 업무 처리와 함께 한다."""
    lines = [l for l in lines if l[1] or l[2]]
    if not lines:
        return
    if sum(l[1] for l in lines) != sum(l[2] for l in lines):
        raise ValueError("차변과 대변이 맞지 않습니다.")
    month = f"{day:%Y-%m}"
    if db.get(ClosedMonth, month):
        db.rollback()
        raise HTTPException(409, f"{month}은 마감된 달이라 전표를 쓸 수 없습니다.")
    db.add(Journal(day=day, memo=memo, source=source, created_by=by,
                   lines=[JournalLine(account=a, debit=d, credit=c) for a, d, c in lines]))


def unit_cost(db: Session, item: Item) -> int:
    """표준원가: 자재는 기준 매입가, 완제품은 BOM 자재비."""
    if item.kind == "material":
        return item.price
    return sum(b.qty * b.material.price for b in db.scalars(select(BomLine).where(BomLine.product_id == item.id)))


def post_shipment(db: Session, order: Order, day: date, by: str):
    """입고·출고 시점의 전표."""
    if order.kind == "sale":
        cost = sum(l.qty * unit_cost(db, l.item) for l in order.lines)
        post(db, day, f"매출 {order.partner.name} #{order.id}",
             [(AR, order.total, 0), (SALES, 0, order.total), (COGS, cost, 0), (STOCK, 0, cost)],
             by, f"order:{order.id}:done")
    else:
        post(db, day, f"매입 {order.partner.name} #{order.id}",
             [(STOCK, order.total, 0), (AP, 0, order.total)], by, f"order:{order.id}:done")


def post_payment(db: Session, order: Order, day: date, by: str):
    debit, credit = (CASH, AR) if order.kind == "sale" else (AP, CASH)
    memo = f"{'수금' if order.kind == 'sale' else '대금 지급'} {order.partner.name} #{order.id}"
    post(db, day, memo, [(debit, order.total, 0), (credit, 0, order.total)], by, f"order:{order.id}:paid")


def post_payroll(db: Session, month: str, slips: list[Payslip], by: str):
    gross = sum(p.base + p.overtime_pay - p.unpaid_deduction for p in slips)
    net = sum(p.net for p in slips)
    day = min(date.today(), month_range(month)[1] - timedelta(1))
    post(db, day, f"{month} 급여", [(SALARY, gross, 0), (WITHHOLD, 0, gross - net), (CASH, 0, net)],
         by, f"payroll:{month}")


def balances(db: Session, start: date = date.min, end: date = date.max) -> dict[str, int]:
    """계정별 (차변 - 대변). 기간은 [start, end)."""
    query = (select(JournalLine.account, func.sum(JournalLine.debit) - func.sum(JournalLine.credit))
             .join(Journal).where(Journal.day >= start, Journal.day < end).group_by(JournalLine.account))
    return dict(db.execute(query).all())


def rows_of(totals: dict[str, int], kind: str, sign: int) -> list[dict]:
    return [{"code": c, "name": n, "amount": sign * totals[c]}
            for c, (n, k) in ACCOUNTS.items() if k == kind and totals.get(c)]


def statements(db: Session, month: str) -> dict:
    start, end = month_range(month)
    period, total = balances(db, start, end), balances(db, end=end)
    revenue, expenses = rows_of(period, "revenue", -1), rows_of(period, "expense", 1)
    assets, liabilities = rows_of(total, "asset", 1), rows_of(total, "liability", -1)
    equity = rows_of(total, "equity", -1)
    retained = -sum(v for c, v in total.items() if ACCOUNTS[c][1] in ("revenue", "expense"))
    equity.append({"code": "-", "name": "이익잉여금(누적 손익)", "amount": retained})
    return {"month": month, "revenue": revenue, "expenses": expenses,
            "net_income": sum(r["amount"] for r in revenue) - sum(r["amount"] for r in expenses),
            "assets": assets, "liabilities": liabilities, "equity": equity,
            "closed": db.get(ClosedMonth, month) is not None}


@router.get("/statements")
def get_statements(month: str = Query(pattern=MONTH), db: Session = Depends(get_db),
                   _: User = Depends(require(*ROLES))):
    return statements(db, month)


@router.get("/journals")
def journals(month: str = Query(pattern=MONTH), db: Session = Depends(get_db), _: User = Depends(require(*ROLES))):
    start, end = month_range(month)
    query = select(Journal).where(Journal.day >= start, Journal.day < end).order_by(Journal.day.desc(), Journal.id.desc())
    rows = db.scalars(query).all()
    cancelled = set(db.scalars(select(Journal.source).where(Journal.source.in_([f"reverse:{j.id}" for j in rows]))))
    return [{"id": j.id, "day": j.day, "memo": j.memo, "auto": j.source is not None, "by": j.created_by,
             "reversed": f"reverse:{j.id}" in cancelled,
             "lines": [{"account": ACCOUNTS[l.account][0], "debit": l.debit, "credit": l.credit} for l in j.lines]}
            for j in rows]


@router.get("/accounts")
def accounts(_: User = Depends(require(*ROLES))):
    return [{"code": c, "name": ACCOUNTS[c][0]} for c in MANUAL]


@router.post("/expenses", status_code=201)
def add_expense(body: ExpenseIn, db: Session = Depends(get_db), user: User = Depends(require(*ROLES))):
    if body.account not in MANUAL:
        raise HTTPException(422, "수기로 쓸 수 없는 계정입니다.")
    if body.day > date.today():
        raise HTTPException(422, "미래 날짜의 전표는 쓸 수 없습니다.")
    post(db, body.day, body.memo, [(body.account, body.amount, 0), (CASH, 0, body.amount)], user.name)
    db.commit()
    return {"ok": True}


@router.post("/journals/{journal_id}/reverse", status_code=201)
def reverse(journal_id: int, db: Session = Depends(get_db), user: User = Depends(require(*ROLES))):
    original = db.get(Journal, journal_id)
    if not original or original.source:
        raise HTTPException(409, "수기 전표만 취소할 수 있습니다. 자동 전표는 업무 화면에서 처리합니다.")
    post(db, date.today(), f"취소: {original.memo}", [(l.account, l.credit, l.debit) for l in original.lines],
         user.name, f"reverse:{original.id}")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "이미 취소한 전표입니다.")
    return {"ok": True}


@router.post("/close")
def close_month(month: str = Query(pattern=MONTH), db: Session = Depends(get_db),
                user: User = Depends(require("admin"))):
    if month >= f"{date.today():%Y-%m}":
        raise HTTPException(422, "지난 달만 마감할 수 있습니다.")
    db.add(ClosedMonth(month=month, closed_by=user.name))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "이미 마감한 달입니다.")
    return {"ok": True}
