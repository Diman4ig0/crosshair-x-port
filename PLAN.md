ПЛАН РАЗРАБОТКИ crosshair-x-port (Linux)
========================================

Записан по запросу. Основан на `STATUS.md`, `README.md`, `docs/`, `patches/`,
`compositor/`, `linux/`, `tests/`, `tui_min.py` + живые проверки.

Честные метки порта соблюдаются: **WORKS / PARTIALLY WORKS / NOT IMPLEMENTED
YET / NOT POSSIBLE ON THIS DISPLAY SERVER** («WORKS» = верифицировано, не
«должно»). **Никакого фейка, DRM-обхода, патча `steam_api64.dll`, инъекций,
античита, записи в чужие данные без явного согласия.**


ТЕКУЩЕЕ СОСТОЯНИЕ (честно)
--------------------------

- **Версия порта: Stable alpha v0.5** (`VERSION`).
- **Steam-интеграция на этой машине: см. `docs/STEAM_INTEGRATION.md`.**

- Порт Crosshair X **15.5.6**, Steam appid **1366800**, Electron **31.7.7**,
  `electron .` **unpackaged** → `@electron-toolkit/utils` `is.dev === true`.
- `patches/patches.json`: **8 патчей**, все `apply.py --check` = applied,
  транзакционно + бэкап + откат `apply.py --revert`, `node --check` OK.
- **Тесты:** `python3 -m pytest tests -q` → **53 passed, 1 skipped**
  (`test_steamworks_real.py` skipped unless enabled против живого Steam).
- **Недавно добавлено (незакоммичено):**
  - `0005` overlay `+ devTools:![]`;
  - `0007-devtools-disabled-menu-window` (`devTools:![]` menu-окно);
  - `0008-dev-options-disabled` (`shouldDisplayDevOptions → ![]`).
  → **видимая консоль выключена, dev-опции в UI скрыты.** `devTools:false`
  делает `webContents.openDevTools()` no-op; CSP/`unsafe-eval` warning
  pre-existing (не порт), sandbox остаётся; **Electron Security Warning не
  считается критичным.**
- **`utils.is.dev` НЕ трогаем** (пользователь: критично). Оно по-прежнему
  управляет `RESOURCES_PATH`, `updateStartupApprovalStatus`(dev-skip),
  `isProductOwned`, `ELECTRON_RENDERER_URL`, `DebugMenu`, `MCPServer`,
  `installDevTools`(Redux), `shouldEnable`, `--enable-dev-pages`,
  `--enable-screenshot-helper`, `--safe-mode`, `NODE_ENV=test`.
- **Steam Workshop работает** (подтверждено пользователем + read-only):
  реальный Linux Steamworks + `SteamAppId=1366800` + Steam + ownership.
  Репо при этом честно держит app-level Steamworks как **NOT VERIFIED**.
- Текущая сессия запущена с `CROSSHAIR_X_STEAMWORKS_JS=.../real` +
  `steam-launch.sh`. `app/` сгенерирован, untracked. Ничего не закоммичено.
- WM автора: **Hyprland 0.56.2**; также **MangoWM 0.18.6** + DMS
  (`dms_tray_recover.sh`, см. незакоммиченную правку: убран `dms restart`),
  плюс **X11** через XWayland. Конфликт `mousex-adapter.service`(active) +
  `crosshairx-cursor-adapter`(inactive).


ПОРЯДОК (как просил)
--------------------

Сначала **пункт 2**, потом **пункт 1**, потом **пункты 3-5**, **пункт 6 в
последнюю очередь**.

  1) **ПУНКТ 2 (FIRST): Steamworks app-level** → раздел «2.» ниже
  2) **ПУНКТ 1:** Discord Rich Presence → раздел «1.»
  3) **ПУНКТ 3:** определение активной игры app-level → «3.»
  4) **ПУНКТ 4:** autostart app-level → «4.»
  5) **ПУНКТ 5:** оверлей / compositor (+ТЕСТЫ НА КАЖДОМ WM + README-ТАБЛИЦА +
     КРАСНОЕ WARNING В tui_min) → «5.»  ← подробные требования
  6) **ПУНКТ 6 (LAST):** кастомный курсор / конфликты / окружение → «6.»

