# printer/printer_service/main.py
"""
列印服務 API

POS 後端在點餐送出後呼叫 POST /print/order，這裡負責排版、轉 ESC/POS、排隊送到印表機。
列印是非同步的：收到請求立刻回 202 + job，不會拖慢點餐。
"""
import io
import logging
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response

from printer_service import escpos, render, transport
from printer_service.jobs import Job, PrintQueue
from printer_service.schemas import JobResponse, OrderTicket

logging.basicConfig(level=logging.INFO)

print_queue = PrintQueue(transport.from_settings())


@asynccontextmanager
async def lifespan(app: FastAPI):
    print_queue.start()
    yield
    print_queue.stop()


app = FastAPI(title="Turkey POS Printer Service", version="1.0.0", lifespan=lifespan)


def _job_out(job: Job) -> JobResponse:
    return JobResponse.model_validate(job, from_attributes=True)


@app.get("/health")
def health():
    routes = print_queue.transport.probe_all()
    return {
        "status": "ok",
        "printer": print_queue.transport.describe(),
        "online": any(routes.values()),
        "routes": routes,
        "failed_jobs": len(print_queue.recent(limit=1000, status="failed")),
    }


@app.post("/print/order", response_model=JobResponse, status_code=202)
def print_order(ticket: OrderTicket):
    """列印點餐單 (立即回傳 job，實際列印在背景依序進行)"""
    title, _ = render.headline_for(ticket)
    data = escpos.build_job(render.render_order(ticket))
    return _job_out(print_queue.submit("order", f"{title} {ticket.order_id}", data))


@app.post("/print/test", response_model=JobResponse, status_code=202)
def print_test():
    """印一張測試單，確認中文字型、切紙正常"""
    return _job_out(print_queue.submit("test", "測試列印", escpos.build_job(render.render_test())))


@app.post("/preview/order", responses={200: {"content": {"image/png": {}}}})
def preview_order(ticket: OrderTicket):
    """不送印，回傳單據的 PNG 預覽 (調整版面用)"""
    buf = io.BytesIO()
    render.render_order(ticket).save(buf, format="PNG")
    return Response(buf.getvalue(), media_type="image/png")


@app.get("/jobs", response_model=List[JobResponse])
def list_jobs(limit: int = Query(50, le=200), status: Optional[str] = None):
    return [_job_out(j) for j in print_queue.recent(limit, status)]


@app.get("/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str):
    job = print_queue.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return _job_out(job)


@app.post("/jobs/{job_id}/retry", response_model=JobResponse, status_code=202)
def retry_job(job_id: str):
    """重印失敗 (或已完成) 的工作"""
    job = print_queue.retry(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return _job_out(job)
