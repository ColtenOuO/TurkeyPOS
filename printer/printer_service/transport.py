# printer/printer_service/transport.py
"""把列印工作送到印表機。USB 走 libusb，網路印表機走 TCP 9100"""
import logging
import socket

import usb.core
import usb.util

from printer_service.config import settings

logger = logging.getLogger(__name__)

USB_CHUNK = 4096


class PrinterError(Exception):
    pass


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
            raise PrinterError(f"找不到 USB 印表機 ({self.vid:04x}:{self.pid:04x})，請確認電源與連接線")
        return dev

    def probe(self) -> bool:
        try:
            self._find()
            return True
        except (PrinterError, usb.core.USBError):
            return False

    def send(self, data: bytes):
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

    def send(self, data: bytes):
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout) as s:
                s.sendall(data)
        except OSError as e:
            raise PrinterError(f"連線印表機 {self.host}:{self.port} 失敗：{e}") from e


def from_settings():
    if settings.PRINTER_TRANSPORT == "tcp":
        if not settings.PRINTER_TCP_HOST:
            raise ValueError("PRINTER_TRANSPORT=tcp 時必須設定 PRINTER_TCP_HOST")
        return TcpTransport(settings.PRINTER_TCP_HOST, settings.PRINTER_TCP_PORT, settings.PRINTER_TIMEOUT_SEC)
    vid, pid = settings.usb_ids
    return UsbTransport(vid, pid, settings.PRINTER_TIMEOUT_SEC)
