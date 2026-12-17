import uuid
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from app.crud.order import build_order_items
from app.models.order import Order, OrderItem
from app.models.product import Product, ProductOption
from app.schemas.order import OrderCreate, OrderItemCreate
from app.schemas.reservation import ReservationCreate


def fake_db(product, options=()):
    """build_order_items 依序查 Product 與 ProductOption，依查詢的 model 回傳對應資料"""
    db = MagicMock()
    by_model = {Product: [product], ProductOption: list(options)}

    def query(model):
        q = MagicMock()
        q.filter.return_value.first.side_effect = lambda: by_model[model].pop(0)
        return q

    db.query.side_effect = query
    return db


def added_items(db):
    return [c.args[0] for c in db.add.call_args_list if isinstance(c.args[0], OrderItem)]


def make_product(price):
    return Product(id=uuid.uuid4(), name="活龍蝦", base_price=price)


def test_custom_price_overrides_unit_price():
    product = make_product(0.0)
    db = fake_db(product)
    order_in = OrderCreate(items=[{"product_id": product.id, "quantity": 2, "custom_price": 1200}])

    total = build_order_items(db, Order(id=uuid.uuid4()), order_in.items)

    (item,) = added_items(db)
    assert item.unit_price == 1200
    assert item.is_custom_price is True
    assert total == 2400


def test_custom_price_replaces_option_surcharge():
    product = make_product(300.0)
    option = ProductOption(id=uuid.uuid4(), name="大份", price_delta=100.0)
    db = fake_db(product, [option])
    order_in = OrderCreate(items=[{
        "product_id": product.id, "quantity": 1, "option_ids": [option.id], "custom_price": 350,
    }])

    total = build_order_items(db, Order(id=uuid.uuid4()), order_in.items)

    assert added_items(db)[0].unit_price == 350  # 自訂價即最終單價，不再加 +100
    assert total == 350


def test_without_custom_price_uses_menu_price():
    product = make_product(300.0)
    db = fake_db(product)
    order_in = OrderCreate(items=[{"product_id": product.id, "quantity": 1}])

    build_order_items(db, Order(id=uuid.uuid4()), order_in.items)

    item = added_items(db)[0]
    assert item.unit_price == 300
    assert item.is_custom_price is False


def test_negative_custom_price_rejected():
    with pytest.raises(ValidationError):
        OrderCreate(items=[{"product_id": uuid.uuid4(), "custom_price": -1}])


def test_reservation_cannot_set_custom_price():
    """顧客端的預定訂單即使帶了 custom_price 也會被忽略，仍以菜單價格計算"""
    product = make_product(300.0)
    reservation = ReservationCreate(
        customer_name="王小明", customer_phone="0912345678", order_type="takeout",
        store_id=uuid.uuid4(),
        items=[{"product_id": product.id, "quantity": 1, "custom_price": 1}],
    )
    assert type(reservation.items[0]) is OrderItemCreate
    db = fake_db(product)

    build_order_items(db, Order(id=uuid.uuid4()), reservation.items)

    item = added_items(db)[0]
    assert item.unit_price == 300
    assert item.is_custom_price is False
