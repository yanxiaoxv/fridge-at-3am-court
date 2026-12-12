"""The Fridge at 3 A.M. -- entry program.

One frame, one joke: at 3 a.m. the fridge holds court. A milk carton
in a judge's wig bangs a carrot gavel over the stinking leftovers in
the dock, a cheese wedge prosecutes, and six eggs sit as the jury.

Everything is drawn procedurally with the Python standard library
only (no Pillow on the grader): a small scanline rasteriser renders
the scene at 2x and box-downsamples to 1024x1024 for clean edges,
then writes a PNG with zlib. Fixed geometry, no assets, no network,
no randomness -- two runs write byte-identical files.

Local check:  mkdir -p out && MAKEFUN_OUTPUT_DIR=out python3 main.py
"""

import math
import os
import struct
import zlib
from pathlib import Path

W = H = 1024
SS = 2  # supersampling factor

# ---------------------------------------------------------------- canvas


def _rgb(hexstr):
    return tuple(int(hexstr[i:i + 2], 16) for i in (1, 3, 5))


INK = _rgb("#232038")       # outline / darkest navy
NIGHT = _rgb("#101736")
NIGHT2 = _rgb("#1d2a5e")
STEEL = _rgb("#c7d5df")
STEEL_D = _rgb("#93a9ba")
CREAM = _rgb("#fdf3d8")
CREAM_D = _rgb("#ecd9ae")
MINT = _rgb("#bfe0d2")
MINT_D = _rgb("#8fc3ae")
WOOD = _rgb("#9a6238")
WOOD_D = _rgb("#74451f")
GOLD = _rgb("#f2b63c")
WHITE = _rgb("#ffffff")
MILK_BLUE = _rgb("#3d7bd6")
CHEESE = _rgb("#ffc93c")
CHEESE_D = _rgb("#e09a1f")
PICKLE = _rgb("#58a447")
PICKLE_D = _rgb("#3c7a30")
EGG = _rgb("#fff6e3")
CARTON = _rgb("#c9a877")
CARTON_D = _rgb("#a37f4e")
RED = _rgb("#e2483d")
PINK = _rgb("#f6a8b8")
BROWN = _rgb("#b06a35")
BROWN_D = _rgb("#7e4520")
GREY_WIG = _rgb("#e8e6df")
SWEAT = _rgb("#6ec6e8")
STINK = _rgb("#7fbf4d")


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def _span(self, y, x0, x1, color, alpha=255):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(x0))
        x1 = min(self.w - 1, int(x1))
        if x1 < x0:
            return
        row = y * self.w * 3
        r, g, b = color
        if alpha >= 255:
            self.px[row + x0 * 3:row + (x1 + 1) * 3] = bytes(color) * (x1 - x0 + 1)
        else:
            a = alpha / 255.0
            ia = 1.0 - a
            for x in range(x0, x1 + 1):
                i = row + x * 3
                self.px[i] = int(self.px[i] * ia + r * a)
                self.px[i + 1] = int(self.px[i + 1] * ia + g * a)
                self.px[i + 2] = int(self.px[i + 2] * ia + b * a)

    def rect(self, x, y, w, h, color, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self._span(yy, x * SS, (x + w) * SS - 1, color, alpha)

    def vgrad(self, x, y, w, h, top, bottom):
        for i in range(int(h * SS)):
            t = i / max(1, int(h * SS) - 1)
            c = tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
            self._span(int(y * SS) + i, x * SS, (x + w) * SS - 1, c)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self._span(yy, (cx - dx) * SS, (cx + dx) * SS - 1, color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def polygon(self, pts, color, alpha=255):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, nodes[i] * SS, nodes[i + 1] * SS - 1, color, alpha)

    def rrect(self, x, y, w, h, r, color, alpha=255):
        self.rect(x + r, y, w - 2 * r, h, color, alpha)
        self.rect(x, y + r, w, h - 2 * r, color, alpha)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color, alpha)

    def line(self, x1, y1, x2, y2, width, color, alpha=255):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist / max(1.0, width / 3)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                        width / 2, color, alpha)

    def polyline(self, pts, width, color, alpha=255):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, color, alpha)

    def arc(self, cx, cy, r, a0, a1, width, color, alpha=255):
        pts = []
        n = max(8, int(abs(a1 - a0) * r / 6))
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.polyline(pts, width, color, alpha)

    def wave(self, x, y, length, amp, width, color, alpha=255, vertical=True):
        pts = []
        for i in range(25):
            t = i / 24
            off = amp * math.sin(t * math.pi * 3)
            if vertical:
                pts.append((x + off, y - length * t))
            else:
                pts.append((x + length * t, y + off))
        self.polyline(pts, width, color, alpha)


