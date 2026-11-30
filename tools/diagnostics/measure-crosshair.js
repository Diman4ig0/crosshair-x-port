// Измерение «рисует ли оверлей что-нибудь на экране» через разницу кадров.
//
// Почему так, а не сравнение по цвету. Первые две версии измерения были
// неверными:
//   1) сравнение «шаблон из снимка окна» против «снимка экрана» — прицел
//      полупрозрачный, в окне он лежит на прозрачном фоне, а на экране
//      смешивается с фоном, и цвет не совпадает. Метод показывал «нет»
//      при видимом прицеле;
//   2) снимки экрана делались не на том рабочем столе, где игра.
//
// Здесь обе проблемы сняты. Снимок экрана делается дважды: с видимым оверлеем
// и со скрытым, после чего сравниваются ТОЛЬКО пиксели внутри области окна.
// Всё, что изменилось, — это и есть вклад оверлея, независимо от его цвета,
// прозрачности и содержимого.
//
// Оверлей скрывается через xdotool windowunmap/windowmap — это трогает только
// X-окно, приложение продолжает работать, состояние настроек не меняется.
//
// Использование:
//   node measure-crosshair.js <метка>
const http = require("http");
const fs = require("fs");
const zlib = require("zlib");
const WebSocket = require("ws");
const { execSync } = require("child_process");

const PORT = process.env.CDP_PORT || 9333;
const TAG = process.argv[2] || "m";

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
    } else if (type === "IDAT") {
      idat.push(d.slice(pos + 8, pos + 8 + len));
    }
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

function hypr() {
  const cs = JSON.parse(execSync("hyprctl clients -j", { encoding: "utf8" }));
  const aw = JSON.parse(execSync("hyprctl activeworkspace -j", { encoding: "utf8" }));
  const ov = cs.find((c) => (c.title || "").startsWith("__CROSSHAIR_OVERLAY"));
  const games = cs
    .filter((c) => (c.class || "").startsWith("steam_app_"))
    .map((c) => `${c.title}@${c.workspace.name}${c.fullscreen ? "/fs" + c.fullscreen : ""}`);
  return { ov, activeWs: aw.name, games };
}

(async () => {
  const list = await new Promise((res) => {
    http
      .get(`http://127.0.0.1:${PORT}/json/list`, (r) => {
        let b = "";
        r.on("data", (d) => (b += d));
        r.on("end", () => res(JSON.parse(b).filter((x) => x.type === "page")));
      })
      .on("error", () => res([]));
  });
  if (!list.some((x) => x.url.includes("crosshair.html"))) {
    console.log("  окно оверлея не найдено в CDP");
    process.exit(1);
  }

  const H = hypr();
  if (!H.ov) {
    console.log("  Hyprland не видит окно оверлея");
    process.exit(1);
  }
  const xid = execSync('DISPLAY=:1 xdotool search --name "__CROSSHAIR_OVERLAY" | head -1', {
    encoding: "utf8",
  }).trim();

  execSync(`grim /tmp/opencode/shots/${TAG}-on.png`);
  execSync(`DISPLAY=:1 xdotool windowunmap ${xid}`);
  await new Promise((r) => setTimeout(r, 700));
  execSync(`grim /tmp/opencode/shots/${TAG}-off.png`);
  await new Promise((r) => setTimeout(r, 300));
  execSync(`DISPLAY=:1 xdotool windowmap ${xid}`);
  await new Promise((r) => setTimeout(r, 700));

  const A = loadPNG(`/tmp/opencode/shots/${TAG}-on.png`);
  const B = loadPNG(`/tmp/opencode/shots/${TAG}-off.png`);

  const OX = H.ov.at[0];
  const OY = H.ov.at[1];
  const OW = H.ov.size[0];
  const OH = H.ov.size[1];

  let changed = 0;
  let minX = 1e9, maxX = -1, minY = 1e9, maxY = -1;
  for (let y = OY; y < OY + OH; y++) {
    for (let x = OX; x < OX + OW; x++) {
      if (x < 0 || y < 0 || x >= A.w || y >= A.h) continue;
      const o = x * A.bpp;
      const diff =
        Math.abs(A.rows[y][o] - B.rows[y][o]) +
        Math.abs(A.rows[y][o + 1] - B.rows[y][o + 1]) +
        Math.abs(A.rows[y][o + 2] - B.rows[y][o + 2]);
      if (diff > 12) {
        changed++;
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }

  console.log(
    `  [${TAG}] на экране видно ${changed} пикселей оверлея -> ${changed ? "ПРИЦЕЛ ВИДЕН" : "ПРИЦЕЛА НЕТ"}`
  );
  if (changed) {
    console.log(`      область X ${minX}..${maxX}, Y ${minY}..${maxY}, центр (${(minX + maxX) / 2}, ${(minY + maxY) / 2})`);
  }
  console.log(
    `      окно: ws=${H.ov.workspace.name} vis=${H.ov.visible ? 1 : 0} map=${H.ov.mapped ? 1 : 0} pin=${H.ov.pinned ? 1 : 0} @${OX},${OY} ${OW}x${OH}`
  );
  console.log(`      активный стул: ${H.activeWs} | игры: ${H.games.length ? H.games.join(", ") : "нет"}`);
})();