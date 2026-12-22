#!/usr/bin/env python3
"""Corgi astronaut slurping ramen in zero gravity.

A cheerful corgi in a tiny spacesuit floats beside a round station
window over Earth, wrestling instant ramen with chopsticks while the
noodles, broth drops and toppings drift away weightlessly.

Pure standard library: a small supersampled rasterizer (scanline
ellipses, polygons, capsules, arcs) plus a hand-written PNG encoder.
Writes one 1024x1024 PNG to /output/entry.png (or argv[1]).
"""
import math
import os
import struct
import sys
import zlib

SS = 2                      # supersampling factor for anti-aliasing
OUT = 1024
W = OUT * SS
H = OUT * SS
px = bytearray(W * H * 3)   # RGB framebuffer at supersampled size

# ---- palette -------------------------------------------------------------
INK = (38, 34, 64)          # cartoon outline, deep indigo
WALL_TOP = (24, 42, 84)
WALL_BOT = (13, 24, 54)
SPACE = (8, 12, 38)
STEEL = (150, 168, 196)
STEEL_DK = (92, 108, 140)
STEEL_LT = (205, 218, 238)
EARTH = (44, 118, 214)
EARTH_DK = (30, 84, 168)
LAND = (74, 184, 110)
LAND_DK = (48, 150, 88)
CLOUD = (240, 248, 255)
ATMO = (120, 220, 255)
FUR = (232, 138, 52)        # corgi orange
FUR_DK = (198, 104, 34)
FUR_LT = (246, 176, 96)
CREAM = (255, 243, 222)
PINK = (250, 150, 160)
TONGUE = (244, 110, 130)
SUIT = (244, 247, 252)
SUIT_SH = (196, 208, 228)
SUIT_DK = (150, 166, 196)
RED = (216, 54, 62)
RED_DK = (168, 34, 44)
ORANGE = (250, 140, 40)
YELLOW = (252, 200, 64)
NOODLE = (252, 214, 120)
NOODLE_DK = (232, 178, 78)
BROTH = (240, 164, 72)
TEAL = (36, 196, 196)
GREEN = (70, 200, 120)
WHITE = (255, 255, 255)
BLACK = (24, 20, 36)
BROWN = (122, 78, 44)
CHOP = (146, 96, 52)


CLIP = None  # optional (cx, cy, r) disc in output coords


def _clip_span(y, x0, x1):
    if CLIP is None:
        return x0, x1
    cx, cy, r = CLIP[0] * SS, CLIP[1] * SS, CLIP[2] * SS
    dy = y - cy
    if abs(dy) > r:
        return 1, 0
    dx = math.sqrt(r * r - dy * dy)
    return max(x0, int(cx - dx)), min(x1, int(cx + dx))


def _span(y, x0, x1, color):
    """Fill a horizontal run on row y (supersampled coords)."""
    if y < 0 or y >= H:
        return
    x0, x1 = _clip_span(y, x0, x1)
    if x0 < 0:
        x0 = 0
    if x1 >= W:
        x1 = W - 1
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    n = x1 - x0 + 1
    px[i:i + n * 3] = bytes(color) * n


def _span_alpha(y, x0, x1, color, alpha):
    if y < 0 or y >= H:
        return
    x0, x1 = _clip_span(y, x0, x1)
    if x1 < x0:
        return
    if x0 < 0:
        x0 = 0
    if x1 >= W:
        x1 = W - 1
    a = alpha / 255.0
    ia = 1.0 - a
    r, g, b = color
    i = (y * W + x0) * 3
    for _ in range(x0, x1 + 1):
        px[i] = int(px[i] * ia + r * a)
        px[i + 1] = int(px[i + 1] * ia + g * a)
        px[i + 2] = int(px[i + 2] * ia + b * a)
        i += 3


def ellipse(cx, cy, rx, ry, color, alpha=255):
    """Filled ellipse in output (1024) coordinates."""
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0, y1 = int(cy - ry), int(cy + ry)
    for y in range(y0, y1 + 1):
        t = (y - cy) / ry
        if t < -1.0 or t > 1.0:
            continue
        dx = rx * math.sqrt(1.0 - t * t)
        if alpha == 255:
            _span(y, int(cx - dx), int(cx + dx), color)
        else:
            _span_alpha(y, int(cx - dx), int(cx + dx), color, alpha)


def circle(cx, cy, r, color, alpha=255):
    ellipse(cx, cy, r, r, color, alpha)