def outline_poly(cv, pts, fill, width=7):
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    big = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy) or 1
        big.append((x + dx / d * width, y + dy / d * width))
    cv.polygon(big, INK)
    cv.polygon(pts, fill)


def outlined_ellipse(cv, cx, cy, rx, ry, fill, width=6):
    cv.ellipse(cx, cy, rx + width, ry + width, INK)
    cv.ellipse(cx, cy, rx, ry, fill)


def outlined_rrect(cv, x, y, w, h, r, fill, width=6):
    cv.rrect(x - width, y - width, w + 2 * width, h + 2 * width, r + width, INK)
    cv.rrect(x, y, w, h, r, fill)


# tiny 5x7 block font, only the letters the scene prints
FONT = {
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "X": ["10001", "01010", "00100", "00100", "00100", "01010", "10001"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    " ": ["00000"] * 7,
}


def text(cv, s, x, y, scale, color):
    cx = x
    for ch in s:
        glyph = FONT[ch]
        for row, line in enumerate(glyph):
            for col, bit in enumerate(line):
                if bit == "1":
                    cv.rect(cx + col * scale, y + row * scale, scale, scale, color)
        cx += 6 * scale
    return cx - x


def eyes(cv, cx, cy, gap, r, look_x=0, look_y=0, lid=0.0):
    """Pair of cartoon eyes; lid 0..1 droops the eyelids (stern judge)."""
    for sgn in (-1, 1):
        ex = cx + sgn * gap
        outlined_ellipse(cv, ex, cy, r, r * 1.18, WHITE, width=4)
        cv.circle(ex + look_x, cy + look_y, r * 0.42, INK)
        cv.circle(ex + look_x + r * 0.14, cy + look_y - r * 0.16, r * 0.13, WHITE)
        if lid > 0:
            cv.ellipse(ex, cy - r * 1.18 + lid * r * 1.1, r + 3, r * 0.62, INK)


def brows(cv, cx, cy, gap, length, angle, width=8):
    for sgn in (-1, 1):
        x = cx + sgn * gap
        cv.line(x - sgn * length / 2, cy - angle, x + sgn * length / 2,
                cy + angle, width, INK)


# ---------------------------------------------------------------- scene


def draw(cv):
    # night kitchen behind the open fridge
    cv.vgrad(0, 0, W, H, NIGHT2, NIGHT)
    for sx, sy, sr in ((52, 120, 4), (968, 90, 5), (40, 420, 3), (982, 520, 4),
                       (70, 800, 3), (960, 860, 4), (150, 40, 3), (880, 34, 3)):
        cv.circle(sx, sy, sr, _rgb("#8fa3d9"), alpha=160)
    cv.ellipse(512, 992, 470, 42, _rgb("#05081c"), alpha=190)

    # fridge body and glowing interior
    outlined_rrect(cv, 72, 42, 880, 940, 40, STEEL, width=7)
    cv.rrect(96, 66, 832, 892, 30, STEEL_D)
    cv.vgrad(118, 88, 788, 848, CREAM, CREAM_D)
    cv.polygon([(118, 88), (196, 88), (196, 936), (118, 936)], MINT, alpha=120)
    cv.polygon([(906, 88), (828, 88), (828, 936), (906, 936)], MINT, alpha=120)
    cv.rrect(118, 88, 788, 848, 22, INK, alpha=0)  # no-op keeps order clear

    # night closes in at the edges; only the bulb's pool is warm
    cv.rect(118, 88, 788, 848, _rgb("#1c2a5e"), alpha=26)
    cv.polygon([(118, 88), (300, 88), (210, 936), (118, 936)],
               _rgb("#141f4a"), alpha=62)
    cv.polygon([(906, 88), (724, 88), (814, 936), (906, 936)],
               _rgb("#141f4a"), alpha=62)
    # bulb and its cone of light
    cv.polygon([(512, 128), (240, 700), (784, 700)], _rgb("#ffe9a8"), alpha=66)
    cv.ellipse(512, 140, 220, 96, _rgb("#ffedb3"), alpha=110)
    for ra in (-0.85, -0.42, 0.42, 0.85):
        cv.line(512 + 54 * math.sin(ra), 140 + 26 * math.cos(ra),
                512 + 82 * math.sin(ra), 140 + 52 * math.cos(ra),
                7, GOLD, alpha=200)
    outlined_ellipse(cv, 512, 132, 40, 30, _rgb("#ffe98a"), width=5)
    cv.ellipse(500, 122, 14, 9, WHITE, alpha=220)
    cv.rect(496, 92, 32, 18, STEEL_D)

    # wall clock: three o'clock sharp
    outlined_ellipse(cv, 214, 196, 56, 56, WHITE, width=7)
    for i in range(12):
        a = i * math.pi / 6
        r1 = 42 if i % 3 else 36
        cv.line(214 + r1 * math.sin(a), 196 - r1 * math.cos(a),
                214 + 48 * math.sin(a), 196 - 48 * math.cos(a), 5, INK)
    cv.line(214, 196, 214, 158, 8, INK)          # minute hand up
    cv.line(214, 196, 246, 196, 10, INK)         # hour hand on three
    cv.circle(214, 196, 7, RED)

    # sleeping jam jar, top-left shelf; ketchup dozing top-right
    cv.rect(150, 300, 560, 12, MINT_D)
    outlined_rrect(cv, 296, 226, 66, 76, 12, _rgb("#c93a5e"), width=5)
    cv.rect(292, 210, 74, 20, GOLD)
    eyes(cv, 329, 262, 15, 8, lid=0.85)
    outlined_rrect(cv, 700, 218, 52, 84, 16, RED, width=5)
    cv.polygon([(712, 218), (740, 218), (734, 190), (718, 190)], RED)
    eyes(cv, 726, 258, 13, 8, lid=0.85)

    # ---- Judge Milk, centre stage behind the bench
    # gable top + carton body
    outline_poly(cv, [(414, 330), (512, 262), (610, 330)], WHITE, width=6)
    outlined_rrect(cv, 414, 322, 196, 248, 14, WHITE, width=6)
    cv.rect(414, 494, 196, 76, MILK_BLUE)
    text(cv, "MILK", 466, 508, 5, WHITE)
    # judge's wig: rows of curls over the gable and down both sides
    for wx, wy in ((430, 300), (472, 278), (512, 270), (552, 278), (594, 300),
                   (418, 344), (606, 344), (414, 392), (610, 392),
                   (420, 440), (604, 440)):
        outlined_ellipse(cv, wx, wy, 30, 28, GREY_WIG, width=5)
    cv.ellipse(512, 292, 62, 30, GREY_WIG)
    # stern face, glaring down at the defendant (lower left):
    # brows slope down toward the middle, unmistakably cross
    cv.line(446, 388, 498, 412, 10, INK)
    cv.line(578, 388, 526, 412, 10, INK)
    eyes(cv, 512, 428, 40, 21, look_x=-8, look_y=7, lid=0.34)
    cv.line(478, 486, 546, 486, 9, INK)          # flat, unimpressed mouth
    cv.ellipse(448, 470, 20, 12, PINK, alpha=150)
    cv.ellipse(576, 470, 20, 12, PINK, alpha=150)

    # raised arm + carrot gavel, motion arcs
    cv.line(604, 520, 692, 438, 26, WHITE)
    cv.line(604, 520, 692, 438, 26, INK, alpha=0)
    cv.circle(696, 434, 20, WHITE)
    # carrot gavel: fat head, tapering to the fist, green top flying
    outline_poly(cv, [(688, 446), (776, 322), (824, 354), (722, 466)],
                 _rgb("#f07f24"), width=6)
    cv.line(752, 362, 788, 392, 8, _rgb("#c75b12"))
    cv.line(724, 400, 756, 428, 8, _rgb("#c75b12"))
    for gx, gy in ((812, 330), (842, 318), (838, 352), (820, 300)):
        cv.line(798, 338, gx, gy, 12, PICKLE)
    # motion arcs trailing the swing, clear of the wig
    cv.arc(712, 452, 118, -1.15, -0.45, 7, INK, alpha=150)
    cv.arc(712, 452, 148, -1.05, -0.55, 7, INK, alpha=95)
    # other arm planted on the bench
    cv.line(420, 520, 356, 566, 26, WHITE)
    cv.circle(352, 570, 19, WHITE)

    # the bench
    outlined_rrect(cv, 292, 562, 440, 104, 10, WOOD, width=7)
    cv.rect(292, 562, 440, 26, WOOD_D)
    for px in (330, 430, 560, 660):
        cv.rect(px, 600, 14, 52, WOOD_D)
    outlined_ellipse(cv, 512, 624, 74, 24, GOLD, width=5)
    cv.circle(512, 624, 11, WOOD_D)
    # the sounding block the carrot is about to hit
    outlined_ellipse(cv, 668, 556, 44, 13, WOOD_D, width=4)

    # pickle bailiff, arms crossed, right of the bench
    outlined_ellipse(cv, 806, 566, 44, 104, PICKLE, width=6)
    for bx, by in ((788, 510), (824, 548), (792, 606), (826, 636)):
        cv.circle(bx, by, 7, PICKLE_D)
    cv.line(772, 506, 798, 518, 8, INK)
    cv.line(840, 506, 814, 518, 8, INK)
    eyes(cv, 806, 538, 19, 12, look_x=-5, look_y=2, lid=0.3)
    cv.arc(806, 592, 17, math.pi + 0.4, 2 * math.pi - 0.4, 7, INK)  # frown
    cv.line(766, 606, 846, 646, 17, PICKLE_D)
    cv.line(846, 606, 766, 646, 17, PICKLE_D)

    # shelf the court stands on
    cv.rect(118, 676, 788, 14, MINT_D)
    cv.rect(118, 690, 788, 8, MINT)

    # ---- defendant: the leftovers, sweating in the dock (lower left)
    cv.ellipse(272, 922, 150, 20, INK, alpha=70)
    cv.wave(214, 712, 74, 13, 8, STINK, alpha=220)
    cv.wave(282, 700, 88, 13, 8, STINK, alpha=220)
    cv.wave(344, 712, 66, 12, 8, STINK, alpha=190)
    # open lid flopped behind
    outline_poly(cv, [(150, 772), (196, 690), (404, 690), (398, 772)],
                 _rgb("#dceef2"), width=6)
    # drumstick poking out of the tub
    cv.line(330, 742, 392, 664, 20, _rgb("#f3e2c2"))
    cv.circle(400, 656, 19, _rgb("#f3e2c2"))
    cv.circle(382, 642, 17, _rgb("#f3e2c2"))
    outlined_ellipse(cv, 296, 726, 66, 48, BROWN, width=6)
    cv.ellipse(272, 708, 30, 16, _rgb("#d18a4a"))
    # tub
    outline_poly(cv, [(146, 766), (404, 766), (378, 916), (172, 916)],
                 _rgb("#f4f7f5"), width=7)
    cv.rect(146, 766, 258, 26, _rgb("#bcd8de"))
    cv.rect(168, 856, 214, 14, RED, alpha=200)
    # guilty face looking up at the judge: brows raised in the middle
    cv.line(216, 818, 262, 796, 9, INK)
    cv.line(334, 818, 288, 796, 9, INK)
    eyes(cv, 275, 834, 38, 20, look_x=7, look_y=-8)
    cv.wave(246, 880, 58, 6, 8, INK, vertical=False)   # wobbly mouth
    for dx, dy in ((168, 806), (388, 796), (402, 842)):
        cv.polygon([(dx, dy - 22), (dx - 12, dy + 8), (dx + 12, dy + 8)], SWEAT)
        cv.circle(dx, dy + 8, 12, SWEAT)
    # the evidence tag: three days past it, and everyone can smell it
    outline_poly(cv, [(318, 884), (396, 884), (396, 922), (318, 922)],
                 _rgb("#fff3b0"), width=4)
    text(cv, "EXP", 330, 892, 3, RED)

    # ---- prosecutor: cheese wedge pointing at the defendant
    cv.ellipse(528, 922, 104, 18, INK, alpha=70)
    outline_poly(cv, [(438, 838), (636, 742), (636, 916)], CHEESE, width=7)
    outline_poly(cv, [(636, 742), (668, 766), (668, 916), (636, 916)],
                 CHEESE_D, width=6)
    for hx, hy, hr in ((586, 806, 21), (540, 862, 15), (606, 876, 13)):
        cv.circle(hx, hy, hr, CHEESE_D)
    brows(cv, 566, 776, 27, 38, 10, width=8)
    eyes(cv, 566, 802, 27, 16, look_x=-7, look_y=1)
    cv.ellipse(552, 846, 17, 22, INK)            # open, accusing mouth
    cv.ellipse(552, 858, 10, 9, RED)
    cv.line(508, 848, 436, 812, 20, CHEESE_D)    # pointing arm
    cv.circle(430, 810, 15, CHEESE_D)
    cv.line(430, 810, 402, 800, 11, CHEESE_D)    # the accusing finger
    # bow tie
    outline_poly(cv, [(566, 884), (528, 866), (528, 902)], INK, width=3)
    outline_poly(cv, [(566, 884), (604, 866), (604, 902)], INK, width=3)
    cv.circle(566, 884, 9, RED)

    # ---- jury: six eggs in their carton (lower right)
    cv.ellipse(788, 922, 140, 20, INK, alpha=70)
    for row, (ey, er) in enumerate(((758, 40), (824, 44))):
        for i, ex in enumerate((700, 788, 876)):
            outlined_ellipse(cv, ex, ey, er * 0.82, er, EGG, width=5)
            look = -6 if row == 0 else -7
            eyes(cv, ex, ey - 4, 14, 10, look_x=look, look_y=-2)
            cv.ellipse(ex - 4, ey + er * 0.52, 8, 10, INK)  # shocked "o"
            cv.ellipse(ex - er * 0.52, ey + er * 0.3, 9, 6, PINK, alpha=160)
            cv.ellipse(ex + er * 0.44, ey + er * 0.3, 9, 6, PINK, alpha=160)
    outline_poly(cv, [(648, 852), (928, 852), (902, 922), (674, 922)],
                 CARTON, width=7)
    cv.rect(660, 866, 256, 16, CARTON_D)
    for lx in (716, 788, 860):
        cv.line(lx, 852, lx - 8, 922, 8, CARTON_D)

    # fridge door bins on the far right edge: this is a fridge, after all
    cv.rect(884, 88, 22, 848, STEEL_D, alpha=160)


# ---------------------------------------------------------------- output


def downsample(cv):
    """Box-downsample the supersampled canvas to W x H RGB bytes."""
    out = bytearray(W * H * 3)
    sw = cv.w
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * sw + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += cv.px[i]
                    g += cv.px[i + 1]
                    b += cv.px[i + 2]
            o = (y * W + x) * 3
            n = SS * SS
            out[o] = r // n
            out[o + 1] = g // n
            out[o + 2] = b // n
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


def render():
    cv = Canvas(W * SS, H * SS)
    draw(cv)
    return png_bytes(downsample(cv))


def main():
    out_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    out_dir.mkdir(parents=True, exist_ok=True)
    data = render()
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(data) <= 1_048_576, "entry.png exceeds the 1 MiB gate"
    (out_dir / "entry.png").write_bytes(data)
    print(f"wrote {out_dir / 'entry.png'}: {W}x{H}, {len(data)} bytes")


if __name__ == "__main__":
    main()
