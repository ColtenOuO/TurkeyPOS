# app/schemas/order.py
import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field

class OrderItemOptionSchema(BaseModel):
    option_name: str
    price_delta: float
    model_config = ConfigDict(from_attributes=True)

class OrderItemSchema(BaseModel):
    product_name: str
    quantity: int
    unit_price: float
    is_custom_price: bool = False
    selected_options: List[OrderItemOptionSchema]
    model_config = ConfigDict(from_attributes=True)

class OrderItemCreate(BaseModel):
    product_id: uuid.UUID
    quantity: int = 1
    option_ids: List[uuid.UUID] = []

class POSOrderItemCreate(OrderItemCreate):
    # 收銀台自訂單價 (時價品項現場報價等)，有值時直接作為最終單價，不再加選項加價。
    # 只開放給 POS 下單；顧客的預定訂單沿用 OrderItemCreate，帶這個欄位也會被忽略
    custom_price: Optional[float] = Field(None, ge=0)

class OrderCreate(BaseModel):
    table_number: Optional[str] = None
    order_type: str = "dine_in"
    items: List[POSOrderItemCreate]

class OrderUpdateStatus(BaseModel):
    status: str

class OrderResponse(BaseModel):
    id: uuid.UUID
    store_id: Optional[uuid.UUID] = None
    table_number: Optional[str]
    order_type: str
    total_price: float
    status: str
    created_at: datetime
    items: List[OrderItemSchema]

    # 預定訂單才有值，供廚房/後台辨識來源
    is_reservation: bool = False
    order_no: Optional[str] = None
    customer_name: Optional[str] = None
    customer_unit: Optional[str] = None
    customer_phone: Optional[str] = None
    delivery_address: Optional[str] = None
    pickup_time: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)