def ring(cx, cy, r, width, color, a0=0.0, a1=360.0, alpha=255):
    """Arc stroke; angles in degrees, 0 = east, growing clockwise."""
    cx, cy, r, width = cx * SS, cy * SS, r * SS, width * SS
    ro = r + width / 2.0
    ri = r - width / 2.0
    y0, y1 = int(cy - ro), int(cy + ro)
    full = (a1 - a0) >= 360.0
    for y in range(y0, y1 + 1):
        dy = y - cy
        if abs(dy) > ro:
            continue
        dxo = math.sqrt(ro * ro - dy * dy)
        if abs(dy) < ri:
            dxi = math.sqrt(ri * ri - dy * dy)
            spans = [(cx - dxo, cx - dxi), (cx + dxi, cx + dxo)]
        else:
            spans = [(cx - dxo, cx + dxo)]
        for sx0, sx1 in spans:
            if full:
                if alpha == 255:
                    _span(y, int(sx0), int(sx1), color)
                else:
                    _span_alpha(y, int(sx0), int(sx1), color, alpha)
            else:
                x = int(sx0)
                while x <= int(sx1):
                    ang = math.degrees(math.atan2(dy, x - cx)) % 360.0
                    if CLIP is not None:
                        ccx, ccy, cr = CLIP[0] * SS, CLIP[1] * SS, CLIP[2] * SS
                        if (x - ccx) ** 2 + (y - ccy) ** 2 > cr * cr:
                            x += 1
                            continue
                    if (ang - a0) % 360.0 <= (a1 - a0):
                        j = (y * W + x) * 3 if 0 <= x < W and 0 <= y < H else -1
                        if j >= 0:
                            if alpha == 255:
                                px[j:j + 3] = bytes(color)
                            else:
                                a = alpha / 255.0
                                ia = 1.0 - a
                                px[j] = int(px[j] * ia + color[0] * a)
                                px[j + 1] = int(px[j + 1] * ia + color[1] * a)
                                px[j + 2] = int(px[j + 2] * ia + color[2] * a)
                    x += 1


def polygon(points, color, alpha=255):
    """Scanline polygon fill, points in output coordinates."""
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    n = len(pts)
    for y in range(y0, y1 + 1):
        nodes = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if yy1 == yy2:
                continue
            if min(yy1, yy2) <= y < max(yy1, yy2):
                nodes.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            if alpha == 255:
                _span(y, int(nodes[i]), int(nodes[i + 1]), color)
            else:
                _span_alpha(y, int(nodes[i]), int(nodes[i + 1]), color, alpha)


def capsule(x1, y1, x2, y2, width, color, alpha=255):
    """Thick round-ended line segment."""
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length * width / 2.0, dx / length * width / 2.0
    polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)
    circle(x1, y1, width / 2.0, color, alpha)
    circle(x2, y2, width / 2.0, color, alpha)


def polyline(points, width, color, alpha=255):
    for i in range(len(points) - 1):
        capsule(points[i][0], points[i][1],
                points[i + 1][0], points[i + 1][1], width, color, alpha)


def bezier(p0, p1, p2, p3, steps=28):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def outlined_ellipse(cx, cy, rx, ry, fill, ow=7):
    ellipse(cx, cy, rx + ow, ry + ow, INK)
    ellipse(cx, cy, rx, ry, fill)


def outlined_circle(cx, cy, r, fill, ow=7):
    outlined_ellipse(cx, cy, r, r, fill, ow)


