#!/usr/bin/env python3
"""Procedural picture: a corgi astronaut slurping ramen in zero gravity.

Pure standard library. Draws the whole scene with scanline vector shapes at
2x supersampling, box-downsamples to exactly 1024x1024, and writes a PNG
with a hand-rolled zlib/struct encoder. Deterministic, no network.
"""
import math
import os
import struct
import zlib

S = 2                      # supersampling factor
W = H = 1024 * S
OUT_W = OUT_H = 1024

# palette (r, g, b)
INK = (34, 44, 74)         # thick outline navy
WALL_TOP = (27, 74, 105)
WALL_BOT = (13, 42, 68)
SPACE = (7, 22, 44)
RIM = (168, 196, 210)
RIM_DARK = (92, 122, 142)
EARTH = (43, 145, 225)
EARTH_DEEP = (24, 105, 190)
LAND = (86, 196, 104)
LAND_DARK = (52, 158, 82)
CLOUD = (245, 250, 255)
ORANGE = (238, 140, 56)
ORANGE_DARK = (205, 105, 34)
CREAM = (255, 243, 222)
PINK = (255, 158, 170)
SUIT = (247, 250, 252)
SUIT_SHADE = (205, 220, 232)
RED = (225, 62, 62)
TEAL = (32, 178, 170)
YELLOW = (255, 201, 60)
NOODLE = (255, 214, 110)
NOODLE_EDGE = (214, 138, 44)
BROTH = (240, 166, 66)
WOOD = (146, 92, 48)
GLASS = (170, 220, 245)
WHITE = (255, 255, 255)

px = bytearray(W * H * 3)


def sc(v):
    return v * S


def span(y, x0, x1, color, alpha=255, clips=()):
    """Fill one horizontal run, optionally clipped to circles (cx, cy, r)."""
    if y < 0 or y >= H:
        return
    for cx, cy, r in clips:
        dy = y - cy
        if abs(dy) >= r:
            return
        half = math.sqrt(r * r - dy * dy)
        x0 = max(x0, cx - half)
        x1 = min(x1, cx + half)
    x0 = max(0, int(math.ceil(x0)))
    x1 = min(W - 1, int(math.floor(x1)))
    if x1 < x0:
        return
    base = (y * W + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 255:
        px[base:base + n * 3] = bytes(color) * n
    else:
        a = alpha / 255.0
        inv = 1.0 - a
        r, g, b = color
        for i in range(base, base + n * 3, 3):
            px[i] = int(px[i] * inv + r * a)
            px[i + 1] = int(px[i + 1] * inv + g * a)
            px[i + 2] = int(px[i + 2] * inv + b * a)


def ellipse(cx, cy, rx, ry, color, alpha=255, clips=(), rot=0.0):
    """Filled ellipse, rot in degrees. Coordinates in 1024-space."""
    cx, cy, rx, ry = sc(cx), sc(cy), sc(rx), sc(ry)
    clips = tuple((sc(a), sc(b), sc(c)) for a, b, c in clips)
    th = math.radians(rot)
    ct, st = math.cos(th), math.sin(th)
    ext = math.sqrt(rx * rx + ry * ry)
    y0, y1 = int(cy - ext), int(cy + ext)
    # quadratic in dx for each dy: A dx^2 + B dx + C <= 0
    A = (ct / rx) ** 2 + (st / ry) ** 2
    for y in range(max(0, y0), min(H - 1, y1) + 1):
        dy = y - cy
        B = 2.0 * dy * ct * st * (1.0 / (rx * rx) - 1.0 / (ry * ry))
        C = dy * dy * ((st / rx) ** 2 + (ct / ry) ** 2) - 1.0
        disc = B * B - 4.0 * A * C
        if disc < 0:
            continue
        root = math.sqrt(disc)
        span(y, cx + (-B - root) / (2 * A), cx + (-B + root) / (2 * A),
             color, alpha, clips)


def circle(cx, cy, r, color, alpha=255, clips=()):
    ellipse(cx, cy, r, r, color, alpha, clips)


def ring(cx, cy, r_out, r_in, color, alpha=255, clips=()):
    """Annulus: outer circle minus inner circle, row by row."""
    cxS, cyS, ro, ri = sc(cx), sc(cy), sc(r_out), sc(r_in)
    clipsS = tuple((sc(a), sc(b), sc(c)) for a, b, c in clips)
    for y in range(max(0, int(cyS - ro)), min(H - 1, int(cyS + ro)) + 1):
        dy = y - cyS
        if abs(dy) >= ro:
            continue
        half_o = math.sqrt(ro * ro - dy * dy)
        if abs(dy) < ri:
            half_i = math.sqrt(ri * ri - dy * dy)
            span(y, cxS - half_o, cxS - half_i, color, alpha, clipsS)
            span(y, cxS + half_i, cxS + half_o, color, alpha, clipsS)
        else:
            span(y, cxS - half_o, cxS + half_o, color, alpha, clipsS)


def polygon(points, color, alpha=255, clips=()):
    """Even-odd scanline polygon fill. Points in 1024-space."""
    pts = [(sc(x), sc(y)) for x, y in points]
    clipsS = tuple((sc(a), sc(b), sc(c)) for a, b, c in clips)
    ys = [p[1] for p in pts]
    n = len(pts)
    for y in range(max(0, int(min(ys))), min(H - 1, int(max(ys))) + 1):
        nodes = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(y, nodes[i], nodes[i + 1], color, alpha, clipsS)


def scaled_poly(points, cx, cy, k):
    return [(cx + (x - cx) * k, cy + (y - cy) * k) for x, y in points]


def line(p1, p2, width, color, alpha=255, clips=(), caps=True):
    """Thick segment, round-capped unless caps=False (translucent strokes)."""
    (x1, y1), (x2, y2) = p1, p2
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length * width / 2, dx / length * width / 2
    polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha, clips)
    if caps:
        circle(x1, y1, width / 2, color, alpha, clips)
        circle(x2, y2, width / 2, color, alpha, clips)


