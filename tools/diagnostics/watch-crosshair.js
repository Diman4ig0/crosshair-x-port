// Наблюдение за прицелом во времени, без вмешательства в систему.
//
// В отличие от предыдущих измерений этот скрипт НИЧЕГО не меняет: он только
// снимает область экрана вокруг центра и ищет в ней характерный признак
// прицела. Признак берётся не из снимка окна, а задаётся явно — зелёный цвет
// с преобладанием зелёного канала. Так замер не зависит от прозрачности прицела
// и не ломает окно, как делал windowunmap/windowmap.
//
// Зачем наблюдение, а не разовый замер: симптом «виден при запуске, потом
// пропадает, и снова виден во время анимации» означает, что решает время, а не
// режим окна. Разовый замер может попасть в любую из фаз и дать неверный ответ.
const { execSync } = require("child_process");
const fs = require("fs");
const zlib = require("zlib");

const SHOTS = "/tmp/opencode/shots";
const DURATION = Number(process.env.WATCH_SECONDS || 120);
const INTERVAL = Number(process.env.WATCH_INTERVAL || 4);

function loadPNG(path) {
  const d = fs.readFileSync(path);
  let pos = 8;
  const idat = [];
  let w, h, color;
  while (pos < d.length) {
    const len = d.readUInt32BE(pos);
    const type = d.toString("latin1", pos + 4, pos + 8);
    if (type === "IHDR") {
      w = d.readUInt32BE(pos + 8);
      h = d.readUInt32BE(pos + 12);
      color = d[pos + 17];
    } else if (type === "IDAT") idat.push(d.slice(pos + 8, pos + 8 + len));
    pos += 12 + len;
  }
  const raw = zlib.inflateSync(Buffer.concat(idat));
  const bpp = color === 6 ? 4 : 3;
  const stride = w * bpp;
  const rows = [];
  let prev = Buffer.alloc(stride);
  let p = 0;
  for (let y = 0; y < h; y++) {
    const f = raw[p++];
    const line = Buffer.from(raw.slice(p, p + stride));
    p += stride;
    for (let i = 0; i < stride; i++) {
      const a = i >= bpp ? line[i - bpp] : 0;
      const b = prev[i];
      const c = i >= bpp ? prev[i - bpp] : 0;
      if (f === 1) line[i] = (line[i] + a) & 255;
      else if (f === 2) line[i] = (line[i] + b) & 255;
      else if (f === 3) line[i] = (line[i] + ((a + b) >> 1)) & 255;
      else if (f === 4) {
        const pa = Math.abs(b - c);
        const pb = Math.abs(a - c);
        const pc = Math.abs(a + b - 2 * c);
        line[i] = (line[i] + (pa <= pb && pa <= pc ? a : pb <= pc ? b : c)) & 255;
      }
    }
    rows.push(line);
    prev = line;
  }
  return { w, h, bpp, rows };
}

// Признак прицела: насыщенный зелёный. У Crosshair X цвет прицела
// настраивается пользователем, поэтому проверка по «зелёному» — это пример
// текущей конфигурации, а не универсальный признак. Если прицел покрасят в
// другой цвет, счётчик обнулится; это видно по нему самому.
function countCrosshair(img, cx, cy, R = 70) {
  const { w, h, bpp, rows } = img;
  let n = 0;
  for (let y = cy - R; y <= cy + R; y++) {
    if (y < 0 || y >= h) continue;
    const r = rows[y];
    for (let x = cx - R; x <= cx + R; x++) {
      if (x < 0 || x >= w) continue;
      const o = x * bpp;
      const R_ = r[o], G = r[o + 1], B = r[o + 2];
      if (G > 140 && G > R_ * 1.7 + 30 && G > B * 1.7 + 30) n++;
    }
  }
  return n;
}

function winInfo() {
  try {
    const cs = JSON.parse(execSync("hyprctl clients -j", { encoding: "utf8" }));
    const ov = cs.find((c) => (c.title || "").startsWith("__CROSSHAIR_OVERLAY"));
    if (!ov) return { none: true };
    const aw = JSON.parse(execSync("hyprctl activeworkspace -j", { encoding: "utf8" }));
    return {
      none: false,
      cx: ov.at[0] + Math.floor(ov.size[0] / 2),
      cy: ov.at[1] + Math.floor(ov.size[1] / 2),
      ws: ov.workspace.name,
      vis: ov.visible ? 1 : 0,
      map: ov.mapped ? 1 : 0,
      pin: ov.pinned ? 1 : 0,
      activeWs: aw.name,
      games: cs
        .filter((c) => (c.class || "").startsWith("steam_app_"))
        .map((c) => `${c.title}@${c.workspace.name}/fs${c.fullscreen}`),
    };
  } catch (e) {
    return { none: true };
  }
}

(async () => {
  const t0 = Date.now();
  console.log(`  наблюдение ${DURATION}s, интервал ${INTERVAL}s. Меняю только скриншоты.`);
  let prevState = null;
  while ((Date.now() - t0) / 1000 < DURATION) {
    const info = winInfo();
    const f = `${SHOTS}/watch.png`;
    try {
      execSync(`grim ${f}`);
      if (info.none) {
        console.log(`  ${String(Math.round((Date.now() - t0) / 1000)).padStart(3)}s  окна оверлея нет`);
      } else {
        const img = loadPNG(f);
        const n = countCrosshair(img, info.cx, info.cy);
        const line =
          `ws=${info.ws} vis=${info.vis} map=${info.map} pin=${info.pin} стул=${info.activeWs} ` +
          `игры=[${info.games.join(" ")}] зелёных=${n} -> ${n > 20 ? "ВИДЕН" : "НЕТ"}`;
        if (line !== prevState) {
          console.log(`  ${String(Math.round((Date.now() - t0) / 1000)).padStart(3)}s  ${line}`);
          prevState = line;
        }
      }
    } catch (e) {
      console.log(`  снимок не удался: ${e.message}`);
    }
    await new Promise((r) => setTimeout(r, INTERVAL * 1000));
  }
  console.log("  наблюдение закончено");
})();