# ---- tiny 5x7 bitmap font ----------------------------------------------
FONT = {
    'A': ".###./#...#/#...#/#####/#...#/#...#/#...#",
    'B': "####./#...#/#...#/####./#...#/#...#/####.",
    'C': ".####/#..../#..../#..../#..../#..../.####",
    'D': "####./#...#/#...#/#...#/#...#/#...#/####.",
    'E': "#####/#..../#..../####./#..../#..../#####",
    'F': "#####/#..../#..../####./#..../#..../#....",
    'G': ".####/#..../#..../#.###/#...#/#...#/.###.",
    'H': "#...#/#...#/#...#/#####/#...#/#...#/#...#",
    'I': "#####/..#../..#../..#../..#../..#../#####",
    'J': "..###/...#./...#./...#./...#./#..#./.##..",
    'K': "#...#/#..#./#.#../##.../#.#../#..#./#...#",
    'L': "#..../#..../#..../#..../#..../#..../#####",
    'M': "#...#/##.##/#.#.#/#.#.#/#...#/#...#/#...#",
    'N': "#...#/##..#/#.#.#/#..##/#...#/#...#/#...#",
    'O': ".###./#...#/#...#/#...#/#...#/#...#/.###.",
    'P': "####./#...#/#...#/####./#..../#..../#....",
    'Q': ".###./#...#/#...#/#...#/#.#.#/#..#./.##.#",
    'R': "####./#...#/#...#/####./#.#../#..#./#...#",
    'S': ".####/#..../#..../.###./....#/....#/####.",
    'T': "#####/..#../..#../..#../..#../..#../..#..",
    'U': "#...#/#...#/#...#/#...#/#...#/#...#/.###.",
    'V': "#...#/#...#/#...#/#...#/#...#/.#.#./..#..",
    'W': "#...#/#...#/#...#/#.#.#/#.#.#/##.##/#...#",
    'X': "#...#/.#.#./..#../..#../..#../.#.#./#...#",
    'Y': "#...#/#...#/.#.#./..#../..#../..#../..#..",
    'Z': "#####/....#/...#./..#../.#.../#..../#####",
    '0': ".###./#..##/#.#.#/##..#/#...#/#...#/.###.",
    '1': "..#../.##../..#../..#../..#../..#../#####",
    '2': ".###./#...#/....#/...#./..#../.#.../#####",
    '3': "#####/...#./..#../...#./....#/#...#/.###.",
    '4': "...#./..##./.#.#./#..#./#####/...#./...#.",
    '5': "#####/#..../####./....#/....#/#...#/.###.",
    '6': ".###./#..../#..../####./#...#/#...#/.###.",
    '7': "#####/....#/...#./..#../..#../..#../..#..",
    '8': ".###./#...#/#...#/.###./#...#/#...#/.###.",
    '9': ".###./#...#/#...#/.####/....#/....#/.###.",
    '-': "...../...../...../#####/...../...../.....",
    '!': "..#../..#../..#../..#../..#../...../..#..",
    ',': "...../...../...../...../..#../..#../.#...",
    '.': "...../...../...../...../...../...../..#..",
    "'": "..#../..#../.#.../...../...../...../.....",
    ' ': "...../...../...../...../...../...../.....",
}


def text_width(s, scale):
    return len(s) * 6 * scale - scale


def draw_text(s, cx, cy, scale, color):
    """Centered bitmap text; scale = size of one font pixel."""
    x = cx - text_width(s, scale) / 2.0
    y = cy - 7 * scale / 2.0
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[' ']).split('/')
        for row, line in enumerate(glyph):
            for col, bit in enumerate(line):
                if bit == '#':
                    polygon([(x + col * scale, y + row * scale),
                             (x + (col + 1) * scale, y + row * scale),
                             (x + (col + 1) * scale, y + (row + 1) * scale),
                             (x + col * scale, y + (row + 1) * scale)], color)
        x += 6 * scale


def star(cx, cy, r, color=WHITE, alpha=255):
    polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28),
             (cx + r, cy), (cx + r * 0.28, cy + r * 0.28),
             (cx, cy + r), (cx - r * 0.28, cy + r * 0.28),
             (cx - r, cy), (cx - r * 0.28, cy - r * 0.28)], color, alpha)


def heart(cx, cy, s, color, alpha=255):
    circle(cx - s * 0.42, cy - s * 0.25, s * 0.5, color, alpha)
    circle(cx + s * 0.42, cy - s * 0.25, s * 0.5, color, alpha)
    polygon([(cx - s * 0.88, cy - s * 0.05), (cx + s * 0.88, cy - s * 0.05),
             (cx, cy + s)], color, alpha)


# ---- cabin wall + window + Earth -----------------------------------------
def draw_background():
    # banded vertical gradient (compresses well, looks painted)
    bands = 48
    for i in range(bands):
        t = i / (bands - 1)
        c = tuple(int(WALL_TOP[k] + (WALL_BOT[k] - WALL_TOP[k]) * t)
                  for k in range(3))
        y0 = int(i * OUT / bands)
        y1 = int((i + 1) * OUT / bands)
        polygon([(0, y0), (OUT, y0), (OUT, y1 + 1), (0, y1 + 1)], c)
    # wall panel seams + rivets
    for x in (86, 938):
        capsule(x, 0, x, OUT, 4, (18, 32, 66))
    for y in (70, 954):
        capsule(0, y, OUT, y, 4, (18, 32, 66))
    for x in (40, 984):
        for y in range(120, 960, 140):
            circle(x, y, 7, STEEL_DK)
            circle(x - 2, y - 2, 2.5, STEEL_LT)
    # little blinking cabin lights
    for (x, y, c) in [(46, 210, RED), (46, 262, GREEN), (978, 210, YELLOW),
                      (978, 262, TEAL), (46, 760, TEAL), (978, 760, RED)]:
        circle(x, y, 13, c, alpha=70)
        circle(x, y, 7, c)
        circle(x - 2, y - 2, 2.5, WHITE)


