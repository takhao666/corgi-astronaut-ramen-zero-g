#!/usr/bin/env python3
"""Houston, We Have Ramen.

Draws a cheerful corgi astronaut slurping instant ramen in zero gravity,
beside a round window overlooking Earth. Pure standard library: a small
supersampling rasteriser plus a hand-rolled PNG encoder. Deterministic,
no network, no third-party packages.

Output: $MAKEFUN_OUTPUT_DIR/entry.png, else /output/entry.png if that
directory exists, else ./entry.png. Exactly 1024x1024.
"""
import math
import os
import struct
import zlib

SIZE = 1024
SS = 2                      # supersampling factor
W = SIZE * SS

# ---- palette (warm cabin against deep space) ------------------------------
INK = (43, 32, 46)          # bold outline
WALL_TOP = (38, 52, 84)
WALL_BOT = (24, 30, 58)
PANEL = (52, 68, 104)
SPACE = (10, 14, 38)
EARTH = (52, 132, 220)
EARTH_DK = (34, 96, 184)
LAND = (74, 184, 110)
CLOUD = (240, 248, 255)
SUIT = (250, 246, 238)
SUIT_SH = (214, 206, 196)
ACCENT = (238, 106, 44)     # mission orange
FUR = (232, 148, 64)        # corgi orange
FUR_DK = (196, 108, 40)
CREAM = (255, 240, 216)
PINK = (244, 120, 140)
CUP = (214, 48, 52)
CUP_DK = (168, 32, 40)
NOODLE = (250, 206, 110)
BROTH = (240, 160, 64)
METAL = (168, 180, 198)
METAL_DK = (104, 116, 140)
GOLD = (252, 196, 76)
WHITE = (255, 255, 255)
BLACK = (26, 20, 30)


class Canvas:
    def __init__(self):
        self.pix = bytearray(W * W * 3)
        self.clip = None    # (cx, cy, r) in supersampled coords

    def span(self, y, x0, x1, color):
        if y < 0 or y >= W:
            return
        if self.clip:
            cx, cy, r = self.clip
            dy = y - cy
            if abs(dy) > r:
                return
            half = int(math.sqrt(r * r - dy * dy))
            x0 = max(x0, cx - half)
            x1 = min(x1, cx + half)
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        self.pix[i:i + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        if rot == 0.0:
            for y in range(int(cy - ry), int(cy + ry) + 1):
                t = (y - cy) / ry
                if abs(t) > 1:
                    continue
                half = int(rx * math.sqrt(1 - t * t))
                self.span(y, int(cx - half), int(cx + half), color)
        else:
            # rotated ellipse: stamp along its long axis
            steps = int(rx * 2)
            ca, sa = math.cos(rot), math.sin(rot)
            for i in range(steps + 1):
                u = -rx + 2 * rx * i / steps
                v = ry * math.sqrt(max(0.0, 1 - (u / rx) ** 2))
                px, py = cx + u * ca, cy + u * sa
                self._disc(px, py, v, color)

    def _disc(self, cx, cy, r, color):
        r = int(r)
        if r < 1:
            r = 1
        for y in range(int(cy - r), int(cy + r) + 1):
            dy = y - cy
            if abs(dy) > r:
                continue
            half = int(math.sqrt(r * r - dy * dy))
            self.span(y, int(cx - half), int(cx + half), color)

    def circle(self, cx, cy, r, color):
        self._disc(cx * SS, cy * SS, r * SS, color)

    def poly(self, pts, color):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, int(nodes[i]), int(nodes[i + 1]), color)

    def line(self, x0, y0, x1, y1, width, color):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(dist * SS / max(1.0, width * SS * 0.4)))
        for i in range(steps + 1):
            t = i / steps
            self._disc((x0 + (x1 - x0) * t) * SS,
                       (y0 + (y1 - y0) * t) * SS, width * SS / 2, color)

    def polyline(self, pts, width, color):
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], width, color)

    def bezier(self, p0, p1, p2, p3, width, color, n=60):
        pts = []
        for i in range(n + 1):
            t = i / n
            u = 1 - t
            x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
            y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
            pts.append((x, y))
        self.polyline(pts, width, color)
        return pts

    def arc(self, cx, cy, r, a0, a1, width, color, ry=None):
        ry = r if ry is None else ry
        steps = max(8, int(abs(a1 - a0) * r))
        pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / steps),
                cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
               for i in range(steps + 1)]
        self.polyline(pts, width, color)

    def ring(self, cx, cy, r, width, color):
        self.arc(cx, cy, r, 0, 2 * math.pi, width, color)

    def rrect(self, x, y, w, h, r, color):
        self.poly([(x + r, y), (x + w - r, y), (x + w, y + r), (x + w, y + h - r),
                   (x + w - r, y + h), (x + r, y + h), (x, y + h - r),
                   (x, y + r)], color)
        for cx, cy in [(x + r, y + r), (x + w - r, y + r),
                       (x + w - r, y + h - r), (x + r, y + h - r)]:
            self.circle(cx, cy, r, color)

    def outlined_ellipse(self, cx, cy, rx, ry, color, ow=7, rot=0.0):
        self.ellipse(cx, cy, rx + ow / 2, ry + ow / 2, INK, rot)
        self.ellipse(cx, cy, rx, ry, color, rot)

    def outlined_poly(self, pts, color, ow=7):
        self.poly(pts, color)
        self.polyline(pts + [pts[0]], ow, INK)