**Отменено пользователем:** «Developer mode» отключать НЕ нужно;
`utils.is.dev` не трогать; патчи 0009/0010 НЕ добавлять. (Консоль и dev-UI уже
сделаны 0007/0008 + 0005.)


Общие принципы для всех пунктов
-------------------------------

- Минимальный diff; платформенный код за существующими интерфейсами/стабами;
  **не модифицировать `out/renderer/`**; изменения в `out/main/index.js` —
  только точечные патчи `patches.json` (reason + status, отменяемые).
- Честный статус; **«не проверено» ≠ «работает»**; **не фейкать**; при неудаче
  → inert/ошибка, НЕ успех. `tests` + `apply.py --check` + `pytest`.
- **Не трогать конфиг пользователя молча.** Инструменты, которые пишут в
  Steam/WM-конфиг, — отдельные, явные, с бэкапом, требуют закрытый Steam и т.п.
  Особенно для пункта 5: **порт не редактирует конфиг WM; он выдаёт сниппет +
  пишет WARNING + ссылку.**
- Не модифицировать игры; не инъектить; не обходить античит; не обходить
  Steam DRM/лицензию; не патчить `steam_api64.dll`.


================================================================
2. ПУНКТ 2 (FIRST) — Steamworks app-level
================================================================

**Цель:** довести `@centerpoint-gaming/steamworks.js` Linux до **честно
подтверждённого app-level end-to-end**, не фейкая. 

**Что УЖЕ есть (не переделывать):**
- shim `linux/shims/@centerpoint-gaming/steamworks.js` = transparent passthrough
  cable; не стаб, не фейк; `init` returns inert при отсутствии real;
  `steamworks-passthrough` лог; `runCallbacks@30Hz`; re-throw; no invented API.
- `steam-launch.sh` wires `CROSSHAIR_X_STEAMWORKS_JS` + `real/` +
  `LD_LIBRARY_PATH`; `SteamAppId/SteamGameId=1366800`.
- `linux/tools/steamworks_linux.sh` (build real MIT napi-rs binding +
  `libsteam_api.so`, post-build API assertion, version warning);
  `linux/tools/steamworks_introspect.js` (read-only API check);
  `steamworks_real` test (skipped unless enabled); `test_steamworks_*`.
- **Read-only ВЕРИФИЦИРОВАНО (вживую + сейчас):** real
  `steamworksjs.linux-x64-gnu.node` + `libsteam_api.so` + Steam + appid +
  ownership → `init OK`; `apps.isSubscribedApp(1366800)=true`;
  `apps.isAppInstalled=true`; `apps.appInstallDir=.../CrosshairX`;
  `utils.getAppId()=1366800`; `SteamAPI_Init loaded steamclient.so`;
  `achievement.names()` → **17 `ACH_*`**; `apps/achievement/stats/workshop/
  overlay/utils/...`; `workshop.*` (`getSubscribedItems`,`getUserItems`,
  `getAllItems`,`getItems`,`getItem`,`state`,`download`,`downloadInfo`,
  `installInfo`,`subscribe`,`unsubscribe`,`createItem`,`updateItem`,
  `updateItemWithCallback`,`deleteItem`,...); приложение загружает `steam:<id>`
  + UGC; app вызывает `steamworks.stats.setInt→true`,`store→true`.
- **Найдено на машине (read-only):** `real/` уже собран в
  `/mnt/data/crosshair-x-port/linux/shims/@centerpoint-gaming/steamworks.js/real`
  и `/tmp/opencode/steamworks-js-src`, `dist/linux64/steamworksjs.linux-x64-gnu.node`
  + `libsteam_api.so`. **Steamworks Workshop Steam:** `steamapps/workshop/
  content/1366800` (10 items). Steam запущен, залогинен (Steam ID ...5889).
- **Что пользователь подтвердил:** Steam Workshop объекты снова отображаются.

