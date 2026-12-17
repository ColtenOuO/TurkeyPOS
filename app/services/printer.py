# app/services/printer.py
"""
與列印服務 (printer/，獨立容器) 溝通。

列印服務只負責排版與送印，不碰資料庫：這裡把訂單整理成列印內容送過去。
"""
import json
import logging
import urllib.error
import urllib.request

from app.core.config import settings
from app.models.order import Order

logger = logging.getLogger(__name__)

TIMEOUT_SEC = 3


class PrinterServiceError(Exception):
    pass


def build_order_ticket(order: Order) -> dict:
    """要在 DB session 還開著時呼叫 (會讀取品項、選項、分店等關聯資料)"""
    ticket = {
        "order_id": str(order.id),
        "order_type": order.order_type,
        "table_number": order.table_number,
        "is_reservation": order.is_reservation,
        "order_no": order.order_no,
        "store_name": order.store_name,
        "created_at": order.created_at.isoformat(),
        "pickup_time": order.pickup_time.isoformat() if order.pickup_time else None,
        "items": [
            {
                "name": item.product_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "custom_price": bool(item.is_custom_price),
                "options": [opt.option_name for opt in item.selected_options],
            }
            for item in order.items
        ],
        "total_price": order.total_price,
    }
    if order.is_reservation:
        ticket["customer"] = {
            "name": order.customer_name,
            "phone": order.customer_phone,
            "unit": order.customer_unit,
            "address": order.delivery_address,
        }
    return ticket


def submit_order_ticket(ticket: dict) -> dict:
    """送到列印服務排隊，回傳列印工作 (job)。列印服務沒設定或連不上時拋出 PrinterServiceError"""
    if not settings.PRINTER_URL:
        raise PrinterServiceError("未設定列印服務 (PRINTER_URL)")

    req = urllib.request.Request(
        f"{settings.PRINTER_URL.rstrip('/')}/print/order",
        data=json.dumps(ticket).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as res:
            return json.loads(res.read())
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise PrinterServiceError(f"無法連線列印服務：{e}") from e


def print_order_quietly(ticket: dict):
    """點餐送出後的背景列印：失敗只記錄，不影響已成立的訂單 (可再從重印 API 補印)"""
    try:
        job = submit_order_ticket(ticket)
        logger.info("已送出列印 order=%s job=%s", ticket["order_id"], job.get("id"))
    except PrinterServiceError as e:
        logger.error("列印失敗 order=%s：%s", ticket["order_id"], e)
