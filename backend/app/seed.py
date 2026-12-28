"""가상의 가구 공방 '온결공방'의 6개월치 데모 데이터. 실행: python -m app.seed --reset"""
import random
import sys
from datetime import date, datetime, time, timedelta

from sqlalchemy import select

from .accounting import CAPITAL, CASH, STOCK, WITHHOLD, post, post_payment, post_payroll, post_shipment, unit_cost
from .common import month_range, shift_month
from .db import Base, SessionLocal, engine
from .models import (Attendance, BomLine, Employee, Event, Item, Journal, Leave, Order, OrderLine, Partner,
                     StockMove, User, WorkOrder)
from .security import hash_password

PASSWORD = "demo1234!"
ACCOUNTS = [("admin", "한서윤", "admin"), ("sales", "오지후", "sales"), ("scm", "문가람", "scm"),
            ("hr", "배수아", "hr"), ("staff", "류도현", "staff"),
            ("acct", "정다은", "acct")]
SUPPLIERS = ["다온목재", "세림철물", "푸른원단"]
CUSTOMERS = ["숲길캠핑", "별밤아웃도어", "한강레저", "바람상회", "산들마트", "노을스토어"]
# 코드, 이름, 단위, 기준 매입가, 안전재고, 납기, 최소 발주, 공급처, 목표 재고
MATERIALS = [
    ("M01", "원목 상판", "장", 18000, 40, 10, 20, "다온목재", 55),
    ("M02", "원목 다리", "개", 3500, 150, 10, 50, "다온목재", 620),
    ("M03", "접이식 경첩", "개", 900, 200, 5, 100, "세림철물", 260),
    ("M04", "나사 세트", "세트", 600, 200, 3, 100, "세림철물", 900),
    ("M05", "캔버스 원단", "m", 7000, 60, 14, 30, "푸른원단", 70),
    ("M06", "알루미늄 프레임", "개", 9500, 50, 12, 20, "세림철물", 180),
]
# 코드, 이름, 판매가, 재고, BOM(자재코드: 수량)
PRODUCTS = [
    ("P01", "캠핑 테이블", 139000, 34, {"M01": 1, "M02": 4, "M03": 2, "M04": 1}),
    ("P02", "접이식 의자", 69000, 62, {"M05": 1, "M06": 1, "M04": 1}),
    ("P03", "원목 선반", 119000, 18, {"M01": 2, "M02": 4, "M04": 1}),
    ("P04", "캠핑 벤치", 129000, 11, {"M01": 1, "M02": 4, "M05": 1, "M04": 2}),
]
# 이름, 계정, 부서, 직급, 월 기본급
EMPLOYEES = [
    ("한서윤", "admin", "경영", "대표", 6_000_000), ("오지후", "sales", "영업", "대리", 3_400_000),
    ("문가람", "scm", "구매생산", "과장", 4_100_000), ("배수아", "hr", "인사", "대리", 3_300_000),
    ("류도현", "staff", "구매생산", "사원", 2_800_000), ("임채원", None, "구매생산", "사원", 2_700_000),
    ("강태오", None, "구매생산", "주임", 3_000_000), ("윤나래", None, "영업", "사원", 2_900_000), ("정다은", "acct", "회계", "대리", 3_300_000),
]


