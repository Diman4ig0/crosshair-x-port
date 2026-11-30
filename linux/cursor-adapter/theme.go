package main

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"image"
	"image/color"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
)

// theme is a built cursor theme: one Xcursor file per X11 cursor name.
type theme struct {
	name    string
	cursors map[string][]byte
}

// buildTheme turns the .cur files the application wrote into Xcursor files.
//
// Every state gets the same set of nominal sizes, with the picture fitted to
// each one. Generating sizes as whole multiples of the source instead would
// give each state a different size ladder, and a request that misses falls back
// to the nearest available — which shows up as a cursor that looks small next to
// the others.
func buildTheme(files map[int]string, sizes []int, inherit string) (*theme, error) {
	if len(files) == 0 {
		return nil, errors.New("no .cur files to convert")
	}

	cursors := map[string][]byte{}
	var digest []string
	ids := make([]int, 0, len(files))
	for id := range files {
		ids = append(ids, id)
	}
	sort.Ints(ids)

	used := 0
	for _, id := range ids {
		st, ok := stateByID[id]
		if !ok {
			logf("no cursor names known for id %d, skipping that file", id)
			continue
		}

		ci, err := readCUR(files[id])
		if err != nil {
			logf("could not read %s: %v", filepath.Base(files[id]), err)
			continue
		}

		data, err := buildSized(ci, sizes)
		if err != nil {
			logf("could not build %s: %v", st.key, err)
			continue
		}

		for _, name := range st.names {
			cursors[name] = data
		}
		used++
		digest = append(digest, fmt.Sprintf("%d:%d:%d:%d", id, ci.img.Bounds().Dx(), ci.img.Bounds().Dy(), len(data)))
	}

	if used == 0 {
		return nil, errors.New("no cursor could be converted")
	}

	// The theme name carries a digest of what went into it. Hyprcursor caches a
	// theme by name and does not re-read the files when setcursor is called again
	// with the same name, so an unchanged name would hide the update. A fresh
	// name per change sidesteps that without needing a compositor restart.
	sum := sha256.Sum256([]byte(strings.Join(digest, "|")))
	short := hex.EncodeToString(sum[:])[:8]

	return &theme{
		name:    "crosshairx-" + short,
		cursors: cursors,
	}, nil
}

// buildSized emits one Xcursor file: the picture resampled to every requested
// nominal size, with the hotspot carried along and clamped.
func buildSized(ci *curImage, sizes []int) ([]byte, error) {
	base := ci.img.Bounds()
	longest := base.Dx()
	if base.Dy() > longest {
		longest = base.Dy()
	}
	if longest < 1 {
		return nil, errors.New("image has no pixels")
	}

	var frames []xcurFrame
	for _, nominal := range sizes {
		target := snapNominal(nominal)
		if target < 8 || target > 256 {
			continue
		}
		if len(frames) >= xcursorMaxTOC {
			logf("stopping at %d frames, the TOC limit is %d", len(frames), xcursorMaxTOC)
			break
		}

		// Scale by the longest side so the picture keeps its proportions; a
		// crosshair's strokes must not get thicker relative to its length.
		k := float64(target) / float64(longest)
		img := ci.img
		if k != 1 {
			img = resample(ci.img, k)
		}
		b := img.Bounds()
		frames = append(frames, xcurFrame{
			img:     img,
			xhot:    int(float64(ci.hotX)*k + 0.5),
			yhot:    int(float64(ci.hotY)*k + 0.5),
			nominal: target,
		})
		_ = b
	}

	if len(frames) == 0 {
		return nil, errors.New("no usable sizes")
	}
	return buildXcursor(frames)
}

// resample scales by an arbitrary factor.
//
// The two directions need different sampling. Upscaling uses nearest-neighbour,
// because the result is meant to stay crisp and smoothing would blur the
// silhouette. Downscaling uses an area average, because the source is an
// anti-aliased render rather than pixel art: nearest-neighbour on the way down
// either drops thin strokes or doubles their thickness, and a crosshair is
// almost nothing but thin strokes.
func resample(src *image.NRGBA, k float64) *image.NRGBA {
	b := src.Bounds()
	w := int(float64(b.Dx())*k + 0.5)
	h := int(float64(b.Dy())*k + 0.5)
	if w < 1 || h < 1 {
		return src
	}
	if w >= b.Dx() && h >= b.Dy() {
		return scaleNearest(src, w/b.Dx(), h/b.Dy())
	}

	dst := image.NewNRGBA(image.Rect(0, 0, w, h))
	sx := float64(b.Dx()) / float64(w)
	sy := float64(b.Dy()) / float64(h)

	for y := 0; y < h; y++ {
		y0 := b.Min.Y + int(float64(y)*sy)
		y1 := b.Min.Y + int(float64(y+1)*sy+0.9999)
		if y1 <= y0 {
			y1 = y0 + 1
		}
		if y1 > b.Max.Y {
			y1 = b.Max.Y
		}
		for x := 0; x < w; x++ {
			x0 := b.Min.X + int(float64(x)*sx)
			x1 := b.Min.X + int(float64(x+1)*sx+0.9999)
			if x1 <= x0 {
				x1 = x0 + 1
			}
			if x1 > b.Max.X {
				x1 = b.Max.X
			}

			// Average in premultiplied space, otherwise fully transparent pixels
			// drag the colour of the edge towards black and the cursor grows a
			// dark fringe.
			var rSum, gSum, bSum, aSum, aMax, n float64
			for yy := y0; yy < y1; yy++ {
				for xx := x0; xx < x1; xx++ {
					c := src.NRGBAAt(xx, yy)
					af := float64(c.A) / 255
					rSum += float64(c.R) * af
					gSum += float64(c.G) * af
					bSum += float64(c.B) * af
					aSum += float64(c.A)
					if float64(c.A) > aMax {
						aMax = float64(c.A)
					}
					n++
				}
			}
			if n == 0 {
				continue
			}
			var r, g, bl uint8
			if aSum > 0 {
				// Undo the premultiplication so the result is straight alpha.
				f := 255 / aSum
				r = clampByte(rSum * f)
				g = clampByte(gSum * f)
				bl = clampByte(bSum * f)
			}
			// Alpha takes the maximum in the block, not the mean.
			//
			// A crosshair at 20 px is nothing but thin strokes, so nearly every
			// output pixel partly overlaps transparent space and the mean leaves
			// the whole cursor semi-transparent — which is exactly the kind of
			// cursor you cannot see. The maximum keeps the solid core solid while
			// the average still shapes the silhouette.
			dst.SetNRGBA(x, y, color.NRGBA{R: r, G: g, B: bl, A: clampByte(aMax)})
		}
	}
	return dst
}

