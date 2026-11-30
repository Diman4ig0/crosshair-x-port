package main

import "sort"

// The 17 cursor states Crosshair X offers, taken from cursorTypeList in the
// bundle. The application maps each to a Windows OCR_* id, writes
// custom-cursor-<id>.cur, and on Windows points the registry at it so the
// replacement is system wide.
//
// On Linux there is no registry and no SetSystemCursor, so the mapping that
// matters is id -> the cursor names a Wayland/X11 theme must provide.
//
// Alias sets follow the same rules the Mouse X adapter had to learn:
//   - Hyprland asks for col-resize / row-resize, not ew-resize / ns-resize.
//   - Window borders are chosen by which edge or corner the pointer is over,
//     not by direction, so left_side, right_side, top_side, bottom_side and the
//     four corner names all have to exist.
//   - A theme that defines only the canonical names is rejected, so every alias
//     is written out.
var stateByID = map[int]state{
	32512: {"Arrow", "Normal Select", []string{
		"left_ptr", "default", "arrow", "pointer", "top_left_arrow",
	}},
	32651: {"Help", "Help Select", []string{
		"help", "whats_this", "question_arrow", "left_ptr_help",
	}},
	32650: {"AppStarting", "Working In Background", []string{
		"wait", "watch", "half_busy", "00000000000000020006000e7e9ffc3f",
	}},
	32514: {"Wait", "Busy", []string{
		"progress", "left_ptr_watch", "00000000000000020006000e7e9ffc3f",
	}},
	32515: {"Crosshair", "Precision Select", []string{
		"crosshair", "cross", "tcross", "diamond_cross",
	}},
	32513: {"IBeam", "Text Select", []string{
		"xterm", "ibeam", "text",
	}},
	32631: {"NWPen", "Handwriting", []string{
		"pencil", "pen", "draw",
	}},
	32648: {"No", "Unavailable", []string{
		"not-allowed", "cross_circle", "forbidden", "no-drop",
	}},
	32645: {"SizeNS", "Vertical Resize", []string{
		"row-resize", "top_side", "bottom_side", "n-resize", "s-resize",
		"ns-resize", "size-v", "v_double_arrow",
	}},
	32644: {"SizeWE", "Horizontal Resize", []string{
		"col-resize", "left_side", "right_side", "e-resize", "w-resize",
		"ew-resize", "size-h", "h_double_arrow",
	}},
	32642: {"SizeNWSE", "Diagonal Resize 1", []string{
		"top_left_corner", "bottom_right_corner", "nw-resize", "se-resize",
		"nwse-resize", "size-bdiag", "bd_double_arrow",
	}},
	32643: {"SizeNESW", "Diagonal Resize 2", []string{
		"top_right_corner", "bottom_left_corner", "ne-resize", "sw-resize",
		"nesw-resize", "size-fdiag", "fd_double_arrow",
	}},
	32646: {"SizeAll", "Move", []string{
		"size-all", "fleur", "move", "closedhand", "hand2",
	}},
	32516: {"UpArrow", "Alternate Select", []string{
		"center_ptr", "up-arrow", "sb_up_arrow",
	}},
	32649: {"Hand", "Link Select", []string{
		"pointing_hand", "hand", "hand1", "hand2", "pointer",
	}},
	32671: {"Pin", "Location Select", []string{
		"pin", "pin2", "map_pin",
	}},
	32672: {"Person", "Person Select", []string{
		"person", "person_mask",
	}},
}

type state struct {
	key   string
	label string
	names []string
}

// idsInOrder returns every known OCR id, sorted, so log output and the summary
// line are stable between runs.
func idsInOrder() []int {
	out := make([]int, 0, len(stateByID))
	for id := range stateByID {
		out = append(out, id)
	}
	sort.Ints(out)
	return out
}

// keyByID maps the application's registry key name back to an id. The store
// file keys the enabled map by name, not by id.
func keyByID(name string) (int, bool) {
	for id, s := range stateByID {
		if s.key == name {
			return id, true
		}
	}
	return 0, false
}