# ---- tiny 5x7 bitmap font (only the glyphs the scene needs) ---------------
FONT = {
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "C": "01110 10001 10000 10000 10000 10001 01110",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "G": "01110 10001 10000 10111 10001 10001 01111",
    "I": "01110 00100 00100 00100 00100 00100 01110",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "P": "11110 10001 10001 11110 10000 10000 10000",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    "2": "01110 10001 00001 00110 01000 10000 11111",
    "K": "10001 10010 10100 11000 10100 10010 10001",
    "1": "00100 01100 00100 00100 00100 00100 01110",
    "-": "00000 00000 00000 01110 00000 00000 00000",
    "!": "00100 00100 00100 00100 00100 00000 00100",
    " ": "00000 00000 00000 00000 00000 00000 00000",
}


def text(cv, x, y, s, scale, color):
    cx = x
    for ch in s:
        glyph = FONT.get(ch, FONT[" "]).split()
        for row, bits in enumerate(glyph):
            for col, bit in enumerate(bits):
                if bit == "1":
                    cv.rrect(cx + col * scale, y + row * scale,
                             scale, scale, scale * 0.3, color)
        cx += 6 * scale
    return cx


def star(cv, x, y, r, color=WHITE):
    cv.poly([(x, y - r), (x + r * 0.28, y - r * 0.28), (x + r, y),
             (x + r * 0.28, y + r * 0.28), (x, y + r),
             (x - r * 0.28, y + r * 0.28), (x - r, y),
             (x - r * 0.28, y - r * 0.28)], color)


def droplet(cv, x, y, r):
    cv.circle(x, y, r, BROTH)
    cv.circle(x - r * 0.35, y - r * 0.35, r * 0.32, CLOUD)


