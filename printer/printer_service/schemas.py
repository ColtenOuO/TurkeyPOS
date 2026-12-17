# printer/printer_service/schemas.py
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class TicketItem(BaseModel):
    name: str
    quantity: int = Field(ge=1)
    unit_price: float = 0.0  # 0 代表時價
    custom_price: bool = False  # 收銀台自訂的單價，單據上加 * 標示
    options: List[str] = []


class TicketCustomer(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    unit: Optional[str] = None
    address: Optional[str] = None


class OrderTicket(BaseModel):
    """
    一張點餐單的列印內容。
    刻意不依賴 POS 資料庫：由 API 組好資料送過來，這個服務只負責排版與送印。
    """
    order_id: str
    order_type: str = "dine_in"  # dine_in | takeout | delivery
    table_number: Optional[str] = None
    is_reservation: bool = False
    order_no: Optional[str] = None
    store_name: Optional[str] = None
    created_at: datetime
    pickup_time: Optional[datetime] = None
    customer: Optional[TicketCustomer] = None
    items: List[TicketItem] = Field(min_length=1)
    total_price: float = 0.0


class JobResponse(BaseModel):
    id: str
    kind: str
    label: str
    status: str  # queued | printing | done | failed
    attempts: int
    error: Optional[str] = None
    created_at: datetime
    finished_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    via: Optional[str] = None