def polyline(points, width, color, alpha=255, clips=(), caps=True):
    for a, b in zip(points, points[1:]):
        line(a, b, width, color, alpha, clips, caps=caps)


def bezier(p0, p1, p2, p3, steps=40):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def arc(cx, cy, r, a0, a1, width, color, alpha=255, clips=()):
    """Annular sector as one polygon strip, so translucent arcs stay smooth
    instead of beading where segment caps overlap."""
    steps = max(12, int(abs(a1 - a0) / 3))
    outer, inner = [], []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        outer.append((cx + (r + width / 2) * math.cos(a),
                      cy + (r + width / 2) * math.sin(a)))
        inner.append((cx + (r - width / 2) * math.cos(a),
                      cy + (r - width / 2) * math.sin(a)))
    polygon(outer + inner[::-1], color, alpha, clips)
    if alpha >= 255:  # round caps only where overlap cannot show
        for a in (a0, a1):
            circle(cx + r * math.cos(math.radians(a)),
                   cy + r * math.sin(math.radians(a)), width / 2, color,
                   clips=clips)


def noodle_strand(points, width=11):
    """A wavy noodle: dark edge under a pale core."""
    polyline(points, width + 5, NOODLE_EDGE)
    polyline(points, width, NOODLE)


def star(cx, cy, r, color=WHITE, alpha=255, clips=()):
    polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
             (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
             (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
             (cx - r * 0.28, cy - r * 0.28)], color, alpha, clips)