def draw_window_and_earth():
    cx, cy, r = 512, 462, 428
    # space disc
    circle(cx, cy, r + 26, INK)
    circle(cx, cy, r + 14, STEEL_DK)
    circle(cx, cy, r, SPACE)
    # stars (fixed pseudo-random scatter, deterministic)
    seed = 1234567
    for _ in range(150):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        ang = (seed % 3600) / 3600.0 * 2 * math.pi
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        rad = math.sqrt((seed % 10000) / 10000.0) * (r - 18)
        x, y = cx + rad * math.cos(ang), cy + rad * math.sin(ang)
        if y > 700 and abs(x - cx) < 430:
            continue  # Earth covers the lower window
        s = 1.6 + (seed % 30) / 12.0
        circle(x, y, s, WHITE, alpha=140 + seed % 115)
    for (x, y, s) in [(196, 210, 15), (836, 176, 18), (892, 392, 13),
                      (150, 470, 12), (700, 118, 13)]:
        star(x, y, s, (255, 240, 190))
    # Earth: a huge blue limb rising across the bottom of the window,
    # clipped to the window disc by redrawing the frame over it later.
    global CLIP
    CLIP = (cx, cy, r)
    ex, ey, er = 512, 962, 548
    circle(ex, ey, er + 10, ATMO, alpha=120)
    circle(ex, ey, er, EARTH)
    # night-side shading on the right limb
    ellipse(ex + 330, ey - 60, 300, 470, EARTH_DK, alpha=110)
    # continents (blobs of overlapping ellipses, clipped by Earth disc
    # visually because they sit well inside it)
    for (x, y, rx, ry, c) in [
            (268, 596, 110, 50, LAND), (330, 652, 90, 58, LAND_DK),
            (220, 692, 70, 44, LAND), (700, 586, 120, 54, LAND),
            (772, 660, 84, 60, LAND_DK), (600, 700, 96, 48, LAND),
            (470, 780, 150, 60, LAND_DK), (180, 790, 80, 46, LAND),
            (852, 756, 70, 42, LAND)]:
        ellipse(x, y, rx, ry, c)
    # cloud swirls
    for (x, y, rx, ry) in [(300, 552, 120, 21), (660, 540, 140, 23),
                           (470, 648, 170, 26), (238, 748, 115, 20),
                           (748, 762, 125, 22), (520, 840, 190, 28)]:
        ellipse(x, y, rx, ry, CLOUD, alpha=215)
        ellipse(x - rx * 0.3, y - 12, rx * 0.55, ry * 0.8, CLOUD, alpha=200)
    # atmosphere rim light along the limb
    ring(ex, ey, er - 4, 9, ATMO, a0=195, a1=345, alpha=200)
    CLIP = None
    # window frame: chunky steel ring + bolts + inner shadow
    ring(cx, cy, r + 8, 30, STEEL)
    ring(cx, cy, r + 8, 30, INK, a0=0, a1=0)  # no-op keeps API honest
    ring(cx, cy, r - 6, 7, (10, 16, 44), alpha=160)
    ring(cx, cy, r + 22, 5, STEEL_LT, a0=150, a1=300, alpha=180)
    for i in range(16):
        ang = i / 16.0 * 2 * math.pi
        x, y = cx + (r + 8) * math.cos(ang), cy + (r + 8) * math.sin(ang)
        circle(x, y, 10, STEEL_DK)
        circle(x - 3, y - 3, 3.5, STEEL_LT)


# ---- the corgi astronaut --------------------------------------------------
def outlined_polygon(points, fill, ow=7):
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    big = []
    for x, y in points:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy) or 1.0
        big.append((x + dx / d * ow, y + dy / d * ow))
    polygon(big, INK)
    polygon(points, fill)


