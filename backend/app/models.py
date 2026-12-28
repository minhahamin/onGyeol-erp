from datetime import date, datetime

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    name: Mapped[str]
    role: Mapped[str]  # admin, sales, scm, hr, staff
    active: Mapped[bool] = mapped_column(default=True)


class AuthToken(Base):
    __tablename__ = "auth_tokens"
    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime]


class Partner(Base):
    __tablename__ = "partners"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    kind: Mapped[str]  # customer, supplier
    contact: Mapped[str] = mapped_column(default="")
    phone: Mapped[str] = mapped_column(default="")
    memo: Mapped[str] = mapped_column(default="")
    active: Mapped[bool] = mapped_column(default=True)


class Item(Base):
    __tablename__ = "items"
    __table_args__ = (CheckConstraint("stock >= 0", name="stock_not_negative"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str] = mapped_column(unique=True)
    kind: Mapped[str]  # product(완제품), material(자재)
    unit: Mapped[str]
    price: Mapped[int]  # 완제품은 판매가, 자재는 기준 매입가
    stock: Mapped[int] = mapped_column(default=0)
    safety_stock: Mapped[int] = mapped_column(default=0)
    lead_days: Mapped[int] = mapped_column(default=7)
    moq: Mapped[int] = mapped_column(default=1)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("partners.id"))
    supplier: Mapped[Partner | None] = relationship()
    active: Mapped[bool] = mapped_column(default=True)


class BomLine(Base):
    __tablename__ = "bom_lines"
    __table_args__ = (UniqueConstraint("product_id", "material_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    material_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    qty: Mapped[int]
    material: Mapped[Item] = relationship(foreign_keys=[material_id])


class Order(Base):
    """수주(sale)와 발주(purchase). 금액은 생성 시점의 단가로 고정한다."""
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"))
    status: Mapped[str]  # pending(승인 대기), ordered, done(출고·입고), cancelled
    ordered_on: Mapped[date]
    done_on: Mapped[date | None]
    paid_on: Mapped[date | None]
    total: Mapped[int]
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    partner: Mapped[Partner] = relationship()
    lines: Mapped[list["OrderLine"]] = relationship(cascade="all, delete-orphan")


class OrderLine(Base):
    __tablename__ = "order_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    qty: Mapped[int]
    price: Mapped[int]
    item: Mapped[Item] = relationship()


class WorkOrder(Base):
    __tablename__ = "work_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    qty: Mapped[int]
    status: Mapped[str]  # planned, done, cancelled
    planned_on: Mapped[date]
    done_on: Mapped[date | None]
    product: Mapped[Item] = relationship()


class StockMove(Base):
    """재고가 바뀐 모든 이력. 품목의 stock은 이 합과 같아야 한다."""
    __tablename__ = "stock_moves"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), index=True)
    qty: Mapped[int]  # 입고 +, 출고 -
    reason: Mapped[str]  # opening, purchase, sale, produce, consume, adjust
    ref: Mapped[str] = mapped_column(default="")
    at: Mapped[datetime] = mapped_column(default=datetime.now)
    item: Mapped[Item] = relationship()


class Employee(Base):
    __tablename__ = "employees"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True)
    name: Mapped[str]
    team: Mapped[str]
    position: Mapped[str]
    joined_on: Mapped[date]
    base_salary: Mapped[int]  # 월 기본급
    annual_leave: Mapped[int] = mapped_column(default=15)


class Attendance(Base):
    __tablename__ = "attendance"
    __table_args__ = (UniqueConstraint("employee_id", "day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    day: Mapped[date]
    clock_in: Mapped[datetime]
    clock_out: Mapped[datetime | None]


class Leave(Base):
    __tablename__ = "leaves"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    start: Mapped[date]
    end: Mapped[date]
    days: Mapped[int]
    kind: Mapped[str]  # annual, unpaid
    reason: Mapped[str]
    status: Mapped[str] = mapped_column(default="pending")  # pending, approved, rejected
    employee: Mapped[Employee] = relationship()


class Payslip(Base):
    __tablename__ = "payslips"
    __table_args__ = (UniqueConstraint("employee_id", "month"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    month: Mapped[str]  # YYYY-MM
    base: Mapped[int]
    overtime_hours: Mapped[float]
    overtime_pay: Mapped[int]
    unpaid_deduction: Mapped[int]
    pension: Mapped[int]
    health: Mapped[int]
    care: Mapped[int]
    employment: Mapped[int]
    tax: Mapped[int]
    net: Mapped[int]
    confirmed: Mapped[bool] = mapped_column(default=False)
    employee: Mapped[Employee] = relationship()


class Journal(Base):
    """전표. 고치거나 지우지 않고, 잘못되면 반대 전표를 쓴다."""
    __tablename__ = "journals"
    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(index=True)
    memo: Mapped[str]
    source: Mapped[str | None] = mapped_column(unique=True)  # 자동 전표의 원천. 같은 건은 한 번만 기록된다.
    created_by: Mapped[str]
    lines: Mapped[list["JournalLine"]] = relationship(cascade="all, delete-orphan")


class JournalLine(Base):
    __tablename__ = "journal_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    journal_id: Mapped[int] = mapped_column(ForeignKey("journals.id"))
    account: Mapped[str]
    debit: Mapped[int] = mapped_column(default=0)
    credit: Mapped[int] = mapped_column(default=0)


class ClosedMonth(Base):
    __tablename__ = "closed_months"
    month: Mapped[str] = mapped_column(primary_key=True)
    closed_by: Mapped[str]


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    start: Mapped[date]
    end: Mapped[date]
    time: Mapped[str] = mapped_column(default="")
    category: Mapped[str]  # meeting, delivery, production, etc
    shared: Mapped[bool] = mapped_column(default=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    owner: Mapped[User] = relationship()


class ChatSession(Base):
    """AI 도우미 대화. 만든 계정만 볼 수 있다."""
    __tablename__ = "chat_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(default=datetime.now)
    messages: Mapped[list["ChatMessage"]] = relationship(cascade="all, delete-orphan", order_by="ChatMessage.id")


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("chat_sessions.id"), index=True)
    question: Mapped[str]
    answer: Mapped[str]  # 당시 답변의 JSON
    used: Mapped[bool] = mapped_column(default=False)  # 초안으로 이미 등록했는지
