package main

import (
	"fmt"
	"image"
	"image/color"
	"image/draw"
	"sort"
)

// The self test installs a theme where every cursor name is a different bright
// colour. Point the pointer at a window border, over text, over a link: the
// colour tells you which name the compositor actually asked for, and whether it
// came from this theme or fell back.
//
// It is the only practical check. Screenshots do not show the cursor at all —
// grim and hyprshot capture the compositor layers and the cursor is drawn
// separately — so comparing screenshots before and after proves nothing.
func runSelfTest() {
	const probeSize = 32
	const name = "crosshairx-cursor-selftest"

	type probe struct {
		id    int
		rgb   color.RGBA
		label string
	}

	// One probe per state, skipping none: the point is to see which names the
	// compositor requests, and that set is larger than the states.
	probes := []probe{
		{32512, color.RGBA{0xff, 0x00, 0xaa, 0xff}, "arrow"},
		{32651, color.RGBA{0xff, 0xa0, 0x00, 0xff}, "help"},
		{32650, color.RGBA{0xc0, 0xc0, 0xc0, 0xff}, "wait"},
		{32514, color.RGBA{0x40, 0x40, 0x40, 0xff}, "busy"},
		{32515, color.RGBA{0x00, 0xff, 0xff, 0xff}, "crosshair"},
		{32513, color.RGBA{0xff, 0x00, 0x00, 0xff}, "text"},
		{32631, color.RGBA{0x00, 0x80, 0x00, 0xff}, "pen"},
		{32648, color.RGBA{0x80, 0x00, 0xff, 0xff}, "not-allowed"},
		{32645, color.RGBA{0x00, 0x80, 0xff, 0xff}, "row-resize"},
		{32644, color.RGBA{0x00, 0xff, 0x00, 0xff}, "col-resize"},
		{32642, color.RGBA{0xff, 0xff, 0x00, 0xff}, "diag-1"},
		{32643, color.RGBA{0xff, 0x80, 0x00, 0xff}, "diag-2"},
		{32646, color.RGBA{0x00, 0xff, 0x80, 0xff}, "move"},
		{32516, color.RGBA{0x80, 0x80, 0xff, 0xff}, "up"},
		{32649, color.RGBA{0xff, 0xff, 0xff, 0xff}, "hand"},
		{32671, color.RGBA{0x00, 0xff, 0xa0, 0xff}, "pin"},
		{32672, color.RGBA{0xa0, 0x00, 0xff, 0xff}, "person"},
	}

	blobs := map[string][]byte{}
	for _, pr := range probes {
		st := stateByID[pr.id]

		probe := drawTagged(probeSize, pr.rgb)

		var frames []xcurFrame
		seen := map[int]bool{}
		for mult := 1; mult <= 8; mult++ {
			nominal := snapNominal(probeSize * mult)
			if nominal > 256 || seen[nominal] {
				continue
			}
			seen[nominal] = true
			frames = append(frames, xcurFrame{
				img:     scaleNearest(probe, mult, mult),
				xhot:    4 * mult,
				yhot:    4 * mult,
				nominal: nominal,
			})
		}

		data, err := buildXcursor(frames)
		if err != nil {
			logf("could not build the probe for %s: %v", st.key, err)
			continue
		}
		// Write every alias, not only the canonical name: a theme defining only
		// the canonical names was rejected outright by the cursor library, so a
		// probe covering only those names cannot tell the two cases apart.
		for _, alias := range st.names {
			blobs[alias] = data
		}
		logf("%-12s -> %s", st.label, joinNames(st.names))
	}

	if len(blobs) == 0 {
		fatal("no probe could be built")
	}

	inherit := currentTheme()
	if inherit == "" {
		inherit = "Bibata-Modern-Ice"
	}
	if err := applyTheme(name, blobs, *flagSize, inherit); err != nil {
		fatal("%v", err)
	}
	fmt.Printf("self test installed as %q\n", name)
	fmt.Println("Point the pointer at a window border, over text, over a link.")
	fmt.Println("Each colour is a different cursor name. A colour not listed above")
	fmt.Println("means the compositor fell back to another theme.")
}

// drawTagged paints a filled square with a hollow centre. The hole keeps it
// distinguishable from a solid block over a bright window.
func drawTagged(sz int, rgb color.RGBA) *image.NRGBA {
	img := image.NewNRGBA(image.Rect(0, 0, sz, sz))
	draw.Draw(img, img.Bounds(), &image.Uniform{rgb}, image.Point{}, draw.Src)

	hole := image.Rect(sz/4, sz/4, 3*sz/4, 3*sz/4)
	draw.Draw(img, hole, &image.Uniform{color.RGBA{0, 0, 0, 0}}, image.Point{}, draw.Src)
	return img
}

func joinNames(names []string) string {
	sorted := append([]string(nil), names...)
	sort.Strings(sorted)
	return fmt.Sprint(sorted)
}