def draw_backpack_and_tail():
    # life-support backpack peeking out behind the suit, right side
    outlined_polygon([(560, 470), (668, 500), (668, 720), (560, 750)],
                     (70, 170, 190), ow=7)
    polygon([(584, 512), (644, 528), (644, 612), (584, 600)], (46, 130, 156))
    circle(614, 660, 17, RED)
    circle(614, 660, 17, INK, alpha=0)
    ring(614, 660, 17, 5, INK)
    circle(608, 654, 5, WHITE)
    for i, c in enumerate([YELLOW, GREEN, TEAL]):
        circle(592 + i * 24, 706, 8, c)
    # air hose looping from backpack up to the helmet
    hose = bezier((620, 500), (700, 430), (672, 352), (638, 328))
    polyline(hose, 30, INK)
    polyline(hose, 19, STEEL_LT)
    polyline(hose[::2], 6, STEEL_DK)
    # corgi tail nub wagging out of the suit, left side
    outlined_circle(252, 726, 46, FUR, ow=7)
    circle(238, 712, 20, CREAM)


def draw_legs():
    # stubby floating legs, kicked out at cheerful angles
    capsule(368, 772, 288, 852, 92, INK)
    capsule(368, 772, 288, 852, 78, SUIT)
    capsule(500, 778, 592, 848, 92, INK)
    capsule(500, 778, 592, 848, 78, SUIT)
    capsule(322, 818, 296, 850, 82, SUIT_SH)   # suit cuff shading
    capsule(552, 816, 584, 846, 82, SUIT_SH)
    # chunky moon boots, toes kicked out
    outlined_ellipse(262, 880, 66, 42, RED, ow=7)
    outlined_ellipse(622, 876, 66, 42, RED, ow=7)
    ellipse(262, 895, 66, 25, RED_DK)
    ellipse(622, 891, 66, 25, RED_DK)
    capsule(214, 862, 310, 862, 11, WHITE)
    capsule(574, 858, 670, 858, 11, WHITE)


def draw_torso():
    outlined_ellipse(432, 668, 192, 182, SUIT, ow=8)
    ellipse(432, 716, 150, 128, SUIT_SH, alpha=120)      # belly shading
    ellipse(368, 596, 92, 110, WHITE, alpha=160)         # chest highlight
    # belt
    ring(432, 668, 178, 26, ORANGE, a0=38, a1=142)
    outlined_polygon([(404, 816), (460, 816), (460, 852), (404, 852)],
                     YELLOW, ow=5)
    # chest control pack
    outlined_polygon([(356, 634), (508, 634), (508, 748), (356, 748)],
                     STEEL_LT, ow=6)
    polygon([(372, 648), (492, 648), (492, 690), (372, 690)], (22, 44, 78))
    # heartbeat line on the little screen, ending in a heart
    polyline([(380, 670), (404, 670), (414, 654), (428, 684),
              (438, 670), (458, 670)], 6, GREEN)
    heart(476, 668, 13, (255, 96, 120))
    for i, c in enumerate([RED, YELLOW, TEAL, GREEN]):
        cx = 386 + i * 34
        circle(cx, 716, 13, INK)
        circle(cx, 716, 10, c)
        circle(cx - 3, 712, 3.5, WHITE)
    # mission patch
    outlined_circle(296, 700, 34, (36, 90, 170), ow=5)
    star(296, 692, 15, YELLOW)
    capsule(278, 718, 314, 718, 7, RED)
    # (the name plate lives on the helmet neck ring, drawn later)


def draw_waving_arm():
    # left arm waving hello at Earth
    capsule(292, 620, 158, 508, 92, INK)
    capsule(292, 620, 158, 508, 78, SUIT)
    capsule(196, 552, 166, 516, 80, SUIT_SH)
    capsule(158, 508, 140, 480, 66, RED)       # cuff
    outlined_circle(128, 448, 48, FUR, ow=7)   # paw
    for (x, y) in [(96, 418), (128, 406), (160, 418)]:
        outlined_circle(x, y, 17, FUR, ow=5)   # toes
    ellipse(128, 460, 22, 17, PINK)            # paw pad
    for (x, y) in [(102, 432), (128, 424), (154, 432)]:
        ellipse(x, y, 8, 10, PINK)


