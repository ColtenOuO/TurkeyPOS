# printer/printer_service/render.py
"""
把點餐單畫成 576 點寬的黑白圖。

不用印表機內建字型：這台是大陸版，內建 GBK 字型印繁中會缺字或變簡體字形，
所以整張單都在伺服器端畫成圖再用 raster 指令送出。
"""
from datetime import datetime
from functools import lru_cache
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

from printer_service.config import settings
from printer_service.schemas import OrderTicket

WIDTH = 576  # 80mm 紙、可印寬 72mm、203dpi，必須是 8 的倍數
PAD = 16
CONTENT_W = WIDTH - PAD * 2

ITEM_SIZE = 40
COL_GAP = 24  # 品名 / 單價 / 數量 三欄之間的間距

# 不可出現在行首的標點，換行時連同前一個字一起移到下一行
NO_LINE_START = set("）)」』】〕，,。.、：:；;！!？?")

ORDER_TYPE_LABELS = {"dine_in": "內用", "takeout": "外帶", "delivery": "外送"}


@lru_cache(maxsize=None)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = settings.PRINTER_FONT_BOLD if bold else settings.PRINTER_FONT_REGULAR
    # ttc 依序收了多種語系的字面，挑出繁中那一個；找不到就用第一個
    index = 0
    while True:
        try:
            f = ImageFont.truetype(path, size, index=index)
        except OSError:
            break
        if f.getname()[0] == settings.PRINTER_FONT_FAMILY:
            return f
        index += 1
    return ImageFont.truetype(path, size)


