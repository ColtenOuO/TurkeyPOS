import threading
import time
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from printer_service import escpos, render
from printer_service.jobs import PrintQueue
from printer_service.schemas import OrderTicket
from printer_service.transport import PrinterError


def make_ticket(**overrides) -> OrderTicket:
    data = {
        "order_id": "3f9a2c1e-0000-0000-0000-000000000000",
        "order_type": "dine_in",
        "table_number": "5",
        "store_name": "總店",
        "created_at": datetime(2026, 12, 18, 19, 32),
        "items": [
            {"name": "川燙白蝦", "quantity": 2, "unit_price": 300},
            {"name": "活龍蝦", "quantity": 1, "unit_price": 0},
        ],
        "total_price": 600,
    }
    data.update(overrides)
    return OrderTicket(**data)


class FakeTransport:
    """記錄送出的資料；fail=True 時模擬印表機離線"""

    def __init__(self, fail=False, delay=0.0):
        self.fail, self.delay = fail, delay
        self.sent = []
        self.active = 0
        self.max_active = 0
        self._lock = threading.Lock()

    def describe(self):
        return "fake"

    def probe(self):
        return not self.fail

    def send(self, data):
        with self._lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        time.sleep(self.delay)
        with self._lock:
            self.active -= 1
        if self.fail:
            raise PrinterError("printer offline")
        self.sent.append(data)