def draw_head():
    # upright corgi ears (behind the face, inside the helmet)
    outlined_polygon([(290, 344), (300, 182), (356, 232), (400, 296)],
                     FUR, ow=8)
    outlined_polygon([(540, 344), (530, 182), (474, 232), (430, 296)],
                     FUR, ow=8)
    polygon([(312, 306), (316, 222), (350, 252), (372, 292)], PINK)
    polygon([(518, 306), (514, 222), (480, 252), (458, 292)], PINK)
    polygon([(312, 306), (316, 222), (332, 240), (348, 292)], (238, 118, 138))
    polygon([(518, 306), (514, 222), (498, 240), (482, 292)], (238, 118, 138))
    # face
    outlined_ellipse(415, 392, 182, 162, FUR, ow=8)
    ellipse(415, 330, 150, 96, FUR_LT, alpha=130)        # forehead light
    ellipse(415, 452, 104, 108, CREAM)                   # white blaze/muzzle
    ellipse(415, 500, 92, 58, CREAM)
    ellipse(300, 452, 44, 34, FUR_DK, alpha=90)          # cheek shading
    ellipse(530, 452, 44, 34, FUR_DK, alpha=90)
    ellipse(312, 478, 34, 20, PINK, alpha=170)           # blush
    ellipse(518, 478, 34, 20, PINK, alpha=170)
    # raised happy eyebrows
    polyline(bezier((306, 322), (338, 300), (378, 300), (398, 320)), 11, FUR_DK)
    polyline(bezier((436, 320), (458, 300), (496, 300), (526, 322)), 11, FUR_DK)
    # big shiny eyes, glancing right toward the noodles
    for cx in (350, 480):
        outlined_ellipse(cx, 378, 31, 40, (40, 26, 30), ow=5)
        circle(cx + 11, 362, 12, WHITE)
        circle(cx - 8, 392, 6, WHITE, alpha=220)
        circle(cx + 14, 386, 4, (255, 220, 180))
    # nose
    outlined_ellipse(415, 452, 37, 27, (52, 34, 44), ow=5)
    ellipse(402, 442, 13, 8, (150, 120, 140))
    capsule(415, 478, 415, 494, 7, FUR_DK)
    # open slurping mouth, noodle strand lands in the right corner
    outlined_ellipse(452, 520, 46, 40, (122, 36, 48), ow=6)
    ellipse(452, 540, 34, 22, TONGUE)
    capsule(430, 528, 474, 528, 6, (214, 80, 100))
    # smile crease on the left + two tiny fangs
    polyline(bezier((352, 500), (372, 528), (398, 538), (420, 534)), 9, FUR_DK)
    polygon([(416, 492), (432, 492), (424, 512)], WHITE)
    polygon([(478, 494), (492, 490), (488, 510)], WHITE)
    # freckle dots on the muzzle
    for (x, y) in [(356, 486), (372, 498), (348, 502)]:
        circle(x, y, 4, FUR_DK, alpha=160)


def draw_helmet():
    cx, cy, r = 415, 378, 242
    circle(cx, cy, r, (170, 225, 255), alpha=26)         # glass tint
    ring(cx, cy, r, 17, STEEL_LT)
    ring(cx, cy, r + 10, 6, INK)
    ring(cx, cy, r - 11, 5, (120, 170, 215), alpha=200)
    # glass highlights
    ring(cx, cy, r - 34, 26, WHITE, a0=168, a1=238, alpha=95)
    ring(cx, cy, r - 34, 13, WHITE, a0=248, a1=282, alpha=70)
    ellipse(268, 238, 42, 20, WHITE, alpha=110)
    circle(590, 528, 10, WHITE, alpha=90)
    circle(612, 496, 6, WHITE, alpha=80)
    # neck ring where helmet meets suit
    ellipse(415, 612, 128, 34, INK)
    ellipse(415, 606, 128, 34, STEEL)
    ellipse(415, 600, 112, 26, STEEL_LT)
    for x in (322, 508):
        circle(x, 606, 6, STEEL_DK)
    draw_text("CORGI-1", 415, 607, 2.6, INK)
    # the all-important RAMEN PORT: a little hatch the noodle
    # strand threads through, so lunch can reach the corgi
    outlined_circle(644, 452, 34, YELLOW, ow=6)
    circle(644, 452, 19, (70, 44, 30))
    circle(644, 452, 19, BROTH, alpha=120)
    for i in range(6):
        ang = i / 6.0 * 2 * math.pi
        circle(644 + 27 * math.cos(ang), 452 + 27 * math.sin(ang), 4.5, INK)


# ---- ramen, chopsticks and floating lunch ---------------------------------
def narutomaki(cx, cy, r):
    outlined_circle(cx, cy, r, WHITE, ow=5)
    ring(cx, cy, r * 0.62, r * 0.3, (250, 120, 150), a0=20, a1=300)
    ring(cx, cy, r * 0.3, r * 0.26, (250, 120, 150), a0=160, a1=480)
    circle(cx, cy, r * 0.16, (250, 120, 150))


