import uuid
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.schemas.order import OrderCreate, OrderResponse, OrderUpdateStatus
from typing import List
from app.crud import order as crud_order
from app.core.config import settings
from app.services import printer

router = APIRouter()

from app.models.store import Store
from app.api.deps import get_current_store, oauth2_scheme
from app.core.security import ALGORITHM, SECRET_KEY
from jose import jwt, JWTError
from typing import Optional
from fastapi import Query

def get_current_actor(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

@router.post("/", response_model=OrderResponse)
def create_order(
    order_in: OrderCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_store: Store = Depends(get_current_store)
):
    """
    建立訂單 (需 Store 權限)，成立後自動送印點餐單
    """
    order = crud_order.create_order(db, order_in, store_id=current_store.id)
    if settings.PRINTER_URL:
        # 列印內容要趁 session 還在時組好；送印放背景，列印服務慢或離線都不影響點餐
        background_tasks.add_task(printer.print_order_quietly, printer.build_order_ticket(order))
    return order

@router.post("/{order_id}/print")
def print_order(
    order_id: uuid.UUID,
    db: Session = Depends(get_db),
    payload: dict = Depends(get_current_actor)
):
    """
    重印點餐單 (Admin or Store；分店只能印自己的訂單)
    回傳列印服務的 job，可用來確認是否已排入佇列
    """
    order = crud_order.get_order(db, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if payload.get("role") == "store" and str(order.store_id) != payload.get("sub"):
        raise HTTPException(status_code=403, detail="無權限列印此訂單")

    try:
        return printer.submit_order_ticket(printer.build_order_ticket(order))
    except printer.PrinterServiceError as e:
        raise HTTPException(status_code=503, detail=str(e))

@router.get("/", response_model=List[OrderResponse])
def get_all_orders(
    db: Session = Depends(get_db), 
    skip: int = 0, 
    limit: int = 100,
    store_id: Optional[uuid.UUID] = Query(None),
    payload: dict = Depends(get_current_actor)
):
    """
    列出訂單
    - Admin: 可看所有 (或用 store_id 過濾)
    - Store: 只能看自己的
    """
    role = payload.get("role", "admin")
    
    if role == "store":
        # Force filter by own store_id
        current_store_id = uuid.UUID(payload.get("sub"))
        return crud_order.get_orders(db, skip=skip, limit=limit, store_id=current_store_id)
    
    # Admin
    return crud_order.get_orders(db, skip=skip, limit=limit, store_id=store_id)

@router.get("/active", response_model=List[OrderResponse])
def get_active_orders(
    db: Session = Depends(get_db),
    payload: dict = Depends(get_current_actor)
):
    """
    列出進行中訂單 (Kitchen View)
    - Admin: 可看所有
    - Store: 只能看自己的
    """
    role = payload.get("role", "admin")
    
    fil_store_id = None
    if role == "store":
        fil_store_id = uuid.UUID(payload.get("sub"))
        
    return crud_order.get_active_orders(db, store_id=fil_store_id)

@router.patch("/{order_id}/status", response_model=OrderResponse)
def update_order_status(
    order_id: uuid.UUID, 
    status_update: OrderUpdateStatus, 
    db: Session = Depends(get_db),
    payload: dict = Depends(get_current_actor)
):
    """
    更新訂單狀態 (Admin or Store)
    """
    return crud_order.update_order_status(db, order_id, status_update.status)

@router.delete("/{order_id}", response_model=OrderResponse)
def delete_order(
    order_id: uuid.UUID, 
    db: Session = Depends(get_db),
    payload: dict = Depends(get_current_actor)
):
    """
    刪除訂單
    """
    order = crud_order.get_order(db, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # 先序列化，刪除後物件會脫離 session 無法再讀取關聯資料
    deleted = OrderResponse.model_validate(order)
    crud_order.delete_order(db, order_id)
    return deleted