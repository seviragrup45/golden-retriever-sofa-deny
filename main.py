#!/usr/bin/env python3
"""Deny Everything: The Golden Retriever Sofa Cushion Contest.

Stdlib-only editorial cartoon renderer. Draws at 2x supersampling with
hand-rolled raster primitives, box-downsamples to 1024x1024, and writes
a PNG with a hand-rolled encoder (zlib + struct). No PIL, no network.
Deterministic: fixed layout, fixed pseudo-random scatter seed.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2
CW, CH = W * SS, H * SS

# Palette (flat editorial)
WALL = (247, 232, 199)
WALL_D = (238, 216, 176)
FLOOR = (196, 138, 88)
FLOOR_D = (170, 112, 66)
RUG = (178, 62, 58)
RUG_D = (146, 44, 44)
SOFA = (38, 110, 116)
SOFA_D = (26, 82, 88)
SOFA_L = (58, 136, 140)
CUSHION = (245, 176, 65)
CUSHION_D = (214, 140, 40)
INK = (43, 32, 28)
GOLD = (232, 163, 61)
GOLD_D = (185, 111, 31)
GOLD_L = (250, 205, 130)
CREAM = (255, 240, 210)
FLUFF = (255, 252, 244)
FLUFF_SH = (214, 205, 190)
PINK = (244, 140, 150)
WHITE = (255, 255, 255)


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    def _row_span(self, y, x0, x1, color):
        if y < 0 or y >= CH:
            return
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        i = (y * CW + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(color) * n

    def rect(self, x, y, w, h, color):
        x, y, w, h = [int(round(v * SS)) for v in (x, y, w, h)]
        for yy in range(y, y + h):
            self._row_span(yy, x, x + w - 1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(cy - ry), int(cy + ry)
        for yy in range(y0, y1 + 1):
            t = (yy - cy) / ry if ry else 0
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._row_span(yy, int(cx - dx), int(cx + dx), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def rrect(self, x, y, w, h, r, color):
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color)

    def polygon(self, pts, color):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._row_span(yy, int(nodes[i]), int(nodes[i + 1]), color)

    def line(self, x1, y1, x2, y2, width, color):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist * 2))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, width / 2, color)

    def polyline(self, pts, width, color, closed=False):
        seq = list(pts) + ([pts[0]] if closed else [])
        for a, b in zip(seq, seq[1:]):
            self.line(a[0], a[1], b[0], b[1], width, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color):
        steps = max(8, int(abs(a1 - a0) * 40))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], width, color)
            prev = p

    def rot_ellipse(self, cx, cy, rx, ry, deg, color, outline=None, ow=5):
        a = math.radians(deg)
        pts = []
        for i in range(48):
            t = 2 * math.pi * i / 48
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * math.cos(a) - ey * math.sin(a),
                        cy + ex * math.sin(a) + ey * math.cos(a)))
        self.polygon(pts, color)
        if outline:
            self.polyline(pts, ow, outline, closed=True)

    def outline_ellipse(self, cx, cy, rx, ry, color, ow=5):
        self.arc(cx, cy, rx, ry, 0, 2 * math.pi, ow, color)

    def outline_rrect(self, x, y, w, h, r, color, ow=6):
        self.line(x + r, y, x + w - r, y, ow, color)
        self.line(x + r, y + h, x + w - r, y + h, ow, color)
        self.line(x, y + r, x, y + h - r, ow, color)
        self.line(x + w, y + r, x + w, y + h - r, ow, color)
        self.arc(x + r, y + r, r, r, math.pi, 1.5 * math.pi, ow, color)
        self.arc(x + w - r, y + r, r, r, 1.5 * math.pi, 2 * math.pi, ow, color)
        self.arc(x + w - r, y + h - r, r, r, 0, 0.5 * math.pi, ow, color)
        self.arc(x + r, y + h - r, r, r, 0.5 * math.pi, math.pi, ow, color)


def fluff(c, cx, cy, s):
    """One cloud of stuffing: shaded outline puffs, white core."""
    k = ((int(cx) * 7 + int(cy) * 13) % 5 - 2) * 0.07
    puffs = [(-0.58, 0.18 + k, 0.52), (-0.18, -0.28, 0.62), (0.28, -0.18 - k, 0.58),
             (0.62, 0.22, 0.46), (-0.28, 0.38, 0.48), (0.3, 0.4 + k, 0.5),
             (0.02, 0.12, 0.55)]
    for dx, dy, r in puffs:
        c.circle(cx + dx * s, cy + dy * s, r * s, FLUFF_SH)
    for dx, dy, r in puffs:
        c.circle(cx + dx * s, cy + dy * s - 2, r * s - 3, FLUFF)


# 5x7 bitmap font for the speech bubble
FONT = {
    'W': ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    'H': ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    'C': ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    'U': ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    'S': ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    'I': ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    'N': ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    '?': ["01110", "10001", "00001", "00110", "00100", "00000", "00100"],
    ' ': ["00000"] * 7,
}


def draw_text(c, text, cx, cy, px, color):
    w = len(text) * 6 * px - px
    x0 = cx - w / 2
    y0 = cy - 3.5 * px
    for i, ch in enumerate(text):
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == '1':
                    c.rect(x0 + (i * 6 + gx) * px, y0 + gy * px,
                           px * 1.08, px * 1.08, color)


def draw(c):
    # Room
    c.rect(0, 0, 1024, 700, WALL)
    c.rect(0, 700, 1024, 324, FLOOR)
    for i in range(6):
        c.line(0, 740 + i * 52, 1024, 740 + i * 52, 4, FLOOR_D)
    c.rect(0, 688, 1024, 14, WALL_D)
    # Picture frame + sun print
    c.rrect(66, 70, 190, 150, 10, INK)
    c.rrect(80, 84, 162, 122, 6, (174, 216, 230))
    c.circle(128, 126, 26, CUSHION)
    c.polygon([(80, 206), (150, 140), (205, 206)], SOFA)
    c.polygon([(140, 206), (200, 152), (242, 206)], SOFA_D)
    # Rug
    c.ellipse(512, 880, 470, 128, RUG_D)
    c.ellipse(512, 872, 450, 118, RUG)
    c.ellipse(512, 872, 360, 88, (196, 82, 76))

    # ---- Sofa ----
    # backrest
    c.rrect(128, 308, 768, 330, 56, SOFA_D)
    c.rrect(144, 322, 736, 300, 48, SOFA)
    c.outline_rrect(144, 322, 736, 300, 48, INK, 7)
    # back cushions: left intact, right intact, centre one BURST
    for x in (176, 640):
        c.rrect(x, 348, 208, 210, 34, SOFA_L)
        c.outline_rrect(x, 348, 208, 210, 34, INK, 6)
        c.line(x + 24, 452, x + 184, 452, 5, SOFA_D)
    # seat base + arms
    c.rrect(112, 560, 800, 170, 44, SOFA)
    c.outline_rrect(112, 560, 800, 170, 44, INK, 7)
    c.line(112, 640, 912, 640, 6, SOFA_D)
    for x in (76, 812):
        c.rrect(x, 492, 136, 252, 52, SOFA_D)
        c.rrect(x + 14, 504, 108, 228, 44, SOFA)
        c.outline_rrect(x + 14, 504, 108, 228, 44, INK, 6)
    for x in (170, 806):
        c.rect(x, 730, 34, 52, INK)

    # Intact yellow throw pillow on the right seat (the survivor)
    sq = [(768 + dx, 552 + dy) for dx, dy in
          [(-52, -62), (40, -72), (66, -30), (58, 52), (8, 70), (-58, 46), (-68, -18)]]
    c.polygon(sq, CUSHION)
    c.polyline(sq, 6, INK, closed=True)
    c.circle(768, 552, 9, CUSHION_D)
    seam = [(768 + dx * 0.78, 552 + dy * 0.78) for dx, dy in
            [(-52, -62), (40, -72), (66, -30), (58, 52), (8, 70), (-58, 46), (-68, -18)]]
    c.polyline(seam, 4, CUSHION_D, closed=True)
    # EXPLODED cushion on the left seat: torn cover, burst seam, stuffing out
    c.polygon([(196, 470), (330, 446), (356, 560), (300, 636), (200, 620), (172, 540)], CUSHION)
    c.polyline([(196, 470), (330, 446), (356, 560), (300, 636), (200, 620), (172, 540)], 7, INK, closed=True)
    # jagged rip down its middle
    rip = [(268, 452), (244, 500), (282, 528), (248, 566), (278, 610)]
    c.polyline(rip, 10, (146, 92, 24))
    c.polyline([(232, 470), (262, 500), (238, 540)], 5, CUSHION_D)
    c.polyline([(312, 470), (290, 520), (318, 570)], 5, CUSHION_D)
    fluff(c, 262, 520, 52)
    fluff(c, 208, 606, 44)
    fluff(c, 330, 612, 42)
    fluff(c, 262, 640, 40)
    # burst lines radiating from the rip
    for x1, y1, x2, y2 in [(214, 448, 192, 414), (276, 430, 276, 392),
                           (340, 442, 366, 412)]:
        c.line(x1, y1, x2, y2, 8, CUSHION_D)
    # stuffing spilling across the seat either side of the dog
    fluff(c, 392, 628, 48)
    fluff(c, 648, 632, 46)
    fluff(c, 724, 648, 40)
    # airborne fluff
    for cx, cy, s_ in [(330, 286, 32), (700, 268, 30), (828, 392, 28),
                      (222, 330, 26), (612, 196, 22), (392, 196, 22),
                      (884, 560, 28), (140, 640, 26)]:
        fluff(c, cx, cy, s_)
    # jagged foam chunks (pale, angular - not eggs)
    for cx, cy in [(700, 716), (262, 726)]:
        cx, cy = cx, cy
        c.polygon([(cx - 30, cy + 12), (cx - 12, cy - 16), (cx + 16, cy - 10),
                   (cx + 32, cy + 9), (cx + 6, cy + 19)], (250, 214, 130))
        c.polyline([(cx - 30, cy + 12), (cx - 12, cy - 16), (cx + 16, cy - 10),
                    (cx + 32, cy + 9), (cx + 6, cy + 19)], 5, INK, closed=True)

    # ---- Golden retriever, sitting proudly in the middle ----
    # hind legs splayed
    c.rot_ellipse(356, 812, 96, 58, -24, GOLD, INK, 6)
    c.rot_ellipse(668, 812, 96, 58, 24, GOLD, INK, 6)
    c.ellipse(292, 862, 62, 34, GOLD_L)
    c.outline_ellipse(292, 862, 62, 34, INK, 6)
    c.ellipse(732, 862, 62, 34, GOLD_L)
    c.outline_ellipse(732, 862, 62, 34, INK, 6)
    for x in (268, 296, 708, 736):
        c.line(x, 842, x, 872, 5, GOLD_D)
    # body
    c.polygon([(512, 540), (648, 620), (676, 850), (348, 850), (376, 620)], GOLD)
    c.ellipse(512, 700, 168, 176, GOLD)
    c.polyline([(376, 620), (348, 850)], 7, INK)
    c.polyline([(648, 620), (676, 850)], 7, INK)
    # fluffy cream chest
    c.ellipse(512, 712, 104, 138, GOLD_L)
    c.ellipse(512, 680, 84, 108, CREAM)
    # front legs straight down, paws planted
    for x in (430, 552):
        c.rrect(x, 712, 62, 150, 28, GOLD)
        c.outline_rrect(x, 712, 62, 150, 28, INK, 6)
        c.ellipse(x + 31, 868, 48, 28, GOLD_L)
        c.outline_ellipse(x + 31, 868, 48, 28, INK, 6)
        c.line(x + 16, 852, x + 16, 878, 5, GOLD_D)
        c.line(x + 46, 852, x + 46, 878, 5, GOLD_D)
    # ears (floppy, darker)
    c.rot_ellipse(372, 512, 58, 122, 14, GOLD_D, INK, 7)
    c.rot_ellipse(652, 512, 58, 122, -14, GOLD_D, INK, 7)
    c.rot_ellipse(380, 522, 34, 88, 14, GOLD)
    c.rot_ellipse(644, 522, 34, 88, -14, GOLD)
    # head
    c.ellipse(512, 486, 152, 138, GOLD)
    c.outline_ellipse(512, 486, 152, 138, INK, 7)
    c.ellipse(512, 420, 118, 74, (240, 180, 84))
    # muzzle
    c.ellipse(512, 562, 88, 62, CREAM)
    c.outline_ellipse(512, 562, 88, 62, INK, 5)
    # nose
    c.ellipse(512, 532, 34, 24, INK)
    c.ellipse(500, 524, 11, 7, (120, 110, 105))
    # guilty little smile, slightly lopsided
    c.line(512, 556, 512, 574, 6, INK)
    c.arc(484, 566, 30, 20, 0.15 * math.pi, 0.95 * math.pi, 7, INK)
    c.arc(544, 562, 26, 17, 0.1 * math.pi, 0.8 * math.pi, 7, INK)
    # eyes glancing sideways (away from the damage)
    for cx in (446, 578):
        c.ellipse(cx, 478, 30, 34, WHITE)
        c.outline_ellipse(cx, 478, 30, 34, INK, 6)
        c.circle(cx + 13, 474, 15, INK)          # pupils pushed to the side
        c.circle(cx + 18, 468, 5, WHITE)
    # raised innocent brows
    c.arc(446, 442, 36, 22, 1.15 * math.pi, 1.9 * math.pi, 9, GOLD_D)
    c.arc(578, 442, 36, 22, 1.1 * math.pi, 1.85 * math.pi, 9, GOLD_D)
    # cheek blush of pure innocence
    c.ellipse(404, 540, 26, 15, PINK)
    c.ellipse(620, 540, 26, 15, PINK)
    # one puff of stuffing stuck on his head, one on his nose
    fluff(c, 574, 356, 34)
    fluff(c, 548, 520, 16)

    # Fluff pile he is sitting in (foreground)
    for cx, cy, s in [(330, 928, 58), (512, 940, 66), (680, 934, 60),
                      (806, 922, 50), (196, 900, 46), (884, 952, 48),
                      (140, 956, 48)]:
        fluff(c, cx, cy, s)
    # torn cushion cover remnant in front of his left paw, stuffing spilling
    strip = [(300, 912), (392, 894), (452, 908), (430, 944), (340, 952), (296, 936)]
    c.polygon(strip, CUSHION)
    c.polyline(strip, 6, INK, closed=True)
    c.polyline([(356, 902), (380, 922), (358, 946)], 6, (146, 92, 24))
    fluff(c, 376, 920, 28)

    # Speech bubble
    c.polygon([(706, 202), (650, 306), (756, 212)], WHITE)
    c.polyline([(706, 202), (650, 306)], 7, INK)
    c.polyline([(756, 212), (650, 306)], 7, INK)
    c.rrect(548, 36, 444, 178, 72, WHITE)
    c.outline_rrect(548, 36, 444, 178, 72, INK, 8)
    draw_text(c, "WHAT", 770, 88, 8, INK)
    draw_text(c, "CUSHION?", 770, 160, 8, INK)


def downsample(c):
    out = bytearray(W * H * 3)
    src = c.px
    for y in range(H):
        r0 = (2 * y) * CW * 3
        r1 = (2 * y + 1) * CW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[j + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
            out[j + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    c = Canvas()
    draw(c)
    data = png_bytes(downsample(c))
    written = []
    for path in ("/output/entry.png", "entry.png"):
        try:
            d = os.path.dirname(path)
            if d:
                os.makedirs(d, exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
            written.append(path)
        except OSError as e:
            print(f"skip {path}: {e}")
    print(f"entry.png {W}x{H} {len(data)} bytes -> {', '.join(written)}")


if __name__ == "__main__":
    main()
