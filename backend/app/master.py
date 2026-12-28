"""기준정보: 거래처, 품목, BOM. 거래 이력이 남도록 삭제하지 않고 사용을 중지한다."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .common import get_or_404
from .db import get_db
from .models import BomLine, Item, Partner, User
from .security import require
from .trade import item_out

router = APIRouter(prefix="/api")

# 거래처 구분별로 관리할 수 있는 역할
PARTNER_ROLES = {"customer": ("admin", "sales"), "supplier": ("admin", "scm")}
SCM = ("admin", "scm")


class PartnerIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=40)
    kind: Literal["customer", "supplier"]
    contact: str = Field(default="", max_length=30)
    phone: str = Field(default="", max_length=30)
    memo: str = Field(default="", max_length=100)
    active: bool = True


class ItemIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=40)
    kind: Literal["product", "material"]
    unit: str = Field(min_length=1, max_length=8)
    price: int = Field(ge=0, le=100_000_000)
    safety_stock: int = Field(default=0, ge=0, le=1_000_000)
    lead_days: int = Field(default=7, ge=0, le=365)
    moq: int = Field(default=1, ge=1, le=100_000)
    supplier_id: int | None = None
    active: bool = True


class BomIn(BaseModel):
    class Line(BaseModel):
        material_id: int
        qty: int = Field(gt=0, le=10_000)

    lines: list[Line] = Field(max_length=30)


def save(db: Session, message: str):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, message)


def check_partner_role(user: User, kind: str):
    if user.role not in PARTNER_ROLES[kind]:
        raise HTTPException(403, "이 구분의 거래처를 관리할 권한이 없습니다.")


@router.post("/partners", status_code=201)
def add_partner(body: PartnerIn, db: Session = Depends(get_db), user: User = Depends(require("admin", "sales", "scm"))):
    check_partner_role(user, body.kind)
    partner = Partner(**body.model_dump())
    db.add(partner)
    save(db, "같은 이름의 거래처가 있습니다.")
    return {"id": partner.id}


@router.put("/partners/{partner_id}")
def edit_partner(partner_id: int, body: PartnerIn, db: Session = Depends(get_db),
                 user: User = Depends(require("admin", "sales", "scm"))):
    partner = get_or_404(db, Partner, partner_id)
    check_partner_role(user, partner.kind)
    if body.kind != partner.kind:
        raise HTTPException(422, "거래처 구분은 바꿀 수 없습니다.")
    for key, value in body.model_dump().items():
        setattr(partner, key, value)
    save(db, "같은 이름의 거래처가 있습니다.")
    return {"id": partner.id}


def check_supplier(db: Session, body: ItemIn):
    if body.kind == "product":
        body.supplier_id = None
    elif body.supplier_id is not None:
        supplier = db.get(Partner, body.supplier_id)
        if not supplier or supplier.kind != "supplier":
            raise HTTPException(422, "공급처를 다시 선택해 주세요.")


@router.post("/items", status_code=201)
def add_item(body: ItemIn, db: Session = Depends(get_db), _: User = Depends(require(*SCM))):
    check_supplier(db, body)
    item = Item(**body.model_dump())  # 재고는 0에서 시작하며 입고·생산·조정으로만 바뀐다.
    db.add(item)
    save(db, "같은 코드나 이름의 품목이 있습니다.")
    return item_out(item)


@router.put("/items/{item_id}")
def edit_item(item_id: int, body: ItemIn, db: Session = Depends(get_db), _: User = Depends(require(*SCM))):
    item = get_or_404(db, Item, item_id)
    if body.kind != item.kind:
        raise HTTPException(422, "품목 구분은 바꿀 수 없습니다.")
    check_supplier(db, body)
    for key, value in body.model_dump().items():
        setattr(item, key, value)
    save(db, "같은 코드나 이름의 품목이 있습니다.")
    db.refresh(item)
    return item_out(item)


@router.put("/boms/{product_id}")
def replace_bom(product_id: int, body: BomIn, db: Session = Depends(get_db), _: User = Depends(require(*SCM))):
    product = get_or_404(db, Item, product_id)
    if product.kind != "product":
        raise HTTPException(422, "완제품에만 BOM을 등록할 수 있습니다.")
    ids = [line.material_id for line in body.lines]
    if len(ids) != len(set(ids)):
        raise HTTPException(422, "같은 자재가 두 번 들어 있습니다.")
    for ident in ids:
        material = db.get(Item, ident)
        if not material or material.kind != "material":
            raise HTTPException(422, "BOM에는 자재만 넣을 수 있습니다.")
    db.execute(delete(BomLine).where(BomLine.product_id == product.id))
    db.add_all(BomLine(product_id=product.id, **line.model_dump()) for line in body.lines)
    db.commit()
    return {"ok": True}