FONT = {
    "R": ["1110", "1001", "1001", "1110", "1010", "1001", "1001"],
    "A": ["0110", "1001", "1001", "1111", "1001", "1001", "1001"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "E": ["1111", "1000", "1000", "1110", "1000", "1000", "1111"],
    "N": ["1001", "1101", "1011", "1001", "1001", "1001", "1001"],
}


def text(word, cx, cy, cell, color):
    widths = [len(FONT[ch][0]) for ch in word]
    total = (sum(widths) + len(word) - 1) * cell
    x = cx - total / 2
    for ch, w in zip(word, widths):
        for row_i, row in enumerate(FONT[ch]):
            for col_i, bit in enumerate(row):
                if bit == "1":
                    polygon([(x + col_i * cell, cy + row_i * cell),
                             (x + (col_i + 1) * cell, cy + row_i * cell),
                             (x + (col_i + 1) * cell, cy + (row_i + 1) * cell),
                             (x + col_i * cell, cy + (row_i + 1) * cell)], color)
        x += (w + 1) * cell


def draw_background():
    for y in range(H):
        t = y / H
        color = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                      for i in range(3))
        span(y, 0, W - 1, color)
    # wall panel seams + rivets, kept subtle
    for x in (90, 950):
        line((x, 0), (x, 1024), 5, (20, 58, 84))
    line((0, 930), (1024, 930), 5, (20, 58, 84))
    for x, y in [(90, 120), (90, 880), (950, 120), (950, 880)]:
        circle(x, y, 9, RIM_DARK)
        circle(x - 3, y - 3, 3, RIM)
    # a few drifting dust sparkles inside the cabin
    for x, y, r in [(120, 300, 10), (150, 760, 8), (920, 700, 9), (880, 90, 8)]:
        star(x, y, r, (150, 205, 230), alpha=160)


def draw_window():
    cx, cy, r_in = 672, 338, 258
    win = ((cx, cy, r_in),)
    # rim
    circle(cx, cy, 300, INK)
    circle(cx, cy, 292, RIM)
    circle(cx, cy, 272, RIM_DARK)
    circle(cx, cy, r_in, SPACE)
    # stars in space
    for x, y, r in [(500, 170, 7), (560, 110, 5), (860, 140, 8), (905, 300, 6),
                    (470, 300, 5), (820, 95, 5), (610, 130, 6), (930, 430, 6)]:
        star(x, y, r, WHITE, clips=win)
    for x, y in [(530, 230), (760, 105), (890, 220), (455, 410), (700, 88)]:
        circle(x, y, 4, (190, 220, 245), clips=win)
    # Earth, big and unmissable inside the window
    ex, ey, er = 705, 455, 228
    earth = ((ex, ey, er), (cx, cy, r_in))
    circle(ex, ey, er, EARTH, clips=win)
    ellipse(ex + 90, ey + 95, 190, 150, EARTH_DEEP, alpha=110, clips=earth)
    # continents: blobby green landmasses
    for bx, by, brx, bry, rot in [(625, 365, 78, 52, -25), (775, 325, 66, 46, 20),
                                  (705, 485, 88, 58, 10), (848, 475, 50, 70, -15),
                                  (595, 525, 44, 34, 30)]:
        ellipse(bx, by, brx, bry, LAND_DARK, clips=earth, rot=rot)
        ellipse(bx - 8, by - 9, brx - 14, bry - 12, LAND, clips=earth, rot=rot)
    for bx, by, r in [(655, 305, 20), (805, 405, 18), (640, 445, 16), (760, 545, 20)]:
        circle(bx, by, r, LAND, clips=earth)
    # clouds: white rounded streaks
    for bx, by, brx in [(640, 395, 85), (800, 360, 70), (700, 540, 95),
                        (610, 480, 60), (850, 520, 55)]:
        ellipse(bx, by, brx, 17, CLOUD, alpha=242, clips=earth)
        ellipse(bx - brx * 0.3, by - 13, brx * 0.45, 14, CLOUD, alpha=242, clips=earth)
    # atmosphere glow + terminator shade
    ring(ex, ey, er, er - 13, (140, 210, 255), alpha=170, clips=win)
    ellipse(ex + 150, ey + 40, 120, 215, (6, 30, 70), alpha=42, clips=earth)
    # glass highlight sweep
    arc(cx, cy, 225, 195, 262, 26, WHITE, alpha=38, clips=win)
    arc(cx, cy, 190, 205, 248, 13, WHITE, alpha=48, clips=win)
    # rim rivets
    for deg in range(0, 360, 30):
        x = cx + 282 * math.cos(math.radians(deg))
        y = cy + 282 * math.sin(math.radians(deg))
        circle(x, y, 10, RIM_DARK)
        circle(x - 3, y - 3, 4, WHITE)


