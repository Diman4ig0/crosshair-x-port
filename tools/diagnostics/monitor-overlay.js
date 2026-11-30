// Фоновый монитор окна оверлея.
//
// Зачем: симптом в том, что прицел виден в оконном режиме и пропадает в
// borderless/fullscreen, но окно при этом продолжает рисовать прицел внутри
// себя (проверено снимком через CDP: 32 непрозрачных пикселя в центре).
// Значит вопрос в том, что Chromium делает с окном, когда его перекрывает
// полноэкранное окно: перестаёт ли он считать его видимым и выдавать кадры.
//
// Поэтому пишем в лог непрерывную телеметрию, а не разовый замер: нужно увидеть
// переход в момент переключения пользователем. По одному срезу непонятно, что
// именно изменилось.
const http = require("http");
const WebSocket = require("ws");

const PORT = process.env.CDP_PORT || 9333;
const OUT = process.env.MON_LOG || "/tmp/opencode/monitor.log";
const fs = require("fs");

function log(line) {
  fs.appendFileSync(OUT, `${new Date().toISOString()} ${line}\n`);
}

function findTarget(cb) {
  http.get(`http://127.0.0.1:${PORT}/json/list`, (r) => {
    let b = "";
    r.on("data", (d) => (b += d));
    r.on("end", () => {
      try {
        const t = JSON.parse(b).find((x) => x.url.includes("crosshair.html"));
        cb(t);
      } catch (e) {
        cb(null);
      }
    });
  }).on("error", () => cb(null));
}

function start() {
  findTarget((t) => {
    if (!t) {
      log("TARGET_NOT_FOUND");
      setTimeout(start, 3000);
      return;
    }
    log(`TARGET_FOUND ${t.id}`);

    const ws = new WebSocket(t.webSocketDebuggerUrl);
    let id = 0;
    const pending = new Map();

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
      const probe = `JSON.stringify({
        vis: document.visibilityState,
        focus: document.hasFocus(),
        w: window.innerWidth, h: window.innerHeight,
        el: (function(){ var e=document.getElementById('crosshair');
             if(!e) return null; var r=e.getBoundingClientRect();
             return [Math.round(r.width), Math.round(r.height)]; })(),
        host: (function(){ var e=document.getElementById('crosshairHost');
             if(!e) return null; var r=e.getBoundingClientRect();
             return [Math.round(r.width), Math.round(r.height)]; })()
      })`;
      let prev = null;
      let n = 0;
      // Опрашиваем часто: цель — поймать момент перехода, а не усреднить.
      const tick = async () => {
        try {
          const d = await call("Runtime.evaluate", {
            expression: probe,
            returnByValue: true,
          });
          const v = d.result && d.result.result && d.result.result.value;
          if (v) {
            // Пишем только при изменении, но счётчик прогресса тоже нужен,
            // чтобы было видно, что монитор жив, а не завис.
            if (v !== prev) {
              log(`CHANGE #${++n} ${v}`);
              prev = v;
            }
          }
        } catch (e) {
          log(`PROBE_ERROR ${e.message}`);
        }
        setTimeout(tick, 400);
      };
      tick();
      log("MONITOR_RUNNING");
    });

    ws.on("close", () => {
      log("WS_CLOSED");
      setTimeout(start, 2000);
    });
  });
}

start();