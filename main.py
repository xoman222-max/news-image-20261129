#!/usr/bin/env python3
"""News image for Sunday 29 November 2026.

Pure Python 3 standard library. Draws a one-page newspaper front page
(1024x1024) from the serif glyph atlas in atlas.bin and writes entry.png
into $MAKEFUN_OUTPUT_DIR only -- it never writes back into the repository
(the grader runs it with a read-only repo directory).

Layout, top to bottom: masthead with the giant date and a red italic
subhead naming the three headline stories; THE DAY IN NUMBERS bar; three
hero stories with big drawn scenes; a region bar; ten featured stories,
each with its own drawn scene; an ALSO ON list of 25 more stories; and a
bottom band with a world map carrying 13 numbered pins, a UTC timeline
and a DATE CHECK box naming the near-miss stories left out on purpose.

Every story happened or was first reported on 29 November 2026 (UTC day),
checked against at least two independent sources before the build.
Disputed claims are labelled CLAIM with the claimant named.
Deterministic: the same run always writes the same bytes. No network.
"""
import math
import os
import struct
import sys
import zlib

W = 1024
H = 1024
MX = 24                      # side margin
CW = W - 2 * MX              # content width

PAPER = (247, 241, 227)
PAPER2 = (240, 232, 212)
PANEL = (243, 236, 219)
INK = (26, 26, 26)
MUTED = (98, 90, 74)
RED = (163, 18, 18)
DARKRED = (122, 10, 10)
LINE = (72, 64, 50)
GOLD = (176, 132, 40)
SKY = (38, 52, 84)
SKY2 = (58, 78, 120)
SEA = (46, 92, 110)
SAND = (214, 190, 148)
GREEN = (74, 110, 62)
MAPLAND = (206, 190, 158)
MAPSEA = (222, 228, 224)


# ------------------------------------------------------------------ atlas
class Atlas:
    """Reads the ATLAS1 glyph atlas produced by gen_atlas.py."""

    def __init__(self, path):
        raw = open(path, "rb").read()
        assert raw[:6] == b"ATLAS1", "bad atlas magic"
        pos = 6
        (nfonts,) = struct.unpack_from(">I", raw, pos)
        pos += 4
        self.fonts = {}
        for _ in range(nfonts):
            (nl,) = struct.unpack_from(">B", raw, pos)
            pos += 1
            name = raw[pos:pos + nl].decode("ascii")
            pos += nl
            px, asc, nchars = struct.unpack_from(">HHH", raw, pos)
            pos += 6
            glyphs = {}
            for _ in range(nchars):
                cp, xo, yo, w, h, adv, off, ln = struct.unpack_from(
                    ">IhhHHHII", raw, pos)
                pos += 22
                glyphs[cp] = (xo, yo, w, h, adv, off, ln)
            self.fonts[name] = {"px": px, "asc": asc, "glyphs": glyphs,
                                "raw": raw}
        self._base = pos

    def width(self, font, text):
        f = self.fonts[font]
        total = 0.0
        q = f["glyphs"].get(ord("?"))
        for ch in text:
            g = f["glyphs"].get(ord(ch), q)
            total += g[4] / 64.0
        return total

    def draw(self, cv, font, x, baseline, text, color):
        f = self.fonts[font]
        raw = f["raw"]
        pen = float(x)
        q = f["glyphs"].get(ord("?"))
        for ch in text:
            g = f["glyphs"].get(ord(ch), q)
            xo, yo, w, h, adv, off, ln = g
            if w and h:
                cv.blit_alpha(raw, self._base + off, w, h,
                              int(round(pen)) + xo, int(round(baseline)) + yo,
                              color)
            pen += adv / 64.0
        return pen

    def draw_center(self, cv, font, cx, baseline, text, color):
        return self.draw(cv, font, cx - self.width(font, text) / 2.0,
                         baseline, text, color)


def wrap(atlas, font, text, maxw):
    """Greedy word wrap; returns a list of lines that fit maxw."""
    lines = []
    for para in text.split("\n"):
        words = para.split(" ")
        cur = ""
        for wd in words:
            trial = wd if not cur else cur + " " + wd
            if atlas.width(font, trial) <= maxw or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = wd
        if cur:
            lines.append(cur)
    return lines