**Осталось (TODO, честно NOT VERIFIED — НЕ заявлять WORKS):**
- [ ] **Решить дистрибуцию real-биндинга.** Решено: вендорят `real/` в репо
      (`linux/shims/@centerpoint-gaming/steamworks.js/real`, уже создан),
      устанавливается по умолчанию в GAME_DIR через install.sh (no `--dest`),
      `--no-dest`/`--repo-only` отключают persistent install. Лицензия честна:
      `real/LICENSE` MIT — JS пакет; `libsteam_api.so` — Steamworks SDK
      redistributable с отдельными условиями распространения, НЕ перелицензирован
      MIT, nessuna clearance за него не заявляется. (Не копировать бинарь молча
      и не утверждать GPL/MIT за .so.)
- [ ] **app-level end-to-end achievements:** реальное действие в приложении →
      `client.achievement.activate(...)` + `client.stats.store()` → **реальная
      ачивка в Steam**. NOT verified. **Не тестировать записью без явного
      согласия пользователя** (нельзя отменить; это меняет данные Steam).
      Не фейкать. achievement defs в Steamworks + appid + ownership +
      `restartAppIfNecessary`. Проверить `ACH_FIRST_CROSSHAIR`, `ACH_APPLY_*`,
      `ACH_DOWNLOADS_*`, `setAchievementUnlocker→SteamAchievements`.
- [ ] **app-level stats:** `client.stats.setInt/getInt/store/resetAll`
      end-to-end (сейчас `setInt→true`,`store→true` в логе, но app-level
      эффект в Steam не сверялся). NOT verified.
- [ ] **app-level Workshop-write:** `subscribe/unsubscribe/download/
      downloadInfo/installInfo/getSubscribedItems/getUserItems/getAllItems/
      getItems/getItem/state`, UGC upload `createItem/updateItem/
      updateItemWithCallback/deleteItem`, `callback.SteamCallback`. Workshop
      **listing** у пользователя работает; **write** NOT verified. **Не писать
      без согласия.**
- [ ] `overlay.activateToWebPage`, friends/cloud/input/matchmaking/auth/
      networking по необходимости. NOT verified.
- [ ] **Сверить версии:** shipped Crosshair X `@centerpoint-gaming/
      steamworks.js` **v0.5.0** scoped vs этот real base (**ceifa 0.4.0**) vs
      shim v0.0.0; NOT verified равенство API. `steamworks_introspect.js`
      + `REQUIRED` список из app-бандлов.
- [ ] Запуск **через `steam-launch.sh`/Steam-redirect**, а не `run.sh`
      (`run.sh` НЕ ставит `SteamAppId`/real-биндинг → раньше Workshop пропадал).
- [ ] Тесты: `test_steamworks_shim`, `test_steamworks_real` (opt-in),
      `test_steamworks_build_check`, `test_steamworks_real` skipped по умолчанию.

**Не делать:** не объявлять achievements/Workshop/stats «WORKS» без end-to-end;
не фейкать; не обходить DRM/licensing/Steamworks; не патчить `steam_api64.dll`;
не инвентить методы; не конвертить failure→success. Репо честно держит
NOT IMPLEMENTED/NOT VERIFIED даже когда read-only ок — **закрываем только то,
что реально доказали, и только если пользователь разрешил запись.**


================================================================
1. ПУНКТ 1 — Discord Rich Presence
================================================================

**Сейчас:** `discordjs` стаб (`linux/shims/discordjs`); `DiscordBridge
unavailable; rich presence disabled`; `[STUB:discordjs]`. В логе `[RichPresence]
Pushing activity...`, но моста к Discord нет. **NOT IMPLEMENTED YET.**
(Известный некритичный `TypeError null not iterable` ×2 при старте упоминается
синхронно с Discord-вызовом и есть и на Windows.)

**Где:** `RichPresence.configure()`, `DiscordBridge`, `discordjs`, `PromoScheduler`
(`MouseX`/`ScopeX` promo payloads), app `RichPresence.configure()` в app-ready.

**TODO:**
- [ ] Реальный **Linux IPC-мост к Discord** за интерфейсом `discordjs`, без
      фейка наличия/успеха. Discord IPC socket `$XDG_RUNTIME_DIR/discord-ipc-*`,
      `app/com.discordapp.Discord`, `app/com.discordapp.DiscordCanary`,
      `app/com.discordapp.DiscordPTB`, flatpak-варианты; `XDG_RUNTIME_DIR`.
- [ ] `SET_ACTIVITY`: маппинг того, что сейчас `Pushing activity` (details/state/
      largeImage/smallImage/smallImageText/buttons) → Discord; rate-limit;
      `client_id`; `join`/`spectate`/`instance` по необходимости.
