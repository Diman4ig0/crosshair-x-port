package main

import (
	"bytes"
	"encoding/binary"
	"errors"
	"fmt"
	"image"
	"image/draw"
	_ "image/png"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
)

// Crosshair X writes one .cur per cursor state into its cursor directory, named
// custom-cursor-<OCRID>.cur. The files are produced by the application's own
// imageToCursorData: a 22 byte ICONDIR plus one ICONDIRENTRY, with a PNG payload
// concatenated instead of a BMP. Verified on the 17 files this application wrote
// on the test machine — all 263 bytes, hotspot 38/38, 76x76 RGBA.
//
//	offset 0   uint16  reserved (0)
//	offset 2   uint16  type, 1 = cursor, 2 = icon; both are produced
//	offset 4   uint16  entry count
//	offset 6   uint8   width  (0 means 256)
//	offset 7   uint8   height (0 means 256)
//	offset 8   uint8   colour count
//	offset 9   uint8   reserved
//	offset 10  uint16  hotspot x
//	offset 12  uint16  hotspot y
//	offset 14  uint32  payload size
//	offset 18  uint32  payload offset (always 22)
//	offset 22  PNG
const (
	curHeaderSize = 22
	curHotXOff    = 10
	curHotYOff    = 12
)

// curFileRe matches the names the application produces.
var curFileRe = regexp.MustCompile(`^custom-cursor-(\d+)\.cur$`)

// curImage is a decoded .cur: the picture plus its hotspot in pixels.
type curImage struct {
	img  *image.NRGBA
	hotX int
	hotY int
}

// cursorDir is where the application puts its cursors. It is derived from
// app.getPath("appData"), which on Linux is ~/.config, and the segment is
// "CrosshairX" with no space. Note this is NOT the electron userData directory,
// which is ~/.config/Crosshair X/ and holds a space.
func cursorDir() (string, error) {
	home, err := os.UserHomeDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(home, ".config", "CrosshairX", "CustomCursors"), nil
}

// parseCUR decodes a .cur file written by Crosshair X.
func parseCUR(data []byte) (*curImage, error) {
	if len(data) < curHeaderSize {
		return nil, errors.New("file is too short to be a .cur")
	}

	count := binary.LittleEndian.Uint16(data[4:6])
	if count < 1 {
		return nil, errors.New("no image entries")
	}

	// A multi entry .cur would mean several sizes. The application only ever
	// writes one, because it builds the file by hand. Refusing anything else is
	// safer than silently taking the first frame of something else.
	if count > 1 {
		return nil, fmt.Errorf("%d entries, expected 1", count)
	}

	hotX := int(binary.LittleEndian.Uint16(data[curHotXOff : curHotXOff+2]))
	hotY := int(binary.LittleEndian.Uint16(data[curHotYOff : curHotYOff+2]))

	payloadSize := binary.LittleEndian.Uint32(data[14:18])
	payloadOff := binary.LittleEndian.Uint32(data[18:22])
	if payloadOff < curHeaderSize {
		payloadOff = curHeaderSize
	}
	if uint64(payloadOff)+uint64(payloadSize) > uint64(len(data)) {
		return nil, fmt.Errorf("payload runs past the end of the file (%d+%d > %d)",
			payloadOff, payloadSize, len(data))
	}
	payload := data[payloadOff : payloadOff+payloadSize]

	// The payload is a PNG. Anything else would mean the file was not produced
	// by imageToCursorData, and guessing at the encoding is how the 36 vs 28 byte
	// header trap gets repeated.
	if !bytes.HasPrefix(payload, []byte("\x89PNG\r\n\x1a\n")) {
		return nil, errors.New("payload is not a PNG")
	}

	src, _, err := image.Decode(bytes.NewReader(payload))
	if err != nil {
		return nil, fmt.Errorf("PNG decode failed: %w", err)
	}

	b := src.Bounds()
	dst := image.NewNRGBA(image.Rect(0, 0, b.Dx(), b.Dy()))
	draw.Draw(dst, dst.Bounds(), src, b.Min, draw.Src)

	return &curImage{img: dst, hotX: hotX, hotY: hotY}, nil
}

// readCUR loads and decodes one .cur from disk.
func readCUR(path string) (*curImage, error) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	return parseCUR(raw)
}

// listCURFiles returns the .cur files in the cursor directory, keyed by OCR id.
func listCURFiles(dir string) (map[int]string, error) {
	entries, err := os.ReadDir(dir)
	if err != nil {
		return nil, err
	}
	out := map[int]string{}
	for _, e := range entries {
		if e.IsDir() {
			continue
		}
		m := curFileRe.FindStringSubmatch(e.Name())
		if m == nil {
			continue
		}
		id, err := strconv.Atoi(m[1])
		if err != nil {
			continue
		}
		out[id] = filepath.Join(dir, e.Name())
	}
	return out, nil
}