def seed(db) -> None:
    rnd = random.Random(7)
    today = date.today()
    users = {u: User(username=u, name=n, role=r, password_hash=hash_password(PASSWORD)) for u, n, r in ACCOUNTS}
    db.add_all(users.values())
    partners = {n: Partner(name=n, kind="supplier") for n in SUPPLIERS}
    partners |= {n: Partner(name=n, kind="customer") for n in CUSTOMERS}
    contacts = ["김서준", "이하은", "박도윤", "최수빈", "정민재", "강지우", "조예린", "윤시우", "장하린"]
    for index, partner in enumerate(partners.values()):
        partner.contact, partner.phone = contacts[index], f"02-000-{1000 + index}"  # 가상의 연락처
    db.add_all(partners.values())
    db.flush()
    items = {}
    for code, name, unit, price, safety, lead, moq, supplier, stock in MATERIALS:
        items[code] = Item(code=code, name=name, kind="material", unit=unit, price=price, safety_stock=safety,
                           lead_days=lead, moq=moq, supplier_id=partners[supplier].id, stock=stock)
    for code, name, price, stock, _ in PRODUCTS:
        items[code] = Item(code=code, name=name, kind="product", unit="개", price=price, safety_stock=10, stock=stock)
    db.add_all(items.values())
    db.flush()
    for code, *_, bom in PRODUCTS:
        db.add_all(BomLine(product_id=items[code].id, material_id=items[m].id, qty=q) for m, q in bom.items())

    def order(kind, partner, lines, day, status="done", paid=True, by="sales"):
        rows = [OrderLine(item_id=items[c].id, qty=q, price=p or items[c].price) for c, q, p in lines]
        done = min(today, day + timedelta(3)) if status == "done" else None
        db.add(Order(kind=kind, partner_id=partners[partner].id, status=status, ordered_on=day, done_on=done,
                     paid_on=min(today, done + timedelta(14)) if done and paid else None,
                     total=sum(r.qty * r.price for r in rows), created_by=users[by].id, lines=rows))

    # 지난 180일의 매출: 뒤로 갈수록 조금씩 늘어난다.
    for offset in range(180, 3, -2):
        day = today - timedelta(offset)
        lines = [(c, rnd.randint(18, 40) + (180 - offset) // 12, 0) for c in rnd.sample(["P01", "P02", "P03", "P04"], rnd.randint(1, 2))]
        order("sale", rnd.choice(CUSTOMERS), lines, day, paid=offset > 25 or rnd.random() < 0.4)
    for offset in range(170, 10, -12):
        day = today - timedelta(offset)
        for code, _, _, price, *_, supplier, _ in MATERIALS:
            if rnd.random() < 0.6:
                order("purchase", supplier, [(code, rnd.randint(10, 18) * 30, 0)], day, by="scm", paid=offset > 30)
    # 눈에 띄는 사례: 오른 단가, 큰 수주, 출고 대기, 승인 대기
    order("purchase", "다온목재", [("M01", 40, 22500)], today - timedelta(6), by="scm", paid=False)
    order("sale", "숲길캠핑", [("P01", 160, 0)], today - timedelta(1), status="ordered")
    order("sale", "별밤아웃도어", [("P02", 12, 0), ("P04", 20, 0)], today, status="ordered")
    order("purchase", "푸른원단", [("M05", 150, 0)], today, status="pending", by="scm")

    for offset in range(90, 0, -3):  # 생산 실적 = 자재 사용 이력
        at = datetime.combine(today - timedelta(offset), time(15))
        code, qty = rnd.choice([p[0] for p in PRODUCTS]), rnd.randint(6, 14)
        bom = next(p[4] for p in PRODUCTS if p[0] == code)
        ref = f"past-{offset}"
        db.add_all(StockMove(item_id=items[m].id, qty=-n * qty, reason="consume", ref=ref, at=at) for m, n in bom.items())
        db.add(StockMove(item_id=items[code].id, qty=qty, reason="produce", ref=ref, at=at))
    db.add(WorkOrder(product_id=items["P01"].id, qty=20, status="planned", planned_on=today))
    db.flush()
    # 품목의 재고가 이력의 합과 같도록 기초 재고를 맞춘다.
    for item in items.values():
        moved = sum(m.qty for m in db.scalars(select(StockMove).where(StockMove.item_id == item.id)))
        db.add(StockMove(item_id=item.id, qty=item.stock - moved, reason="opening", at=datetime.combine(today - timedelta(181), time(9))))

    employees = []
    for name, account, team, position, salary in EMPLOYEES:
        employees.append(Employee(user_id=users[account].id if account else None, name=name, team=team,
                                  position=position, base_salary=salary,
                                  joined_on=today - timedelta(rnd.randint(300, 1500))))
    db.add_all(employees)
    db.flush()
    first = month_range(shift_month(f"{today:%Y-%m}", -2))[0]
    day = first
    while day < today:
        if day.weekday() < 5:
            for e in employees:
                start = datetime.combine(day, time(9)) - timedelta(minutes=rnd.randint(0, 15))
                extra = rnd.randint(90, 170) if e.name == "강태오" else rnd.choice([0, 0, 0, 30, 60])
                db.add(Attendance(employee_id=e.id, day=day, clock_in=start,
                                  clock_out=datetime.combine(day, time(18)) + timedelta(minutes=extra)))
        day += timedelta(1)
    monday = today + timedelta(days=7 - today.weekday())
    db.add(Leave(employee_id=employees[4].id, start=monday, end=monday + timedelta(1), days=2, kind="annual", reason="가족 여행"))
    db.add(Leave(employee_id=employees[7].id, start=monday + timedelta(4), end=monday + timedelta(4), days=1, kind="annual", reason="개인 일정"))
    events = [("주간 업무 회의", 0, "10:00", "meeting"), ("숲길캠핑 납품", 2, "14:00", "delivery"),
              ("월말 재고 실사", 3, "", "production"), ("신제품 시안 검토", 6, "15:00", "meeting"),
              ("별밤아웃도어 방문 상담", 9, "11:00", "etc"), ("주간 업무 회의", 7, "10:00", "meeting"),
              ("주간 업무 회의", -7, "10:00", "meeting"), ("한강레저 납품", -4, "13:00", "delivery"),
              ("안전 교육", -11, "16:00", "etc")]
    for title, offset, clock, category in events:
        when = today + timedelta(offset)
        db.add(Event(title=title, start=when, end=when, time=clock, category=category, owner_id=users["admin"].id))
    db.commit()

    from .hr import calculate
    this_month = f"{today:%Y-%m}"
    for delta in range(-5, 0):
        month = shift_month(this_month, delta)
        slips = [calculate(db, e, month) for e in employees]
        if delta >= -2:  # 근태 기록이 있는 최근 두 달만 명세서를 남긴다.
            for slip in slips:
                slip.confirmed = True
                db.add(slip)
        post_payroll(db, month, slips, "배수아")
    seed_books(db, today)
    db.commit()


def seed_books(db, today) -> None:
    """지난 거래를 전표로 옮기고, 현금·재고의 기초 잔액을 만든다."""
    for o in db.scalars(select(Order).where(Order.status == "done").order_by(Order.done_on, Order.id)):
        post_shipment(db, o, o.done_on, "자동")
        if o.paid_on:
            post_payment(db, o, o.paid_on, "자동")
    for delta in range(-5, 1):
        first = month_range(shift_month(f"{today:%Y-%m}", delta))[0]
        for account, memo, amount, day in (("819", "공방 임차료", 2_500_000, 5), ("815", "전기·수도 요금", 640_000, 12),
                                           ("833", "온라인 광고비", 900_000, 18)):
            when = first.replace(day=day)
            if when <= today:
                post(db, when, memo, [(account, amount, 0), (CASH, 0, amount)], "정다은")
    for delta in range(-5, 0):  # 급여에서 뗀 예수금은 다음 달 10일에 납부한다.
        month = shift_month(f"{today:%Y-%m}", delta)
        due = month_range(shift_month(month, 1))[0].replace(day=10)
        payroll = db.scalar(select(Journal).where(Journal.source == f"payroll:{month}"))
        if payroll and due <= today:
            amount = sum(l.credit for l in payroll.lines if l.account == WITHHOLD)
            post(db, due, f"{month} 원천세·4대보험 납부", [(WITHHOLD, amount, 0), (CASH, 0, amount)], "정다은")
    db.flush()
    # 장부의 재고자산이 현재 재고 x 표준원가와 같아지도록 기초 재고를 정한다.
    on_hand = sum(i.stock * unit_cost(db, i) for i in db.scalars(select(Item)))
    moved = sum(l.debit - l.credit for j in db.scalars(select(Journal)) for l in j.lines if l.account == STOCK)
    opening_stock, cash = on_hand - moved, 180_000_000
    post(db, today - timedelta(181), "기초 잔액",
         [(CASH, cash, 0), (STOCK, opening_stock, 0), (CAPITAL, 0, cash + opening_stock)], "자동", "opening")


def seed_if_empty() -> None:
    with SessionLocal() as db:
        if not db.scalar(select(User.id).limit(1)):
            seed(db)


if __name__ == "__main__":
    if "--reset" in sys.argv:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    seed_if_empty()