- [ ] Деградация: Discord не установлен/не запущен → inert + честный лог, как
      сейчас; не блокировать приложение; не фейкать «presence set».
- [ ] Тесты на уровне shim-а (мок IPC), не требующие установленного Discord;
      live-test отдельно и честно пометить.
**Не делать:** не фейкать presence; не требовать Discord для работы приложения.


================================================================
3. ПУНКТ 3 — Определение активной игры app-level
================================================================

**Сейчас:** `wineventjs` стаб возвращает ничего; активное окно не детектится;
БД `known_games.json` Windows-имена (`cs2.exe`,`rustclient.exe`); app-level
**NOT IMPLEMENTED**. `processPath.split("\\").pop()→path.basename` (**0003
сделан**), но БД не матчится. app-level Steam path (`winreg.get("SteamPath")`)
пуст → **«Indexed 0 games»**. Port-level `linux/tools/game_detect.py`
(read-only best-effort) **отдельно**, **не впаяно**.

**Где:** `wineventjs`, `GameDetection`, `InstalledGames`, `out/main/
GameDetection/known_games.json`, `exeNames`, `winreg`, `linux/tools/
game_detect.py`, `linux/tools/steam_path.py`, `steamapps/appmanifest_*.acf`,
`libraryfolders.vdf`, `/proc`, `steam_app_<appid>`, `_NET_ACTIVE_WINDOW`,
`wlr-foreign-toplevel`, XDG activation, `hyprctl/swaymsg/niri/xdotool`.

**TODO:**
- [ ] Реальный `wineventjs` на Linux: активное окно + список процессов.
      **X11 `_NET_ACTIVE_WINDOW`**; **Wayland `wlr-foreign-toplevel`** /
      **XDG activation**; учитывать XWayland. Не инъекции/античит.
- [ ] **Linux process-name mapping** для `known_games.json` `exeNames`
      (`cs2.exe→cs2`, `rustclient.exe→rustclient`, ...) **без перезаписи
      Windows-полей**; учитывать `processPath` базовое имя (0003), Wine/Proton
      пути, `steam_app_<appid>`.
- [ ] Подключить `game_detect.py`/`wineventjs` к app-level `GameDetection`.
- [ ] app-level **Steam path** внутри приложения: вместо `winreg.get("SteamPath")`
      подать Steam root из `steam_path.py` / `libraryfolders.vdf`. Port-level
      уже **WORKS**; не ломать. Это также чинит «Indexed 0 games».
- [ ] Тесты на mapping + shim, без запущенных игр; live — отдельно и честно.
**Не делать:** не модифицировать игры, не инъектить, не обходить античит.
**Честно:** PARTIALLY; app-level NOT IMPLEMENTED.


================================================================
4. ПУНКТ 4 — Autostart app-level
================================================================

**Сейчас:** app-level toggle **не работает** (`winreg` пуст). **Port-level
WORKS:** XDG `~/.config/autostart/crosshair-x.desktop`, `Exec=<repo>/run.sh`,
`linux/tools/autostart.py --install/--remove/--show/--dry-run`, атомарно,
бэкап-один-раз, экранирование Exec, **явно, не тихо**; uninstall убирает;
bare-WM → `exec .../run.sh`. В dev `updateStartupApprovalStatus` пропускает
(`utils.is.dev`, не трогаем).

**TODO:**
- [ ] app-level autostart toggle → **вызывать `autostart.py`-логику / писать
      XDG `.desktop`**, а не `winreg`. Требует XDG-autostart-aware сессии.
- [ ] **Не включать молча**; **не ломать то, что уже port-level WORKS**;
      согласовать с `launchOnStartup` prefs; согласовать со Steam-launch
      (`steam-launch.sh` vs `run.sh`; при через Steam не дублировать).
- [ ] Тесты (уже `tests/test_autostart.py`); не трогать пользовательский
      `~/.config/autostart` без явного действия.
**Честно:** port-level WORKS; app-level NOT IMPLEMENTED.


================================================================
5. ПУНКТ 5 — Оверлей / compositor (+ТЕСТЫ НА КАЖДОМ WM + README + WARNING)
================================================================

