# printer/printer_service/transport.py
"""
把列印工作送到印表機。USB 走 libusb，網路 (Wi-Fi) 印表機走 TCP 9100。
每種傳輸方式都提供 describe() / probe() / send(data) → 實際使用的傳輸方式描述
"""
import logging
import socket

import usb.core
import usb.util

from printer_service.config import settings

logger = logging.getLogger(__name__)

USB_CHUNK = 4096
CLOSE_WAIT_SEC = 1.5


class PrinterError(Exception):
    def __init__(self, message: str, sent: bool = True):
        super().__init__(message)
        # 是否可能已有資料送到印表機。為 False (例如連不上) 才可以自動重試，否則會重複出單
        self.sent = sent


class UsbTransport:
    """
    Kickpi 的核心沒有編 usblp (CONFIG_USB_PRINTER)，不會出現 /dev/usb/lp0，
    所以直接用 libusb 對 bulk OUT endpoint 寫入。
    每次列印都重新找裝置，印表機被拔掉再插回去也能繼續印。
    """

    def __init__(self, vid: int, pid: int, timeout_sec: float):
        self.vid, self.pid = vid, pid
        self.timeout_ms = int(timeout_sec * 1000)

    def describe(self) -> str:
        return f"usb {self.vid:04x}:{self.pid:04x}"

    def _find(self):
        dev = usb.core.find(idVendor=self.vid, idProduct=self.pid)
        if dev is None:
            raise PrinterError(f"找不到 USB 印表機 ({self.vid:04x}:{self.pid:04x})，請確認電源與連接線", sent=False)
        return dev

    def probe(self) -> bool:
        try:
            self._find()
            return True
        except (PrinterError, usb.core.USBError):
            return False

    def probe_all(self) -> dict[str, bool]:
        return {self.describe(): self.probe()}

    def send(self, data: bytes) -> str:
        dev = self._find()
        try:
            try:
                cfg = dev.get_active_configuration()
            except usb.core.USBError:
                dev.set_configuration()
                cfg = dev.get_active_configuration()

            intf = cfg[(0, 0)]
            if dev.is_kernel_driver_active(intf.bInterfaceNumber):
                dev.detach_kernel_driver(intf.bInterfaceNumber)

            ep = usb.util.find_descriptor(
                intf,
                custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT,
            )
            if ep is None:
                raise PrinterError("印表機沒有可寫入的 USB endpoint")

            for i in range(0, len(data), USB_CHUNK):
                ep.write(data[i:i + USB_CHUNK], timeout=self.timeout_ms)
        except usb.core.USBError as e:
            raise PrinterError(f"USB 傳送失敗：{e}") from e
        finally:
            usb.util.dispose_resources(dev)
        return self.describe()


class TcpTransport:
    def __init__(self, host: str, port: int, timeout_sec: float):
        self.host, self.port, self.timeout = host, port, timeout_sec

    def describe(self) -> str:
        return f"tcp {self.host}:{self.port}"

    def probe(self) -> bool:
        try:
            socket.create_connection((self.host, self.port), timeout=self.timeout).close()
            return True
        except OSError:
            return False

    def probe_all(self) -> dict[str, bool]:
        return {self.describe(): self.probe()}

    def send(self, data: bytes) -> str:
        try:
            s = socket.create_connection((self.host, self.port), timeout=self.timeout)
        except OSError as e:
            raise PrinterError(f"連線印表機 {self.host}:{self.port} 失敗：{e}", sent=False) from e

        try:
            s.sendall(data)
            # 送完先半關閉 (送 FIN)，等印表機那端關閉再斷線。直接 close 時若有印表機回傳的未讀資料
            # (自動狀態回報等)，核心會改送 RST，可能讓印表機丟掉還沒處理完的資料而掉單
            s.shutdown(socket.SHUT_WR)
            s.settimeout(CLOSE_WAIT_SEC)
            try:
                while s.recv(1024):
                    pass
            except socket.timeout:
                pass  # 印表機不主動關閉連線也沒關係，等一下就結束
        except OSError as e:
            raise PrinterError(f"傳送到印表機 {self.host}:{self.port} 失敗：{e}") from e
        finally:
            s.close()
        return self.describe()


class FallbackTransport:
    """
    依序嘗試多種傳輸方式 (預設 Wi-Fi → USB)。
    只有「連不上、確定沒送出任何資料」才換下一種；已送出部分資料就直接回報失敗，
    否則同一張單會從兩條路各印一次。
    """

    def __init__(self, *transports):
        self.transports = transports

    def describe(self) -> str:
        return " → ".join(t.describe() for t in self.transports)

    def probe(self) -> bool:
        return any(t.probe() for t in self.transports)

    def probe_all(self) -> dict[str, bool]:
        return {name: ok for t in self.transports for name, ok in t.probe_all().items()}

    def send(self, data: bytes) -> str:
        errors = []
        for t in self.transports:
            try:
                return t.send(data)
            except PrinterError as e:
                if e.sent:
                    raise
                logger.warning("%s 連不上，改用下一種方式：%s", t.describe(), e)
                errors.append(str(e))
        raise PrinterError("；".join(errors), sent=False)


def from_settings():
    """
    PRINTER_TRANSPORT:
      auto (預設)：有設定 PRINTER_TCP_HOST 就先走 Wi-Fi，連不上再走 USB；沒設定就只走 USB
      tcp / usb：只用指定的方式
    """
    mode = settings.PRINTER_TRANSPORT
    if mode not in ("auto", "tcp", "usb"):
        raise ValueError(f"PRINTER_TRANSPORT 必須是 auto / tcp / usb，目前為 {mode!r}")

    vid, pid = settings.usb_ids
    usb_t = UsbTransport(vid, pid, settings.PRINTER_TIMEOUT_SEC)
    if mode == "usb":
        return usb_t

    if not settings.PRINTER_TCP_HOST:
        if mode == "tcp":
            raise ValueError("PRINTER_TRANSPORT=tcp 時必須設定 PRINTER_TCP_HOST")
        return usb_t
    tcp_t = TcpTransport(settings.PRINTER_TCP_HOST, settings.PRINTER_TCP_PORT, settings.PRINTER_TIMEOUT_SEC)
    return tcp_t if mode == "tcp" else FallbackTransport(tcp_t, usb_t)