def draw():
    cv = Canvas()

    # cabin wall: warm vertical gradient + panels + rivets
    for row in range(SIZE):
        t = row / SIZE
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                    for i in range(3))
        cv.span(row * SS, 0, W - 1, col)
        cv.span(row * SS + 1, 0, W - 1, col)
    for x in (64, 700, 952):
        cv.line(x, 0, x, SIZE, 5, PANEL)
    cv.line(0, 872, SIZE, 872, 5, PANEL)
    for x in range(90, 1000, 150):
        for y in (40, 900, 980):
            cv.circle(x, y, 6, METAL_DK)
            cv.circle(x - 2, y - 2, 2, METAL)

    # ---- round window overlooking Earth (left) ---------------------------
    wx, wy, wr = 318, 372, 262
    cv.circle(wx, wy, wr + 34, METAL_DK)
    cv.circle(wx, wy, wr + 34, METAL_DK)
    cv.ring(wx, wy, wr + 34, 8, INK)
    cv.circle(wx, wy, wr + 16, METAL)
    cv.circle(wx, wy, wr, SPACE)
    cv.clip = (wx * SS, wy * SS, wr * SS)
    # stars (fixed pseudo-random field, deterministic)
    seed = 1234567
    for _ in range(110):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        sx = wx - wr + (seed % (2 * wr))
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        sy = wy - wr + (seed % (2 * wr))
        if math.hypot(sx - wx, sy - wy) < wr - 14 and sy < wy + 90:
            cv.circle(sx, sy, 2.6 if seed % 5 else 4.2, CLOUD)
    star(cv, 168, 196, 15)
    star(cv, 478, 158, 11, GOLD)
    star(cv, 118, 420, 10)
    # Earth: big curve filling the bottom of the window
    cv.circle(wx + 30, wy + 470, 470, (120, 200, 255))       # atmosphere glow
    cv.circle(wx + 30, wy + 478, 458, EARTH)
    cv.circle(wx + 30, wy + 560, 430, EARTH_DK)
    cv.circle(wx + 30, wy + 478, 458, EARTH)
    for cx, cy, rx, ry, rot in [(190, 520, 95, 42, -0.4), (360, 470, 80, 36, 0.3),
                                 (480, 545, 70, 34, -0.2), (270, 600, 90, 40, 0.15)]:
        cv.ellipse(cx, cy, rx, ry, LAND, rot)
    for cx, cy, rx, ry in [(150, 478, 74, 20), (330, 540, 96, 24),
                           (500, 486, 66, 18), (240, 640, 110, 26),
                           (430, 618, 84, 22)]:
        cv.ellipse(cx, cy, rx, ry, CLOUD)
    cv.arc(wx + 30, wy + 478, 458, math.pi * 1.18, math.pi * 1.82, 7, CLOUD)
    # little moon
    cv.circle(486, 252, 34, (226, 228, 236))
    cv.circle(474, 240, 8, (196, 200, 212))
    cv.circle(498, 266, 6, (196, 200, 212))
    cv.circle(492, 238, 5, (196, 200, 212))
    cv.clip = None
    cv.ring(wx, wy, wr, 7, INK)
    for i in range(12):                                        # window bolts
        a = i * math.pi / 6
        bx, by = wx + (wr + 25) * math.cos(a), wy + (wr + 25) * math.sin(a)
        cv.circle(bx, by, 9, METAL_DK)
        cv.circle(bx - 3, by - 3, 3, CLOUD)
    # glass glint
    cv.arc(wx, wy, wr - 42, math.pi * 1.08, math.pi * 1.42, 13, (190, 220, 250))

    # control panel, lower left
    cv.rrect(84, 716, 238, 128, 18, PANEL)
    cv.polyline([(84, 734), (84, 826), (102, 844), (304, 844), (322, 826),
                 (322, 734), (304, 716), (102, 716), (84, 734)], 6, INK)
    for i, col in enumerate([CUP, GOLD, LAND, EARTH]):
        cv.circle(128 + i * 52, 758, 17, col)
        cv.circle(122 + i * 52, 752, 5, CLOUD)
    cv.rrect(108, 792, 190, 30, 8, SPACE)
    text(cv, 122, 799, "O2 OK", 2.2, (120, 240, 170))

    # ---- floating extras: escaped food ----------------------------------
    # narutomaki slice drifting away
    cv.outlined_ellipse(838, 176, 40, 34, WHITE, 6, rot=0.5)
    cv.arc(838, 176, 20, 0, math.pi * 4.4, 8, PINK)
    cv.circle(838, 176, 6, PINK)
    # lone noodle loop near the window
    cv.arc(648, 150, 34, 0, math.pi * 2, 9, NOODLE)
    cv.arc(648, 150, 34, 0, math.pi * 2, 3, BROTH)
    cv.bezier((682, 138), (724, 104), (742, 150), (776, 122), 8, NOODLE)
    for x, y, r in [(596, 222, 10), (706, 252, 8), (918, 300, 11),
                    (560, 120, 7), (884, 96, 8), (958, 520, 9)]:
        droplet(cv, x, y, r)

    # ---- corgi astronaut, floating centre-right, tilted ------------------
    # backpack / life-support box behind the suit
    cv.rrect(812, 430, 128, 216, 26, METAL)
    cv.polyline([(812, 456), (812, 620), (838, 646), (914, 646), (940, 620),
                 (940, 456), (914, 430), (838, 430), (812, 456)], 7, INK)
    cv.rrect(836, 462, 80, 58, 12, PANEL)
    cv.circle(858, 491, 13, LAND)
    cv.circle(896, 491, 13, GOLD)
    cv.rrect(836, 540, 80, 16, 8, ACCENT)
    cv.rrect(836, 568, 80, 16, 8, METAL_DK)

    # hind legs kicking in zero-g (short corgi legs, orange boots)
    cv.line(700, 700, 640, 800, 62, INK)
    cv.line(700, 700, 640, 800, 48, SUIT)
    cv.outlined_ellipse(628, 822, 52, 36, ACCENT, 7, rot=0.7)
    cv.line(790, 716, 790, 826, 62, INK)
    cv.line(790, 716, 790, 826, 48, SUIT)
    cv.outlined_ellipse(796, 852, 54, 36, ACCENT, 7, rot=-0.25)
    cv.ellipse(628, 806, 40, 16, WHITE, 0.7)
    cv.ellipse(796, 836, 42, 16, WHITE, -0.25)

    # stubby tail poking out of the suit
    cv.outlined_ellipse(884, 676, 40, 34, FUR, 7, rot=-0.6)
    cv.ellipse(896, 664, 20, 15, CREAM, -0.6)

    # torso: round little spacesuit belly
    cv.outlined_ellipse(742, 588, 158, 168, SUIT, 8, rot=0.12)
    cv.ellipse(700, 660, 104, 92, SUIT_SH, 0.12)
    cv.ellipse(742, 588, 158, 168, SUIT, 0.12)
    cv.arc(742, 588, 158, 0, 2 * math.pi, 8, INK, ry=168)
    # chest control unit + mission patch
    cv.rrect(668, 540, 132, 104, 18, PANEL)
    cv.polyline([(668, 558), (668, 626), (686, 644), (782, 644), (800, 626),
                 (800, 558), (782, 540), (686, 540), (668, 558)], 6, INK)
    cv.circle(700, 576, 16, CUP)
    cv.circle(746, 576, 16, GOLD)
    cv.circle(700, 616, 13, LAND)
    cv.rrect(728, 604, 56, 24, 8, SPACE)
    text(cv, 738, 610, "1", 1.8, (120, 240, 170))
    # round mission patch: tiny corgi over Earth
    cv.circle(826, 648, 40, EARTH)
    cv.ring(826, 648, 40, 6, GOLD)
    cv.ellipse(826, 672, 30, 16, LAND)
    cv.circle(826, 636, 17, FUR)
    cv.poly([(814, 624), (810, 606), (824, 618)], FUR_DK)
    cv.poly([(838, 624), (842, 606), (828, 618)], FUR_DK)
    cv.circle(820, 634, 3, BLACK)
    cv.circle(832, 634, 3, BLACK)
    cv.ellipse(826, 644, 7, 5, CREAM)
    # suit stripes + belt
    cv.arc(742, 612, 150, math.pi * 0.15, math.pi * 0.85, 16, ACCENT, ry=158)
    cv.rrect(716, 724, 58, 34, 8, GOLD)
    cv.rrect(728, 732, 34, 18, 5, INK)

    # left paw holding the ramen cup out front
    cv.line(640, 560, 520, 640, 66, INK)
    cv.line(640, 560, 520, 640, 52, SUIT)
    cv.arc(612, 578, 34, 0, 2 * math.pi, 12, ACCENT)

    # ramen cup (big, readable): red trapezoid, peeled lid, label
    cup_x, cup_y = 452, 612          # top-left of the rim
    cv.outlined_poly([(cup_x, cup_y), (cup_x + 196, cup_y),
                      (cup_x + 172, cup_y + 196), (cup_x + 24, cup_y + 196)],
                     CUP, 8)
    cv.poly([(cup_x + 24, cup_y + 196), (cup_x + 172, cup_y + 196),
             (cup_x + 164, cup_y + 150), (cup_x + 32, cup_y + 150)], CUP_DK)
    # peeled foil lid flapping in zero-g
    cv.outlined_poly([(cup_x + 6, cup_y - 4), (cup_x - 78, cup_y - 66),
                      (cup_x - 30, cup_y - 104), (cup_x + 66, cup_y - 40)],
                     METAL, 7)
    cv.line(cup_x - 60, cup_y - 70, cup_x + 30, cup_y - 30, 5, METAL_DK)
    # broth surface + noodle mound
    cv.outlined_ellipse(cup_x + 98, cup_y, 98, 30, BROTH, 7)
    for cx, cy, r in [(500, 600, 34), (552, 590, 40), (606, 602, 32)]:
        cv.arc(cx, cy, r, math.pi, 2 * math.pi, 10, NOODLE, ry=r * 0.55)
    cv.circle(528, 596, 13, PINK)     # narutomaki in the cup
    cv.arc(528, 596, 7, 0, math.pi * 3.4, 4, WHITE)
    cv.ellipse(592, 592, 20, 13, (255, 236, 190))   # half egg
    cv.circle(592, 592, 8, GOLD)
    # label
    cv.rrect(cup_x + 22, cup_y + 62, 122, 58, 12, CREAM)
    text(cv, cup_x + 32, cup_y + 76, "RAMEN", 3.0, CUP_DK)
    cv.line(cup_x + 34, cup_y + 106, cup_x + 132, cup_y + 106, 5, GOLD)
    # paw gripping the cup's right side
    cv.outlined_ellipse(648, 690, 42, 50, FUR, 7, rot=0.3)
    for i in range(3):
        cv.line(622 + i * 22, 652, 618 + i * 22, 682, 7, FUR_DK)

    # ---- head inside a glass helmet bubble -------------------------------
    hx, hy = 716, 330
    # ears first (they poke up inside the bubble)
    cv.outlined_poly([(hx - 118, hy - 66), (hx - 138, hy - 196),
                      (hx - 52, hy - 128)], FUR, 8)
    cv.poly([(hx - 108, hy - 92), (hx - 118, hy - 168), (hx - 70, hy - 122)], PINK)
    cv.outlined_poly([(hx + 104, hy - 78), (hx + 150, hy - 200),
                      (hx + 44, hy - 134)], FUR, 8)
    cv.poly([(hx + 102, hy - 104), (hx + 130, hy - 172), (hx + 66, hy - 128)], PINK)
    # head
    cv.outlined_ellipse(hx, hy, 138, 122, FUR, 8)
    cv.ellipse(hx, hy - 88, 96, 46, FUR_DK)            # darker cap
    cv.ellipse(hx, hy, 138, 122, FUR)
    cv.arc(hx, hy, 138, 0, 2 * math.pi, 8, INK, ry=122)
    # white blaze + muzzle
    cv.ellipse(hx - 6, hy + 18, 44, 96, CREAM)
    cv.outlined_ellipse(hx - 10, hy + 62, 76, 54, CREAM, 6)
    # cheeks
    cv.ellipse(hx - 96, hy + 44, 30, 20, (248, 170, 120))
    cv.ellipse(hx + 88, hy + 40, 30, 20, (248, 170, 120))
    # happy eyes, glancing down-left at the noodles
    for ex in (hx - 64, hx + 52):
        cv.outlined_ellipse(ex, hy - 18, 21, 27, BLACK, 4)
        cv.circle(ex - 7, hy - 30, 8, WHITE)
        cv.circle(ex + 6, hy - 6, 4, WHITE)
    cv.arc(hx - 64, hy - 52, 30, math.pi * 1.12, math.pi * 1.72, 9, FUR_DK, ry=18)
    cv.arc(hx + 52, hy - 56, 30, math.pi * 1.28, math.pi * 1.88, 9, FUR_DK, ry=18)
    # nose + open slurping mouth + tongue
    cv.outlined_ellipse(hx - 14, hy + 40, 30, 21, BLACK, 5)
    cv.ellipse(hx - 24, hy + 33, 11, 6, (120, 110, 130))
    cv.outlined_ellipse(hx - 16, hy + 92, 40, 30, (120, 44, 52), 6)
    cv.outlined_ellipse(hx - 8, hy + 112, 27, 20, PINK, 5, rot=0.25)
    cv.line(hx - 16, hy + 100, hx - 12, hy + 122, 5, (214, 84, 104))

    # right paw up by the helmet, holding chopsticks to the mouth
    cv.line(838, 540, 896, 430, 66, INK)
    cv.line(838, 540, 896, 430, 52, SUIT)
    cv.arc(866, 486, 34, 0, 2 * math.pi, 12, ACCENT)
    cv.outlined_ellipse(892, 406, 46, 42, FUR, 7, rot=-0.4)
    for i in range(3):
        cv.line(866 + i * 20, 382, 862 + i * 20, 406, 6, FUR_DK)

    # chopsticks: from paw down-left to the noodle bundle at the mouth.
    # (Drawn over the helmet rim: in zero-g, lunch wins over protocol.)
    cv.line(928, 386, 706, 430, 13, INK)
    cv.line(928, 386, 706, 430, 8, (150, 96, 52))
    cv.line(912, 424, 702, 452, 13, INK)
    cv.line(912, 424, 702, 452, 8, (170, 112, 62))

    # noodle bundle travelling cup -> chopsticks -> mouth, strands escaping
    for off, col in [(-16, NOODLE), (0, NOODLE), (16, NOODLE)]:
        cv.bezier((556 + off, 592), (620 + off, 520), (648 + off, 486),
                  (698 + off // 2, 436), 11, INK)
        cv.bezier((556 + off, 592), (620 + off, 520), (648 + off, 486),
                  (698 + off // 2, 436), 7, col)
    # wavy strands from bundle into the mouth
    for dy in (-12, 2, 16):
        cv.bezier((700, 436 + dy), (676, 424 + dy), (692, 444 + dy),
                  (692, 436 + dy), 10, INK)
        cv.bezier((700, 436 + dy), (676, 424 + dy), (692, 444 + dy),
                  (692, 436 + dy), 6, NOODLE)
    # escaped strands curling off into the cabin
    cv.bezier((640, 500), (560, 430), (600, 356), (516, 330), 10, INK)
    cv.bezier((640, 500), (560, 430), (600, 356), (516, 330), 6, NOODLE)
    cv.bezier((660, 486), (596, 420), (560, 300), (612, 216), 10, INK)
    cv.bezier((660, 486), (596, 420), (560, 300), (612, 216), 6, NOODLE)
    cv.arc(500, 322, 22, 0, math.pi * 2, 8, NOODLE)
    for x, y, r in [(586, 404, 9), (654, 372, 7), (560, 512, 8),
                    (700, 540, 7), (492, 452, 7)]:
        droplet(cv, x, y, r)
    # steam / broth vapour blobs rising off the cup
    for x, y, r in [(500, 540, 16), (548, 508, 20), (600, 536, 14)]:
        cv.arc(x, y, r, math.pi * 0.9, math.pi * 2.1, 7, (200, 222, 245), ry=r * 1.25)

    # helmet bubble over the head (rim + glints; face stays clear)
    cv.ring(hx, hy - 16, 196, 10, (196, 224, 250))
    cv.ring(hx, hy - 16, 196, 4, INK)
    cv.arc(hx, hy - 16, 168, math.pi * 1.06, math.pi * 1.44, 16, (225, 242, 255))
    cv.arc(hx, hy - 16, 176, math.pi * 0.08, math.pi * 0.3, 10, (190, 220, 250))
    # neck ring where bubble meets suit
    cv.outlined_ellipse(hx + 6, hy + 172, 122, 26, METAL, 7)
    cv.ellipse(hx + 6, hy + 166, 106, 18, METAL_DK)
    cv.ellipse(hx + 6, hy + 160, 106, 17, METAL)
    for i in range(5):
        cv.circle(hx - 84 + i * 44, hy + 170, 7, INK)

    # slurp motion marks by the mouth
    for a in (-0.5, -0.15, 0.2):
        x0 = hx - 118 + 26 * math.cos(a)
        y0 = hy + 84 + 40 * math.sin(a)
        cv.line(x0 - 34, y0, x0, y0 + 8 * math.sin(a), 8, GOLD)

    # warm vignette corners (flat bands, keeps PNG small)
    for i, shade in enumerate([(18, 22, 44), (22, 27, 52)]):
        m = 10 + i * 14
        cv.polyline([(m, m), (SIZE - m, m), (SIZE - m, SIZE - m),
                     (m, SIZE - m), (m, m)], 12, shade)
    return cv


def encode_png(cv):
    # box-downsample SSxSS -> 1024x1024, then encode RGB PNG
    src = cv.pix
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)  # filter: none
        for x in range(SIZE):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += src[i]
                    g += src[i + 1]
                    b += src[i + 2]
            n = SS * SS
            raw += bytes((r // n, g // n, b // n))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    png = encode_png(draw())
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or (
        "/output" if os.path.isdir("/output") else ".")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(png)
    print(f"wrote {path}: {SIZE}x{SIZE}, {len(png)} bytes")


if __name__ == "__main__":
    main()