class Canvas:
    """由上往下排版，高度不夠時自動加長，最後裁到實際用到的高度"""

    def __init__(self):
        self.img = Image.new("L", (WIDTH, 1200), 255)
        self.draw = ImageDraw.Draw(self.img)
        self.y = PAD

    def _ensure(self, height: int):
        need = self.y + height + PAD
        if need <= self.img.height:
            return
        grown = Image.new("L", (WIDTH, max(need, self.img.height * 2)), 255)
        grown.paste(self.img, (0, 0))
        self.img = grown
        self.draw = ImageDraw.Draw(self.img)

    def gap(self, h: int):
        self.y += h

    def rule(self, thickness: int = 3, gap: int = 12):
        self._ensure(thickness + gap * 2)
        self.y += gap
        self.draw.rectangle((PAD, self.y, WIDTH - PAD - 1, self.y + thickness - 1), fill=0)
        self.y += thickness + gap

    def text(self, s: str, size: int, bold: bool = False, indent: int = 0, right: Optional[str] = None):
        """寫一段會自動換行的文字；right 會靠右放在第一行 (例如數量)"""
        f = rf = font(size, bold)
        right_w = int(self.draw.textlength(right, font=rf)) + 16 if right else 0

        lines = wrap(self.draw, s, f, CONTENT_W - indent - right_w)
        line_h = int(size * 1.3)
        self._ensure(line_h * len(lines))
        for i, line in enumerate(lines):
            self.draw.text((PAD + indent, self.y), line, font=f, fill=0)
            if i == 0 and right:
                self.draw.text((WIDTH - PAD, self.y), right, font=rf, fill=0, anchor="ra")
            self.y += line_h

    def item(self, name: str, price: str, qty: str, price_w: int, qty_w: int):
        """品項列：品名 (過長自動換行) | 單價 | 數量，價格與數量各自靠右對齊成欄"""
        f = font(ITEM_SIZE, True)
        qty_x = WIDTH - PAD
        price_x = qty_x - qty_w - COL_GAP

        lines = wrap(self.draw, name, f, price_x - price_w - COL_GAP - PAD)
        line_h = int(ITEM_SIZE * 1.3)
        self._ensure(line_h * len(lines))
        self.draw.text((price_x, self.y), price, font=f, fill=0, anchor="ra")
        self.draw.text((qty_x, self.y), qty, font=f, fill=0, anchor="ra")
        for line in lines:
            self.draw.text((PAD, self.y), line, font=f, fill=0)
            self.y += line_h

    def headline(self, s: str, tag: str):
        """大字標題 (桌號 / 單號)，右側放反白的類型標籤"""
        f = font(80, True)
        tf = font(36, True)
        h = 96
        self._ensure(h)
        self.draw.text((PAD, self.y + h // 2), s, font=f, fill=0, anchor="lm")

        tw = int(self.draw.textlength(tag, font=tf))
        x1, x0 = WIDTH - PAD, WIDTH - PAD - tw - 28
        y0, y1 = self.y + h // 2 - 30, self.y + h // 2 + 30
        self.draw.rounded_rectangle((x0, y0, x1, y1), radius=8, fill=0)
        self.draw.text(((x0 + x1) // 2, (y0 + y1) // 2), tag, font=tf, fill=255, anchor="mm")
        self.y += h

    def result(self) -> Image.Image:
        return self.img.crop((0, 0, WIDTH, self.y + PAD))


def wrap(draw: ImageDraw.ImageDraw, s: str, f: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    """中文可在任意字元斷行，所以逐字累加，超過寬度就換行"""
    lines, cur = [], ""
    for ch in s:
        if cur and draw.textlength(cur + ch, font=f) > max_w:
            if ch in NO_LINE_START and len(cur) > 1:
                lines.append(cur[:-1])
                cur = cur[-1] + ch
            else:
                lines.append(cur)
                cur = ch.lstrip()
        else:
            cur += ch
    return lines + [cur] if cur or not lines else lines


def fmt_time(dt: datetime) -> str:
    return dt.strftime("%m/%d %H:%M")


def fmt_price(unit_price: float, custom: bool = False) -> str:
    """
    品項單價 (已含客製選項加價)。
    收銀台自訂的價格加 * (單據最下方註明 * 表示時價)；未定價的 0 元品項印「時價」
    """
    if custom:
        return f"${unit_price:,.0f}*"
    return "時價" if unit_price == 0 else f"${unit_price:,.0f}"


def headline_for(t: OrderTicket) -> tuple[str, str]:
    if t.is_reservation:
        tag = "外送" if t.order_type == "delivery" else "自取"
        return f"#{t.order_no or '—'}", tag
    if t.order_type == "takeout":
        return "外帶", "外帶"
    return (f"{t.table_number} 桌" if t.table_number else "內用"), "內用"


def render_order(t: OrderTicket) -> Image.Image:
    c = Canvas()

    title, tag = headline_for(t)
    c.headline(title, tag)

    shop = " ".join(s for s in (settings.PRINTER_SHOP_NAME, t.store_name) if s)
    c.text(shop, 28)
    if t.is_reservation:
        c.text(f"下單 {fmt_time(t.created_at)}", 28)
    else:
        c.text(f"{fmt_time(t.created_at)}　單號 {t.order_id.replace('-', '')[:6].upper()}", 28)

    # 預定單：取餐時間與顧客資料
    if t.is_reservation:
        c.rule(2, 10)
        if t.pickup_time:
            c.text(f"取餐 {fmt_time(t.pickup_time)}", 40, bold=True)
        cust = t.customer
        if cust:
            c.text("　".join(s for s in (cust.name, cust.phone) if s), 34, bold=True)
            if cust.unit:
                c.text(f"單位：{cust.unit}", 30)
            if cust.address:
                c.text(f"地址：{cust.address}", 30)

    c.rule(4, 14)

    # 單價、數量欄寬取這張單最寬的值，整欄靠右對齊
    rows = [(item, fmt_price(item.unit_price, item.custom_price), f"x{item.quantity}") for item in t.items]
    f = font(ITEM_SIZE, True)
    price_w = max(int(c.draw.textlength(price, font=f)) for _, price, _ in rows)
    qty_w = max(int(c.draw.textlength(qty, font=f)) for _, _, qty in rows)

    for item, price, qty in rows:
        c.item(item.name, price, qty, price_w, qty_w)
        for opt in item.options:
            c.text(f"+ {opt}", 32, indent=24)
        c.gap(10)

    c.rule(4, 4)

    dishes = len(t.items)
    portions = sum(i.quantity for i in t.items)
    market = sum(1 for i in t.items if i.unit_price == 0 and not i.custom_price)
    c.text(f"共 {dishes} 道 / {portions} 份", 32, bold=True, right=f"合計 ${t.total_price:,.0f}")
    if market:
        c.text(f"另有時價 {market} 項，金額另計", 28)
    if any(i.custom_price for i in t.items):
        c.text("* 表示時價", 28)

    return c.result()


def render_test() -> Image.Image:
    c = Canvas()
    c.headline("測試", "列印")
    c.text(settings.PRINTER_SHOP_NAME, 28)
    c.text(datetime.now().strftime("%Y/%m/%d %H:%M:%S"), 28)
    c.rule(4, 14)
    c.text("繁體中文：鮑魚、海參、虎斑、龍蝦", 36, bold=True)
    c.text("ABC abc 0123456789 $1,234", 32)
    return c.result()
