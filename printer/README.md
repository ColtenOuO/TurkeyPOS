# 列印服務 (printer)

> 這份 README 寫給接手修改這個模組的 agent／開發者。修改前請先讀完「背景」與「不能動的約束」。

## 背景

- **主機**：Kickpi 開發板（Rockchip RK3568，ARM64，Ubuntu 20.04，核心 5.10.160）。TurkeyPOS 全部以 docker compose 跑在上面。
- **印表機**：芯燁 Xprinter XP-N160II，80mm 熱敏、ESC/POS 相容、自動切紙。同一台同時接 **Wi-Fi**（`192.168.2.169:9100`，MAC `A4:B0:39:EC:D6:64`）與 **USB**（`lsusb` 顯示 `0483:5743`）。預設走 Wi-Fi，連不上時改走 USB。
- **流程**：POS 點餐送出 → 後端 (`api`) 建立訂單 → 背景呼叫本服務 `POST /print/order` → 排版、轉 ESC/POS、排隊送印。

本服務是獨立容器 (`turkey_printer`)，**不連資料庫**：列印內容由後端組好送來 (`app/services/printer.py`)，這裡只管排版與送印。

## 為什麼用點陣圖列印

這台印表機是中國大陸版，內建字型以 GBK/GB18030 為主，直接送繁體中文可能缺字或印出簡體字形。因此：

1. 用 Pillow 把整張單據畫成黑白圖（字型：Noto Sans CJK **TC**，容器內安裝 `fonts-noto-cjk`）。
2. 轉成 ESC/POS `GS v 0` raster 指令。
3. 用 libusb (pyusb) 直接寫入印表機的 bulk OUT endpoint。

## 為什麼不用 /dev/usb/lp0

Kickpi 的核心沒有編 `usblp`（`CONFIG_USB_PRINTER is not set`，`modprobe usblp` 也找不到），所以不會有 `/dev/usb/lp0`。
改用 libusb，容器掛載整個 `/dev/bus/usb` 並以 `device_cgroup_rules: c 189:* rmw` 開放 USB 裝置，印表機拔掉重插 (裝置編號改變) 也不用重啟容器。

## 檔案

| 檔案 | 說明 |
|---|---|
| `printer_service/main.py` | HTTP API |
| `printer_service/render.py` | 排版：`render_order(ticket) → Image` |
| `printer_service/escpos.py` | 轉換：`build_job(image) → bytes` (`ESC @` + raster 分段 + 走紙 + 切紙) |
| `printer_service/transport.py` | 送出：`TcpTransport` (Wi-Fi) / `UsbTransport` / `FallbackTransport` (依序嘗試)，皆為 `send(bytes) → 實際走的方式` |
| `printer_service/jobs.py` | 佇列：單一 worker thread 依序送印，保留最近 200 筆工作供查詢 / 重印 |
| `print-usb.mjs` | 最早的 Node.js 原型 (寫 `/dev/usb/lp0`)，已由本服務取代，僅供參考 |

## API

| Method | Path | 說明 |
|---|---|---|
| `POST` | `/print/order` | 列印點餐單，立即回 `202` + job，實際列印在背景 |
| `POST` | `/print/test` | 印測試單 |
| `POST` | `/preview/order` | 不送印，回傳單據 PNG（調版面用） |
| `GET` | `/jobs?status=failed` | 最近的列印工作 |
| `GET` | `/jobs/{id}` | 單一工作狀態：`queued` / `printing` / `done` / `failed`，`via` 為實際走的方式 |
| `POST` | `/jobs/{id}/retry` | 重印 |
| `GET` | `/health` | 各傳輸方式是否連得上 (`routes`)、任一可用即 `online`、失敗工作數 |

POS 後端另有 `POST /api/v1/orders/{order_id}/print`（需登入）可重印任一訂單。

連接埠只綁 `127.0.0.1:8100`（本服務沒有驗證），在 Kickpi 上測試：

```bash
curl -X POST localhost:8100/print/test
curl localhost:8100/health
```

## 單據內容

- **標題**（80px 粗體）：內用 `5 桌`、外帶 `外帶`、預定單 `#48213`；右側反白標籤 `內用`/`外帶`/`外送`/`自取`
- 店名 + 分店、下單時間、單號（訂單 UUID 前 6 碼，預定單則用訂單編號）
- 預定單另印：取餐時間、姓名電話、單位、地址
- 品項（44px 粗體）＋ 數量靠右；客製選項 `+ 少辣`；價格 0 的品項標 `※ 時價`；過長品名自動換行
- 合計：`共 N 道 / M 份`、`合計 $X`，有時價品項時加註「另有時價 N 項，金額另計」

## 設定 (環境變數)

| 變數 | 預設 | 說明 |
|---|---|---|
| `PRINTER_TRANSPORT` | `auto` | `auto`：先 Wi-Fi 再 USB (未設 `PRINTER_TCP_HOST` 則只走 USB)；`tcp`、`usb`：只用該方式 |
| `PRINTER_TCP_HOST` / `PRINTER_TCP_PORT` | — / `9100` | Wi-Fi 出單機，寫在專案根目錄的 `.env` |
| `PRINTER_USB_ID` | `0483:5743` | `lsusb` 的 vendor:product |
| `PRINTER_TIMEOUT_SEC` | `5` | USB 寫入 / TCP 連線逾時 |
| `PRINTER_SHOP_NAME` | `阿不拉海鮮` | 單據上的店名 |

## 不能動的約束

- **不要改回印表機內建文字模式列印中文**。英數字也一律走點陣圖，保持單一路徑。
- **`WIDTH` 必須是 8 的倍數**，且不能超過 576。
- **寫入同一台印表機必須序列化**（目前由 `PrintQueue` 的單一 worker 保證）。
- **ARM64**：新增套件要確認有 linux-arm64 wheel 或能在板子上編譯。
- 不要引入 CUPS 或系統列印服務；只送 raw ESC/POS。
- 列印失敗不能影響點餐：後端送印放在 background task，失敗只記 log，可再重印。
- **已送出部分資料的失敗不可自動重試、也不可改走另一條路**（`PrinterError.sent == True`），否則會重複出單。只有「連不上」才會重試或改走 USB。
- TCP 送完不要立刻關閉連線：先 `shutdown(SHUT_WR)` 再等印表機關閉（最多 1.5 秒），否則可能送出 RST 造成掉單。

## Wi-Fi 注意事項

- 曾發生 IP 衝突：出單機原本設 `192.168.2.200`，但該位址被 Bambu 3D 印表機 (`x2d`) 佔用，出單機完全連不到。請在路由器為出單機保留固定 IP。
- Wi-Fi 模組 (WF-B30D) 出廠為 AP 模式（SSID `Printer`、`http://10.10.100.254`），要從該網頁設定成 STA 模式連到店內網路。

## 測試

```bash
cd printer && pytest            # 開發機沒有 Noto 字型時會自動改用系統 CJK 字型
docker compose exec printer pytest
```

## 待辦

1. 多台印表機：依站別（後廚 / 櫃檯）分流，每台一個佇列。
2. 狀態查詢：`DLE EOT n` 查缺紙、開蓋。
3. 前端：廚房畫面加「重印」按鈕、印表機離線提示（呼叫 `/api/v1/orders/{id}/print` 與 `/health`）。
4. 櫃檯收據版型（單價、小計、收款找零）。
