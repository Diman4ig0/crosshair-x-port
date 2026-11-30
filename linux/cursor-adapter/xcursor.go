package main

import (
	"errors"
	"fmt"
	"image"
)

// Xcursor on-disk constants, from X11's libXcursor (xcfile.h).
//
//	header   magic "Xcur", header size 16, version 1.0, ntoc
//	TOC      ntoc entries of {type, subtype, position}
//	chunks   image chunks, each a 36-byte header then width*height ARGB32
//
// Every field of an image chunk is a 32-bit word, including width, height,
// xhot, yhot and delay — which is easy to get wrong, since XcursorChunkInfo
// is widely quoted as using uint16 for the geometry. Verified against the
// Adwaita theme on this machine: 88 + 36 + 24*24*4 == 2428, exactly where
// the second TOC entry points.
//
// The pixels are native uint32, so on little-endian hosts they land in the
// file as B,G,R,A bytes, in top-down row order — the opposite of the
// bottom-up DIBs a .ani file uses.
const (
	xcursorMagic   = 0x72756358 // "Xcur"
	xcursorVersion = 0x00010000
	xcursorImage   = 0xfffd0002
	xcursorComment = 0xfffdffff

	xcursorHeaderSize  = 16
	xcursorTOCEntry    = 12
	xcursorChunkHeader = 36 // sizeof(XcursorChunkInfo)
	xcursorMaxTOC      = 256
)

// nominalSizes are the cursor sizes a compositor is likely to ask for. The
// loader picks the closest available, so emitting several helps.
var nominalSizes = []int{16, 20, 24, 28, 32, 40, 48, 56, 64, 72, 80, 96, 112, 128, 160, 192, 224, 256}

type xcurFrame struct {
	img     *image.NRGBA
	xhot    int
	yhot    int
	delay   int // milliseconds
	nominal int
}

// snapNominal maps a pixel width onto the nearest nominal cursor size.
func snapNominal(w int) int {
	if w < 1 {
		w = 1
	}
	for _, n := range nominalSizes {
		if w <= n {
			return n
		}
	}
	if w%2 == 1 {
		w++
	}
	return w
}

func appendU32(b []byte, v uint32) []byte {
	return append(b, byte(v), byte(v>>8), byte(v>>16), byte(v>>24))
}

func buildXcursor(frames []xcurFrame) ([]byte, error) {
	if len(frames) == 0 {
		return nil, errors.New("no frames to write")
	}
	if len(frames) > xcursorMaxTOC {
		return nil, fmt.Errorf("%d frames exceeds the %d entry TOC limit", len(frames), xcursorMaxTOC)
	}

	// Chunk offsets follow the header and the whole TOC.
	pos := make([]int, len(frames))
	off := xcursorHeaderSize + xcursorTOCEntry*len(frames)
	for i, f := range frames {
		if f.nominal <= 0 || f.nominal > 0xffff {
			return nil, fmt.Errorf("frame %d: bad nominal size %d", i, f.nominal)
		}
		b := f.img.Bounds()
		if b.Dx() > 0xffff || b.Dy() > 0xffff {
			return nil, fmt.Errorf("frame %d: %dx%d too large", i, b.Dx(), b.Dy())
		}
		pos[i] = off
		off += xcursorChunkHeader + b.Dx()*b.Dy()*4
	}

	buf := make([]byte, 0, off)
	buf = appendU32(buf, xcursorMagic)
	buf = appendU32(buf, xcursorHeaderSize)
	buf = appendU32(buf, xcursorVersion)
	buf = appendU32(buf, uint32(len(frames)))

	for i, f := range frames {
		buf = appendU32(buf, xcursorImage)
		buf = appendU32(buf, uint32(f.nominal))
		buf = appendU32(buf, uint32(pos[i]))
	}

	for _, f := range frames {
		b := f.img.Bounds()
		w, h := b.Dx(), b.Dy()

		buf = appendU32(buf, xcursorChunkHeader)
		buf = appendU32(buf, xcursorImage)
		buf = appendU32(buf, uint32(f.nominal))
		buf = appendU32(buf, 1)
		buf = appendU32(buf, uint32(w))
		buf = appendU32(buf, uint32(h))
		buf = appendU32(buf, uint32(clampHot(f.xhot, w)))
		buf = appendU32(buf, uint32(clampHot(f.yhot, h)))
		buf = appendU32(buf, uint32(f.delay))

		for y := 0; y < h; y++ {
			for x := 0; x < w; x++ {
				c := f.img.NRGBAAt(x, y)
				buf = append(buf, c.B, c.G, c.R, c.A)
			}
		}
	}

	return buf, nil
}

func clampHot(v, dim int) int {
	if dim <= 0 {
		return 0
	}
	if v < 0 {
		return 0
	}
	if v >= dim {
		return dim - 1
	}
	return v
}