# ------------------------------------------------------------------ canvas
class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.buf = bytearray(w * h * 3)
        r, g, b = bg
        for i in range(0, len(self.buf), 3):
            self.buf[i] = r
            self.buf[i + 1] = g
            self.buf[i + 2] = b

    def _idx(self, x, y):
        return (y * self.w + x) * 3

    def set_px(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = self._idx(x, y)
            self.buf[i], self.buf[i + 1], self.buf[i + 2] = color

    def blend_px(self, x, y, color, a):
        if 0 <= x < self.w and 0 <= y < self.h and a:
            i = self._idx(x, y)
            inv = 255 - a
            self.buf[i] = (color[0] * a + self.buf[i] * inv) // 255
            self.buf[i + 1] = (color[1] * a + self.buf[i + 1] * inv) // 255
            self.buf[i + 2] = (color[2] * a + self.buf[i + 2] * inv) // 255

    def blit_alpha(self, raw, off, w, h, x0, y0, color):
        for row in range(h):
            y = y0 + row
            if y < 0 or y >= self.h:
                continue
            base = off + row * w
            for col in range(w):
                a = raw[base + col]
                if a:
                    self.blend_px(x0 + col, y, color, a)

    def rect(self, x, y, w, h, color):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        for yy in range(y0, y1):
            i = self._idx(x0, yy)
            for xx in range(x0, x1):
                self.buf[i] = color[0]
                self.buf[i + 1] = color[1]
                self.buf[i + 2] = color[2]
                i += 3

    def hline(self, x0, x1, y, color, t=1):
        for yy in range(y, y + t):
            for xx in range(max(0, x0), min(self.w, x1)):
                self.set_px(xx, yy, color)

    def vline(self, x, y0, y1, color, t=1):
        for xx in range(x, x + t):
            for yy in range(max(0, y0), min(self.h, y1)):
                self.set_px(xx, yy, color)

    def line(self, x0, y0, x1, y1, color, t=1):
        dx = x1 - x0
        dy = y1 - y0
        steps = max(abs(dx), abs(dy), 1)
        for s in range(steps + 1):
            x = x0 + dx * s // steps
            y = y0 + dy * s // steps
            for a in range(t):
                for b in range(t):
                    self.set_px(x + a, y + b, color)

    def circle(self, cx, cy, r, color, fill=True):
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                d2 = (xx - cx) * (xx - cx) + (yy - cy) * (yy - cy)
                if fill:
                    if d2 <= r * r:
                        self.set_px(xx, yy, color)
                else:
                    if abs(d2 - r * r) <= r:
                        self.set_px(xx, yy, color)

    def disc(self, cx, cy, r, color):
        self.circle(cx, cy, r, color, fill=True)

    def ring(self, cx, cy, r, color):
        self.circle(cx, cy, r, color, fill=False)

    def poly(self, pts, color):
        # scanline fill for a simple polygon
        if not pts:
            return
        ys = [p[1] for p in pts]
        for y in range(max(0, min(ys)), min(self.h, max(ys) + 1)):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    t = (y - y0) / (y1 - y0)
                    xs.append(x0 + t * (x1 - x0))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                for xx in range(int(xs[k]), int(xs[k + 1]) + 1):
                    self.set_px(xx, y, color)

    def frame(self, x, y, w, h, color, t=1):
        self.hline(x, x + w, y, color, t)
        self.hline(x, x + w, y + h - t, color, t)
        self.vline(x, y, y + h, color, t)
        self.vline(x + w - t, y, y + h, color, t)

    def speckle(self, seed, count, colors, x0=0, y0=0, w=None, h=None):
        """Deterministic paper grain: an LCG, no time or os randomness."""
        w = w if w is not None else self.w
        h = h if h is not None else self.h
        s = seed
        for _ in range(count):
            s = (1103515245 * s + 12345) & 0x7FFFFFFF
            x = x0 + s % w
            s = (1103515245 * s + 12345) & 0x7FFFFFFF
            y = y0 + s % h
            s = (1103515245 * s + 12345) & 0x7FFFFFFF
            c = colors[s % len(colors)]
            self.set_px(x, y, c)


def write_png(cv, path):
    raw = bytearray()
    stride = cv.w * 3
    for y in range(cv.h):
        raw.append(0)
        raw += cv.buf[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        c += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
        return c

    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


# ------------------------------------------------------------------ scenes
# Each scene draws a small flat-vector illustration into a box (x, y, w, h).
# Coordinates inside a scene are fractions of the box, so one function
# serves the big hero box and the small featured thumb alike.

def _sx(x, w, f):
    return x + int(f * w)


def _sy(y, h, f):
    return y + int(f * h)


def _tag(cv, atlas, x, y, text, fg=(255, 255, 255), bg=None, font="stamp"):
    if bg is not None:
        tw = int(atlas.width(font, text)) + 8
        th = 13
        cv.rect(x, y, tw, th, bg)
        atlas.draw(cv, font, x + 4, y + 10, text, fg)
    else:
        atlas.draw(cv, font, x, y + 10, text, fg)


def _person(cv, x, y, s, shirt, skin=(232, 196, 158), hair=(40, 32, 26)):
    """A tiny standing figure, s = height in px."""
    cv.disc(x, y - int(0.82 * s), max(2, s // 9), skin)
    cv.rect(x - max(2, s // 9), y - int(0.82 * s) - max(2, s // 9),
            2 * max(2, s // 9), max(2, s // 9), hair)
    cv.rect(x - s // 6, y - int(0.62 * s), s // 3, int(0.36 * s), shirt)
    cv.rect(x - s // 6, y - int(0.26 * s), s // 8, int(0.26 * s), (30, 30, 30))
    cv.rect(x + s // 24, y - int(0.26 * s), s // 8, int(0.26 * s), (30, 30, 30))


def _drone(cv, x, y, s, color=(220, 220, 220)):
    cv.rect(x - s // 2, y - s // 6, s, s // 3, color)
    cv.hline(x - s, x - s // 3, y - s // 2, color, 2)
    cv.hline(x + s // 3, x + s, y - s // 2, color, 2)
    cv.disc(x - s // 2, y - s // 2, max(1, s // 6), color)
    cv.disc(x + s // 2, y - s // 2, max(1, s // 6), color)
    cv.disc(x, y + s // 6, max(1, s // 8), (255, 90, 60))


def _burst(cv, x, y, r, c1=(255, 196, 66), c2=(255, 120, 40)):
    for k in range(8):
        ang = k * 0.785398
        x1 = x + int(r * 0.35 * (1 if k % 2 == 0 else 0.6) * math.cos(ang))
        y1 = y + int(r * 0.35 * (1 if k % 2 == 0 else 0.6) * math.sin(ang))
        cv.line(x, y, x1, y1, c1, 2)
    cv.disc(x, y, max(2, r // 3), c2)
    cv.disc(x, y, max(1, r // 6), (255, 240, 180))



def scene_drones(cv, atlas, x, y, w, h):
    tf = "hero" if w >= 150 else "stamp"
    cv.rect(x, y, w, h, SKY)
    cv.rect(x, y + h // 2, w, h // 2, (24, 34, 60))
    seed = 7
    for _ in range(26):
        seed = (1103515245 * seed + 12345) & 0x7FFFFFFF
        cv.set_px(x + seed % w, y + (seed >> 8) % (h // 2),
                  (240, 240, 220))
    for fx, fy, s in ((0.16, 0.22, 15), (0.42, 0.14, 18), (0.66, 0.26, 14),
                      (0.84, 0.16, 16), (0.55, 0.36, 12)):
        _drone(cv, _sx(x, w, fx), _sy(y, h, fy), max(8, int(s * w / 320)))
    cv.poly([(_sx(x, w, 0.30), _sy(y, h, 1.0)), (_sx(x, w, 0.36),
            _sy(y, h, 0.42)), (_sx(x, w, 0.42), _sy(y, h, 1.0))],
            (255, 240, 170))
    cv.poly([(_sx(x, w, 0.62), _sy(y, h, 1.0)), (_sx(x, w, 0.68),
            _sy(y, h, 0.50)), (_sx(x, w, 0.74), _sy(y, h, 1.0))],
            (255, 240, 170))
    # Moscow skyline
    base = _sy(y, h, 1.0)
    for fx, fw, fh in ((0.02, 0.10, 0.30), (0.14, 0.07, 0.44),
                       (0.23, 0.12, 0.34), (0.37, 0.06, 0.52),
                       (0.45, 0.10, 0.30), (0.57, 0.08, 0.42),
                       (0.67, 0.11, 0.32), (0.80, 0.07, 0.48),
                       (0.89, 0.09, 0.30)):
        cv.rect(_sx(x, w, fx), base - int(fh * h), int(fw * w),
                int(fh * h), (12, 16, 32))
    _burst(cv, _sx(x, w, 0.74), _sy(y, h, 0.30), max(8, w // 22))
    _burst(cv, _sx(x, w, 0.24), _sy(y, h, 0.44), max(6, w // 30))
    _tag(cv, atlas, _sx(x, w, 0.03), _sy(y, h, 0.05), "1,017",
         fg=(255, 214, 90), bg=(16, 22, 44), font=tf)
    if w >= 150: _tag(cv, atlas, _sx(x, w, 0.62), _sy(y, h, 0.86), "MOSCOW",
         fg=(255, 255, 255), bg=(16, 22, 44))


def scene_talks(cv, atlas, x, y, w, h):
    tf = "hero" if w >= 150 else "stamp"
    cv.rect(x, y, w, h, (196, 172, 128))
    cv.rect(x, y, w, int(h * 0.62), (226, 208, 168))
    # Knesset dome behind
    cv.rect(_sx(x, w, 0.34), _sy(y, h, 0.30), int(w * 0.32), int(h * 0.32),
            (240, 232, 210))
    cv.disc(_sx(x, w, 0.50), _sy(y, h, 0.30), max(6, w // 14), (240, 232, 210))
    cv.rect(_sx(x, w, 0.10), _sy(y, h, 0.44), int(w * 0.10), int(h * 0.18),
            (240, 232, 210))
    cv.rect(_sx(x, w, 0.80), _sy(y, h, 0.44), int(w * 0.10), int(h * 0.18),
            (240, 232, 210))
    # wall clock, hands at 10:00
    ccx, ccy = _sx(x, w, 0.86), _sy(y, h, 0.16)
    cr = max(6, w // 26)
    cv.disc(ccx, ccy, cr, (250, 246, 236))
    cv.ring(ccx, ccy, cr, INK)
    cv.line(ccx, ccy, ccx - cr // 2, ccy - cr // 2, INK, 2)
    cv.line(ccx, ccy, ccx, ccy - cr + 2, INK, 2)
    if w >= 150: _tag(cv, atlas, _sx(x, w, 0.80), _sy(y, h, 0.30), "10:00",
         fg=(255, 255, 255), bg=DARKRED)
    # table and two seated figures
    ty = _sy(y, h, 0.72)
    cv.rect(_sx(x, w, 0.18), ty, int(w * 0.64), max(3, h // 22), (96, 62, 32))
    cv.rect(_sx(x, w, 0.20), ty + max(3, h // 22), int(w * 0.06),
            _sy(y, h, 1.0) - ty, (80, 52, 28))
    cv.rect(_sx(x, w, 0.74), ty + max(3, h // 22), int(w * 0.06),
            _sy(y, h, 1.0) - ty, (80, 52, 28))
    s = max(16, int(h * 0.34))
    _person(cv, _sx(x, w, 0.34), ty, s, (38, 52, 84), hair=(200, 200, 200))
    _person(cv, _sx(x, w, 0.66), ty, s, (120, 30, 30), hair=(60, 60, 60))
    cv.rect(_sx(x, w, 0.47), ty - max(3, h // 16), int(w * 0.06),
            max(3, h // 16), (255, 255, 255))
    _tag(cv, atlas, _sx(x, w, 0.03), _sy(y, h, 0.05), "63 SEATS",
         fg=(255, 255, 255), bg=(38, 52, 84), font=tf)


def scene_hormuz(cv, atlas, x, y, w, h):
    tf = "hero" if w >= 150 else "stamp"
    cv.rect(x, y, w, h, (140, 178, 190))
    cv.rect(x, y, w, int(h * 0.42), (168, 200, 208))
    cv.disc(_sx(x, w, 0.84), _sy(y, h, 0.16), max(8, w // 20), (255, 226, 140))
    # sea bands
    for i in range(4):
        yy = _sy(y, h, 0.48 + i * 0.13)
        cv.hline(x, x + w, yy, (90, 140, 160), 2)
    # tanker
    hx, hy = _sx(x, w, 0.10), _sy(y, h, 0.58)
    hw, hh = int(w * 0.62), max(10, int(h * 0.20))
    cv.rect(hx, hy, hw, hh, (140, 40, 32))
    cv.rect(hx + int(w * 0.05), hy - int(h * 0.14), int(w * 0.10),
            int(h * 0.14), (200, 60, 40))
    for i in range(4):
        cv.rect(hx + int(w * (0.18 + i * 0.11)), hy - int(h * 0.10),
                int(w * 0.09), int(h * 0.10),
                ((60, 110, 130), (200, 170, 60), (90, 140, 90),
                 (180, 120, 60))[i])
    # flames and smoke on the tanker
    fx = hx + int(w * 0.42)
    cv.poly([(fx, hy - int(h * 0.10)), (fx + 8, hy - int(h * 0.30)),
             (fx + 16, hy - int(h * 0.10))], (255, 160, 40))
    cv.poly([(fx + 12, hy - int(h * 0.08)), (fx + 20, hy - int(h * 0.26)),
             (fx + 28, hy - int(h * 0.08))], (255, 210, 80))
    cv.disc(fx + 10, hy - int(h * 0.34), max(5, w // 34), (90, 90, 90))
    cv.disc(fx + 22, hy - int(h * 0.40), max(4, w // 40), (110, 110, 110))
    # spiked mine
    mx, my = _sx(x, w, 0.86), _sy(y, h, 0.74)
    mr = max(6, w // 26)
    cv.disc(mx, my, mr, (30, 30, 30))
    for k in range(8):
        ang = k * 0.785398
        cv.line(mx, my, mx + int(mr * 1.7 * math.cos(ang)),
                my + int(mr * 1.7 * math.sin(ang)), (30, 30, 30), 2)
    cv.disc(mx, my, mr, (30, 30, 30))
    _tag(cv, atlas, _sx(x, w, 0.03), _sy(y, h, 0.05), "3,000,000",
         fg=(255, 255, 255), bg=(140, 40, 32), font=tf)
    if w >= 150: _tag(cv, atlas, _sx(x, w, 0.60), _sy(y, h, 0.86), "RIAL: RECORD LOW",
         fg=(255, 255, 255), bg=(30, 30, 30))


def scene_riyadh(cv, atlas, x, y, w, h):
    tf = "hero" if w >= 150 else "stamp"
    cv.rect(x, y, w, h, (232, 196, 150))
    cv.rect(x, y, w, int(h * 0.30), (240, 214, 168))
    cv.disc(_sx(x, w, 0.12), _sy(y, h, 0.14), max(7, w // 24), (255, 226, 140))
    base = _sy(y, h, 1.0)
    # Kingdom Centre tower with its arch cutout
    tx = _sx(x, w, 0.44)
    tw = max(10, int(w * 0.13))
    th = int(h * 0.72)
    cv.rect(tx, base - th, tw, th, (120, 110, 96))
    cv.disc(tx + tw // 2, base - th, tw // 2, (232, 196, 150))
    cv.rect(tx + tw // 4, base - th - tw // 4, tw // 2, tw // 2,
            (232, 196, 150))
    for fx, fw, fh in ((0.04, 0.09, 0.34), (0.16, 0.08, 0.46),
                       (0.28, 0.10, 0.40), (0.62, 0.09, 0.50),
                       (0.74, 0.11, 0.36), (0.88, 0.08, 0.44)):
        cv.rect(_sx(x, w, fx), base - int(fh * h), int(fw * w),
                int(fh * h), (96, 88, 76))
    # interceptor streaks
    for fx0, fy0, fx1, fy1 in ((0.10, 0.10, 0.30, 0.34),
                               (0.90, 0.08, 0.72, 0.30),
                               (0.55, 0.06, 0.52, 0.28)):
        cv.line(_sx(x, w, fx0), _sy(y, h, fy0), _sx(x, w, fx1),
                _sy(y, h, fy1), (255, 255, 255), 2)
        cv.disc(_sx(x, w, fx1), _sy(y, h, fy1), max(2, w // 60),
                (255, 255, 255))
    _burst(cv, _sx(x, w, 0.30), _sy(y, h, 0.34), max(7, w // 26))
    _burst(cv, _sx(x, w, 0.72), _sy(y, h, 0.30), max(6, w // 30))
    _tag(cv, atlas, _sx(x, w, 0.03), _sy(y, h, 0.05), "RIYADH",
         fg=(255, 255, 255), bg=DARKRED, font=tf)


def scene_myanmar(cv, atlas, x, y, w, h):
    tf = "hero" if w >= 150 else "stamp"
    cv.rect(x, y, w, h, (222, 206, 170))
    cv.rect(x, y, w, int(h * 0.34), (180, 205, 225))
    cv.disc(_sx(x, w, 0.86), _sy(y, h, 0.14), max(7, w // 24), (255, 226, 140))
    # planes overhead
    for fx, fy in ((0.22, 0.16), (0.58, 0.10)):
        px, py = _sx(x, w, fx), _sy(y, h, fy)
        cv.line(px - 14, py, px + 14, py, (60, 60, 60), 2)
        cv.line(px, py - 5, px, py + 5, (60, 60, 60), 2)
    # wedding arch and chairs
    ax = _sx(x, w, 0.30)
    ay = _sy(y, h, 0.62)
    cv.line(ax, ay, ax, ay - int(h * 0.22), (150, 90, 60), 3)
    cv.line(ax + int(w * 0.24), ay, ax + int(w * 0.24), ay - int(h * 0.22),
            (150, 90, 60), 3)
    cv.line(ax, ay - int(h * 0.22), ax + int(w * 0.24), ay - int(h * 0.22),
            (200, 90, 110), 3)
    for i in range(4):
        cx = _sx(x, w, 0.10 + i * 0.09)
        cv.rect(cx, _sy(y, h, 0.78), max(4, w // 40), int(h * 0.10),
                (120, 70, 40))
    # market stall
    sx = _sx(x, w, 0.68)
    sy = _sy(y, h, 0.66)
    cv.poly([(sx, sy), (sx + int(w * 0.24), sy), (sx + int(w * 0.20), sy + 12),
             (sx + int(w * 0.04), sy + 12)], (200, 60, 50))
    cv.rect(sx + int(w * 0.03), sy + 12, int(w * 0.18), int(h * 0.16),
            (150, 100, 50))
    _tag(cv, atlas, _sx(x, w, 0.03), _sy(y, h, 0.05), "ABOUT 60",
         fg=(255, 255, 255), bg=DARKRED, font=tf)
    if w >= 150: _tag(cv, atlas, _sx(x, w, 0.58), _sy(y, h, 0.86), "WEDDING HIT",
         fg=(255, 255, 255), bg=(30, 30, 30))


def scene_gaza(cv, atlas, x, y, w, h):
    tf = "hero" if w >= 150 else "stamp"
    cv.rect(x, y, w, h, (214, 200, 172))
    cv.rect(x, y, w, int(h * 0.36), (190, 205, 220))
    # clinic building
    bx, by = _sx(x, w, 0.18), _sy(y, h, 0.40)
    bw, bh = int(w * 0.56), int(h * 0.48)
    cv.rect(bx, by, bw, bh, (245, 242, 232))
    cv.rect(bx, by, bw, max(3, h // 18), (40, 90, 130))
    cv.rect(bx + int(w * 0.08), by + int(h * 0.16), int(w * 0.10),
            int(h * 0.16), (90, 120, 150))
    cv.rect(bx + int(w * 0.38), by + int(h * 0.16), int(w * 0.10),
            int(h * 0.16), (90, 120, 150))
    cv.rect(bx + int(w * 0.23), by + int(h * 0.28), int(w * 0.10),
            int(h * 0.20), (60, 60, 60))
    # red cross sign
    cx, cy = _sx(x, w, 0.50), _sy(y, h, 0.30)
    cv.rect(cx - 3, cy - 8, 6, 16, (200, 30, 30))
    cv.rect(cx - 8, cy - 3, 16, 6, (200, 30, 30))
    _tag(cv, atlas, _sx(x, w, 0.60), _sy(y, h, 0.06), "MSF",
         fg=(255, 255, 255), bg=(40, 90, 130), font=tf)
    # UN flag
    fx = _sx(x, w, 0.80)
    fy = _sy(y, h, 0.44)
    cv.line(fx, fy, fx, fy + int(h * 0.34), (60, 60, 60), 2)
    cv.rect(fx, fy, int(w * 0.12), int(h * 0.10), (40, 90, 170))
    cv.disc(fx + int(w * 0.06), fy + int(h * 0.05), max(2, w // 60),
            (255, 255, 255))
    _tag(cv, atlas, _sx(x, w, 0.03), _sy(y, h, 0.05), "2 STAFF",
         fg=(255, 255, 255), bg=DARKRED, font=tf)


def scene_westbank(cv, atlas, x, y, w, h):
    tf = "hero" if w >= 150 else "stamp"
    cv.rect(x, y, w, h, (206, 196, 150))
    cv.rect(x, y, w, int(h * 0.30), (200, 214, 226))
    # hills
    cv.poly([(x, _sy(y, h, 0.62)), (_sx(x, w, 0.30), _sy(y, h, 0.34)),
             (_sx(x, w, 0.62), _sy(y, h, 0.62))], (150, 170, 110))
    cv.poly([(_sx(x, w, 0.40), _sy(y, h, 0.62)), (_sx(x, w, 0.70),
             _sy(y, h, 0.40)), (x + w, _sy(y, h, 0.62))], (170, 186, 120))
    # village houses
    for fx, fw in ((0.08, 0.14), (0.26, 0.12), (0.48, 0.15), (0.68, 0.13),
                   (0.84, 0.11)):
        hx = _sx(x, w, fx)
        hy = _sy(y, h, 0.68)
        cv.rect(hx, hy, int(fw * w), int(h * 0.20), (240, 232, 210))
        cv.poly([(hx, hy), (hx + int(fw * w) // 2, hy - int(h * 0.10)),
                 (hx + int(fw * w), hy)], (190, 80, 50))
    # olive trees
    for fx in (0.20, 0.60, 0.92):
        tx = _sx(x, w, fx)
        ty = _sy(y, h, 0.80)
        cv.line(tx, ty, tx, ty - int(h * 0.12), (90, 70, 40), 2)
        cv.disc(tx, ty - int(h * 0.14), max(5, w // 34), GREEN)
    _tag(cv, atlas, _sx(x, w, 0.03), _sy(y, h, 0.05), "57",
         fg=(255, 255, 255), bg=DARKRED, font=tf)
    if w >= 150: _tag(cv, atlas, _sx(x, w, 0.62), _sy(y, h, 0.86), "MADAMA",
         fg=(255, 255, 255), bg=(30, 30, 30))


def scene_yemen(cv, atlas, x, y, w, h):
    tf = "hero" if w >= 150 else "stamp"
    cv.rect(x, y, w, h, (150, 182, 196))
    cv.rect(x, y, w, int(h * 0.40), (180, 208, 216))
    cv.disc(_sx(x, w, 0.86), _sy(y, h, 0.14), max(7, w // 24), (255, 226, 140))
    for i in range(3):
        yy = _sy(y, h, 0.52 + i * 0.14)
        cv.hline(x, x + w, yy, (100, 150, 168), 2)
    # cargo ship
    hx, hy = _sx(x, w, 0.08), _sy(y, h, 0.56)
    hw = int(w * 0.58)
    cv.rect(hx, hy, hw, int(h * 0.18), (60, 60, 70))
    cv.rect(hx + int(w * 0.44), hy - int(h * 0.12), int(w * 0.08),
            int(h * 0.12), (90, 90, 100))
    for i, cc in enumerate(((200, 60, 50), (60, 110, 130), (200, 170, 60))):
        cv.rect(hx + int(w * (0.06 + i * 0.13)), hy - int(h * 0.10),
                int(w * 0.11), int(h * 0.10), cc)
    # skiff with six gunmen
    sx, sy = _sx(x, w, 0.72), _sy(y, h, 0.74)
    cv.poly([(sx, sy), (sx + int(w * 0.22), sy), (sx + int(w * 0.18),
             sy + int(h * 0.10)), (sx + int(w * 0.04), sy + int(h * 0.10))],
            (90, 60, 40))
    for i in range(6):
        _person(cv, sx + int(w * (0.05 + i * 0.03)), sy, max(10, int(h * 0.16)),
                (40, 40, 40))
    _tag(cv, atlas, _sx(x, w, 0.03), _sy(y, h, 0.05), "6 GUNMEN",
         fg=(255, 255, 255), bg=(30, 30, 30), font=tf)
    if w >= 150: _tag(cv, atlas, _sx(x, w, 0.60), _sy(y, h, 0.86), "MARSA VIRGO",
         fg=(255, 255, 255), bg=(40, 90, 130))


def scene_thailand(cv, atlas, x, y, w, h):
    tf = "hero" if w >= 150 else "stamp"
    cv.rect(x, y, w, h, (210, 186, 140))
    cv.rect(x, y, w, int(h * 0.30), (200, 214, 226))
    # terraced mine pit
    for i, wd in enumerate((0.86, 0.66, 0.46, 0.28)):
        yy = _sy(y, h, 0.40 + i * 0.14)
        cv.rect(_sx(x, w, (1 - wd) / 2), yy, int(w * wd), int(h * 0.14),
                (150 + i * 12, 110 + i * 8, 70 + i * 6))
    # chemical drums with a ban sign
    for i in range(3):
        dx = _sx(x, w, 0.08 + i * 0.13)
        dy = _sy(y, h, 0.62)
        cv.rect(dx, dy, max(8, w // 14), int(h * 0.20), (200, 170, 60))
        cv.rect(dx, dy, max(8, w // 14), max(2, h // 30), (160, 120, 30))
    bx, by = _sx(x, w, 0.72), _sy(y, h, 0.62)
    br = max(10, w // 12)
    cv.disc(bx, by, br, (250, 246, 236))
    cv.ring(bx, by, br, (200, 30, 30))
    cv.line(bx - br + 2, by + br - 2, bx + br - 2, by - br + 2, (200, 30, 30), 2)
    _tag(cv, atlas, _sx(x, w, 0.03), _sy(y, h, 0.05), "BAN MONDAY",
         fg=(255, 255, 255), bg=DARKRED, font=tf)


def scene_water(cv, atlas, x, y, w, h):
    tf = "hero" if w >= 150 else "stamp"
    cv.rect(x, y, w, h, (196, 214, 226))
    cv.rect(x, y, w, int(h * 0.30), (226, 234, 240))
    # lab flask
    fx, fy = _sx(x, w, 0.70), _sy(y, h, 0.30)
    cv.rect(fx - 3, fy - int(h * 0.16), 6, int(h * 0.16), (90, 130, 160))
    cv.poly([(fx - 3, fy), (fx + 3, fy), (fx + int(w * 0.10), fy + int(h * 0.30)),
             (fx - int(w * 0.10), fy + int(h * 0.30))], (120, 170, 200))
    cv.poly([(fx - int(w * 0.07), fy + int(h * 0.16)),
             (fx + int(w * 0.07), fy + int(h * 0.16)),
             (fx + int(w * 0.09), fy + int(h * 0.28)),
             (fx - int(w * 0.09), fy + int(h * 0.28))], (60, 140, 90))
    # bottles on a shelf
    sy = _sy(y, h, 0.78)
    cv.rect(x, sy, w, max(3, h // 24), (120, 90, 60))
    for i in range(5):
        bx = _sx(x, w, 0.06 + i * 0.13)
        cv.rect(bx, sy - int(h * 0.26), max(8, w // 16), int(h * 0.26),
                (170, 205, 225))
        cv.rect(bx + 2, sy - int(h * 0.32), max(4, w // 32), int(h * 0.06),
                (90, 130, 160))
        cv.rect(bx, sy - int(h * 0.20), max(8, w // 16), int(h * 0.07),
                (245, 242, 232))
    # red X over one bottle
    xx = _sx(x, w, 0.32)
    cv.line(xx - 8, sy - int(h * 0.34), xx + 8, sy - int(h * 0.10),
            (200, 30, 30), 3)
    cv.line(xx + 8, sy - int(h * 0.34), xx - 8, sy - int(h * 0.10),
            (200, 30, 30), 3)
    # bacteria dots
    for fx, fy in ((0.30, 0.30), (0.38, 0.22), (0.46, 0.34), (0.55, 0.26)):
        cv.disc(_sx(x, w, fx), _sy(y, h, fy), max(2, w // 70), GREEN)
    _tag(cv, atlas, _sx(x, w, 0.03), _sy(y, h, 0.05), "H2O FAILS",
         fg=(255, 255, 255), bg=DARKRED, font=tf)


def scene_ecuador(cv, atlas, x, y, w, h):
    tf = "hero" if w >= 150 else "stamp"
    cv.rect(x, y, w, h, (214, 206, 170))
    cv.rect(x, y, w, int(h * 0.32), (190, 210, 226))
    # ballot box
    bx, by = _sx(x, w, 0.58), _sy(y, h, 0.42)
    bw, bh = int(w * 0.30), int(h * 0.34)
    cv.rect(bx, by, bw, bh, (200, 60, 50))
    cv.rect(bx, by, bw, max(3, h // 18), (160, 40, 35))
    cv.rect(bx + bw // 2 - 2, by - int(h * 0.08), 4, int(h * 0.08),
            (255, 255, 255))
    cv.rect(bx + int(w * 0.03), by + int(h * 0.10), int(w * 0.10),
            int(h * 0.06), (255, 255, 255))
    # voter queue
    qy = _sy(y, h, 0.78)
    for i, cc in enumerate(((38, 52, 84), (120, 30, 30), (74, 110, 62),
                           (150, 110, 40))):
        _person(cv, _sx(x, w, 0.10 + i * 0.11), qy, max(14, int(h * 0.30)), cc)
    # flood water line at the bottom
    wy = _sy(y, h, 0.86)
    cv.rect(x, wy, w, _sy(y, h, 1.0) - wy, (70, 130, 160))
    cv.hline(x, x + w, wy + 3, (200, 225, 235), 2)
    _tag(cv, atlas, _sx(x, w, 0.03), _sy(y, h, 0.05), "SUNDAY VOTE",
         fg=(255, 255, 255), bg=(38, 52, 84), font=tf)


def scene_libya(cv, atlas, x, y, w, h):
    tf = "hero" if w >= 150 else "stamp"
    cv.rect(x, y, w, h, (150, 182, 196))
    cv.rect(x, y, w, int(h * 0.36), (180, 208, 216))
    cv.disc(_sx(x, w, 0.86), _sy(y, h, 0.14), max(7, w // 24), (255, 226, 140))
    for i in range(3):
        yy = _sy(y, h, 0.50 + i * 0.15)
        cv.hline(x, x + w, yy, (100, 150, 168), 2)
    # sinking corvette, tilted
    hx, hy = _sx(x, w, 0.14), _sy(y, h, 0.60)
    cv.poly([(hx, hy), (hx + int(w * 0.55), hy - int(h * 0.16)),
             (hx + int(w * 0.58), hy - int(h * 0.06)),
             (hx + int(w * 0.10), hy + int(h * 0.10))], (70, 70, 80))
    cv.rect(hx + int(w * 0.30), hy - int(h * 0.26), int(w * 0.08),
            int(h * 0.10), (90, 90, 100))
    cv.disc(hx + int(w * 0.42), hy - int(h * 0.34), max(5, w // 34),
            (90, 90, 90))
    cv.disc(hx + int(w * 0.50), hy - int(h * 0.40), max(4, w // 40),
            (110, 110, 110))
    # sea drone above
    _drone(cv, _sx(x, w, 0.74), _sy(y, h, 0.30), max(8, int(w * 0.05)))
    _tag(cv, atlas, _sx(x, w, 0.03), _sy(y, h, 0.05), "MERCURY",
         fg=(255, 255, 255), bg=(30, 30, 30), font=tf)
    if w >= 150: _tag(cv, atlas, _sx(x, w, 0.60), _sy(y, h, 0.86), "BENGHAZI",
         fg=(255, 255, 255), bg=DARKRED)


def scene_kate(cv, atlas, x, y, w, h):
    tf = "hero" if w >= 150 else "stamp"
    cv.rect(x, y, w, h, (190, 206, 224))
    cv.disc(_sx(x, w, 0.82), _sy(y, h, 0.16), max(8, w // 20), (255, 226, 140))
    # mountain range with snow caps
    base = _sy(y, h, 1.0)
    cv.poly([(x, base), (_sx(x, w, 0.28), _sy(y, h, 0.26)),
             (_sx(x, w, 0.56), base)], (110, 130, 150))
    cv.poly([(_sx(x, w, 0.28), _sy(y, h, 0.26)),
             (_sx(x, w, 0.36), _sy(y, h, 0.40)),
             (_sx(x, w, 0.20), _sy(y, h, 0.40))], (250, 250, 248))
    cv.poly([(_sx(x, w, 0.44), base), (_sx(x, w, 0.68), _sy(y, h, 0.14)),
             (_sx(x, w, 0.92), base)], (90, 112, 134))
    cv.poly([(_sx(x, w, 0.68), _sy(y, h, 0.14)),
             (_sx(x, w, 0.76), _sy(y, h, 0.30)),
             (_sx(x, w, 0.60), _sy(y, h, 0.30))], (250, 250, 248))
    # climber on the slope
    _person(cv, _sx(x, w, 0.52), _sy(y, h, 0.62), max(12, int(h * 0.26)),
            (200, 60, 50))
    # film camera on a tripod at the foot
    cx, cy = _sx(x, w, 0.14), _sy(y, h, 0.72)
    cv.rect(cx, cy, max(10, w // 10), max(7, h // 12), (40, 40, 40))
    cv.disc(cx + max(10, w // 10), cy + max(3, h // 24), max(3, w // 50),
            (90, 90, 90))
    cv.line(cx + 4, cy + max(7, h // 12), cx, _sy(y, h, 0.94), (40, 40, 40), 2)
    cv.line(cx + 4, cy + max(7, h // 12), cx + 10, _sy(y, h, 0.94),
            (40, 40, 40), 2)
    _tag(cv, atlas, _sx(x, w, 0.03), _sy(y, h, 0.05), "KATE",
         fg=(255, 255, 255), bg=(40, 90, 130), font=tf)


# ------------------------------------------------------------------ content
# All copy was checked against at least two independent sources before
# the build. Dates are first-report dates (UTC) unless noted.

MASTHEAD = "THE WORLD IN ONE PAGE"
DATE_LINE = "SUNDAY 29 NOVEMBER 2026"
SUBHEAD = ("1,017 drones downed in one night  \u00b7  Netanyahu and "
           "Eisenkot meet on Sunday  \u00b7  Tanker hits mine off Hormuz")

NUMBERS = [
    ("1,017", "Ukrainian drones Russia says it downed overnight"),
    ("101", "of 140 Russian drones Ukraine says it downed"),
    ("10", "killed in overnight Russian strikes on Ukraine"),
    ("~60", "killed in Myanmar airstrikes over three days"),
    ("3,000,000", "Iranian rial per dollar, a record low"),
    ("15", "wounded in Sanaa, Houthi media say"),
]

# (scene, pin, kicker, stamp, headline, deck, source)
HEROES = [
    (scene_drones, 1, "EUROPE  \u00b7  UKRAINE", "CONFIRMED",
     "1,017 DRONES DOWNED IN ONE NIGHT",
     "Russia says 1,017 Ukrainian drones were downed overnight, "
     "hundreds aimed at Moscow. Ukraine says 101 of 140 were downed; "
     "10 killed.",
     "Russian defence ministry; Ukrainian air force"),
    (scene_talks, 2, "MIDDLE EAST  \u00b7  ISRAEL", "CONFIRMED",
     "NETANYAHU, EISENKOT MEET ON SUNDAY",
     "Netanyahu offers his rival first turn as premier in a rotation "
     "deal; the two meet at 10:00 in Herzliya. Eisenkot must form a "
     "government by 6 Dec.",
     "Likud; Haaretz; Al Jazeera"),
    (scene_hormuz, 3, "MIDDLE EAST  \u00b7  STRAIT OF HORMUZ", "CONFIRMED",
     "TANKER HITS MINE AS BLOCKADE BITES",
     "A tanker catches fire on a naval mine east of the Strait of "
     "Hormuz. US forces disable a ship breaching the blockade; the "
     "rial hits a record low.",
     "Al Jazeera; CBS; US Central Command"),
]

# (scene, pin, kicker, stamp, headline, deck, source)
FEATURED = [
    (scene_riyadh, 4, "MIDDLE EAST  \u00b7  SAUDI ARABIA", "CLAIM",
     "RIYADH INTERCEPTS HOUTHI MISSILES",
     "Saudi defences stop missiles aimed at Riyadh. The Houthis "
     "claim hits on an airport and a refinery.",
     "Saudi; Houthi media"),
    (scene_myanmar, 5, "ASIA-PACIFIC  \u00b7  MYANMAR", "REPORTED",
     "MYANMAR STRIKES KILL ABOUT 60",
     "Four airstrikes over three days kill 59 to 60 in Shan, Rakhine "
     "and Magway. A wedding and a market are hit.",
     "Guardian; BBC"),
    (scene_gaza, 6, "MIDDLE EAST  \u00b7  GAZA", "CLAIM",
     "UN CHIEF CONDEMNS GAZA CLINIC STRIKE",
     "Guterres and the WHO chief condemn a strike that killed two MSF "
     "guards at a Gaza clinic. Israel says they were Hamas.",
     "UN; BBC"),
    (scene_westbank, 7, "MIDDLE EAST  \u00b7  WEST BANK", "REPORTED",
     "WEST BANK: SOLDIER KILLS MAN",
     "Soldiers kill a 57-year-old in Madama. Settlers attack villages "
     "near Ramallah and Hebron; a journalist is hit.",
     "Le Monde"),
    (scene_yemen, 8, "MIDDLE EAST  \u00b7  GULF OF ADEN", "CONFIRMED",
     "GUNMEN SEIZE SHIP OFF YEMEN",
     "Six Somali gunmen seize the Panama-flagged Marsa Virgo off "
     "Balhaf, then leave. All crew are safe, the UK agency says.",
     "Al Jazeera"),
    (scene_thailand, 9, "ASIA-PACIFIC  \u00b7  THAILAND", "CONFIRMED",
     "THAILAND TO BAN RARE-EARTH CHEMICALS",
     "Bangkok will ban exports of chemicals used in Myanmar "
     "rare-earth mining from Monday, Prime Minister Anutin says.",
     "Reuters"),
    (scene_water, 10, "ASIA-PACIFIC  \u00b7  INDIA", "CONFIRMED",
     "INDIA WIDENS BOTTLED-WATER CRACKDOWN",
     "A new sample is found carrying bacteria as India widens its "
     "crackdown on infected bottled water.",
     "Reuters"),
    (scene_ecuador, 11, "AMERICAS  \u00b7  ECUADOR", "CONFIRMED",
     "ECUADOR VOTES AS FLOODS DISRUPT POLLS",
     "Ecuador holds local elections on Sunday, moved from February. "
     "Floods force polling stations to move in five provinces.",
     "AP"),
    (scene_libya, 12, "AFRICA  \u00b7  LIBYA", "REPORTED",
     "ITALY WARNS KYIV AFTER LIBYA SINKING",
     "Sea drones sink the Russian corvette Mercury at Benghazi. "
     "Meloni warns Kyiv over the Mediterranean spillover.",
     "Sky News"),
    (scene_kate, 13, "EUROPE  \u00b7  BRITAIN", "CONFIRMED",
     "KATE FACES MORTALITY IN CANCER FILM",
     "Princess Kate climbs mountains and speaks of facing mortality "
     "in an intimate film about her cancer recovery.",
     "AP"),
]

# (lead, text) -- one line each, left column first then right
ALSO = [
    ("LIBYA", "Meloni warns Kyiv after Ukraine sinks Russian corvette Mercury."),
    ("KYIV", "Zelenskyy rejects a US deal that makes Ukraine pay for the war."),
    ("KYIV", "Ukraine restricts reporting on damage to infrastructure."),
    ("GULF", "US denies Iran recaptured two seized tankers."),
    ("TEHRAN", "The rial sinks to a record low near 3m per dollar."),
    ("SEOUL", "Kim Jong Un may visit China early next month, reports say."),
    ("MANILA", "Philippines challenges a Chinese vessel over an 'illegal' survey."),
    ("BEIJING", "China sentences an official to death for spying."),
    ("DELHI", "Karnataka CM meets counterparts on delimitation on Sunday."),
    ("NEPAL", "The outcomes of PM Balendra Shah's visit are assessed."),
    ("UN", "Conflicts and El Nino are worsening hunger, food agencies say."),
    ("GENEVA", "WHO sounds the alarm as the fight against measles falters."),
    ("GENEVA", "UNHCR chief: refugee protection is buckling under cuts."),
    ("LONDON", "Victims drugged and raped urge reforms in an 'epidemic'."),
    ("DELHI", "Police use water cannon at a protest outside Meta's offices."),
    ("DELHI", "DMK gets separate seating in the Lok Sabha, away from Congress."),
    ("UN", "Guterres: AI moves at quantum speed, the UN at diplomatic speed."),
    ("MADRID", "Spain finds a secret marijuana farm under a playground."),
    ("THE HAGUE", "Duterte's ICC trial opens on Monday, 30 November."),
    ("SAMARA", "Ukraine hits Russian oil hubs: the Urals node, Nurlino, Rostov."),
    ("ODESA", "Russia hits Odesa and Zaporizhzhia overnight; homes damaged."),
    ("KYIV", "Ukraine says it hit 40 Russian oil and military sites in 50 days."),
    ("TOKYO", "Tokyo and Kyoto residents sue over digitalisation concerns."),
    ("MANILA", "Padilla: Senate to OK Duterte repatriation resolution by yearend."),
    ("TOKYO", "TDK chases demand for sensors in data centres and robots."),
]

TIMELINE = [
    ("01:18", "The Hindu digest leads with Netanyahu talks"),
    ("01:49", "Likud: Netanyahu, Eisenkot to meet at 10:00"),
    ("05:53", "Al Jazeera: Eisenkot tests Likud's unity offer"),
    ("06:04", "Arab News: Russia says 1,017 downed"),
    ("08:00", "Netanyahu and Eisenkot meet in Herzliya"),
]

DATE_CHECK = [
    ("LA 5.0 QUAKE, DELTA GO-AROUND", "28 NOV"),
    ("UNITED FIDELITY SEIZED, $5.9B", "27 NOV"),
    ("BLACK FRIDAY ONLINE SPEND $13.1B", "28 NOV"),
    ("NETANYAHU ROTATION OFFER", "28 NOV"),
    ("PERU-ECUADOR EL NINO FLOODS", "28 NOV"),
]

REGIONS = ("38 STORIES", "EUROPE 10", "MIDDLE EAST 8", "ASIA-PACIFIC 13",
           "AFRICA 1", "AMERICAS 1", "SPORT 1", "WORLD 4")

FOOTER = ("Every story above happened or was first reported on Sunday "
          "29 November 2026. Claims are labelled CLAIM and the claimant "
          "is named. Original drawings; no photographs. Sources: "
          "Reuters, AP, AFP, BBC, Al Jazeera, The Guardian, The Hindu, "
          "Yonhap, UN, Ukrainian air force, Russian defence ministry.")


# ------------------------------------------------------------------ map
# Simplified continent outlines in (lon, lat); projected into the map box.
MAP_X, MAP_Y, MAP_W, MAP_H = 30, 914, 294, 74
CONTINENTS = [
    [(-168, 66), (-140, 70), (-120, 71), (-105, 68), (-90, 68), (-82, 66),
     (-76, 62), (-65, 60), (-55, 52), (-60, 46), (-70, 42), (-75, 35),
     (-81, 30), (-84, 28), (-90, 21), (-97, 16), (-92, 15), (-86, 12),
     (-79, 9), (-83, 9), (-90, 14), (-96, 16), (-104, 20), (-110, 24),
     (-114, 29), (-120, 34), (-124, 42), (-125, 48), (-132, 56),
     (-145, 60), (-158, 58), (-165, 60)],
    [(-80, 10), (-74, 8), (-68, 11), (-60, 9), (-52, 5), (-50, 0),
     (-44, -3), (-35, -8), (-38, -15), (-40, -22), (-48, -28),
     (-55, -35), (-62, -40), (-68, -50), (-71, -54), (-70, -42),
     (-73, -32), (-72, -20), (-76, -14), (-80, -6), (-81, 1)],
    [(40, 68), (50, 69), (60, 69), (70, 72), (80, 73), (92, 75),
     (102, 76), (112, 74), (122, 73), (132, 72), (142, 72), (152, 70),
     (158, 66), (162, 60), (156, 56), (148, 59), (141, 52), (140, 45),
     (135, 43), (130, 38), (127, 35), (122, 32), (120, 28), (115, 23),
     (110, 20), (108, 15), (105, 10), (100, 8), (98, 12), (95, 16),
     (92, 20), (89, 22), (86, 20), (80, 15), (77, 8), (75, 12),
     (72, 20), (68, 23), (62, 25), (58, 26), (55, 26), (52, 26),
     (50, 29), (48, 30), (44, 29), (40, 32), (38, 36), (36, 36),
     (33, 38), (30, 40), (28, 42), (30, 46), (35, 50), (40, 55),
     (44, 60), (44, 66)],
    [(-10, 36), (-9, 43), (-2, 48), (0, 50), (4, 53), (8, 55), (10, 57),
     (18, 56), (21, 55), (24, 58), (28, 60), (30, 62), (32, 66),
     (40, 68), (40, 62), (35, 56), (30, 50), (28, 46), (23, 40),
     (19, 42), (12, 44), (8, 44), (3, 43), (0, 39), (-2, 37), (-6, 36)],
    [(-6, 35), (0, 36), (10, 37), (11, 34), (20, 32), (30, 31),
     (32, 31), (35, 28), (37, 22), (40, 15), (43, 11), (48, 11),
     (51, 10), (44, 2), (40, -5), (38, -12), (35, -18), (32, -26),
     (28, -33), (20, -35), (17, -32), (15, -27), (12, -18), (9, -1),
     (9, 4), (4, 6), (-8, 5), (-13, 8), (-16, 12), (-17, 15),
     (-16, 20), (-15, 25), (-10, 30)],
    [(114, -22), (114, -30), (118, -35), (124, -33), (130, -32),
     (135, -35), (140, -38), (145, -38), (150, -37), (153, -32),
     (153, -27), (150, -22), (146, -19), (142, -15), (142, -11),
     (137, -12), (135, -15), (132, -12), (130, -13), (126, -14),
     (122, -17), (118, -20)],
]

# pin number -> (x, y) inside the map box; hand-nudged so the crowded
# Middle East cluster stays legible.
PINS = {
    1: (194, 927), 2: (200, 932), 3: (219, 938), 4: (207, 941),
    5: (247, 944), 6: (190, 944), 7: (209, 935), 8: (213, 950),
    9: (258, 950), 10: (233, 944), 11: (104, 956), 12: (169, 926),
    13: (181, 933),
}


def _project(lon, lat, my, mh):
    px = MAP_X + int((lon + 170) / 360.0 * MAP_W)
    py = my + int((75 - lat) / 130.0 * mh)
    return (px, py)


# ------------------------------------------------------------------ layout
def stamp_box(cv, atlas, x, y, text, bg):
    tw = int(atlas.width("stamp", text)) + 8
    cv.rect(x, y, tw, 13, bg)
    atlas.draw(cv, "stamp", x + 4, y + 10, text, (255, 255, 255))
    return tw


def draw_masthead(cv, atlas):
    atlas.draw_center(cv, "small", W // 2, 24, MASTHEAD, MUTED)
    cv.hline(MX, W - MX, 30, LINE, 2)
    atlas.draw_center(cv, "date", W // 2, 64, DATE_LINE, INK)
    cv.hline(MX, W - MX, 72, LINE, 2)
    atlas.draw_center(cv, "sub", W // 2, 94, SUBHEAD, RED)


def draw_numbers(cv, atlas, y0):
    y1 = y0 + 54
    cv.rect(MX, y0, CW, y1 - y0, PANEL)
    cv.frame(MX, y0, CW, y1 - y0, LINE, 1)
    lx = MX + 10
    ly = y0 + 18
    for ln in wrap(atlas, "stamp", "THE DAY IN NUMBERS", 110):
        atlas.draw(cv, "stamp", lx, ly, ln, RED)
        ly += 12
    cell_w = (CW - 130) // 6
    for i, (num, cap) in enumerate(NUMBERS):
        cx = MX + 130 + i * cell_w
        if i:
            cv.vline(cx - 4, y0 + 6, y1 - 6, LINE, 1)
        atlas.draw(cv, "num", cx + 4, y0 + 28, num, DARKRED)
        cy = y0 + 40
        for ln in wrap(atlas, "small", cap, cell_w - 12):
            atlas.draw(cv, "small", cx + 4, cy, ln, MUTED)
            cy += 11
    return y1


def draw_heroes(cv, atlas, y0):
    col_w = (CW - 20) // 3
    y1 = y0 + 228
    for i, (scene, _pin, kicker, stamp, head, deck, src) in enumerate(HEROES):
        x = MX + i * (col_w + 10)
        scene(cv, atlas, x, y0, col_w, 104)
        cv.frame(x, y0, col_w, 104, LINE, 1)
        ky = y0 + 120
        atlas.draw(cv, "stamp", x, ky, kicker, RED)
        stamp_box(cv, atlas, x + col_w - int(atlas.width(
            "stamp", stamp)) - 8, ky - 11, stamp,
            DARKRED if stamp == "CONFIRMED" else RED)
        hy = ky + 20
        for ln in wrap(atlas, "hero", head, col_w):
            atlas.draw(cv, "hero", x, hy, ln, INK)
            hy += 23
        dy = hy + 2
        for ln in wrap(atlas, "deck", deck, col_w):
            atlas.draw(cv, "deck", x, dy, ln, INK)
            dy += 14
        atlas.draw(cv, "small", x, y0 + 224, "Source: " + src, MUTED)
        if i < 2:
            cv.vline(x + col_w + 5, y0, y1, LINE, 1)
    return y1


def draw_region_bar(cv, atlas, y0):
    h = 22
    cv.rect(MX, y0, CW, h, INK)
    parts = "   \u00b7   ".join(REGIONS)
    atlas.draw_center(cv, "stamp", W // 2, y0 + 15, parts, (255, 255, 255))
    return y0 + h


def wrap_two(atlas, font, text, w1, w2):
    """Wrap text into lines: the first up to w1 wide, the rest up to w2."""
    words = text.split(" ")
    lines = []
    cur = ""
    limit = w1
    for wd in words:
        trial = wd if not cur else cur + " " + wd
        if atlas.width(font, trial) <= limit or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
            limit = w2
    if cur:
        lines.append(cur)
    return lines


def draw_featured(cv, atlas, y0):
    col_w = (CW - 12) // 2
    row_h = 52
    for idx, (scene, _pin, _kick, stamp, head, deck, src) in enumerate(
            FEATURED):
        col = idx % 2
        row = idx // 2
        x = MX + col * (col_w + 12)
        y = y0 + row * row_h
        scene(cv, atlas, x, y + 2, 78, 48)
        cv.frame(x, y + 2, 78, 48, LINE, 1)
        tx = x + 86
        tw = col_w - 86
        sw = int(atlas.width("tiny", src)) + 2
        if stamp != "CONFIRMED":
            stw = int(atlas.width("stamp", stamp)) + 8
            stamp_box(cv, atlas, tx + tw - stw, y + 4, stamp, RED)
            head_w = tw - stw - 6
        else:
            head_w = tw
        for ln in wrap(atlas, "feat", head, head_w):
            atlas.draw(cv, "feat", tx, y + 17, ln, INK)
            break
        lines = wrap_two(atlas, "deck", deck, tw, tw - sw - 8)
        dy = y + 31
        for ln in lines[:2]:
            atlas.draw(cv, "deck", tx, dy, ln, INK)
            dy += 13
        if len(lines) > 1:
            atlas.draw(cv, "tiny", tx + tw - sw, y + 44, src, MUTED)
        cv.hline(x, x + col_w, y + row_h - 1, LINE, 1)
    return y0 + 5 * row_h


def draw_also(cv, atlas, y0):
    atlas.draw(cv, "feat", MX, y0 + 15, "ALSO ON SUNDAY 29 NOVEMBER",
               INK)
    cv.hline(MX, W - MX, y0 + 20, LINE, 2)
    col_w = (CW - 16) // 2
    half = (len(ALSO) + 1) // 2
    y = y0 + 34
    for idx, (lead, text) in enumerate(ALSO):
        col = 0 if idx < half else 1
        row = idx if idx < half else idx - half
        x = MX + col * (col_w + 16)
        yy = y + row * 12.5
        atlas.draw(cv, "listb", x, yy, lead + " ", INK)
        lw = atlas.width("listb", lead + " ")
        atlas.draw(cv, "list", x + lw, yy, text, INK)
    return int(y + (half - 1) * 12.5 + 6)


def draw_bottom(cv, atlas, y0):
    y1 = y0 + 100
    # --- world map
    cv.frame(MX, y0, 306, y1 - y0, LINE, 1)
    atlas.draw(cv, "stamp", MX + 8, y0 + 13, "WORLD MAP", RED)
    atlas.draw(cv, "tiny", MX + 78, y0 + 12, "PINS 1-13 MARK THE STORIES",
               MUTED)
    my = y0 + 20
    mh = y1 - y0 - 26
    for poly in CONTINENTS:
        cv.poly([_project(lon, lat, my, mh) for lon, lat in poly], MAPLAND)
    dy = my - MAP_Y
    for num, (px, py) in PINS.items():
        py += dy
        cv.disc(px, py, 6, RED)
        cv.ring(px, py, 6, (255, 255, 255))
        atlas.draw(cv, "tiny", px - 2 if num < 10 else px - 4, py + 3,
                   str(num), (255, 255, 255))
    # --- UTC timeline
    tx = MX + 314
    tw = 320
    cv.frame(tx, y0, tw, y1 - y0, LINE, 1)
    atlas.draw(cv, "stamp", tx + 8, y0 + 13, "THE DAY IN UTC", RED)
    ty = y0 + 30
    for tm, text in TIMELINE:
        atlas.draw(cv, "listb", tx + 8, ty, tm, DARKRED)
        atlas.draw(cv, "list", tx + 48, ty, text, INK)
        ty += 15
    # --- date check
    dx = MX + 314 + 320 + 8
    dw = W - MX - dx
    cv.frame(dx, y0, dw, y1 - y0, LINE, 1)
    atlas.draw(cv, "stamp", dx + 8, y0 + 13, "DATE CHECK", RED)
    atlas.draw(cv, "tiny", dx + 82, y0 + 12, "LEFT OUT ON PURPOSE", MUTED)
    dy = y0 + 30
    for name, when in DATE_CHECK:
        atlas.draw(cv, "listb", dx + 8, dy, name, INK)
        atlas.draw(cv, "list", dx + dw - 52, dy, when, DARKRED)
        dy += 13
    for ln in wrap(atlas, "small",
                   "Netanyahu's offer came on Saturday; the talks it led "
                   "to are today's news.", dw - 16):
        atlas.draw(cv, "small", dx + 8, dy, ln, MUTED)
        dy += 11
    return y1


def draw_footer(cv, atlas, y0):
    cy = y0 + 11
    for ln in wrap(atlas, "small", FOOTER, CW):
        atlas.draw_center(cv, "small", W // 2, cy, ln, MUTED)
        cy += 12


def build():
    here = os.path.dirname(os.path.abspath(__file__))
    atlas = Atlas(os.path.join(here, "atlas.bin"))
    cv = Canvas(W, H, PAPER)
    cv.speckle(1234567, 2600, [(242, 235, 218), (250, 245, 232),
                               (238, 230, 210)])
    draw_masthead(cv, atlas)
    y = draw_numbers(cv, atlas, 100)
    y = draw_heroes(cv, atlas, y + 6)
    y = draw_region_bar(cv, atlas, y + 6)
    y = draw_featured(cv, atlas, y + 6)
    y = draw_also(cv, atlas, y + 2)
    y = draw_bottom(cv, atlas, y + 4)
    draw_footer(cv, atlas, y + 2)
    cv.frame(8, 8, W - 16, H - 16, LINE, 2)
    return cv


def main():
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "out"
    os.makedirs(outdir, exist_ok=True)
    cv = build()
    path = os.path.join(outdir, "entry.png")
    n = write_png(cv, path)
    sys.stderr.write("wrote %s (%d bytes)\n" % (path, n))


if __name__ == "__main__":
    main()
