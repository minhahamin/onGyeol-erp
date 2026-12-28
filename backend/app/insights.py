"""발주 추천과 이상 징후. LLM이 아니라 재고 이력으로 계산하는 규칙·통계 방식이다."""
import math
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .common import month_range, shift_month
from .models import Attendance, BomLine, Employee, Item, Order, OrderLine, Payslip, StockMove

WINDOW_DAYS = 90
COVER_DAYS = 30  # 입고 후 이만큼 버틸 수량을 추천한다.


def reorder(db: Session) -> list[dict]:
    since = datetime.now() - timedelta(days=WINDOW_DAYS)
    used = dict(db.execute(select(StockMove.item_id, -func.sum(StockMove.qty))
                           .where(StockMove.reason == "consume", StockMove.at >= since)
                           .group_by(StockMove.item_id)).all())
    incoming = dict(db.execute(select(OrderLine.item_id, func.sum(OrderLine.qty)).join(Order)
                               .where(Order.kind == "purchase", Order.status.in_(("pending", "ordered")))
                               .group_by(OrderLine.item_id)).all())
    # 미출고 수주 중 완제품 재고로 못 채우는 만큼을 BOM으로 풀어 자재 필요량을 구한다.
    open_sales = db.execute(select(OrderLine.item_id, func.sum(OrderLine.qty)).join(Order)
                            .where(Order.kind == "sale", Order.status == "ordered")
                            .group_by(OrderLine.item_id)).all()
    required: dict[int, int] = defaultdict(int)
    for product_id, qty in open_sales:
        short = qty - db.get(Item, product_id).stock
        if short > 0:
            for line in db.scalars(select(BomLine).where(BomLine.product_id == product_id)):
                required[line.material_id] += line.qty * short

    result = []
    for item in db.scalars(select(Item).where(Item.kind == "material", Item.active).order_by(Item.code)):
        daily = used.get(item.id, 0) / WINDOW_DAYS
        available = item.stock + incoming.get(item.id, 0) - required[item.id]
        point = math.ceil(daily * item.lead_days + item.safety_stock)
        if available >= point:
            continue
        need = daily * (item.lead_days + COVER_DAYS) + item.safety_stock - available
        qty = math.ceil(need / item.moq) * item.moq
        days_left = int(item.stock / daily) if daily else None
        result.append({
            "item_id": item.id, "name": item.name, "unit": item.unit, "supplier_id": item.supplier_id,
            "supplier": item.supplier.name if item.supplier else None, "stock": item.stock,
            "incoming": incoming.get(item.id, 0), "required": required[item.id], "daily": round(daily, 1),
            "point": point, "days_left": days_left, "qty": qty, "amount": qty * item.price,
            "urgent": days_left is not None and days_left <= item.lead_days,
            "why": f"가용 {available:,}{item.unit}(재고 {item.stock:,} + 입고 예정 {incoming.get(item.id, 0):,}"
                   f" − 수주 필요 {required[item.id]:,})이 재주문점 {point:,}보다 적습니다. "
                   f"하루 평균 {daily:.1f}{item.unit} 사용, 납기 {item.lead_days}일.",
        })
    return sorted(result, key=lambda r: (not r["urgent"], r["days_left"] if r["days_left"] is not None else 9999))


def anomalies(db: Session, role: str) -> list[dict]:
    found = []
    recent = date.today() - timedelta(days=30)
    if role in ("admin", "scm", "sales"):
        kinds = {"admin": ("sale", "purchase"), "scm": ("purchase",), "sales": ("sale",)}[role]
        lines = db.execute(select(OrderLine, Order).join(Order).where(
            Order.kind.in_(kinds), Order.status != "cancelled")).all()
        history = defaultdict(list)
        for line, order in lines:
            key = ("price", line.item_id) if order.kind == "purchase" else ("qty", line.item_id)
            history[key].append((line, order))
        for key, rows in history.items():
            for line, order in rows:
                others = [l for l, o in rows if o.id != order.id]
                if order.ordered_on < recent or len(others) < 3:
                    continue
                field = "price" if key[0] == "price" else "qty"
                average = sum(getattr(l, field) for l in others) / len(others)
                ratio = getattr(line, field) / average
                if field == "price" and ratio > 1.15:
                    found.append({"level": "warn", "title": "매입 단가 급등",
                                  "text": f"발주 #{order.id} {line.item.name} 단가 {line.price:,}원 (평균보다 {ratio - 1:.0%} 높음)"})
                elif field == "qty" and ratio > 3:
                    found.append({"level": "info", "title": "평소보다 큰 수주",
                                  "text": f"수주 #{order.id} {order.partner.name} {line.item.name} {line.qty:,}{line.item.unit} (이 품목 평균 수주의 {ratio:.1f}배)"})
    if role in ("admin", "hr"):
        from .hr import overtime_hours  # 순환 import 방지
        month = f"{date.today():%Y-%m}"
        start, end = month_range(month)
        for e in db.scalars(select(Employee)):
            hours = overtime_hours(list(db.scalars(select(Attendance).where(
                Attendance.employee_id == e.id, Attendance.day >= start, Attendance.day < end))))
            if hours >= 30:
                found.append({"level": "warn", "title": "연장근로 많음", "text": f"{e.name}({e.team}) 이번 달 {hours}시간"})
        previous = {p.employee_id: p.net for p in db.scalars(select(Payslip).where(
            Payslip.month == shift_month(month, -2)))}
        for p in db.scalars(select(Payslip).where(Payslip.month == shift_month(month, -1))):
            before = previous.get(p.employee_id)
            if before and abs(p.net / before - 1) > 0.15:
                found.append({"level": "info", "title": "급여 변동 큼",
                              "text": f"{p.employee.name} {p.month} 실수령액이 전월 대비 {p.net / before - 1:+.0%}"})
    return found
