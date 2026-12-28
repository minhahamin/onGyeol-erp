from datetime import date

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from .models import Item, StockMove


def get_or_404(db: Session, model, ident: int):
    obj = db.get(model, ident)
    if not obj:
        raise HTTPException(404, "대상을 찾을 수 없습니다.")
    return obj


def move_stock(db: Session, item: Item, qty: int, reason: str, ref: str = "", at=None) -> None:
    """재고를 바꾸는 유일한 통로. 조건부 UPDATE라 동시에 출고해도 음수가 되지 않는다."""
    changed = db.execute(
        update(Item).where(Item.id == item.id, Item.stock + qty >= 0).values(stock=Item.stock + qty)
    ).rowcount
    if not changed:
        db.rollback()
        raise HTTPException(409, f"'{item.name}' 재고가 부족합니다(필요 {-qty:,}{item.unit}).")
    extra = {"at": at} if at else {}
    db.add(StockMove(item_id=item.id, qty=qty, reason=reason, ref=ref, **extra))


def claim(db: Session, model, ident: int, expected, **values) -> None:
    """상태가 expected일 때만 바꾼다. 두 번 눌러도 한 번만 처리된다."""
    changed = db.execute(update(model).where(model.id == ident, expected).values(**values)).rowcount
    if not changed:
        db.rollback()
        raise HTTPException(409, "이미 처리됐거나 지금 상태에서는 할 수 없습니다.")


def month_range(month: str) -> tuple[date, date]:
    """'YYYY-MM' -> [시작일, 다음 달 시작일)"""
    year, number = map(int, month.split("-"))
    return date(year, number, 1), date(year + number // 12, number % 12 + 1, 1)


def shift_month(month: str, delta: int) -> str:
    year, number = map(int, month.split("-"))
    index = year * 12 + number - 1 + delta
    return f"{index // 12}-{index % 12 + 1:02d}"
