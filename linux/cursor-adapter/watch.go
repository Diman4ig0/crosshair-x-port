package main

import (
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"
)

// setCursor applies the theme two ways, and both are needed.
//
//	hyprctl setcursor   takes effect immediately, but is lost on a config reload
//	gsettings cursor-* is read by the compositor at startup only, so it gives
//	                   persistence and nothing more
//
// gsettings first so the live poke is what actually changes the cursor, and so
// the choice survives a reboot if the compositor dies before the poke.
func setCursor(theme string, size int) error {
	persisted := false
	if hasCommand("gsettings") {
		if err := setGSettingsCursor(theme, size); err != nil {
			logf("could not persist the theme in gsettings: %v", err)
		} else {
			persisted = true
			logf("persisted in gsettings (survives reload and reboot)")
		}
	}

	var live error
	switch {
	case hasCommand("hyprctl"):
		live = run("hyprctl", "setcursor", theme, strconv.Itoa(size))
	case hasCommand("swaymsg"):
		live = run("swaymsg", "cursor", "set", theme)
	default:
		live = fmt.Errorf("no supported compositor command found (hyprctl, swaymsg)")
	}

	if live != nil && !persisted {
		return live
	}
	return nil
}

func setGSettingsCursor(theme string, size int) error {
	if err := run("gsettings", "set", "org.gnome.desktop.interface", "cursor-theme", theme); err != nil {
		return err
	}
	return run("gsettings", "set", "org.gnome.desktop.interface", "cursor-size", strconv.Itoa(size))
}

// currentTheme reads the theme the compositor is using now, so it can be
// restored on reset and used as the Inherits base.
func currentTheme() string {
	if hasCommand("gsettings") {
		out, err := exec.Command("gsettings", "get",
			"org.gnome.desktop.interface", "cursor-theme").Output()
		if err == nil {
			v := strings.TrimSpace(string(out))
			v = strings.Trim(v, "'")
			if v != "" {
				return v
			}
		}
	}
	return ""
}

// run executes without a shell, so a theme name containing spaces needs no
// quoting and cannot be interpreted as anything else.
func run(name string, args ...string) error {
	cmd := exec.Command(name, args...)
	out, err := cmd.CombinedOutput()
	if err != nil {
		return fmt.Errorf("%s %s: %v: %s", name, strings.Join(args, " "), err,
			strings.TrimSpace(string(out)))
	}
	return nil
}

func hasCommand(name string) bool {
	_, err := exec.LookPath(name)
	return err == nil
}

// customCursor is the shape the application keeps in its electron store.
type customCursor struct {
	KeepOnReboot bool              `json:"keepOnReboot"`
	Enabled      map[string]string `json:"enabled"`
}

// storePath is the electron store file. It lives in userData, which on Linux is
// ~/.config/Crosshair X/ with a space — a different directory from cursorDir.
func storePath() (string, error) {
	home, err := os.UserHomeDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(home, ".config", "Crosshair X", "crosshairx-user-preferences.json"), nil
}

// readEnabled returns the customCursor.enabled map, or nil when there is none.
//
// This is the authoritative trigger rather than the files on disk: applying a
// cursor always writes the .cur files, but a reset only clears the store and
// leaves the files behind, so watching the directory cannot see a reset.
func readEnabled() (map[string]string, bool, error) {
	path, err := storePath()
	if err != nil {
		return nil, false, err
	}
	raw, err := os.ReadFile(path)
	if err != nil {
		if os.IsNotExist(err) {
			return nil, false, nil
		}
		return nil, false, err
	}
	var doc struct {
		CustomCursor *customCursor `json:"customCursor"`
	}
	if err := json.Unmarshal(raw, &doc); err != nil {
		return nil, false, fmt.Errorf("%s is not valid JSON: %w", path, err)
	}
	if doc.CustomCursor == nil {
		return nil, false, nil
	}
	return doc.CustomCursor.Enabled, true, nil
}

// fingerprint describes the current selection, so the watcher only acts on a
// real change rather than on every poll.
func fingerprint(enabled map[string]string, files map[int]string) string {
	keys := make([]string, 0, len(enabled))
	for k := range enabled {
		keys = append(keys, k)
	}
	sort.Strings(keys)

	var b strings.Builder
	for _, k := range keys {
		b.WriteString(k)
		b.WriteByte('=')
		b.WriteString(enabled[k])
		b.WriteByte(';')
	}

	ids := make([]int, 0, len(files))
	for id := range files {
		ids = append(ids, id)
	}
	sort.Ints(ids)
	for _, id := range ids {
		fmt.Fprintf(&b, "%d:%s;", id, files[id])
	}
	return b.String()
}