func clampByte(v float64) uint8 {
	i := int(v + 0.5)
	if i < 0 {
		return 0
	}
	if i > 255 {
		return 255
	}
	return uint8(i)
}

// scaleNearest is nearest-neighbour with independent factors, used when growing.
func scaleNearest(src *image.NRGBA, kx, ky int) *image.NRGBA {
	b := src.Bounds()
	if kx < 1 {
		kx = 1
	}
	if ky < 1 {
		ky = 1
	}
	dst := image.NewNRGBA(image.Rect(0, 0, b.Dx()*kx, b.Dy()*ky))
	for y := 0; y < dst.Bounds().Dy(); y++ {
		for x := 0; x < dst.Bounds().Dx(); x++ {
			dst.SetNRGBA(x, y, src.NRGBAAt(x/kx, y/ky))
		}
	}
	return dst
}

// themeRoots lists every directory a libXcursor based loader searches.
//
// Placement is not obvious: Hyprcursor scans /usr/share/icons,
// ~/.local/share/icons and ~/.icons, but on this machine a theme reachable only
// through ~/.local/share/icons was ignored while the same files through ~/.icons
// took effect. So write everywhere we can and warn about the rest.
var themeRoots = []string{
	"/usr/share/icons",
	defaultIconsDir(),
	homeDir(".icons"),
}

func defaultIconsDir() string { return homeDir(".local", "share", "icons") }

func homeDir(parts ...string) string {
	home, err := os.UserHomeDir()
	if err != nil {
		return ""
	}
	return filepath.Join(append([]string{home}, parts...)...)
}

// applyTheme writes the theme and asks the compositor to load it.
//
// inherit is written into index.theme so that cursor names this theme does not
// define still resolve. It matters when the user replaced only some of the 17
// states: without it the remaining names would fall back to whatever the
// Inherits line says instead of the theme that was active before.
func applyTheme(name string, cursors map[string][]byte, size int, inherit string) error {
	written, failed := 0, 0
	var lastErr error

	for _, root := range themeRoots {
		if root == "" {
			continue
		}
		if *flagIcons != "" && *flagIcons != defaultIconsDir() && root != *flagIcons {
			continue
		}

		dir := filepath.Join(root, name, "cursors")
		if err := writeThemeDir(dir, name, cursors, size, inherit); err != nil {
			failed++
			lastErr = err
			logf("could not write to %s: %v", dir, err)
			continue
		}
		written++
		logf("installed to %s", dir)
	}

	if written == 0 {
		if lastErr != nil {
			return fmt.Errorf("no theme directory could be written: %w", lastErr)
		}
		return errors.New("no theme directory could be written")
	}
	if failed > 0 {
		logf("%d of %d locations were not writable", failed, written+failed)
	}

	if *flagDry {
		logf("dry run: prepared %d cursor file(s)", len(cursors))
		return nil
	}
	return setCursor(name, size)
}

func writeThemeDir(dir, name string, cursors map[string][]byte, size int, inherit string) error {
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return err
	}
	for file, data := range cursors {
		if err := os.WriteFile(filepath.Join(dir, file), data, 0o644); err != nil {
			return err
		}
	}

	// An empty Inherits is valid and means "inherit nothing", but it would leave
	// undefined names unresolvable, so fall back to a name rather than leaving
	// the field blank.
	if inherit == "" {
		inherit = "Bibata-Modern-Ice"
	}

	var index strings.Builder
	fmt.Fprintf(&index,
		"[Icon Theme]\nName=%s\nComment=Converted from a Crosshair X custom cursor by crosshairx-cursor-adapter\nInherits=%s\n\n",
		name, inherit)
	fmt.Fprintf(&index, "[Cursor]\nSize=%d\nType=Fixed\n", size)
	return os.WriteFile(filepath.Join(dir, "..", "index.theme"), []byte(index.String()), 0o644)
}

// parseSizes turns a comma separated list into a sorted, deduplicated slice.
// One unparsable entry must not silently produce an empty theme.
func parseSizes(spec string) []int {
	var out []int
	seen := map[int]bool{}
	for _, part := range strings.Split(spec, ",") {
		part = strings.TrimSpace(part)
		if part == "" {
			continue
		}
		n, err := strconv.Atoi(part)
		if err != nil || n <= 0 {
			logf("ignoring unusable size %q", part)
			continue
		}
		if !seen[n] {
			seen[n] = true
			out = append(out, n)
		}
	}
	sort.Ints(out)
	return out
}