**Сейчас:** `__CROSSHAIR_OVERLAY` transparent alwaysOnTop click-through окно —
задача **compositor'а**; Electron не переживает workspace switch. Патчи 0005
(`movable/resizable:false`, `devTools:![]`), 0006 (reapply `setIgnoreMouseEvents`),
`skipTaskbar`, `type:'toolbar'`. **XWayland `--ozone-platform=x11` обязателен.**
**`movable:false` НЕ запрещает перетаскивание** (compositor тащит; нет
`no_drag`; `hl.dsp.window.move` no-op). **pin привязан к workspace.**
`skipTaskbar`→не `_NET_WM_STATE_SKIP_TASKBAR`. `compositor/`: hyprland, sway,
kde, niri, mangowm, gnome. **Только Hyprland 0.56 + MangoWM(basic) верифицированы.**
Общее требование: title match `^__CROSSHAIR_OVERLAY$`, **float**, **overlay/
above fullscreen**, **all workspaces**, **no focus**, **no border**,
**click-through**, **not tiled**. 

**(a) ТЕСТЫ НА КАЖДОМ МЕНЕДЖЕРЕ «насколько возможно»:**
Менеджеры: **Hyprland**, **Sway**, **KDE/KWin**, **niri**, **MangoWM**,
**GNOME/Mutter**, **X11 (no compositor / plain WM)**. Честно: нельзя live-тестить
неустановленные WM; **не заявлять WORKS без теста.**

- [ ] **Автотесты (unit, без живого WM), `tests/test_compositor_*.py`:**
      - генерируемые сниппеты содержат title-match `__CROSSHAIR_OVERLAY` +
        float + overlay/above + all-workspaces + no-focus + no-border +
        click-through; **title `__CROSSHAIR_OVERLAY`** в бандле не менялся;
      - патчи 0005/0006 якоря стабильны; `devTools` не влияет на оверлей;
      - синтаксис конфигов **валидируется самим WM, если он установлен**:
        Hyprland `hyprctl keyword`/Lua; Sway `swaymsg`/`sway -C`; **MangoWM
        `mango -p`** (уже используется); niri `niri validate`; KDE KWin-script
        load; **тест skipped, если WM не найден** (честно `skipped`, не `passed`).
- [ ] **Live-матрица на каждом WM (как сделано для Hyprland/MangoWM):**
      запустить порт (`steam-launch.sh`, XWayland), применить сниппет, измерить.
      Переиспользовать **`tools/diagnostics/measure-crosshair.js`** (CDP +
      `xdotool windowunmap/windowmap`, frame-diff, без смены настроек; сравнить
      пиксели внутри окна; пример `92` vs `0`, flicker `50`, Deadlock `0`) и
      **`tools/diagnostics/watch-crosshair.js`**.
- [ ] **Per-manager checklist (ручной + авто где есть):**
      - **Hyprland:** `pin`,`float`,`no_focus`,title; **не** `special:alwaysover`
        (над borderless-игрой не рисуется); нет `no_drag` в 0.56; `hl.dsp.window.
        move` no-op; pin→workspace. Файл `hyprland/crosshair-x-overlay.lua`
        (`~/.config/hypr/...`). 
      - **Sway (wlroots):** `fullscreen_output`,`move position 0 0`,`floating
        enable`,`for_window [title=...]`; runtime `swaymsg`; нет «all
        workspaces»→только текущий; click-through на wlroots **проверить**.
      - **KDE/KWin 6:** KWin-script `keepAbove`,`on all desktops`,`no border`,
        `no focus`,skip taskbar; **`qdbus org.kde.KWin /Scripting loadScript
        <file>`** без правки kwinrc; KWin-правила окон; `kde/crosshair-x.js`
        написан по докам, **не тестирован**.
      - **niri:** `niri/config.kdl`; single scrolling; always-on-top; нет
        спец-слоёв; runtime `niri msg` по возможности; **не тестирован**.
      - **MangoWM (0.18.6, dwl/mango):** `window_rule` `is_overlay`+`is_floating`
        +`is_open_silent`,title `^__CROSSHAIR_OVERLAY$`,XWayland; `mango -p`;
        click-through; **basic верифицирован**; `mangowm/crosshair-x-overlay.conf`.
        **MangoWM+DMS:** трей; `dms_tray_recover.sh` (`dms ipc call tray menu`;
        `dms restart` убран пользователем); **не ломать**; `key_trace.sh`.
      - **GNOME/Mutter:** **NOT POSSIBLE** без **GNOME Shell extension**
        (отдельная разработка); не обещать config-фикс.
      - **X11 (no WM / plain WM):** X11 window rules; `xprop`; `_NET_WM_*`;
        `_NET_WM_WINDOW_TYPE` NORMAL остаётся; click-through на X11 работает;
        `XCURSOR_THEME`/`xsettingsd`. 