def draw_corgi():
    # ---- back limbs (paddling in zero-G) ----
    line((300, 700), (215, 790), 74, INK)          # left leg outline
    line((300, 700), (215, 790), 58, SUIT)
    ellipse(198, 812, 58, 40, INK, rot=35)         # left boot
    ellipse(198, 812, 48, 31, RED, rot=35)
    ellipse(182, 798, 30, 16, (245, 120, 110), rot=35)
    line((480, 715), (545, 805), 74, INK)          # right leg
    line((480, 715), (545, 805), 58, SUIT)
    ellipse(562, 828, 58, 40, INK, rot=-30)
    ellipse(562, 828, 48, 31, RED, rot=-30)
    ellipse(546, 814, 30, 16, (245, 120, 110), rot=-30)
    # left arm paddling out
    line((255, 600), (150, 545), 70, INK)
    line((255, 600), (150, 545), 54, SUIT)
    circle(138, 538, 40, INK)                      # glove
    circle(138, 538, 32, ORANGE)
    for dx, dy in [(-16, -14), (2, -20), (18, -10)]:
        circle(138 + dx, 538 + dy, 11, ORANGE)
    ellipse(138, 552, 17, 12, PINK)                 # paw pad

    # ---- torso: chubby white spacesuit, tilted as it floats ----
    ellipse(385, 655, 198, 178, INK, rot=-12)
    ellipse(385, 655, 186, 166, SUIT, rot=-12)
    ellipse(320, 730, 130, 95, SUIT_SHADE, alpha=120, rot=-12)
    # belly patch (corgi cream showing through a suit panel)
    ellipse(385, 700, 105, 92, CREAM, rot=-12)
    ellipse(385, 700, 105, 92, CREAM, rot=-12)
    arc(385, 700, 100, 15, 165, 6, (225, 205, 175))
    # chest control pack
    polygon(scaled_poly([(300, 545), (470, 545), (470, 650), (300, 650)],
                        385, 598, 1.06), INK)
    polygon([(300, 545), (470, 545), (470, 650), (300, 650)], (58, 84, 120))
    polygon([(300, 545), (470, 545), (470, 572), (300, 572)], TEAL)
    for i, col in enumerate([RED, YELLOW, (90, 220, 130)]):
        circle(335 + i * 52, 606, 17, INK)
        circle(335 + i * 52, 606, 12, col)
        circle(331 + i * 52, 601, 4, WHITE)
    # mission patch: tiny planet
    circle(432, 606, 20, INK)
    circle(432, 606, 15, EARTH)
    ellipse(427, 601, 8, 6, LAND)
    arc(432, 606, 24, 160, 380, 5, YELLOW)
    # belt
    arc(385, 655, 172, 25, 155, 20, RED)
    circle(385, 820, 20, INK)
    circle(385, 820, 14, YELLOW)
    star(385, 820, 9, INK)
    # suit collar ring under the helmet
    ellipse(365, 520, 150, 46, INK)
    ellipse(365, 514, 142, 40, RIM)
    ellipse(365, 508, 120, 30, RIM_DARK)

    # ---- ears (big corgi triangles) ----
    for ear, inner in [([(282, 330), (238, 178), (372, 222)],
                        [(290, 292), (262, 208), (338, 236)]),
                       ([(448, 330), (492, 178), (358, 222)],
                        [(440, 292), (468, 208), (392, 236)])]:
        cx = sum(p[0] for p in ear) / 3
        cy = sum(p[1] for p in ear) / 3
        polygon(scaled_poly(ear, cx, cy, 1.09), INK)
        polygon(ear, ORANGE)
        polygon(inner, PINK)
        polygon(scaled_poly(inner, cx, cy, 0.72), (255, 190, 198))

    # ---- head: big, round, cheerful (sized so the ears clear it) ----
    circle(365, 382, 150, INK)
    circle(365, 382, 141, ORANGE)
    ellipse(365, 322, 104, 66, (250, 168, 92))     # forehead light
    # white face blaze + muzzle
    ellipse(365, 442, 98, 84, CREAM)
    ellipse(365, 360, 46, 82, CREAM)
    ellipse(278, 455, 54, 48, CREAM)
    ellipse(452, 455, 54, 48, CREAM)
    # bright open eyes, locked on the escaping noodle
    for ex in (306, 424):
        ellipse(ex, 378, 25, 31, INK)
        ellipse(ex, 378, 18, 24, (52, 36, 30))
        circle(ex - 6, 367, 7, WHITE)
        circle(ex + 6, 387, 4, WHITE)
    # raised brows
    arc(306, 340, 31, 205, 330, 10, ORANGE_DARK)
    arc(424, 340, 31, 210, 335, 10, ORANGE_DARK)
    # blush
    ellipse(266, 440, 27, 15, PINK, alpha=190)
    ellipse(464, 440, 27, 15, PINK, alpha=190)
    # nose + open slurping mouth with tongue
    ellipse(365, 444, 32, 23, INK)
    ellipse(354, 436, 11, 7, (110, 120, 150))
    ellipse(365, 500, 48, 37, INK)                 # open mouth
    ellipse(365, 506, 39, 29, (122, 44, 52))
    ellipse(365, 524, 28, 15, PINK)                # tongue
    line((365, 512), (365, 533), 5, (235, 120, 140))
    polygon([(334, 476), (352, 476), (343, 493)], WHITE)   # fang
    polygon([(396, 476), (378, 476), (387, 493)], WHITE)
    # (no chin tuft: it read as a stray tooth under the tongue)

    # ---- helmet glass bubble over the head (ears stay inside the glass) ----
    circle(365, 362, 222, GLASS, alpha=34)
    ring(365, 362, 226, 212, (205, 238, 252), alpha=235)
    ring(365, 362, 226, 220, INK, alpha=120)
    arc(365, 362, 192, 152, 230, 20, WHITE, alpha=110)
    arc(365, 362, 168, 170, 214, 10, WHITE, alpha=140)
    circle(222, 248, 12, WHITE, alpha=170)


