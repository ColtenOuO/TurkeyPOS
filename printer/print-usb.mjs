// 在 Kickpi (RK3568) 上把單據畫成點陣圖，透過 USB (/dev/usb/lp0) 送到 ESC/POS 熱敏印表機
// 安裝：sudo apt install fonts-noto-cjk && npm i @napi-rs/canvas
// 執行：node print-usb.mjs

import { createCanvas, GlobalFonts } from '@napi-rs/canvas';
import fs from 'node:fs/promises';

const DEVICE = process.env.PRINTER_DEV || '/dev/usb/lp0'; // 建議改成 udev 固定名稱，例如 /dev/printer-kitchen
const WIDTH = 576; // 80mm 紙、可印寬 72mm、203dpi → 576 點（必須是 8 的倍數）

// 中文字型：Debian/Ubuntu 安裝 fonts-noto-cjk 後的路徑，若不同請用 `fc-list | grep CJK` 查
GlobalFonts.registerFromPath('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', 'CJK');
GlobalFonts.registerFromPath('/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc', 'CJKBold');

// ---------- 1. 排版：把單據畫成圖 ----------
function renderTicket({ table, station, time, items }) {
  const pad = 8;
  const lineH = 48;
  let noteLines = items.filter(i => i.note).length;
  const height = 150 + items.length * lineH + noteLines * 36 + 40;

  const canvas = createCanvas(WIDTH, height);
  const g = canvas.getContext('2d');
  g.fillStyle = '#fff';
  g.fillRect(0, 0, WIDTH, height);
  g.fillStyle = '#000';

  g.font = '80px CJKBold';
  g.fillText(`${table} 桌`, pad, 84);
  g.font = '28px CJK';
  g.fillText(`${station}　${time}`, pad, 126);
  g.fillRect(pad, 140, WIDTH - pad * 2, 3);

  let y = 140 + lineH;
  for (const it of items) {
    g.font = '40px CJKBold';
    g.fillText(it.name, pad, y);
    const q = `x${it.qty}`;
    g.fillText(q, WIDTH - pad - g.measureText(q).width, y);
    y += lineH;
    if (it.note) {
      g.font = '30px CJK';
      g.fillText(`  ※ ${it.note}`, pad, y - 12);
      y += 36;
    }
  }
  return g.getImageData(0, 0, WIDTH, height);
}

// ---------- 2. 轉成 ESC/POS raster (GS v 0) ----------
// 分段送，每段最多 STRIP 行，避免部分印表機緩衝區塞爆
const STRIP = 200;

function toRaster({ width, height, data }) {
  const bpr = width / 8; // 每行 bytes
  const chunks = [];
  for (let y0 = 0; y0 < height; y0 += STRIP) {
    const h = Math.min(STRIP, height - y0);
    const bits = Buffer.alloc(bpr * h);
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < width; x++) {
        const i = ((y0 + y) * width + x) * 4;
        const lum = 0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2];
        if (lum < 128) bits[y * bpr + (x >> 3)] |= 0x80 >> (x & 7); // 1 = 印黑
      }
    }
    const header = Buffer.from([0x1d, 0x76, 0x30, 0x00, bpr & 0xff, bpr >> 8, h & 0xff, h >> 8]);
    chunks.push(header, bits);
  }
  return Buffer.concat(chunks);
}

function buildJob(imageData) {
  return Buffer.concat([
    Buffer.from([0x1b, 0x40]),             // ESC @   初始化
    toRaster(imageData),
    Buffer.from([0x1b, 0x64, 0x04]),       // ESC d 4 走紙 4 行
    Buffer.from([0x1d, 0x56, 0x42, 0x00]), // GS V B 0 切紙
  ]);
}

// ---------- 3. 送出：寫入 USB 裝置檔，用佇列確保同一時間只有一張 ----------
let queue = Promise.resolve();
export function print(ticket) {
  const job = buildJob(renderTicket(ticket));
  queue = queue.then(() => fs.writeFile(DEVICE, job)).catch(err => {
    console.error('列印失敗：', err.message); // 之後可改成推播到櫃檯畫面
  });
  return queue;
}

// ---------- 測試 ----------
if (import.meta.url === `file://${process.argv[1]}`) {
  const t0 = Date.now();
  await print({
    table: 'A3',
    station: '後廚',
    time: new Date().toLocaleTimeString('zh-TW', { hour12: false }),
    items: [
      { name: '宮保雞丁', qty: 1 },
      { name: '蒜炒高麗菜', qty: 2, note: '不要辣' },
      { name: '酸辣湯', qty: 1 },
    ],
  });
  console.log(`完成，耗時 ${Date.now() - t0} ms`);
}
