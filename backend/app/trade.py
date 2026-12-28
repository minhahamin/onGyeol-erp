"""수주·발주·생산·재고."""
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .accounting import ADJUST, STOCK, post, post_payment, post_shipment, unit_cost
from .common import claim, get_or_404, move_stock
from .db import get_db
from .models import BomLine, Item, Order, OrderLine, Partner, StockMove, User, WorkOrder
from .security import require

router = APIRouter(prefix="/api")

APPROVAL_LIMIT = 1_000_000  # 이 금액 이상의 발주는 관리자 승인이 필요하다.
SALES = ("admin", "sales")
SCM = ("admin", "scm")
TRADE = ("admin", "sales", "scm")


class LineIn(BaseModel):
    item_id: int
    qty: int = Field(gt=0, le=100_000)


class OrderIn(BaseModel):
    partner_id: int
    lines: list[LineIn] = Field(min_length=1, max_length=20)


class WorkIn(BaseModel):
    product_id: int
    qty: int = Field(gt=0, le=10_000)


class AdjustIn(BaseModel):
    qty: int = Field(ge=-100_000, le=100_000)
    note: str = Field(min_length=2, max_length=100)


def require_kind(kind: str, user: User):
    if user.role not in (SALES if kind == "sale" else SCM):
        raise HTTPException(403, "권한이 없습니다.")


def order_out(o: Order) -> dict:
    return {"id": o.id, "kind": o.kind, "partner": o.partner.name, "status": o.status,
            "ordered_on": o.ordered_on, "done_on": o.done_on, "paid_on": o.paid_on, "total": o.total,
            "lines": [{"item": l.item.name, "unit": l.item.unit, "qty": l.qty, "price": l.price} for l in o.lines]}


def item_out(i: Item) -> dict:
    return {"id": i.id, "code": i.code, "name": i.name, "kind": i.kind, "unit": i.unit, "price": i.price,
            "stock": i.stock, "safety_stock": i.safety_stock, "supplier_id": i.supplier_id,
            "supplier": i.supplier.name if i.supplier else None, "lead_days": i.lead_days, "moq": i.moq, "active": i.active}


@router.get("/items")
def items(db: Session = Depends(get_db), _: User = Depends(require(*TRADE))):
    return [item_out(i) for i in db.scalars(select(Item).order_by(Item.kind.desc(), Item.code))]


@router.get("/partners")
def partners(db: Session = Depends(get_db), _: User = Depends(require(*TRADE))):
    return [{"id": p.id, "name": p.name, "kind": p.kind, "contact": p.contact, "phone": p.phone, "memo": p.memo,
             "active": p.active} for p in db.scalars(select(Partner).order_by(Partner.name))]


@router.get("/orders")
def orders(kind: Literal["sale", "purchase"], db: Session = Depends(get_db), user: User = Depends(require(*TRADE))):
    require_kind(kind, user)
    query = select(Order).where(Order.kind == kind).order_by(Order.ordered_on.desc(), Order.id.desc()).limit(200)
    return [order_out(o) for o in db.scalars(query)]


@router.post("/orders/{kind}", status_code=201)
def create_order(kind: Literal["sale", "purchase"], body: OrderIn, db: Session = Depends(get_db),
                 user: User = Depends(require(*TRADE))):
    require_kind(kind, user)
    partner = get_or_404(db, Partner, body.partner_id)
    if partner.kind != ("customer" if kind == "sale" else "supplier"):
        raise HTTPException(422, "거래처 구분이 맞지 않습니다.")
    if not partner.active:
        raise HTTPException(422, "거래 중지된 거래처입니다.")
    lines = []
    for line in body.lines:
        item = get_or_404(db, Item, line.item_id)
        if item.kind != ("product" if kind == "sale" else "material"):
            raise HTTPException(422, "수주는 완제품, 발주는 자재만 담을 수 있습니다.")
        if not item.active:
            raise HTTPException(422, f"사용 중지된 품목입니다: {item.name}")
        # 단가는 화면이 아니라 서버의 품목 정보로 정한다.
        lines.append(OrderLine(item_id=item.id, qty=line.qty, price=item.price))
    total = sum(l.qty * l.price for l in lines)
    needs_approval = kind == "purchase" and total >= APPROVAL_LIMIT and user.role != "admin"
    order = Order(kind=kind, partner_id=partner.id, status="pending" if needs_approval else "ordered",
                  ordered_on=date.today(), total=total, created_by=user.id, lines=lines)
    db.add(order)
    db.commit()
    db.refresh(order)
    return order_out(order)


