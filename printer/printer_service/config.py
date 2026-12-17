# printer/printer_service/config.py
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # auto: 先走 Wi-Fi (PRINTER_TCP_HOST)，連不上再走 USB；沒設定 PRINTER_TCP_HOST 時只走 USB
    # tcp:  只走 Wi-Fi / 網路 (RAW 9100)
    # usb:  只走 USB，直接用 libusb 寫入 (Kickpi 核心沒有 usblp，不會有 /dev/usb/lp0)
    PRINTER_TRANSPORT: str = "auto"
    PRINTER_USB_ID: str = "0483:5743"  # Xprinter XP-N160II，lsusb 看到的 vendor:product
    PRINTER_TCP_HOST: str = ""
    PRINTER_TCP_PORT: int = 9100
    PRINTER_TIMEOUT_SEC: float = 5.0

    PRINTER_SHOP_NAME: str = "阿不拉海鮮"

    # 字型：Debian 的 fonts-noto-cjk。ttc 內含日/韓/簡/繁多種字面，依 FAMILY 挑繁中
    PRINTER_FONT_REGULAR: str = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
    PRINTER_FONT_BOLD: str = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
    PRINTER_FONT_FAMILY: str = "Noto Sans CJK TC"

    model_config = SettingsConfigDict(extra="ignore")

    @property
    def usb_ids(self) -> tuple[int, int]:
        vid, pid = self.PRINTER_USB_ID.split(":")
        return int(vid, 16), int(pid, 16)


settings = Settings()