def wait_for(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return
        time.sleep(0.01)
    raise AssertionError("timeout")


# ---------- ESC/POS ----------

def test_raster_header_and_size():
    img = Image.new("L", (render.WIDTH, 450), 255)
    img.putpixel((0, 0), 0)  # 左上角一個黑點

    raster = escpos.to_raster(img)

    bpr = render.WIDTH // 8
    # 450 行切成 200 + 200 + 50 三段，每段 8 bytes header
    assert len(raster) == bpr * 450 + 8 * 3
    assert raster[:8] == bytes([0x1D, 0x76, 0x30, 0x00, bpr, 0, 200, 0])
    assert raster[8] == 0x80  # MSB = 最左邊的點、1 = 印黑
    assert raster[9] == 0x00


def test_build_job_initializes_and_cuts():
    job = escpos.build_job(Image.new("L", (render.WIDTH, 10), 255))
    assert job.startswith(escpos.INIT)
    assert job.endswith(escpos.FEED + escpos.CUT)


def test_raster_rejects_width_not_multiple_of_8():
    with pytest.raises(ValueError):
        escpos.to_raster(Image.new("L", (570, 10), 255))


# ---------- 排版 ----------

@pytest.mark.parametrize("overrides, expected", [
    ({}, ("5 桌", "內用")),
    ({"order_type": "takeout", "table_number": "Takeout"}, ("外帶", "外帶")),
    ({"is_reservation": True, "order_type": "delivery", "order_no": "12345"}, ("#12345", "外送")),
    ({"is_reservation": True, "order_type": "takeout", "order_no": "12345"}, ("#12345", "自取")),
])
def test_headline(overrides, expected):
    assert render.headline_for(make_ticket(**overrides)) == expected


@pytest.mark.parametrize("price, custom, expected", [
    (300, False, "$300"),
    (1280, False, "$1,280"),
    (350.0, False, "$350"),
    (0, False, "時價"),
    (520, True, "$520*"),  # 收銀台自訂價
    (0, True, "$0*"),      # 自訂成 0 元也照實印出，不當成未定價的時價
])
def test_fmt_price(price, custom, expected):
    assert render.fmt_price(price, custom) == expected


def test_custom_price_adds_footnote():
    plain = render.render_order(make_ticket(items=[{"name": "活龍蝦", "quantity": 1, "unit_price": 0}]))
    custom = render.render_order(make_ticket(items=[
        {"name": "活龍蝦", "quantity": 1, "unit_price": 1200, "custom_price": True},
    ]))
    # 前者有「另有時價…」一行，後者改為「* 表示時價」一行，高度相同代表兩者擇一出現
    assert plain.height == custom.height
    both = render.render_order(make_ticket(items=[
        {"name": "活龍蝦", "quantity": 1, "unit_price": 0},
        {"name": "倒吊魚", "quantity": 1, "unit_price": 800, "custom_price": True},
    ]))
    assert both.height > custom.height


def test_wrap_never_starts_line_with_closing_punctuation():
    from PIL import ImageDraw
    draw = ImageDraw.Draw(Image.new("L", (render.WIDTH, 10)))
    f = render.font(render.ITEM_SIZE, True)
    # 寬度剛好放得下「清蒸沙公（季節性」，「）」原本會被擠到下一行
    max_w = int(draw.textlength("清蒸沙公（季節性", font=f))

    lines = render.wrap(draw, "清蒸沙公（季節性）", f, max_w)

    assert lines == ["清蒸沙公（季節", "性）"]


def test_render_width_and_height_grows_with_items():
    small = render.render_order(make_ticket())
    big = render.render_order(make_ticket(items=[{"name": f"菜{i}", "quantity": 1, "unit_price": 100}
                                                 for i in range(40)]))
    assert small.width == big.width == render.WIDTH
    assert big.height > small.height


def test_long_item_name_wraps_instead_of_overflowing():
    short = render.render_order(make_ticket(items=[{"name": "炒蛤蜊", "quantity": 1, "unit_price": 250}]))
    long = render.render_order(make_ticket(items=[{"name": "曼波魚炒鯊魚" * 4, "quantity": 1, "unit_price": 400}]))
    assert long.height > short.height


def test_render_reservation_with_customer():
    img = render.render_order(make_ticket(
        is_reservation=True, order_type="delivery", order_no="12345",
        pickup_time=datetime(2026, 12, 18, 20, 0),
        customer={"name": "王小明", "phone": "0912345678", "unit": "XX 公司", "address": "台北市信義路一段一號"},
    ))
    assert img.width == render.WIDTH


# ---------- 佇列 ----------

def test_queue_prints_one_job_at_a_time():
    t = FakeTransport(delay=0.02)
    q = PrintQueue(t)
    q.start()
    jobs = [q.submit("order", str(i), bytes([i])) for i in range(10)]
    wait_for(lambda: all(j.status == "done" for j in jobs))
    q.stop()

    assert t.sent == [bytes([i]) for i in range(10)]  # 依序、完整
    assert t.max_active == 1  # 從未同時寫入


def test_failed_job_is_kept_and_can_be_retried():
    t = FakeTransport(fail=True)
    q = PrintQueue(t)
    q.start()
    job = q.submit("order", "5 桌", b"data")
    wait_for(lambda: job.status == "failed")
    assert job.error == "printer offline"
    assert q.recent(status="failed") == [job]

    t.fail = False  # 印表機恢復
    q.retry(job.id)
    wait_for(lambda: job.status == "done")
    q.stop()

    assert job.attempts == 2
    assert job.error is None
    assert t.sent == [b"data"]


# ---------- API ----------

@pytest.fixture
def client(monkeypatch):
    from printer_service import main
    fake = FakeTransport()
    q = PrintQueue(fake)
    monkeypatch.setattr(main, "print_queue", q)
    with TestClient(main.app) as c:  # lifespan 會啟動 / 停止 q 的 worker
        yield c, fake


def test_print_order_returns_job_and_prints(client):
    c, fake = client
    res = c.post("/print/order", json=make_ticket().model_dump(mode="json"))

    assert res.status_code == 202
    job_id = res.json()["id"]
    wait_for(lambda: c.get(f"/jobs/{job_id}").json()["status"] == "done")
    assert fake.sent[0].startswith(escpos.INIT)


def test_print_order_rejects_empty_items(client):
    c, _ = client
    body = make_ticket().model_dump(mode="json")
    body["items"] = []
    assert c.post("/print/order", json=body).status_code == 422


def test_preview_returns_png(client):
    c, fake = client
    res = c.post("/preview/order", json=make_ticket().model_dump(mode="json"))
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/png"
    assert fake.sent == []  # 預覽不送印


def test_unknown_job_404(client):
    c, _ = client
    assert c.get("/jobs/nope").status_code == 404
    assert c.post("/jobs/nope/retry").status_code == 404