@router.post("/orders/{order_id}/{action}")
def act_on_order(order_id: int, action: Literal["approve", "cancel", "complete", "pay"],
                 db: Session = Depends(get_db), user: User = Depends(require(*TRADE))):
    order = get_or_404(db, Order, order_id)
    require_kind(order.kind, user)
    if action == "approve":
        if user.role != "admin":
            raise HTTPException(403, "승인은 관리자만 할 수 있습니다.")
        claim(db, Order, order.id, Order.status == "pending", status="ordered", approved_by=user.id)
    elif action == "cancel":
        claim(db, Order, order.id, Order.status.in_(("pending", "ordered")), status="cancelled")
    elif action == "complete":
        claim(db, Order, order.id, Order.status == "ordered", status="done", done_on=date.today())
        sign, reason = (-1, "sale") if order.kind == "sale" else (1, "purchase")
        for line in order.lines:  # 한 품목이라도 부족하면 전체가 되돌려진다.
            move_stock(db, line.item, sign * line.qty, reason, f"#{order.id}")
        post_shipment(db, order, date.today(), user.name)
    else:
        claim(db, Order, order.id, (Order.status == "done") & Order.paid_on.is_(None), paid_on=date.today())
        post_payment(db, order, date.today(), user.name)
    db.commit()
    db.refresh(order)
    return order_out(order)


def bom_of(db: Session, product_id: int) -> list[BomLine]:
    return list(db.scalars(select(BomLine).where(BomLine.product_id == product_id)))


def work_out(db: Session, w: WorkOrder) -> dict:
    needs = [{"name": b.material.name, "unit": b.material.unit, "need": b.qty * w.qty, "stock": b.material.stock}
             for b in bom_of(db, w.product_id)]
    return {"id": w.id, "product": w.product.name, "qty": w.qty, "status": w.status,
            "planned_on": w.planned_on, "done_on": w.done_on, "needs": needs}


@router.get("/works")
def works(db: Session = Depends(get_db), _: User = Depends(require(*SCM))):
    query = select(WorkOrder).order_by(WorkOrder.id.desc()).limit(100)
    return [work_out(db, w) for w in db.scalars(query)]


@router.get("/boms")
def boms(db: Session = Depends(get_db), _: User = Depends(require(*SCM))):
    products = db.scalars(select(Item).where(Item.kind == "product", Item.active).order_by(Item.code))
    result = []
    for p in products:
        lines = bom_of(db, p.id)
        result.append({"id": p.id, "name": p.name, "price": p.price,
                       "material_cost": sum(b.qty * b.material.price for b in lines),
                       "lines": [{"material_id": b.material_id, "name": b.material.name, "qty": b.qty, "unit": b.material.unit} for b in lines]})
    return result


@router.post("/works", status_code=201)
def create_work(body: WorkIn, db: Session = Depends(get_db), _: User = Depends(require(*SCM))):
    product = get_or_404(db, Item, body.product_id)
    if product.kind != "product" or not product.active or not bom_of(db, product.id):
        raise HTTPException(422, "BOM이 등록된 완제품만 생산할 수 있습니다.")
    work = WorkOrder(product_id=product.id, qty=body.qty, status="planned", planned_on=date.today())
    db.add(work)
    db.commit()
    db.refresh(work)
    return work_out(db, work)


@router.post("/works/{work_id}/{action}")
def act_on_work(work_id: int, action: Literal["complete", "cancel"], db: Session = Depends(get_db),
                _: User = Depends(require(*SCM))):
    work = get_or_404(db, WorkOrder, work_id)
    if action == "cancel":
        claim(db, WorkOrder, work.id, WorkOrder.status == "planned", status="cancelled")
    else:
        claim(db, WorkOrder, work.id, WorkOrder.status == "planned", status="done", done_on=date.today())
        ref = f"W{work.id}"
        for line in bom_of(db, work.product_id):
            move_stock(db, line.material, -line.qty * work.qty, "consume", ref)
        move_stock(db, work.product, work.qty, "produce", ref)
    db.commit()
    db.refresh(work)
    return work_out(db, work)


@router.get("/moves")
def moves(item_id: int | None = None, db: Session = Depends(get_db), _: User = Depends(require(*TRADE))):
    query = select(StockMove).order_by(StockMove.at.desc(), StockMove.id.desc()).limit(100)
    if item_id:
        query = query.where(StockMove.item_id == item_id)
    return [{"id": m.id, "item": m.item.name, "unit": m.item.unit, "qty": m.qty, "reason": m.reason,
             "ref": m.ref, "at": m.at} for m in db.scalars(query)]


@router.post("/items/{item_id}/adjust")
def adjust(item_id: int, body: AdjustIn, db: Session = Depends(get_db), user: User = Depends(require(*SCM))):
    item = get_or_404(db, Item, item_id)
    if not body.qty:
        raise HTTPException(422, "조정 수량을 입력해 주세요.")
    move_stock(db, item, body.qty, "adjust", f"{body.note} ({user.name})")
    value = abs(body.qty) * unit_cost(db, item)
    debit, credit = (STOCK, ADJUST) if body.qty > 0 else (ADJUST, STOCK)
    post(db, date.today(), f"재고 조정 {item.name}: {body.note}", [(debit, value, 0), (credit, 0, value)], user.name,
         f"adjust:{item.id}:{datetime.now().isoformat()}")
    db.commit()
    db.refresh(item)
    return item_out(item)