def egg_half(cx, cy, rx, ry):
    outlined_ellipse(cx, cy, rx, ry, WHITE, ow=5)
    ellipse(cx, cy, rx * 0.52, ry * 0.58, (252, 176, 48))
    ellipse(cx - rx * 0.16, cy - ry * 0.18, rx * 0.2, ry * 0.22,
             (255, 214, 110))


def droplet(cx, cy, s, color=BROTH):
    circle(cx, cy + s * 0.3, s * 0.62, color)
    polygon([(cx - s * 0.55, cy + s * 0.35), (cx + s * 0.55, cy + s * 0.35),
             (cx, cy - s)], color)
    circle(cx - s * 0.22, cy + s * 0.28, s * 0.18, WHITE, alpha=200)


def noodle_strand(points, width=13):
    polyline(points, width + 5, NOODLE_DK)
    polyline(points, width, NOODLE)


def draw_ramen_arm():
    # right arm reaching out with the chopsticks
    capsule(568, 648, 650, 524, 92, INK)
    capsule(568, 648, 650, 524, 78, SUIT)
    capsule(622, 566, 646, 532, 80, SUIT_SH)
    capsule(650, 524, 662, 500, 66, RED)       # cuff


def draw_bowl():
    cx, cy = 772, 636
    # bowl body: red, with a cream band and a foot ring
    outlined_ellipse(cx, cy, 158, 112, RED, ow=8)
    ellipse(cx, cy + 38, 132, 72, RED_DK, alpha=130)
    ring(cx, cy, 140, 20, CREAM, a0=25, a1=155)
    for i in range(5):                          # dots on the band
        ang = math.radians(45 + i * 22.5)
        circle(cx + 140 * math.cos(ang), cy + 140 * math.sin(ang) * 0.72,
               8, RED)
    outlined_polygon([(cx - 52, cy + 104), (cx + 52, cy + 104),
                      (cx + 40, cy + 130), (cx - 40, cy + 130)],
                     RED_DK, ow=6)
    draw_text("RAMEN", cx, cy + 62, 3.6, WHITE)
    # broth surface + noodle mound
    outlined_ellipse(cx, cy - 66, 158, 46, BROTH, ow=7)
    ellipse(cx, cy - 70, 140, 36, (248, 188, 96))
    for (x, y, rx, ry) in [(cx - 70, cy - 78, 62, 24), (cx + 10, cy - 88, 72, 28),
                           (cx + 84, cy - 74, 54, 22), (cx - 6, cy - 66, 84, 24)]:
        ellipse(x, y, rx, ry, NOODLE)
        ring(x, y, rx * 0.55, 7, NOODLE_DK, a0=180, a1=340, alpha=200)
    # toppings riding on top
    egg_half(cx - 96, cy - 84, 40, 27)
    narutomaki(cx + 104, cy - 88, 30)
    for (x, y) in [(cx - 30, cy - 96), (cx + 44, cy - 78), (cx - 52, cy - 62),
                   (cx + 70, cy - 100), (cx + 6, cy - 58)]:
        ring(x, y, 8, 6, GREEN)
    # steam curls turning into hearts (it smells THAT good)
    for (x, y, s) in [(cx + 140, cy - 196, 17), (cx + 104, cy - 140, 13),
                      (cx - 152, cy - 196, 14)]:
        heart(x, y, s, (255, 150, 170), alpha=215)


