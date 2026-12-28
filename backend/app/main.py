import os
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import accounting, hr, insights, chats, master, schedule, trade
from .common import month_range, shift_month
from .db import Base, engine, get_db
from .models import Item, Leave, Order, User
from .security import bearer, current_user, hash_token, issue_token, require, verify_password
from .seed import seed_if_empty

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    seed_if_empty()
    yield


app = FastAPI(title="Ongyeol ERP", lifespan=lifespan)
app.include_router(trade.router)
app.include_router(hr.router)
app.include_router(accounting.router)
app.include_router(schedule.router)
app.include_router(chats.router)
app.include_router(master.router)


class LoginIn(BaseModel):
    username: str = Field(max_length=50)
    password: str = Field(max_length=100)


@app.post("/api/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == body.username))
    if not user or not user.active or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "아이디 또는 비밀번호가 맞지 않습니다.")
    return {"token": issue_token(db, user), "user": {"name": user.name, "role": user.role}}


@app.post("/api/logout", status_code=204)
def logout(cred=Depends(bearer), _: User = Depends(current_user), db: Session = Depends(get_db)):
    from .models import AuthToken
    if row := db.get(AuthToken, hash_token(cred.credentials)):
        db.delete(row)
        db.commit()


@app.get("/api/reorder")
def reorder(db: Session = Depends(get_db), _: User = Depends(require("admin", "scm"))):
    return insights.reorder(db)


@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(current_user)):
    role = user.role
    month = f"{date.today():%Y-%m}"

    def total(*where) -> int:
        return db.scalar(select(func.coalesce(func.sum(Order.total), 0)).where(*where))

    def monthly(kind: str, m: str) -> int:
        start, end = month_range(m)
        return total(Order.kind == kind, Order.status == "done", Order.done_on >= start, Order.done_on < end)

    cards, months = [], []
    if role in ("admin", "sales"):
        cards += [
            {"label": "이번 달 매출", "value": monthly("sale", month), "money": True,
             "previous": monthly("sale", shift_month(month, -1))},
            {"label": "미수금", "value": total(Order.kind == "sale", Order.status == "done", Order.paid_on.is_(None)), "money": True},
            {"label": "출고 대기 수주", "value": db.scalar(select(func.count()).select_from(Order).where(Order.kind == "sale", Order.status == "ordered"))},
        ]
        months = [{"label": m, "value": monthly("sale", m)} for m in (shift_month(month, d) for d in range(-5, 1))]
    low = []
    if role in ("admin", "scm"):
        low = [{"name": i.name, "stock": i.stock, "safety": i.safety_stock, "unit": i.unit}
               for i in db.scalars(select(Item).where(Item.stock < Item.safety_stock))]
        cards += [
            {"label": "승인 대기 발주", "value": db.scalar(select(func.count()).select_from(Order).where(Order.status == "pending"))},
            {"label": "발주 추천 자재", "value": len(insights.reorder(db))},
        ]
    if role in ("admin", "acct"):
        books = accounting.statements(db, month)
        cards.append({"label": "이번 달 손익", "value": books["net_income"], "money": True})
    if role == "acct":
        cards += [
            {"label": "미수금", "value": total(Order.kind == "sale", Order.status == "done", Order.paid_on.is_(None)), "money": True},
            {"label": "미지급금", "value": total(Order.kind == "purchase", Order.status == "done", Order.paid_on.is_(None)), "money": True},
        ]
    if role in ("admin", "hr"):
        cards.append({"label": "결재 대기 휴가", "value": db.scalar(select(func.count()).select_from(Leave).where(Leave.status == "pending"))})
    upcoming = schedule.between(db, user, date.today(), date.today() + timedelta(days=14))
    return {"upcoming": upcoming, "cards": cards, "months": months, "low_stock": low, "alerts": insights.anomalies(db, role)}


static = os.getenv("STATIC_DIR")
if static:
    root = Path(static).resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str, request: Request):
        if path.startswith("api/"):
            raise HTTPException(404)
        target = (root / path).resolve()
        return FileResponse(target if target.is_file() and target.is_relative_to(root) else root / "index.html")