- [ ] **Не трогать конфиг пользователя:** порт только **выдаёт сниппет** +
      инструкции + WARNING; авто-применение конфига WM **не делается** (как
      сейчас). Если добавлять runtime-применение (см. (c)) — это **опция**,
      явная, с бэкапом/откатом, не молча.

**(b) README-ТАБЛИЦА (добавить в `compositor/README.md` / `README.md`):**
Колонки (минимум): `Manager` | `Session` | `Status` (WORKS/PARTIALLY/NOT
IMPLEMENTED/NOT POSSIBLE) | `Verified?` | `What breaks` (pin/all-workspaces/
click-through/drag/skipTaskbar/focus/native-Wayland...) | `How to fix` (файл +
точные ключи + runtime-команда + куда класть + **restart/reload WM** + XWayland)
| `Fix WITHOUT touching user config?` (**YES-runtime / PARTIAL / NO /
NOT-POSSIBLE**) | `Fixable at all?` (в т.ч. **GNOME→extension**, **native
Wayland click-through→NOT POSSIBLE**) | `Link` (repo how-to page per manager).
Строки: Hyprland / Sway / KDE-KWin / niri / MangoWM(+DMS) / GNOME / X11.
**Честность:** «fixable without touching user config» **≠** «applied
automatically»; GNOME-extension и native-Wayland click-through — NOT POSSIBLE;
часть WM поддерживает **runtime IPC** (`hyprctl`,`swaymsg`,KWin `qdbus
loadScript`,`niri msg`,`mango -p`+IPC) — пометить `YES-runtime`/`PARTIAL`,
**порт сейчас не применяет автоматически**. См. существующий текст в
`compositor/README.md` (не выкидывать).

**(c) КРАСНОЕ WARNING В `tui_min.py` (min-TUI):**
- [ ] **Детектировать текущий WM/compositor** read-only: `$XDG_CURRENT_DESKTOP`,
      `$XDG_SESSION_TYPE`, `$WAYLAND_DISPLAY`, `$DISPLAY`, `$XDG_RUNTIME_DIR`,
      `$HYPRLAND_INSTANCE_SIGNATURE`, `pgrep -x hyprland|sway|kwin_wayland|
      kwin_x11|niri|mango|gnome-shell`, `hyprctl`,`swaymsg`,`niri`,`mango`,
      `kreadconfig6/kreadconfig5`,`gsettings`, `loginctl`. Не писать ничего.
- [ ] Определить **«problematic manager»** (из таблицы: GNOME/NOT POSSIBLE;
      Sway/KDE/niri/untested; native-Wayland click-through; unknown; Hyprland
      pin/no-drag; MangoWM+DMS; X11-no-WM...). 
- [ ] При обнаружении **печатать КРАСНЫМ** (ANSI `\033[31m ... \033[0m`, уважать
      `NO_COLOR`, не ломать non-TTY; скриптовые `install|update|uninstall`
      режимы тоже; **не блокировать**, не падать, не менять конфиг). 

      **Точная строка (как просил пользователь):**

      `WARNING: You are using {manager_name} it has some problems. to fix the problem read {link}`

      где `{manager_name}` = имя WM (например `GNOME`,`Sway`,`KDE`,`niri`,
      `MangoWM`,`Hyprland`,`X11`,`unknown`), `{link}` = **ссылка на repo
      how-to-fix-for-this-manager страницу** (`compositor/<manager>/README.md`
      или `compositor/README.md#<anchor>` + `docs/`; `<link to repo how to fix
      for this manager page>`). Минимум **red + warning + name + link**, точно
      как в запросе (`WARNING:You are using {manager_name} it has some problems.
      to fix the problem read {link...}`). 