def draw_ramen():
    # lifted + escaping noodles are drawn after the cup; chopsticks first
    # ---- cup: big instant-ramen tub, lower right, tilted in zero-G ----
    cup = [(612, 648), (868, 648), (828, 872), (652, 872)]
    polygon(scaled_poly(cup, 740, 760, 1.045), INK)
    polygon(cup, WHITE)
    # shading on the cup's right side, under everything else
    polygon([(800, 648), (868, 648), (828, 872), (792, 872)], (225, 235, 245))
    # red band + label
    polygon([(626, 712), (854, 712), (846, 778), (634, 778)], RED)
    polygon([(640, 800), (840, 800), (832, 848), (648, 848)], (255, 230, 200))
    circle(740, 745, 47, INK)
    circle(740, 745, 41, YELLOW)
    # noodle swirl icon in the label
    arc(740, 738, 24, 0, 300, 7, NOODLE_EDGE)
    arc(740, 738, 13, 60, 380, 6, NOODLE_EDGE)
    polygon([(712, 762), (768, 762), (758, 782), (722, 782)], RED)
    text("RAMEN", 740, 806, 6, RED)
    # broth surface + noodle mound
    ellipse(740, 648, 140, 44, INK)
    ellipse(740, 648, 131, 37, BROTH)
    ellipse(740, 640, 112, 32, NOODLE)
    for pts in [bezier((655, 638), (700, 612), (745, 656), (800, 630)),
                bezier((670, 652), (720, 628), (770, 660), (822, 642)),
                bezier((690, 626), (730, 606), (775, 634), (815, 620))]:
        noodle_strand(pts, 9)
    # toppings: egg, narutomaki, greens
    ellipse(668, 632, 30, 20, WHITE)
    circle(668, 632, 12, (255, 170, 40))
    circle(820, 640, 21, WHITE)
    arc(820, 640, 12, 0, 320, 6, PINK)
    for x, y in [(712, 622), (760, 618), (795, 652), (690, 656)]:
        circle(x, y, 9, (70, 190, 95))
        circle(x, y, 4, (170, 240, 180))

    # ---- chopsticks from the paw into the noodles ----
    line((548, 528), (712, 648), 17, INK)
    line((548, 528), (712, 648), 11, WOOD)
    line((582, 508), (748, 630), 17, INK)
    line((582, 508), (748, 630), 11, (172, 116, 64))
    circle(548, 528, 10, RED)
    circle(582, 508, 10, RED)

    # ---- right arm + paw gripping the chopsticks ----
    line((500, 625), (592, 578), 72, INK)
    line((500, 625), (592, 578), 56, SUIT)
    circle(600, 572, 42, INK)
    circle(600, 572, 34, ORANGE)
    for dx, dy in [(-20, -18), (0, -26), (20, -16)]:
        circle(600 + dx, 572 + dy, 12, ORANGE)
    ellipse(600, 588, 18, 12, PINK)

    # ---- the funny bit: noodles escaping in zero-G ----
    # a lifted bundle hanging from the chopstick tips back into the cup
    for off in (-26, -9, 9, 26):
        pts = bezier((728 + off, 636), (712 + off, 700),
                     (752 + off, 716), (736 + off, 668))
        noodle_strand(pts, 9)
    # one long strand floats away toward the helmet, curling as it goes
    pts = (bezier((716, 628), (640, 540), (585, 585), (560, 505)) +
           bezier((560, 505), (540, 440), (600, 415), (568, 372))[1:] +
           bezier((568, 372), (545, 338), (505, 352), (512, 392))[1:])
    noodle_strand(pts, 11)
    # ...and lands in a curl right on the helmet glass by the nose
    arc(512, 402, 26, 0, 330, 15, NOODLE_EDGE)
    arc(512, 402, 26, 0, 330, 9, NOODLE)
    arc(512, 402, 12, 40, 380, 12, NOODLE_EDGE)
    arc(512, 402, 12, 40, 380, 7, NOODLE)
    # a second escapee drifting up-right with a broth droplet train
    pts = bezier((790, 612), (845, 545), (800, 500), (858, 452))
    noodle_strand(pts, 10)
    arc(866, 440, 20, 20, 340, 13, NOODLE_EDGE)
    arc(866, 440, 20, 20, 340, 8, NOODLE)
    # floating broth droplets + a stray green onion ring
    for x, y, r in [(640, 470, 13), (600, 640, 10), (880, 560, 12),
                    (905, 640, 9), (540, 300, 9), (700, 545, 8)]:
        circle(x, y, r, BROTH)
        circle(x - r // 3, y - r // 3, max(3, r // 3), (255, 226, 160))
    ring(925, 505, 17, 9, (70, 190, 95))
    # steam curls drifting sideways, because zero-G
    for pts in [bezier((700, 585), (678, 550), (712, 528), (696, 492)),
                bezier((775, 590), (754, 555), (786, 536), (772, 502))]:
        polyline(pts, 8, WHITE, alpha=85, caps=False)


def render():
    draw_background()
    draw_window()
    draw_corgi()
    draw_ramen()
    # downsample 2x2 box -> 1024x1024
    out = bytearray(OUT_W * OUT_H * 3)
    for y in range(OUT_H):
        r0 = (2 * y) * W * 3
        r1 = r0 + W * 3
        o = y * OUT_W * 3
        for x in range(OUT_W):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            j = o + x * 3
            out[j] = (px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) >> 2
            out[j + 1] = (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) >> 2
            out[j + 2] = (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) >> 2
    return bytes(out)


def write_png(path, rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = bytearray()
    stride = OUT_W * 3
    for y in range(OUT_H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", OUT_W, OUT_H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    out_path = os.environ.get("ENTRY_OUTPUT", "/output/entry.png")
    write_png(out_path, render())


if __name__ == "__main__":
    main()
