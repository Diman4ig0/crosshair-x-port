// Захват состояния оверлея по требованию: снимок окна + снимок экрана.
//
// Нужно, чтобы сравнить два факта одновременно:
//   1) рисует ли окно оверлея прицел внутри себя;
//   2) видно ли его на экране поверх игры.
// Если (1) да, а (2) нет — приложение исправно, проблема в композиторе
// или в том, что Chromium перестаёт отдавать кадры перекрытому окну.
const http = require("http");
const fs = require("fs");
const WebSocket = require("ws");
const { execSync } = require("child_process");

const PORT = process.env.CDP_PORT || 9333;
const TAG = process.argv[2] || "snap";

function targets(cb) {
  http.get(`http://127.0.0.1:${PORT}/json/list`, (r) => {
    let b = "";
    r.on("data", (d) => (b += d));
    r.on("end", () => {
      try {
        cb(JSON.parse(b).filter((x) => x.type === "page"));
      } catch (e) {
        cb([]);
      }
    });
  }).on("error", () => cb([]));
}

targets((ts) => {
  const ov = ts.find((x) => x.url.includes("crosshair.html"));
  const menu = ts.find((x) => x.url.includes("/out/renderer/index.html"));

  console.log("  окон в CDP:", ts.length, "| оверлей:", !!ov, "| меню:", !!menu);

  if (ov) {
    const ws = new WebSocket(ov.webSocketDebuggerUrl);
    let id = 0;
    ws.on("open", () => {
      ws.send(JSON.stringify({ id: ++id, method: "Page.captureScreenshot", params: { format: "png" } }));
    });
    ws.on("message", (m) => {
      const d = JSON.parse(m);
      if (d.result && d.result.data) {
        const p = `/tmp/opencode/shots/${TAG}-window.png`;
        fs.writeFileSync(p, Buffer.from(d.result.data, "base64"));
        console.log("  окно оверлея ->", p, fs.statSync(p).size, "байт");
        process.exit(0);
      }
    });
    setTimeout(() => process.exit(1), 10000);
  } else {
    console.log("  окно оверлея не найдено");
    process.exit(1);
  }
});