- [ ] Вызывать проверку в `tui_min` (минимум перед/после Install и при запуске
      меню), **Python stdlib only**, без сети. Тесты на детект (мок env/pgrep)
      + на формат строки + цвет + `NO_COLOR`. **Не редактировать WM-конфиг.**

**Не делать:** не лезть в конфиг пользователя молча; не обещать то, что WM не
умеет; не ломать Hyprland/MangoWM WORKS; GNOME-extension не подменять конфигом.


================================================================
6. ПУНКТ 6 (LAST) — Кастомный курсор / конфликты / окружение
================================================================

**Сейчас:** app-level **WORKS с `linux/cursor-adapter/`** (Go `crosshairx-
cursor-adapter watch`, `go build`, stdlib, offline; `SetSystemCursor` koffi-стаб
→ **инертно без адаптера**; 17→75; reset restores; XWayland `XCURSOR_THEME`/
`xsettingsd`); **системный курсор**, не только в окне; **MouseX на паузе**;
**конфликт** `mousex-adapter.service` + `crosshairx-cursor-adapter` оба пишут
тему. У тебя `mousex-adapter.service` active, `crosshairx-cursor-adapter`
inactive. 

**TODO (LAST):**
- [x] **Разведён/задокументирован выбор одного адаптера:** cursor-adapter отказывается
      применять тему, пока `mousex-adapter.service` активен (watch и `apply -force`
      оба бэкафятся и выходят с exit 0, не трогая gsettings/hyprctl).
      `mousex-adapter.service` remains active+enabled (user choice);
      `crosshairx-cursor-adapter.service` stays disabled. Не запускать оба.
- [ ] (опц.) cursor-adapter диагностика/`selftest`, `watch` verify, тесты Go
      (`go test ./...`); X11-тема (`XCURSOR_THEME`,`xsettingsd`).
- [ ] **gamescope --cursor** для игр, которые прячут курсор — **not implemented**.


ОТМЕНЕНО / НЕ ДЕЛАЕМ
--------------------

- **Developer mode:** не отключать `utils.is.dev`; `utils.is.dev` критично;
  0009/0010 НЕ добавлять. Уже сделаны только 0007/0008 + `devTools:![]`(0005).
- **NOT POSSIBLE ON THIS DISPLAY SERVER:** Windows Gaming Bar (`cpgwinrt`);
  GNOME above-all-workspaces (нужен extension); **native Wayland transparent
  click-through**. 
- **CSP/`unsafe-eval`:** pre-existing, renderer не трогаем; warning некритичен;
  sandbox остаётся; (`ELECTRON_DISABLE_SECURITY_WARNINGS` — отдельный выбор,
  не фикс CSP). 
- **Steamworks:** не фейкать, не DRM/licensing обход, не патч `steam_api64.dll`,
  не писать в Steam без явного согласия. 
- **Games:** не модифицировать, не инъектить, не античит. 
- **mousex** paused. **Discord** не фейкать. 


ЧЕСТНЫЙ СТАТУС ПУНКТОВ
----------------------

| # | Пункт | Сейчас | После TODO (честно) |
|---|-------|--------|---------------------|
| 2 | Steamworks app-level | read-only verified + Workshop user-confirmed; real bundled (MIT JS + .so separate Steamworks SDK terms) | app-level end-to-end **только если доказано + разрешена запись**, иначе оставить NOT VERIFIED |
| 1 | Discord Rich Presence | stub → real Linux Discord IPC shim | basic presence через `discord-ipc-N`; NOT full Game SDK; inert без Discord; no faking |
| 3 | Game detection app-level | stub + port-level `game_detect.py` | real `wineventjs` + Linux name-map + Steam path; app-level |
| 4 | Autostart app-level | port-level WORKS; app-level no | app→XDG `autostart.py`, явно, не молча |
| 5 | Overlay/compositor | Hyprland+MangoWM verified | тесты каждый WM + README-таблица + red WARNING `tui_min`, без правки WM-конфига |
| 6 | Custom cursor | WORKS с adapter; mousex conflict | развести mousex vs cursor-adapter (LAST) |

Начинаем с **пункта 2**.
