import uuid
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from unittest.mock import MagicMock

from app.api.deps import get_current_store
from app.api.v1.endpoints import orders
from app.core.config import settings
from app.db.session import get_db
from app.models.order import Order, OrderItem, OrderItemOption
from app.models.store import Store
from app.services import printer

app = FastAPI()
app.include_router(orders.router, prefix="/api/v1/orders")

STORE_ID = uuid.uuid4()


def make_order(**overrides) -> Order:
    """不經過 DB，直接在記憶體組出一筆訂單 (含品項、選項、分店)"""
    fields = {
        "id": uuid.uuid4(),
        "table_number": "5",
        "order_type": "dine_in",
        "total_price": 850.0,
        "status": "pending",
        "created_at": datetime(2026, 12, 18, 19, 32),
        "store_id": STORE_ID,
        "is_reservation": False,
    }
    order = Order(**{**fields, **overrides})
    order.store = Store(id=STORE_ID, name="總店", password_hash="x")
    order.items = [
        OrderItem(product_name="川燙白蝦", quantity=2, unit_price=300.0, is_custom_price=False,
                  selected_options=[OrderItemOption(option_name="少辣", price_delta=0.0)]),
        OrderItem(product_name="活龍蝦", quantity=1, unit_price=1200.0, is_custom_price=True,
                  selected_options=[]),
    ]
    return order


# ---------- 組列印內容 ----------

def test_build_order_ticket_dine_in():
    order = make_order()

    ticket = printer.build_order_ticket(order)

    assert ticket["order_id"] == str(order.id)
    assert ticket["table_number"] == "5"
    assert ticket["store_name"] == "總店"
    assert ticket["created_at"] == "2026-12-18T19:32:00"
    assert ticket["items"] == [
        {"name": "川燙白蝦", "quantity": 2, "unit_price": 300.0, "custom_price": False, "options": ["少辣"]},
        {"name": "活龍蝦", "quantity": 1, "unit_price": 1200.0, "custom_price": True, "options": []},
    ]
    assert "customer" not in ticket


def test_build_order_ticket_reservation_includes_customer():
    order = make_order(
        table_number=None, order_type="delivery", is_reservation=True, order_no="48213",
        customer_name="王小明", customer_phone="0912345678", customer_unit="信義國小",
        delivery_address="台北市信義路五段7號", pickup_time=datetime(2026, 12, 18, 18, 30),
    )

    ticket = printer.build_order_ticket(order)

    assert ticket["order_no"] == "48213"
    assert ticket["pickup_time"] == "2026-12-18T18:30:00"
    assert ticket["customer"] == {
        "name": "王小明", "phone": "0912345678", "unit": "信義國小", "address": "台北市信義路五段7號",
    }


def test_submit_without_printer_url_raises(monkeypatch):
    monkeypatch.setattr(settings, "PRINTER_URL", "")
    with pytest.raises(printer.PrinterServiceError):
        printer.submit_order_ticket({"order_id": "x"})


def test_print_quietly_swallows_errors(monkeypatch):
    def boom(ticket):
        raise printer.PrinterServiceError("offline")
    monkeypatch.setattr(printer, "submit_order_ticket", boom)

    printer.print_order_quietly({"order_id": "x"})  # 不應拋出


# ---------- API ----------

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "PRINTER_URL", "http://printer:8100")
    app.dependency_overrides[get_db] = lambda: MagicMock()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def as_actor(role: str, sub: str):
    app.dependency_overrides[orders.get_current_actor] = lambda: {"role": role, "sub": sub}


def test_create_order_sends_ticket_to_printer(client, monkeypatch):
    order = make_order()
    monkeypatch.setattr("app.crud.order.create_order", lambda db, order_in, store_id: order)
    printed = []
    monkeypatch.setattr(printer, "print_order_quietly", printed.append)
    app.dependency_overrides[get_current_store] = lambda: Store(id=STORE_ID, name="總店", password_hash="x")

    res = client.post("/api/v1/orders/", json={
        "table_number": "5", "order_type": "dine_in",
        "items": [{"product_id": str(uuid.uuid4()), "quantity": 2}],
    })

    assert res.status_code == 200
    assert len(printed) == 1
    assert printed[0]["order_id"] == str(order.id)


def test_create_order_skips_printing_when_not_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "PRINTER_URL", "")
    monkeypatch.setattr("app.crud.order.create_order", lambda db, order_in, store_id: make_order())
    printed = []
    monkeypatch.setattr(printer, "print_order_quietly", printed.append)
    app.dependency_overrides[get_current_store] = lambda: Store(id=STORE_ID, name="總店", password_hash="x")

    res = client.post("/api/v1/orders/", json={"table_number": "5", "items": []})

    assert res.status_code == 200
    assert printed == []


def test_reprint_returns_job(client, monkeypatch):
    order = make_order()
    monkeypatch.setattr("app.crud.order.get_order", lambda db, order_id: order)
    monkeypatch.setattr(printer, "submit_order_ticket", lambda ticket: {"id": "job1", "status": "queued"})
    as_actor("store", str(STORE_ID))

    res = client.post(f"/api/v1/orders/{order.id}/print")

    assert res.status_code == 200
    assert res.json() == {"id": "job1", "status": "queued"}


def test_reprint_other_store_forbidden(client, monkeypatch):
    order = make_order()
    monkeypatch.setattr("app.crud.order.get_order", lambda db, order_id: order)
    as_actor("store", str(uuid.uuid4()))

    assert client.post(f"/api/v1/orders/{order.id}/print").status_code == 403


def test_reprint_not_found(client, monkeypatch):
    monkeypatch.setattr("app.crud.order.get_order", lambda db, order_id: None)
    as_actor("admin", "admin")

    assert client.post(f"/api/v1/orders/{uuid.uuid4()}/print").status_code == 404


def test_reprint_printer_offline_returns_503(client, monkeypatch):
    order = make_order()
    monkeypatch.setattr("app.crud.order.get_order", lambda db, order_id: order)

    def offline(ticket):
        raise printer.PrinterServiceError("無法連線列印服務")
    monkeypatch.setattr(printer, "submit_order_ticket", offline)
    as_actor("admin", "admin")

    res = client.post(f"/api/v1/orders/{order.id}/print")

    assert res.status_code == 503
    assert res.json()["detail"] == "無法連線列印服務"
