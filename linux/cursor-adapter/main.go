// Command crosshairx-cursor-adapter makes the custom cursor feature of Crosshair
// X work on Linux.
//
// The problem it solves. Crosshair X changes the system cursor through the Win32
// call SetSystemCursor, which needs FFI into user32.dll. On Linux that FFI is not
// available, so the feature is inert: the application writes the cursor to disk
// and then nothing happens.
//
// The approach. Do not patch the application and do not intercept its calls.
// Watch what it writes, convert it, and hand it to the compositor. A Wayland
// client cannot replace the system cursor itself — the cursor belongs to the
// compositor — but a cursor theme can be handed to it, which is what this does.
//
// A session looks like this:
//
//	apply a custom cursor in the Crosshair X interface
//	  the application writes ~/.config/CrosshairX/CustomCursors/custom-cursor-<id>.cur
//	  this tool notices, converts those files into an Xcursor theme
//	  and applies it through gsettings and hyprctl
//
//	reset the cursor in the same interface
//	  the application clears the store but leaves the files behind
//	  this tool restores the theme that was active before
//
// That asymmetry is why the store file is the trigger rather than the files.
//
// Usage:
//
//	crosshairx-cursor-adapter watch          follow the application
//	crosshairx-cursor-adapter apply          convert and apply once
//	crosshairx-cursor-adapter list           show what the application has written
//	crosshairx-cursor-adapter inspect FILE   describe one .cur file
package main

import (
	"flag"
	"fmt"
	"os"
	"strings"
)

var (
	flagSize  = flag.Int("size", 32, "nominal cursor size to register with the compositor")
	flagSizes = flag.String("sizes", "16,20,24,28,32,40,48,64,96,128",
		"nominal cursor sizes to embed for every state")
	flagIcons = flag.String("icons", "", "write the theme here only (default: every location libXcursor searches)")
	flagDry   = flag.Bool("dry", false, "convert and write files but do not touch the compositor")
	flagForce = flag.Bool("force", false, "apply every .cur in the directory, ignoring the store")
	flagQuiet = flag.Bool("quiet", false, "only report problems")
)

func logf(format string, args ...any) {
	if *flagQuiet {
		return
	}
	fmt.Fprintf(os.Stderr, format+"\n", args...)
}

func fatal(format string, args ...any) {
	fmt.Fprintf(os.Stderr, "error: "+format+"\n", args...)
	os.Exit(1)
}

func usage() {
	fmt.Fprintf(os.Stderr, `crosshairx-cursor-adapter — apply Crosshair X custom cursors on Linux

  watch                 follow the application and apply changes
  apply                 convert the current cursors and apply them once
  list                  list the .cur files the application has written
  inspect FILE          describe a single .cur file
  selftest              install a probe theme with a distinct colour per cursor
                        name, then apply it
  restore               put back the theme that was active before

Flags:
`)
	flag.PrintDefaults()
}

// reorderArgs moves flags ahead of the command so they parse wherever they were
// typed. A bare "-" and anything after "--" are left alone.
func reorderArgs(in []string) []string {
	var flags, rest []string
	seenDashDash := false
	for _, a := range in {
		switch {
		case seenDashDash:
			rest = append(rest, a)
		case a == "--":
			flags = append(flags, a)
			seenDashDash = true
		case a == "-" || !strings.HasPrefix(a, "-"):
			rest = append(rest, a)
		default:
			flags = append(flags, a)
		}
	}
	return append(flags, rest...)
}

func main() {
	// Go's flag package stops at the first non-flag argument, so "apply -dry"
	// would leave -dry as a positional argument and run for real. That is exactly
	// the mistake that makes a dry run touch the compositor.
	//
	// The fix is to reorder os.Args once, putting every flag ahead of the
	// command, rather than trying to re-parse: flag.Parse() always starts from
	// os.Args again, so a "parse the leftovers" loop never makes progress.
	flag.CommandLine.Parse(reorderArgs(os.Args[1:]))

	switch flag.Arg(0) {
	case "watch":
		w := &watcher{}
		if err := w.run(); err != nil {
			fatal("%v", err)
		}
	case "apply":
		runApply()
	case "list":
		runList()
	case "inspect":
		runInspect()
	case "selftest":
		runSelfTest()
	case "restore":
		runRestore()
	case "", "-h", "--help", "help":
		usage()
	default:
		usage()
		fatal("unknown command %q", flag.Arg(0))
	}
}

