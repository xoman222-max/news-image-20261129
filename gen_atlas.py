#!/usr/bin/env python3
"""Build atlas.bin for the 29 November 2026 news image.

Build-time tool only (uses PIL); the entry program itself is pure stdlib and
just reads atlas.bin. Format ATLAS1:
  magic b"ATLAS1", u32 nfonts
  per font: u8 name length, name bytes, u16 px, u16 asc, u16 nchars
  per char: u32 codepoint, i16 xoff, i16 yoff, u16 w, u16 h, u16 adv64,
            u32 blob offset, u32 blob length
  then the concatenated grayscale glyph bitmaps, one byte per pixel.
xoff/yoff are the bitmap origin relative to the pen baseline (yoff is
negative above the baseline). adv64 is the advance width in 1/64 px.
Only ASCII 32..126 plus a small set of punctuation codepoints.
"""
import struct

from PIL import Image, ImageDraw, ImageFont

SERIF_B = "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf"
SERIF_R = "/usr/share/fonts/truetype/noto/NotoSerif-Regular.ttf"
SERIF_I = "/usr/share/fonts/truetype/noto/NotoSerif-Italic.ttf"

FONTS = [
    ("mast", SERIF_B, 56),
    ("date", SERIF_B, 34),
    ("num", SERIF_B, 28),
    ("hero", SERIF_B, 21),
    ("feat", SERIF_B, 15),
    ("deck", SERIF_R, 12),
    ("listb", SERIF_B, 11),
    ("list", SERIF_R, 11),
    ("sub", SERIF_I, 15),
    ("stamp", SERIF_B, 10),
    ("small", SERIF_R, 10),
    ("tiny", SERIF_B, 9),
]

CHARS = [chr(c) for c in range(32, 127)] + [
    "\u2014", "\u2013", "\u00b7", "\u2018", "\u2019", "\u201c", "\u201d",
    "\u20ac", "\u2026", "\u00d7", "\u00b0", "\u2010", "\u00a3",
]


def build():
    out = bytearray()
    out += b"ATLAS1"
    out += struct.pack(">I", len(FONTS))
    blob = bytearray()
    for name, path, px in FONTS:
        font = ImageFont.truetype(path, px)
        asc, _desc = font.getmetrics()
        recs = []
        for ch in CHARS:
            img = Image.new("L", (px * 3, px * 3), 0)
            d = ImageDraw.Draw(img)
            d.text((px, px), ch, font=font, fill=255)
            bbox = img.getbbox()
            adv = font.getlength(ch)
            if bbox is None:
                recs.append((ord(ch), 0, 0, 0, 0, int(round(adv * 64)), 0, 0))
                continue
            x0, y0, x1, y1 = bbox
            w, h = x1 - x0, y1 - y0
            data = img.crop(bbox).tobytes()
            off = len(blob)
            blob += data
            baseline_y = px + asc
            recs.append((ord(ch), x0 - px, y0 - baseline_y, w, h,
                         int(round(adv * 64)), off, len(data)))
        nb = name.encode("ascii")
        out += struct.pack(">B", len(nb)) + nb
        out += struct.pack(">HHH", px, asc, len(recs))
        for (cp, xo, yo, w, h, adv, off, ln) in recs:
            out += struct.pack(">IhhHHHII", cp, xo, yo, w, h, adv, off, ln)
    out += blob
    return bytes(out)


if __name__ == "__main__":
    data = build()
    open("atlas.bin", "wb").write(data)
    print("atlas.bin bytes:", len(data))
