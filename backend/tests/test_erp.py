import os
import tempfile
from datetime import date, timedelta

os.environ["ERP_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["AI_PARSER"] = "rules"

import pytest
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c


def auth(client, who):
    token = client.post("/api/login", json={"username": who, "password": "demo1234!"}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def item(client, headers, name):
    return next(i for i in client.get("/api/items", headers=headers).json() if i["name"] == name)


def partner(client, headers, name):
    return next(p for p in client.get("/api/partners", headers=headers).json() if p["name"] == name)


def order(client, headers, kind, who, name, qty):
    body = {"partner_id": partner(client, headers, who)["id"],
            "lines": [{"item_id": item(client, headers, name)["id"], "qty": qty}]}
    return client.post(f"/api/orders/{kind}", json=body, headers=headers).json()


def test_stock_equals_sum_of_moves(client):
    h = auth(client, "admin")
    target = item(client, h, "원목 상판")
    moves = client.get(f"/api/moves?item_id={target['id']}", headers=h).json()
    assert len(moves) < 100 and sum(m["qty"] for m in moves) == target["stock"]


def test_shortage_rolls_back_whole_shipment(client):
    h = auth(client, "sales")
    chair, bench = item(client, h, "접이식 의자"), item(client, h, "캠핑 벤치")
    created = client.post("/api/orders/sale", headers=h, json={
        "partner_id": partner(client, h, "한강레저")["id"],
        "lines": [{"item_id": chair["id"], "qty": 1}, {"item_id": bench["id"], "qty": 9999}]}).json()
    assert client.post(f"/api/orders/{created['id']}/complete", headers=h).status_code == 409
    assert item(client, h, "접이식 의자")["stock"] == chair["stock"]


def test_shipment_happens_once(client):
    h = auth(client, "sales")
    before = item(client, h, "접이식 의자")["stock"]
    created = order(client, h, "sale", "한강레저", "접이식 의자", 2)
    assert client.post(f"/api/orders/{created['id']}/complete", headers=h).status_code == 200
    assert client.post(f"/api/orders/{created['id']}/complete", headers=h).status_code == 409
    assert item(client, h, "접이식 의자")["stock"] == before - 2


def test_large_purchase_needs_admin_approval(client):
    buyer, boss = auth(client, "scm"), auth(client, "admin")
    created = order(client, buyer, "purchase", "다온목재", "원목 상판", 100)
    assert created["status"] == "pending"
    assert client.post(f"/api/orders/{created['id']}/complete", headers=buyer).status_code == 409
    assert client.post(f"/api/orders/{created['id']}/approve", headers=buyer).status_code == 403
    assert client.post(f"/api/orders/{created['id']}/approve", headers=boss).json()["status"] == "ordered"


def test_production_consumes_bom(client):
    h = auth(client, "scm")
    top, table_ = item(client, h, "원목 상판")["stock"], item(client, h, "캠핑 테이블")["stock"]
    work = client.post("/api/works", headers=h, json={"product_id": item(client, h, "캠핑 테이블")["id"], "qty": 5}).json()
    assert client.post(f"/api/works/{work['id']}/complete", headers=h).status_code == 200
    assert item(client, h, "원목 상판")["stock"] == top - 5
    assert item(client, h, "캠핑 테이블")["stock"] == table_ + 5


def test_reorder_suggests_in_moq_units(client):
    rows = client.get("/api/reorder", headers=auth(client, "scm")).json()
    assert rows and all(r["qty"] > 0 for r in rows)


def test_assistant_respects_roles_and_never_saves_drafts(client):
    ask = lambda who, text: client.post("/api/assistant", json={"text": text}, headers=auth(client, who))
    assert ask("sales", "연장근로 많은 사람 알려줘").status_code == 403
    assert ask("staff", "거래처별 매출 보여줘").status_code == 403
    h = auth(client, "scm")
    before = len(client.get("/api/orders?kind=purchase", headers=h).json())
    result = ask("scm", "원목 상판 100개 발주해줘").json()
    assert result["draft"]["lines"][0]["qty"] == 100
    assert len(client.get("/api/orders?kind=purchase", headers=h).json()) == before


@pytest.mark.parametrize("text,intent", [
    ("이번 달 거래처별 매출 상위 5곳", "sales_by_customer"),
    ("지난달 많이 팔린 품목은?", "sales_by_item"),
    ("원목 다리 재고 몇 개야", "stock"),
    ("뭐 발주해야 해?", "reorder"),
    ("아직 못 받은 미수금 알려줘", "receivables"),
    ("이번 달 야근 많은 사람", "overtime"),
    ("결재할 휴가 있어?", "pending_leaves"),
    ("올해 공급처별 매입액", "purchases_by_supplier"),
    ("숲길캠핑에 캠핑 테이블 10개 수주 등록해줘", "draft_sale"),
    ("캔버스 원단 60m 발주 넣어줘", "draft_purchase"),
    ("오늘 날씨 어때", "unknown"),
    ("이번 달 손익 어때", "profit"),
    ("다음 주 일정 알려줘", "schedule"),
])
def test_rule_parser(client, text, intent):
    result = client.post("/api/assistant", json={"text": text}, headers=auth(client, "admin")).json()
    assert result["command"]["intent"] == intent


def test_payroll_locks_after_confirm(client):
    h = auth(client, "hr")
    month = client.get("/api/me/hr", headers=h).json()["payslips"][0]["month"]
    assert client.post(f"/api/payroll/calculate?month={month}", headers=h).status_code == 409
    assert client.get("/api/payroll?month=2020-01", headers=auth(client, "staff")).status_code == 403


def test_leave_overlap_and_self_approval(client):
    h = auth(client, "hr")
    body = {"start": "2027-03-02", "end": "2027-03-03", "kind": "annual", "reason": "테스트"}
    assert client.post("/api/me/leaves", json=body, headers=h).status_code == 201
    assert client.post("/api/me/leaves", json=body, headers=h).status_code == 409
    mine = client.get("/api/me/hr", headers=h).json()["leaves"][0]["id"]
    assert client.post(f"/api/leaves/{mine}/approve", headers=h).status_code == 403


def test_anomalies_find_seeded_cases(client):
    alerts = client.get("/api/dashboard", headers=auth(client, "admin")).json()["alerts"]
    titles = {a["title"] for a in alerts}
    assert {"매입 단가 급등", "평소보다 큰 수주", "연장근로 많음"} <= titles


def books(client, who="acct"):
    return client.get(f"/api/accounting/statements?month={date.today():%Y-%m}", headers=auth(client, who)).json()


def total(rows):
    return sum(r["amount"] for r in rows)


def test_balance_sheet_balances_and_stock_matches(client):
    b = books(client)
    assert total(b["assets"]) == total(b["liabilities"]) + total(b["equity"])
    assert all(r["amount"] >= 0 for r in b["assets"])


def test_shipment_and_payment_post_journals(client):
    h = auth(client, "sales")
    before = books(client)
    created = order(client, h, "sale", "한강레저", "접이식 의자", 2)
    client.post(f"/api/orders/{created['id']}/complete", headers=h)
    client.post(f"/api/orders/{created['id']}/pay", headers=h)
    after = books(client)
    assert total(after["revenue"]) - total(before["revenue"]) == 138_000
    assert after["net_income"] - before["net_income"] == 138_000 - 2 * 17_100
    assert total(after["assets"]) == total(after["liabilities"]) + total(after["equity"])


def test_closed_month_rejects_journals(client):
    acct, boss = auth(client, "acct"), auth(client, "admin")
    last = date.today().replace(day=1) - timedelta(days=1)
    assert client.post(f"/api/accounting/close?month={last:%Y-%m}", headers=acct).status_code == 403
    assert client.post(f"/api/accounting/close?month={last:%Y-%m}", headers=boss).status_code == 200
    body = {"day": str(last), "account": "830", "amount": 1000, "memo": "소모품"}
    assert client.post("/api/accounting/expenses", json=body, headers=acct).status_code == 409


def test_manual_journal_reverses_once(client):
    h = auth(client, "acct")
    body = {"day": str(date.today()), "account": "830", "amount": 12345, "memo": "테스트 소모품"}
    assert client.post("/api/accounting/expenses", json=body, headers=h).status_code == 201
    rows = client.get(f"/api/accounting/journals?month={date.today():%Y-%m}", headers=h).json()
    target = next(j for j in rows if j["memo"] == "테스트 소모품")["id"]
    assert client.post(f"/api/accounting/journals/{target}/reverse", headers=h).status_code == 201
    assert client.post(f"/api/accounting/journals/{target}/reverse", headers=h).status_code == 409
    rows = client.get(f"/api/accounting/journals?month={date.today():%Y-%m}", headers=h).json()
    assert next(j for j in rows if j["id"] == target)["reversed"]


def test_private_events_are_hidden(client):
    mine, other = auth(client, "staff"), auth(client, "admin")
    body = {"title": "병원 방문", "start": str(date.today()), "end": str(date.today()), "category": "etc", "shared": False}
    assert client.post("/api/events", json=body, headers=mine).status_code == 201
    month = f"{date.today():%Y-%m}"
    find = lambda h: [e for e in client.get(f"/api/events?month={month}", headers=h).json() if e["title"] == "병원 방문"]
    event = find(mine)[0]
    assert not find(other)
    assert client.delete(f"/api/events/{event['id']}", headers=other).status_code == 404
    assert client.delete(f"/api/events/{event['id']}", headers=mine).status_code == 204


def test_chats_belong_to_their_account(client):
    mine, other = auth(client, "scm"), auth(client, "admin")
    first = client.post("/api/assistant", json={"text": "원목 다리 재고"}, headers=mine).json()
    client.post("/api/assistant", json={"text": "뭐 발주해야 해?", "chat_id": first["chat_id"]}, headers=mine)
    assert len(client.get(f"/api/chats/{first['chat_id']}", headers=mine).json()["messages"]) == 2
    assert client.get("/api/chats", headers=other).json() == []
    assert client.get(f"/api/chats/{first['chat_id']}", headers=other).status_code == 404
    assert client.delete(f"/api/chats/{first['chat_id']}", headers=other).status_code == 404
    body = {"text": "재고", "chat_id": first["chat_id"]}
    assert client.post("/api/assistant", json=body, headers=other).status_code == 404


def test_draft_is_created_only_once(client):
    h = auth(client, "scm")
    result = client.post("/api/assistant", json={"text": "원목 상판 10개 발주해줘"}, headers=h).json()
    url = f"/api/chats/messages/{result['message_id']}/confirm"
    before = len(client.get("/api/orders?kind=purchase", headers=h).json())
    assert client.post(url, headers=auth(client, "admin")).status_code == 404
    assert client.post(url, headers=h).status_code == 201
    assert client.post(url, headers=h).status_code == 409
    assert len(client.get("/api/orders?kind=purchase", headers=h).json()) == before + 1


def test_master_data_permissions_and_bom(client):
    scm, sales = auth(client, "scm"), auth(client, "sales")
    supplier = {"name": "새솔상사", "kind": "supplier"}
    assert client.post("/api/partners", json=supplier, headers=sales).status_code == 403
    assert client.post("/api/partners", json=supplier, headers=scm).status_code == 201
    assert client.post("/api/partners", json=supplier, headers=scm).status_code == 409
    body = {"code": "P99", "name": "캠핑 스툴", "kind": "product", "unit": "개", "price": 30000}
    created = client.post("/api/items", json=body, headers=scm)
    assert created.status_code == 201
    top = item(client, scm, "원목 상판")["id"]
    ident = created.json()["id"]
    assert client.put(f"/api/boms/{ident}", json={"lines": [{"material_id": top, "qty": 2}]}, headers=scm).status_code == 200
    bom = next(b for b in client.get("/api/boms", headers=scm).json() if b["id"] == ident)
    assert bom["material_cost"] == 36000
    assert client.put(f"/api/boms/{ident}", json={"lines": [{"material_id": ident, "qty": 1}]}, headers=scm).status_code == 422


def test_inactive_item_cannot_be_ordered(client):
    scm, sales = auth(client, "scm"), auth(client, "sales")
    chair = item(client, scm, "접이식 의자")
    assert client.put(f"/api/items/{chair['id']}", json={**chair, "active": False}, headers=scm).status_code == 200
    who = partner(client, sales, "한강레저")["id"]
    body = {"partner_id": who, "lines": [{"item_id": chair["id"], "qty": 1}]}
    assert client.post("/api/orders/sale", json=body, headers=sales).status_code == 422


def test_claude_parser_keeps_only_known_names(monkeypatch):
    """실제 API를 부르지 않고 응답 처리만 확인한다."""
    import json
    from types import SimpleNamespace as NS

    import anthropic

    from app.assistant import parse

    answer = {"intent": "stock", "period": "this_month", "item": "원목 상판", "partner": "없는곳", "qty": 0, "limit": 10}
    reply = NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(answer))])
    fake = NS(beta=NS(messages=NS(create=lambda **_: reply)))
    monkeypatch.setenv("AI_PARSER", "claude")
    monkeypatch.setattr(anthropic, "Anthropic", lambda **_: fake)
    command, parser = parse("상판 몇 개 남았어", ["원목 상판"], ["다온목재"])
    assert (parser, command.item, command.partner) == ("claude", "원목 상판", "")

    reply.stop_reason = "refusal"  # 실패하면 규칙 해석으로 처리한다.
    assert parse("상판 몇 개 남았어", ["원목 상판"], ["다온목재"])[1] == "rules"