// watcher polls the store and the cursor directory.
//
// Polling rather than inotify or intercepting the application: it survives any
// update of the application, because nothing about its internals is assumed
// beyond the two paths above.
type watcher struct {
	prevApplied   string
	previousTheme string
	started       bool
	sizes         []int
}

func (w *watcher) run() error {
	dir, err := cursorDir()
	if err != nil {
		return err
	}
	w.sizes = parseSizes(*flagSizes)

	logf("watching %s", dir)
	logf("and %s", mustStorePath())

	for {
		enabled, hasCustomCursor, err := readEnabled()
		if err != nil {
			logf("%v", err)
		}

		files, err := listCURFiles(dir)
		if err != nil {
			files = nil
		}

		// Prefer the paths the application recorded.
		selected := map[int]string{}
		for key, path := range enabled {
			if id, ok := keyByID(key); ok {
				if _, err := os.Stat(path); err == nil {
					selected[id] = path
				}
			}
		}

		// Falling back to "every .cur in the directory" is only correct while the
		// application has never recorded a choice. Once customCursor exists, an
		// empty enabled map means the user reset, and treating that as "apply
		// whatever is on disk" would undo the reset and re-apply the very theme
		// that was just discarded.
		if len(selected) == 0 && !hasCustomCursor {
			selected = files
		}

		fp := fingerprint(enabled, selected)

		switch {
		case len(selected) == 0:
			if w.started && w.prevApplied != "none" {
				logf("the application reports no custom cursor, restoring %q",
					w.previousTheme)
				w.restore()
			}
			w.prevApplied = "none"

		case fp == w.prevApplied:
			// Nothing changed.

		default:
			w.apply(selected)
			w.prevApplied = fp
		}

		w.started = true
		time.Sleep(500 * time.Millisecond)
	}
}

func (w *watcher) apply(selected map[int]string) {
	if w.previousTheme == "" {
		w.previousTheme = currentTheme()
		if w.previousTheme != "" {
			logf("current theme is %q, will restore it on reset", w.previousTheme)
		}
	}

	// Refuse to fight another tool over the same setting. If mousex-adapter is
	// active it also writes gsettings cursor-theme and calls hyprctl setcursor;
	// two tools doing that overwrite each other, last writer wins. cursor-adapter
	// backs off instead of entering a silent tug-of-war.
	if other := foreignThemeOwner(); other != "" && other != w.previousTheme {
		logf("refusing to apply cursor theme: %s is active and owns the cursor theme; run only one adapter (disable mousex-adapter.service or crosshairx-cursor-adapter.service)", other)
		return
	}

	th, err := buildTheme(selected, w.sizes, w.previousTheme)
	if err != nil {
		logf("%v", err)
		return
	}

	names := 0
	for _, id := range idsInOrder() {
		if _, ok := selected[id]; ok {
			names++
		}
	}
	logf("applying theme %s from %d of 17 states", th.name, names)

	if err := applyTheme(th.name, th.cursors, *flagSize, w.previousTheme); err != nil {
		logf("could not apply: %v", err)
	}
}

func (w *watcher) restore() {
	target := w.previousTheme
	if target == "" {
		target = "Bibata-Modern-Ice"
	}
	size := *flagSize
	if s := currentSize(); s > 0 {
		size = s
	}
	logf("restoring %s at size %d", target, size)
	if err := setCursor(target, size); err != nil {
		logf("could not restore: %v", err)
	}
}

func currentSize() int {
	if !hasCommand("gsettings") {
		return 0
	}
	out, err := exec.Command("gsettings", "get",
		"org.gnome.desktop.interface", "cursor-size").Output()
	if err != nil {
		return 0
	}
	return parseSizes(strings.TrimSpace(string(out)))[0]
}

// foreignThemeOwner names another adapter that also writes the cursor theme, so
// the conflict is visible instead of producing a silent tug of war.
func foreignThemeOwner() string {
	for _, unit := range []string{"mousex-adapter.service"} {
		if hasCommand("systemctl") {
			out, err := exec.Command("systemctl", "--user", "is-active", unit).Output()
			if err == nil && strings.TrimSpace(string(out)) == "active" {
				return unit
			}
		}
	}
	return ""
}

func mustStorePath() string {
	p, err := storePath()
	if err != nil {
		return "(unknown)"
	}
	return p
}