func runApply() {
	dir, err := cursorDir()
	if err != nil {
		fatal("%v", err)
	}
	files, err := listCURFiles(dir)
	if err != nil {
		fatal("could not read %s: %v", dir, err)
	}

	// Let the store decide which states are active. When it exists and is
	// empty, that is a reset, not "apply everything on disk", so the directory is
	// only used when the store has never been written, or when -force says to
	// ignore the store deliberately.
	if *flagForce {
		all, err := listCURFiles(dir)
		if err != nil {
			fatal("could not read %s: %v", dir, err)
		}
		files = all
	} else if enabled, hasCustomCursor, err := readEnabled(); err == nil && hasCustomCursor {
		chosen := map[int]string{}
		for key, path := range enabled {
			if id, ok := keyByID(key); ok {
				chosen[id] = path
			}
		}
		if len(chosen) == 0 {
			fatal("the application reports no custom cursor is applied.\n" +
				"       Run 'restore' to put back the previous theme, or 'apply -force'\n" +
				"       to apply every .cur in the directory regardless of the store.")
		}
		files = chosen
	}

	if len(files) == 0 {
		fatal("no custom cursors found in %s", dir)
	}

	inherit := currentTheme()
	if inherit == "" {
		inherit = "Bibata-Modern-Ice"
	}

	// Refuse to fight another tool over the same setting. If mousex-adapter is
	// active it also writes gsettings cursor-theme and calls hyprctl setcursor;
	// back off instead of entering a silent tug-of-war.
	if other := foreignThemeOwner(); other != "" {
		logf("refusing to apply cursor theme: %s is active and owns the cursor theme; run only one adapter (disable mousex-adapter.service or crosshairx-cursor-adapter.service)", other)
		os.Exit(0)
	}

	th, err := buildTheme(files, parseSizes(*flagSizes), inherit)
	if err != nil {
		fatal("%v", err)
	}
	logf("built theme %s with %d cursor file(s)", th.name, len(th.cursors))
	if err := applyTheme(th.name, th.cursors, *flagSize, inherit); err != nil {
		fatal("%v", err)
	}
}

func runList() {
	dir, err := cursorDir()
	if err != nil {
		fatal("%v", err)
	}
	files, err := listCURFiles(dir)
	if err != nil {
		fatal("could not read %s: %v", dir, err)
	}
	if len(files) == 0 {
		fmt.Printf("%s contains no custom cursors\n", dir)
		return
	}

	enabled, _, _ := readEnabled()
	active := map[int]bool{}
	for key := range enabled {
		if id, ok := keyByID(key); ok {
			active[id] = true
		}
	}

	fmt.Printf("%s\n\n", dir)
	for _, id := range idsInOrder() {
		path, ok := files[id]
		st := stateByID[id]
		mark := " "
		if active[id] {
			mark = "*"
		}
		if !ok {
			fmt.Printf("  %s %-5d %-12s %-22s (no file)\n", mark, id, st.key, st.label)
			continue
		}
		ci, err := readCUR(path)
		if err != nil {
			fmt.Printf("  %s %-5d %-12s %-22s unreadable: %v\n", mark, id, st.key, st.label, err)
			continue
		}
		b := ci.img.Bounds()
		fmt.Printf("  %s %-5d %-12s %-22s %dx%d hotspot %d,%d\n",
			mark, id, st.key, st.label, b.Dx(), b.Dy(), ci.hotX, ci.hotY)
	}
	fmt.Printf("\n%d file(s), %d state(s) marked active\n", len(files), len(active))
}

func runInspect() {
	if flag.NArg() < 2 {
		fatal("usage: crosshairx-cursor-adapter inspect FILE.cur")
	}
	raw, err := os.ReadFile(flag.Arg(1))
	if err != nil {
		fatal("%v", err)
	}
	if len(raw) < curHeaderSize {
		fatal("file is too short to be a .cur")
	}
	fmt.Printf("  file            %s\n", flag.Arg(1))
	fmt.Printf("  size            %d bytes\n", len(raw))
	fmt.Printf("  reserved        %d\n", uint16(raw[0])|uint16(raw[1])<<8)
	fmt.Printf("  type            %d\n", uint16(raw[2])|uint16(raw[3])<<8)
	fmt.Printf("  entries         %d\n", uint16(raw[4])|uint16(raw[5])<<8)
	fmt.Printf("  hotspot         %d, %d\n",
		uint16(raw[curHotXOff])|uint16(raw[curHotXOff+1])<<8,
		uint16(raw[curHotYOff])|uint16(raw[curHotYOff+1])<<8)

	ci, err := parseCUR(raw)
	if err != nil {
		fatal("payload: %v", err)
	}
	b := ci.img.Bounds()
	fmt.Printf("  image           %dx%d\n", b.Dx(), b.Dy())
	fmt.Printf("  payload         PNG at offset %d, %d bytes\n", curHeaderSize, len(raw)-curHeaderSize)
}

func runRestore() {
	target := currentTheme()
	if target == "" {
		target = "Bibata-Modern-Ice"
	}
	size := *flagSize
	if s := currentSize(); s > 0 {
		size = s
	}
	logf("applying %s at size %d", target, size)
	if err := setCursor(target, size); err != nil {
		fatal("%v", err)
	}
}
