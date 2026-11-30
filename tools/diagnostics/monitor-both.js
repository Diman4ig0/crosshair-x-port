// Комбинированный монитор: состояние окна у Hyprland + состояние у Chromium.
//
// Зачем два источника. Симптом такой: окно оверлея рисует прицел внутри себя
// (подтверждено снимком через CDP), Chromium считает окно видимым, Hyprland
// показывает pinned: true — а на экране прицела нет. Чтобы понять, кто именно
// его убирает, нужно ловить момент исчезновения и смотреть оба уровня сразу:
//
//   если у Hyprland окно стало hidden/unmapped -> окно прячет приложение
//   (то есть вызывается hide() или меняется selectedDisplayMode);
//   если у Hyprland окно на месте, visible и pinned, но на экране его нет ->
//   окно есть и считается видимым, пропадает только при компоновке.
//
// Один источник не различает эти случаи, поэтому и два.
const http = require("http");
const fs = require("fs");
const { execSync } = require("child_process");
const WebSocket = require("ws");

const PORT = process.env.CDP_PORT || 9333;
const OUT = process.env.MON_LOG || "/tmp/opencode/monitor2.log";
const TITLES = ["__CROSSHAIR_OVERLAY", "Crosshair X", "Deadlock"];

const log = (l) => fs.appendFileSync(OUT, `${new Date().toISOString().slice(11, 23)} ${l}\n`);

function hyprState() {
  let clients;
  try {
    clients = JSON.parse(execSync("hyprctl clients -j", { encoding: "utf8" }));
  } catch (e) {
    return "HYPR_FAIL";
  }
  const parts = [];
  for (const c of clients) {
    const t = c.title || "";
    if (!TITLES.some((x) => t.startsWith(x))) continue;
    parts.push(
      `${t.slice(0, 12)}[vis=${c.visible ? 1 : 0} map=${c.mapped ? 1 : 0} ` +
      `pin=${c.pinned ? 1 : 0} fs=${c.fullscreen} ws=${c.workspace.name} sz=${c.size}]`
    );
  }
  return parts.join(" ") || "NO_WINDOWS";
}

function target(cb) {
  http
    .get(`http://127.0.0.1:${PORT}/json/list`, (r) => {
      let b = "";
      r.on("data", (d) => (b += d));
      r.on("end", () => {
        try {
          cb(JSON.parse(b).find((x) => x.url.includes("crosshair.html")));
        } catch (e) {
          cb(null);
        }
      });
    })
    .on("error", () => cb(null));
}

function start() {
  target((t) => {
    if (!t) {
      log("NO_TARGET");
      setTimeout(start, 3000);
      return;
    }
    const ws = new WebSocket(t.webSocketDebuggerUrl);
    let id = 0;
    let pending = new Map();
    const call = (method, params) =>
      new Promise((res) => {
        const my = ++id;
        pending.set(my, res);
        ws.send(JSON.stringify({ id: my, method, params: params || {} }));
      });

    ws.on("message", (m) => {
      const d = JSON.parse(m);
      if (pending.has(d.id)) {
        pending.get(d.id)(d);
        pending.delete(d.id);
      }
    });

    ws.on("open", async () => {
      await call("Runtime.enable");
      log("MONITOR2_RUNNING");
      let prev = "";
      const tick = async () => {
        let vis = "?";
        try {
          const d = await call("Runtime.evaluate", {
            // Элемента с id "crosshair" в разметке нет — прицел рисуется
            // вложенными SVG. Поэтому считаем узлы и спрашиваем про SVG:
            // это покажет, что окно продолжает рисовать, даже когда на экране
            // ничего не видно.
            expression:
              "document.visibilityState + '/svg=' + document.querySelectorAll('svg').length" +
              " + '/nodes=' + document.getElementsByTagName('*').length",
            returnByValue: true,
          });
          vis = d.result?.result?.value ?? "?";
        } catch (e) {
          vis = "ERR";
        }
        const line = `CHROME=${vis} | ${hyprState()}`;
        if (line !== prev) {
          log("STATE " + line);
          prev = line;
        }
        setTimeout(tick, 300);
      };
      tick();
    });

    ws.on("close", () => {
      log("WS_CLOSED");
      setTimeout(start, 2000);
    });
  });
}

start();