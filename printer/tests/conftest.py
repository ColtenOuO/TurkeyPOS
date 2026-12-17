"""
容器裡有 fonts-noto-cjk；在沒有 Noto 字型的開發機上跑測試時，
改用系統內任一套 CJK 字型，避免 import 設定時就找不到字型。
"""
import os

_FALLBACK_FONTS = [
    "/System/Library/Fonts/Hiragino Sans GB.ttc",  # macOS
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
]

if not os.path.exists("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
    for path in _FALLBACK_FONTS:
        if os.path.exists(path):
            os.environ.setdefault("PRINTER_FONT_REGULAR", path)
            os.environ.setdefault("PRINTER_FONT_BOLD", path)
            break