def draw_chopsticks_and_noodles():
    # the lifted noodle bundle, high above the bowl
    bx, by = 752, 378
    for dx in (-34, -16, 2, 20, 36):
        pts = bezier((bx + dx, by - 6), (bx + dx * 1.7, by + 70),
                     (bx + dx * 0.4, by + 130), (bx + dx * 1.3, by + 196))
        noodle_strand(pts, 12)
    ellipse(bx, by, 52, 30, NOODLE)
    ring(bx, by, 34, 8, NOODLE_DK, a0=170, a1=350)
    ring(bx + 8, by + 4, 20, 7, NOODLE_DK, a0=190, a1=360)
    # one heroic strand escapes sideways, threads the helmet's
    # ramen port, and lands straight in the corgi's mouth
    hero = (bezier((bx - 44, by + 8), (668, 372), (640, 408), (644, 452)) +
            bezier((644, 452), (596, 492), (540, 500), (492, 508))[1:])
    noodle_strand(hero, 13)
    hero2 = (bezier((bx - 38, by + 26), (676, 404), (652, 434), (650, 470)) +
             bezier((650, 470), (604, 512), (546, 524), (496, 528))[1:])
    noodle_strand(hero2, 9)
    # chopsticks from the paw up to the bundle
    capsule(648, 516, bx - 8, by - 26, 17, INK)
    capsule(648, 516, bx - 8, by - 26, 11, CHOP)
    capsule(676, 530, bx + 26, by - 18, 17, INK)
    capsule(676, 530, bx + 26, by - 18, 11, (172, 118, 66))
    capsule(648, 516, 662, 492, 15, (110, 70, 38))   # grip shading
    # paw gripping the sticks
    outlined_ellipse(660, 516, 44, 38, FUR, ow=7)
    for (x, y) in [(634, 492), (662, 484), (690, 494)]:
        outlined_circle(x, y, 16, FUR, ow=5)
    ellipse(660, 528, 20, 14, PINK)
    # slurp motion lines near the mouth
    for (x1, y1, x2, y2) in [(540, 462, 572, 448), (548, 500, 584, 500),
                             (536, 536, 566, 548)]:
        capsule(x1, y1, x2, y2, 8, WHITE, alpha=200)


def draw_floating_lunch():
    # weightless escapees drifting around the cabin
    narutomaki(892, 286, 34)
    egg_half(138, 646, 46, 32)
    droplet(902, 472, 26)
    droplet(862, 540, 18)
    droplet(196, 286, 20)
    droplet(700, 238, 16)
    droplet(120, 812, 18)
    # a runaway onigiri, drifting off with the rest of lunch
    outlined_polygon([(902, 782), (956, 866), (848, 866)], WHITE, ow=7)
    polygon([(880, 822), (924, 822), (924, 866), (880, 866)], (34, 52, 58))
    circle(902, 806, 9, (250, 120, 140))
    for (x, y) in [(884, 800), (920, 800), (868, 838), (938, 838)]:
        circle(x, y, 4, (214, 222, 232))
    # loose noodle curls: tight little spirals, not letters
    for (cx, cy, r) in [(246, 152, 17), (842, 146, 15), (700, 300, 13)]:
        ring(cx, cy, r, 10, NOODLE_DK)
        ring(cx, cy, r, 6, NOODLE)
        ring(cx, cy, r * 0.45, 8, NOODLE_DK)
        ring(cx, cy, r * 0.45, 5, NOODLE)
    # sparkles of pure joy
    for (x, y, s) in [(96, 372, 16), (936, 356, 18), (676, 128, 15),
                      (330, 96, 14), (946, 756, 15)]:
        star(x, y, s, (255, 232, 150))
    heart(120, 176, 17, (255, 130, 155), alpha=220)
    heart(922, 196, 14, (255, 130, 155), alpha=220)


def draw_signs():
    # station name plate, top-left
    outlined_polygon([(36, 30), (268, 30), (268, 84), (36, 84)],
                     (20, 36, 74), ow=5)
    draw_text("SS CORGI-1", 152, 58, 3.6, (255, 224, 130))
    # caption plate along the bottom
    outlined_polygon([(158, 928), (866, 928), (866, 990), (158, 990)],
                     (14, 26, 58), ow=6)
    draw_text("HOUSTON, THE NOODLES ARE ESCAPING!", 512, 960, 3.0, WHITE)


# ---- PNG output -------------------------------------------------------------
def downscale():
    """Box-downsample the supersampled framebuffer to 1024x1024."""
    out = bytearray(OUT * OUT * 3)
    src, dst = px, out
    for y in range(OUT):
        r0 = (2 * y) * W * 3
        r1 = r0 + W * 3
        o = y * OUT * 3
        for x in range(OUT):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            dst[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            dst[o + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
            dst[o + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
            o += 3
    return out


def write_png(path, rgb):
    raw = bytearray()
    stride = OUT * 3
    for y in range(OUT):
        raw.append(0)  # filter: none
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(kind, data):
        body = kind + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def render():
    draw_background()
    draw_window_and_earth()
    draw_backpack_and_tail()
    draw_waving_arm()
    draw_torso()
    draw_legs()
    draw_head()
    draw_helmet()
    draw_ramen_arm()
    draw_bowl()
    draw_chopsticks_and_noodles()
    draw_floating_lunch()
    draw_signs()


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    render()
    size = write_png(path, downscale())
    print(f"wrote {path}: {OUT}x{OUT} PNG, {size} bytes")


if __name__ == "__main__":
    main()



