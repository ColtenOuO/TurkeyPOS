# printer/printer_service/escpos.py
"""把黑白點陣圖轉成 ESC/POS 列印工作 (GS v 0 raster)"""
from PIL import Image

# 分段送，每段最多 STRIP 行，避免印表機緩衝區塞爆
STRIP = 200

INIT = b"\x1b\x40"            # ESC @     初始化
FEED = b"\x1b\x64\x04"        # ESC d 4   走紙 4 行
CUT = b"\x1d\x56\x42\x00"     # GS V B 0  切紙


def to_raster(img: Image.Image) -> bytes:
    width, height = img.size
    if width % 8:
        raise ValueError("影像寬度必須是 8 的倍數")

    # 灰階 < 128 視為黑點；mode "1" 打包後 MSB 為最左邊的點，1 = 印黑
    bits = img.convert("L").point(lambda p: 255 if p < 128 else 0, mode="1").tobytes()
    bpr = width // 8

    chunks = []
    for y0 in range(0, height, STRIP):
        h = min(STRIP, height - y0)
        header = bytes([0x1D, 0x76, 0x30, 0x00, bpr & 0xFF, bpr >> 8, h & 0xFF, h >> 8])
        chunks.append(header + bits[y0 * bpr:(y0 + h) * bpr])
    return b"".join(chunks)


def build_job(img: Image.Image) -> bytes:
    return INIT + to_raster(img) + FEED + CUT
