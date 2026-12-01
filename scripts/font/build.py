#!/usr/bin/env python3
"""
Build the full Ankit Hand font from the traced source.

AnkitHand-source.ttf holds what was traced from my handwriting: A-Z, a-z,
0-9 and most ASCII punctuation. Everything else is made here in the same
hand, two ways:

  * from my own strokes, moved, scaled, mirrored or turned: the j's dot
    becomes umlaut dots, the apostrophe becomes curly quotes, the comma a
    comma accent, the digits superscripts and fractions, ! and ? turn over;
  * with a marker pen matched to mine (112 units wide on a 1000 grid, with
    a little wobble in width and line) for shapes the source never drew:
    accents, brackets, braces, dashes, currency signs and so on.

Accented letters are composites of a letter and an accent, set on that
letter's own top or foot, since my letters vary in height.

Writes public/fonts/AnkitHand-Regular.ttf (the download) and
src/assets/fonts/AnkitHand-Regular.woff2 (what the site loads).

    pip install fonttools skia-pathops brotli
    python3 scripts/font/build.py        # from the repo root
"""

import math
import random
import unicodedata

import pathops
from fontTools.agl import UV2AGL
from fontTools.misc.transform import Transform
from fontTools.pens.areaPen import AreaPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.reverseContourPen import ReverseContourPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import Glyph

SRC = "scripts/font/AnkitHand-source.ttf"
OUT_TTF = "public/fonts/AnkitHand-Regular.ttf"
OUT_WOFF2 = "src/assets/fonts/AnkitHand-Regular.woff2"
VERSION = 2.0

W = 112  # my marker's width, measured from l and the hyphen
WM = 96  # accents run a touch thinner so they don't clot

font = TTFont(SRC)
gs = font.getGlyphSet()
glyf = font["glyf"]
hmtx = font["hmtx"]
G = {chr(c): n for c, n in font.getBestCmap().items()}  # char -> source glyph
NEW_CMAP = {}  # codepoint -> glyph name


# ─── Geometry ────────────────────────────────────────────────────────────


def T(dx=0, dy=0, s=1.0, sx=None, sy=None, rot=0.0, cx=0.0, cy=0.0):
    """p' = R(rot) · S · (p - c) + c + d, as a fontTools Transform."""
    sx = s if sx is None else sx
    sy = s if sy is None else sy
    c, n = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    m00, m01, m10, m11 = c * sx, -n * sy, n * sx, c * sy
    ox = cx + dx - (m00 * cx + m01 * cy)
    oy = cy + dy - (m10 * cx + m11 * cy)
    return Transform(m00, m10, m01, m11, ox, oy)


def empty():
    return pathops.Path()


def clean(path):
    return pathops.simplify(path, fix_winding=True)


def union(*paths):
    out = empty()
    for p in paths:
        out = pathops.op(out, p, pathops.PathOp.UNION, fix_winding=True)
    return out


def src(name, t=Transform(), contours=None):
    """A source glyph (or some of its contours) as a path."""
    rec = RecordingPen()
    gs[name].draw(rec)
    path = empty()
    pen = TransformPen(path.getPen(), t)
    i = 0
    for op, args in rec.value:
        if contours is None or i in contours:
            getattr(pen, op)(*args)
        if op in ("closePath", "endPath"):
            i += 1
    return clean(path)


def moved(path, t):
    out = empty()
    path.draw(TransformPen(out.getPen(), t))
    return clean(out)


def box(path):
    return path.bounds  # xMin, yMin, xMax, yMax


def band(path, lo, hi):
    """Bounds of the part of a shape between two heights."""
    r = empty()
    pen = r.getPen()
    pen.moveTo((-3000, lo))
    pen.lineTo((-3000, hi))
    pen.lineTo((4000, hi))
    pen.lineTo((4000, lo))
    pen.closePath()
    part = pathops.op(path, r, pathops.PathOp.INTERSECTION, fix_winding=True)
    return part.bounds


# ─── The pen ─────────────────────────────────────────────────────────────


def bez(p0, p1, p2, p3, step=9):
    est = sum(math.dist(a, b) for a, b in ((p0, p1), (p1, p2), (p2, p3)))
    n = max(4, int(est / step))
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append(
            (
                u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1],
            )
        )
    return out


def line(p0, p1, step=9):
    n = max(2, int(math.dist(p0, p1) / step))
    return [(p0[0] + (p1[0] - p0[0]) * i / n, p0[1] + (p1[1] - p0[1]) * i / n) for i in range(n + 1)]


def chain(*segs):
    """A centerline from lines (2 points), quadratic (3) and cubic (4) Béziers."""
    pts = []
    for seg in segs:
        if len(seg) == 3:  # raise a quadratic to a cubic
            (x0, y0), (x1, y1), (x2, y2) = seg
            seg = ((x0, y0), (x0 + 2 / 3 * (x1 - x0), y0 + 2 / 3 * (y1 - y0)), (x2 + 2 / 3 * (x1 - x2), y2 + 2 / 3 * (y1 - y2)), (x2, y2))
        part = line(*seg) if len(seg) == 2 else bez(*seg)
        if pts and math.dist(pts[-1], part[0]) < 1e-6:
            part = part[1:]
        pts.extend(part)
    return pts


def _poly(pen, pts):
    area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    if area > 0:  # clockwise, like TrueType outer contours
        pts = pts[::-1]
    pen.moveTo(pts[0])
    for p in pts[1:]:
        pen.lineTo(p)
    pen.closePath()


def stroke(pts, w=W, seed=1, wobble=2.2):
    """Ink a centerline with a round marker whose width and line drift a little."""
    rnd = random.Random(seed)
    ph = [rnd.uniform(0, 2 * math.pi) for _ in range(4)]
    total = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)) or 1
    acc, ink = 0.0, []
    for i, (x, y) in enumerate(pts):
        if i:
            acc += math.dist(pts[i - 1], pts[i])
        s = acc / total
        r = w / 2 * (1 + 0.05 * math.sin(2 * math.pi * 1.3 * s + ph[0]) + 0.03 * math.sin(2 * math.pi * 2.9 * s + ph[1]))
        ink.append(
            (
                x + wobble * math.sin(2 * math.pi * 1.1 * s + ph[2]),
                y + wobble * math.cos(2 * math.pi * 0.8 * s + ph[3]),
                r,
            )
        )
    path = empty()
    pen = path.getPen()
    for x, y, r in ink:
        _poly(pen, [(x + r * math.cos(a), y + r * math.sin(a)) for a in (2 * math.pi * k / 28 for k in range(28))])
    for (x0, y0, r0), (x1, y1, r1) in zip(ink, ink[1:]):
        d = math.dist((x0, y0), (x1, y1))
        if d < 1e-6:
            continue
        nx, ny = -(y1 - y0) / d, (x1 - x0) / d
        _poly(pen, [(x0 + nx * r0, y0 + ny * r0), (x1 + nx * r1, y1 + ny * r1), (x1 - nx * r1, y1 - ny * r1), (x0 - nx * r0, y0 - ny * r0)])
    return clean(path)


def strokes(*centerlines, w=W, seed=1):
    return union(*(stroke(c, w, seed + i * 7) for i, c in enumerate(centerlines)))


def ring(cx, cy, r, w, seed):
    pts = [(cx + r * math.cos(2 * math.pi * k / 72 + 1.9), cy + r * math.sin(2 * math.pi * k / 72 + 1.9)) for k in range(76)]
    return stroke(pts, w, seed, wobble=1.6)


# ─── Glyph output ────────────────────────────────────────────────────────


def _rdp(pts, tol):
    if len(pts) < 3:
        return pts
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    dx, dy = x1 - x0, y1 - y0
    norm = math.hypot(dx, dy) or 1e-9
    far, idx = -1.0, 0
    for i in range(1, len(pts) - 1):
        d = abs(dy * pts[i][0] - dx * pts[i][1] + x1 * y0 - y1 * x0) / norm
        if d > far:
            far, idx = d, i
    if far <= tol:
        return [pts[0], pts[-1]]
    return _rdp(pts[: idx + 1], tol)[:-1] + _rdp(pts[idx:], tol)


def to_glyph(path):
    rec = RecordingPen()
    path.draw(rec)
    contours, cur = [], []
    for op, args in rec.value:
        cur.append((op, args))
        if op in ("closePath", "endPath"):
            contours.append(cur)
            cur = []
    def signed(c):
        a = AreaPen()
        r = RecordingPen()
        r.value = c
        r.replay(a)
        return a.value

    areas = [signed(c) for c in contours]
    outer = max(areas, key=abs) if areas else 0
    # Joins can leave slivers with no area, or specks of hole no pen would
    # leave; real counters (°, ©, the ring) are thousands of units.
    contours = [c for c, a in zip(contours, areas) if abs(a) >= 50 and not (a * outer < 0 and abs(a) < 1500)]
    area = AreaPen()
    rec.replay(area)
    ttpen = TTGlyphPen(glyf)
    pen = ReverseContourPen(ttpen) if area.value > 0 else ttpen
    for c in contours:
        if all(op in ("moveTo", "lineTo", "closePath") for op, _ in c):
            pts = [args[0] for op, args in c if op in ("moveTo", "lineTo")]
            if len(pts) > 8:  # thin the pen's dense polygons, keep their shape
                # A closed outline starts and ends on one point, so split it at
                # the point farthest from the start and thin each half.
                k = max(range(len(pts)), key=lambda i: math.dist(pts[0], pts[i]))
                pts = _rdp(pts[: k + 1], 0.7)[:-1] + _rdp(pts[k:] + [pts[0]], 0.7)[:-1]
            pen.moveTo(pts[0])
            for p in pts[1:]:
                pen.lineTo(p)
            pen.closePath()
        else:
            for op, args in c:
                getattr(pen, op)(*args)
    return ttpen.glyph()


def name_for(cp):
    return UV2AGL.get(cp, f"uni{cp:04X}")


def put(name, glyph, adv, cps=()):
    glyf[name] = glyph
    if glyph.numberOfContours:
        glyph.recalcBounds(glyf)
    hmtx[name] = (int(round(adv)), getattr(glyph, "xMin", 0) if glyph.numberOfContours else 0)
    for cp in cps:
        NEW_CMAP[cp] = name


def simple(name, path, cps=(), lsb=25, rsb=25, adv=None, keep_x=False):
    """A new glyph from a shape, given the source's 25-unit sidebearings."""
    x0, _, x1, _ = box(path)
    if not keep_x:
        path = moved(path, T(dx=lsb - x0))
        x0, x1 = lsb, lsb + (x1 - x0)
    put(name, to_glyph(path), adv if adv is not None else x1 + rsb, cps)
    return name


def composite(name, parts, adv, cps=()):
    pen = TTGlyphPen(glyf)
    for part, dx, dy in parts:
        pen.addComponent(part, (1, 0, 0, 1, int(round(dx)), int(round(dy))))
    put(name, pen.glyph(), adv, cps)
    return name


def adv(name):
    return hmtx[name][0]


SHAPES = {}


def shape(name):
    if name not in SHAPES:
        SHAPES[name] = src(name)
    return SHAPES[name]


# ─── Accents ─────────────────────────────────────────────────────────────
# Above-accents sit on (0, 0) at their bottom centre; below-accents hang
# from (0, 0) at their top centre. ".case" versions are flatter, for capitals.

jdot = src("j", contours={1})
jx0, jy0, jx1, jy1 = box(jdot)
JDOT = moved(jdot, T(dx=-(jx0 + jx1) / 2, dy=-jy0))  # j's own dot, bottom centre at 0,0


def dots(n, gap, s):
    d = moved(JDOT, T(s=s))
    return union(*(moved(d, T(dx=(i - (n - 1) / 2) * gap)) for i in range(n)))


def acute(f):
    return stroke(chain(((-50, 0), (-20, 45 * f), (18, 112 * f), (55, 168 * f))), WM, 11)


def mirror_x(path):
    return moved(path, T(sx=-1, sy=1))


def accents(f, seed):
    a = acute(f)
    return {
        "acute": a,
        "grave": mirror_x(a),
        "circumflex": stroke(chain(((-112, 0), (0, 150 * f)), ((0, 150 * f), (112, 0))), WM, seed + 1),
        "caron": stroke(chain(((-112, 150 * f), (0, 0)), ((0, 0), (112, 150 * f))), WM, seed + 2),
        "breve": stroke(chain(((-108, 150 * f), (-88, 2), (88, 2), (108, 150 * f))), WM, seed + 3),
        "macron": stroke(chain(((-118, 48), (-40, 66), (40, 46), (118, 68))), WM, seed + 4),
        "tilde": stroke([(-122 + 244 * t / 40, 62 * f + 46 * f * math.sin(2 * math.pi * t / 40)) for t in range(41)], WM, seed + 5),
        "ring": ring(0, 78 * f + 4, 74 * (0.9 + 0.1 * f), 80, seed + 6),
        "dieresis": dots(2, 165, 0.82),
        "dotaccent": dots(1, 0, 0.88),
        "hungarumlaut": union(moved(a, T(dx=-62, s=0.92)), moved(a, T(dx=66, s=0.92))),
    }


ABOVE = accents(1.0, 20)
ABOVE_CASE = accents(0.78, 40)

q_x0, q_y0, q_x1, q_y1 = box(shape("quotesingle"))
QUOTE = moved(shape("quotesingle"), T(dx=-(q_x0 + q_x1) / 2, dy=-q_y0))  # ’ with its foot centred on 0,0
c_x0, c_y0, c_x1, c_y1 = box(shape("comma"))
BELOW = {
    "cedilla": stroke(chain(((4, 14), (2, -52)), ((2, -52), (98, -58), (96, -176), (-46, -182))), WM, 61),
    "ogonek": stroke(chain(((0, 6), (-88, -52), (-74, -196), (58, -172))), WM, 62),
    "commabelow": moved(shape("comma"), T(s=0.42, dx=-(c_x0 + c_x1) / 2 * 0.42, dy=-c_y1 * 0.42)),
}
TURNED_COMMA = moved(QUOTE, T(s=0.62, rot=180))  # ģ's accent, over the g
TURNED_COMMA = moved(TURNED_COMMA, T(dy=-box(TURNED_COMMA)[1]))
APOSTROPHE_CARON = moved(QUOTE, T(s=0.72))  # ď ľ ť Ľ: the caron as a tick by the stem

for k, p in ABOVE.items():
    simple(f"mk.{k}", p, keep_x=True, adv=0)
for k, p in ABOVE_CASE.items():
    simple(f"mk.{k}.case", p, keep_x=True, adv=0)
for k, p in BELOW.items():
    simple(f"mk.{k}", p, keep_x=True, adv=0)
simple("mk.commaturned", TURNED_COMMA, keep_x=True, adv=0)
simple("mk.caronvert", APOSTROPHE_CARON, keep_x=True, adv=0)

# Dotless i and j: the stems without their dots.
simple("dotlessi", src("i", contours={0}), [0x0131], keep_x=True, adv=adv("i"))
simple("uni0237", src("j", contours={0}), [0x0237], keep_x=True, adv=adv("j"))
I_DOT_FOOT = box(src("i", contours={1}))
J_DOT_FOOT = box(src("j", contours={1}))

COMBINING = {
    0x300: "grave", 0x301: "acute", 0x302: "circumflex", 0x303: "tilde", 0x304: "macron",
    0x306: "breve", 0x307: "dotaccent", 0x308: "dieresis", 0x30A: "ring", 0x30B: "hungarumlaut",
    0x30C: "caron", 0x326: "commabelow", 0x327: "cedilla", 0x328: "ogonek",
}
# Where my convention differs from the decomposition: Latvian comma accents,
# ģ's turned comma, and the caron that becomes a tick beside an ascender.
OVERRIDE = {
    0x0122: "commabelow", 0x0123: "commaturned", 0x0136: "commabelow", 0x0137: "commabelow",
    0x013B: "commabelow", 0x013C: "commabelow", 0x0145: "commabelow", 0x0146: "commabelow",
    0x0156: "commabelow", 0x0157: "commabelow",
    0x010F: "caronvert", 0x013D: "caronvert", 0x013E: "caronvert", 0x0165: "caronvert",
}


def accented(cp):
    decomp = unicodedata.decomposition(chr(cp)).split()
    if len(decomp) != 2 or decomp[0].startswith("<"):
        return False
    base_ch, mark_cp = chr(int(decomp[0], 16)), int(decomp[1], 16)
    if mark_cp not in COMBINING or base_ch not in G:
        return False
    kind = OVERRIDE.get(cp, COMBINING[mark_cp])
    base = G[base_ch]
    upper = base_ch.isupper()
    above = kind in ABOVE or kind == "commaturned"
    if above and base_ch == "i":
        base = "dotlessi"
    if above and base_ch == "j":
        base = "uni0237"
    bp = shape(G[base_ch]) if base not in ("dotlessi", "uni0237") else src(base_ch, contours={0})
    x0, y0, x1, y1 = box(bp)
    h = y1 - y0
    width = adv(base)
    if kind == "caronvert":
        ax0, _, _, ay1 = box(APOSTROPHE_CARON)
        parts = [(base, 0, 0), ("mk.caronvert", x1 - 22 - ax0, y1 + 6 - ay1)]
        width += 70
    elif above:
        if base == "dotlessi":
            cx, top = (I_DOT_FOOT[0] + I_DOT_FOOT[2]) / 2, I_DOT_FOOT[1] - 10
        elif base == "uni0237":
            cx, top = (J_DOT_FOOT[0] + J_DOT_FOOT[2]) / 2, J_DOT_FOOT[1] - 10
        else:
            bx0, _, bx1, _ = band(bp, y1 - 0.3 * h, y1 + 1)
            cx, top = (bx0 + bx1) / 2, y1 + (42 if upper else 50)
        mark = "mk.commaturned" if kind == "commaturned" else (f"mk.{kind}.case" if upper else f"mk.{kind}")
        parts = [(base, 0, 0), (mark, cx, top)]
    else:
        bx0, _, bx1, _ = band(bp, y0 - 1, y0 + 0.25 * h)
        if kind == "ogonek":
            parts = [(base, 0, 0), ("mk.ogonek", bx1 - 46, y0 + 8)]
        elif kind == "cedilla":
            parts = [(base, 0, 0), ("mk.cedilla", (bx0 + bx1) / 2, y0 + 12)]
        else:
            parts = [(base, 0, 0), ("mk.commabelow", (bx0 + bx1) / 2, y0 - 36)]
    composite(name_for(cp), parts, width, [cp])
    return True


for cp in list(range(0xC0, 0x100)) + list(range(0x100, 0x180)) + [0x218, 0x219, 0x21A, 0x21B]:
    if chr(cp) not in G and cp not in NEW_CMAP:
        accented(cp)

# ─── Letters that aren't a letter plus an accent ─────────────────────────


def bar_through(base, y, x_from, x_to, seed, w=W * 0.9):
    return union(shape(base), stroke(chain(((x_from, y - 4), (x_to, y + 6))), w, seed))


def letter_box(ch):
    return box(shape(G[ch]))


def stem_x(ch, lo, hi):
    b = band(shape(G[ch]), lo, hi)
    return (b[0] + b[2]) / 2


def put_letter(cp, path, base_adv=None):
    name = name_for(cp)
    x0, _, x1, _ = box(path)
    simple(name, path, [cp], keep_x=True, adv=base_adv if base_adv is not None else x1 + 25)
    return name


# Ligatures, written as two letters run together
composite("AE", [("A", 0, 0), ("E", adv("A") - 150, 0)], adv("A") - 150 + adv("E"), [0xC6])
composite("ae", [("a", 0, 0), ("e", adv("a") - 140, 0)], adv("a") - 140 + adv("e"), [0xE6])
composite("OE", [("O", 0, 0), ("E", adv("O") - 120, 0)], adv("O") - 120 + adv("E"), [0x152])
composite("oe", [("o", 0, 0), ("e", adv("o") - 110, 0)], adv("o") - 110 + adv("e"), [0x153])
composite("IJ", [("I", 0, 0), ("J", adv("I") - 40, 0)], adv("I") - 40 + adv("J"), [0x132])
composite("ij", [("i", 0, 0), ("j", adv("i") + 10, 0)], adv("i") + 10 + adv("j"), [0x133])

# Slashed and barred letters
for cp, ch in ((0xD8, "O"), (0xF8, "o")):
    x0, y0, x1, y1 = letter_box(ch)
    put_letter(cp, union(shape(G[ch]), stroke(chain(((x0 - 10, y0 - 50), (x1 + 10, y1 + 50))), W * 0.85, cp)), adv(G[ch]))
x0, y0, x1, y1 = letter_box("D")
dstem = stem_x("D", y0 + 0.4 * (y1 - y0), y0 + 0.5 * (y1 - y0))
dbar = put_letter(0x110, bar_through("D", (y0 + y1) / 2, x0 - 70, x0 + 190, 71), adv("D"))
composite("Eth", [(dbar, 0, 0)], adv("D"), [0xD0])
x0, y0, x1, y1 = letter_box("d")
put_letter(0x111, bar_through("d", y1 - 120, x1 - 230, x1 + 50, 72), adv("d") + 30)
x0, y0, x1, y1 = letter_box("H")
put_letter(0x126, bar_through("H", y1 - 150, x0 - 40, x1 + 40, 73), adv("H") + 20)
x0, y0, x1, y1 = letter_box("h")
put_letter(0x127, bar_through("h", y1 - 130, x0 - 50, x0 + 230, 74), adv("h"))
x0, y0, x1, y1 = letter_box("T")
tx = stem_x("T", y0, y0 + 0.4 * (y1 - y0))
put_letter(0x166, bar_through("T", (y0 + y1) / 2 - 20, tx - 120, tx + 120, 75), adv("T"))
x0, y0, x1, y1 = letter_box("t")
tx = stem_x("t", y0 + 40, y0 + 200)
put_letter(0x167, bar_through("t", 250, tx - 115, tx + 115, 76), adv("t"))
x0, y0, x1, y1 = letter_box("L")
lx = stem_x("L", y0 + 150, y0 + 350)
put_letter(0x141, union(shape("L"), stroke(chain(((lx - 110, 230), (lx + 130, 420))), W * 0.85, 77)), adv("L"))
x0, y0, x1, y1 = letter_box("l")
lx = stem_x("l", 250, 450)
put_letter(0x142, union(shape("l"), stroke(chain(((lx - 120, 300), (lx + 130, 470))), W * 0.85, 78)), adv("l") + 40)

# Middle-dot L, apostrophe n, kra, eng, long s, sharp s, eth, thorn, mu, florin
PERIOD = shape("period")
px0, py0, px1, py1 = box(PERIOD)
MIDDOT = moved(PERIOD, T(s=0.62, dx=-px0 * 0.62, dy=250 - (py0 + py1) / 2 * 0.62))
simple("periodcentered", MIDDOT, [0xB7, 0x2219])
composite("Ldot", [("L", 0, 0), ("periodcentered", adv("L") - 60, 0)], adv("L") - 60 + adv("periodcentered"), [0x13F])
composite("ldot", [("l", 0, 0), ("periodcentered", adv("l") - 10, 0)], adv("l") - 10 + adv("periodcentered"), [0x140])
composite("quoteright", [("quotesingle", 0, 0)], adv("quotesingle"), [0x2019, 0x2BC])
composite("napostrophe", [("quoteright", 0, 0), ("n", adv("quotesingle") - 40, 0)], adv("quotesingle") - 40 + adv("n"), [0x149])
kb = letter_box("K")
put_letter(0x138, moved(shape("K"), T(s=0.78)), adv("K") * 0.78)
for cp, ch in ((0x14A, "N"), (0x14B, "n")):
    x0, y0, x1, y1 = letter_box(ch)
    rx = band(shape(G[ch]), y0, y0 + 120)[2] - 52
    hook = stroke(chain(((rx, 60), (rx + 4, -90)), ((rx + 4, -90), (rx + 6, -190), (rx - 70, -215), (rx - 150, -170))), W, cp)
    put_letter(cp, union(shape(G[ch]), hook), adv(G[ch]))
simple("longs", strokes(chain(((110, 0), (104, 470)), ((104, 470), (100, 660), (230, 720), (320, 640)))), [0x17F])
simple("germandbls", strokes(chain(((95, -8), (92, 500)), ((92, 500), (90, 680), (380, 690), (330, 500)), ((330, 500), (300, 420), (220, 410), (230, 400)), ((230, 400), (470, 380), (450, 30), (200, 40)))), [0xDF])
ob = letter_box("o")
o = moved(shape("o"), T(s=0.95))
oxb = box(o)
eth = union(o, stroke(chain(((oxb[2] - 60, oxb[3] - 70), (oxb[2] + 10, 640), (oxb[0] + 120, 760), (oxb[0] + 40, 740))), W, 81), stroke(chain(((oxb[0] + 120, 560), (oxb[2] - 10, 700))), W * 0.85, 82))
simple("eth", eth, [0xF0])
simple("Thorn", strokes(chain(((95, -6), (100, 650))), chain(((100, 500), (420, 520), (430, 170), (100, 190)))), [0xDE])
pb = letter_box("p")
px = stem_x("p", pb[1], pb[1] + 200)
put_letter(0xFE, union(shape("p"), stroke(chain(((px, 380), (px + 6, 720))), W, 83)), adv("p"))
ub = letter_box("u")
ux = band(shape("u"), ub[3] - 120, ub[3])[0] + 55
put_letter(0xB5, union(shape("u"), stroke(chain(((ux, 120), (ux - 6, -230))), W, 84)), adv("u"))
fb = letter_box("f")
fx = stem_x("f", fb[1], fb[1] + 120)
put_letter(0x192, union(moved(shape("f"), T(dx=60)), stroke(chain(((fx + 60, 40), (fx + 64, -110), (fx + 30, -230), (fx - 90, -190))), W, 85)), adv("f") + 60)

# ─── Punctuation ─────────────────────────────────────────────────────────

QUOTE_SHAPE = shape("quotesingle")
qb = box(QUOTE_SHAPE)
QUOTE_TURNED = moved(QUOTE_SHAPE, T(rot=180, cx=(qb[0] + qb[2]) / 2, cy=(qb[1] + qb[3]) / 2))
simple("quoteleft", QUOTE_TURNED, [0x2018], keep_x=True, adv=adv("quotesingle"))
composite("quotedblright", [("quotesingle", 0, 0), ("quotesingle", 175, 0)], adv("quotesingle") + 175, [0x201D])
composite("quotedblleft", [("quoteleft", 0, 0), ("quoteleft", 175, 0)], adv("quotesingle") + 175, [0x201C])
composite("quotesinglbase", [("quotesingle", 0, -qb[1] - 150)], adv("quotesingle"), [0x201A])
composite("quotedblbase", [("quotesingle", 0, -qb[1] - 150), ("quotesingle", 175, -qb[1] - 150)], adv("quotesingle") + 175, [0x201E])

simple("endash", stroke(chain(((40, 246), (300, 262), (520, 256))), W, 91), [0x2013, 0x2012, 0x2212])
simple("emdash", stroke(chain(((40, 250), (520, 268), (1000, 256))), W, 92), [0x2014, 0x2015])
simple("ellipsis", union(*(moved(PERIOD, T(s=0.72, dx=i * 200)) for i in range(3))), [0x2026], rsb=40)
simple("bullet", moved(PERIOD, T(s=0.95, dy=258 - (py0 + py1) / 2 * 0.95)), [0x2022], lsb=50, rsb=50)


def chevron(x, top, mid, bottom, depth, seed, w=W * 0.92):
    return stroke(chain(((x + depth, top), (x, mid)), ((x, mid), (x + depth, bottom))), w, seed)


simple("guilsinglleft", chevron(60, 410, 262, 114, 170, 93), [0x2039], lsb=40, rsb=40)
simple("guilsinglright", mirror_x(chevron(60, 410, 262, 114, 170, 94)), [0x203A], lsb=40, rsb=40)
simple("guillemotleft", union(chevron(60, 410, 262, 114, 170, 95), chevron(230, 410, 262, 114, 170, 96)), [0xAB], lsb=40, rsb=40)
simple("guillemotright", mirror_x(union(chevron(60, 410, 262, 114, 170, 97), chevron(230, 410, 262, 114, 170, 98))), [0xBB], lsb=40, rsb=40)

eb = box(shape("exclam"))
simple("exclamdown", moved(shape("exclam"), T(rot=180, cx=(eb[0] + eb[2]) / 2, cy=(eb[1] + eb[3]) / 2, dy=-300)), [0xA1])
qsb = box(shape("question"))
simple("questiondown", moved(shape("question"), T(rot=180, cx=(qsb[0] + qsb[2]) / 2, cy=(qsb[1] + qsb[3]) / 2, dy=-(qsb[3] - 520))), [0xBF])

simple("dagger", strokes(chain(((200, -110), (204, 700))), chain(((70, 480), (330, 492)))), [0x2020])
simple("daggerdbl", strokes(chain(((200, -110), (204, 700))), chain(((70, 480), (330, 492))), chain(((74, 140), (330, 150)))), [0x2021])
pcb = box(shape("percent"))
simple("perthousand", union(shape("percent"), moved(PERIOD, T(s=0.7, dx=pcb[2] + 10 - px0 * 0.7, dy=pcb[1] - py0 * 0.7))), [0x2030])
simple("minute", stroke(chain(((150, 700), (96, 500))), W * 0.85, 99), [0x2032])
simple("second", strokes(chain(((150, 700), (96, 500))), chain(((290, 700), (236, 500))), w=W * 0.85, seed=100), [0x2033])
simple("fraction", moved(shape("slash"), T(s=0.82)), [0x2044])
simple("paragraph", union(strokes(chain(((300, -100), (304, 700))), chain(((430, -100), (432, 700))), chain(((150, 700), (440, 704)))), stroke(chain(((290, 640), (110, 650), (110, 400), (290, 410))), W * 1.25, 101)), [0xB6])
s_shape = shape("s")
sb = box(s_shape)
simple("section", union(moved(s_shape, T(s=0.78, dy=330)), moved(s_shape, T(s=0.78, dx=20, dy=-40))), [0xA7])

# ─── Brackets, bars and the rest of ASCII ────────────────────────────────

simple("bracketleft", strokes(chain(((330, 704), (150, 700)), ((150, 700), (154, -110)), ((154, -110), (324, -114)))), [0x5B])
simple("bracketright", mirror_x(strokes(chain(((330, 704), (150, 700)), ((150, 700), (154, -110)), ((154, -110), (324, -114))), seed=5)), [0x5D])
brace = chain(((330, 700), (210, 700), (220, 560), (214, 430)), ((214, 430), (210, 330), (170, 296), (96, 294)), ((96, 294), (170, 290), (212, 250), (214, 160)), ((214, 160), (218, 20), (210, -110), (330, -110)))
simple("braceleft", stroke(brace, W, 102), [0x7B])
simple("braceright", mirror_x(stroke(brace, W, 103)), [0x7D])
simple("bar", stroke(chain(((150, -200), (156, 300), (148, 760))), W, 104), [0x7C], lsb=90, rsb=90)
simple("brokenbar", strokes(chain(((150, -160), (152, 230))), chain(((152, 330), (150, 720)))), [0xA6], lsb=90, rsb=90)
sl = shape("slash")
slb = box(sl)
simple("backslash", mirror_x(sl), [0x5C])
simple("less", chevron(70, 470, 282, 94, 360, 105), [0x3C], lsb=40, rsb=40)
simple("greater", mirror_x(chevron(70, 470, 282, 94, 360, 106)), [0x3E], lsb=40, rsb=40)
simple("asciicircum", stroke(chain(((60, 440), (210, 660)), ((210, 660), (360, 440))), W, 107), [0x5E])
simple("asciitilde", stroke([(60 + 400 * t / 50, 300 + 70 * math.sin(2 * math.pi * t / 50)) for t in range(51)], W, 108), [0x7E])
simple("grave", moved(ABOVE["grave"], T(dy=540)), [0x60], lsb=60, rsb=60)
Sb = box(shape("S"))
Sx = (Sb[0] + Sb[2]) / 2
simple("dollar", union(shape("S"), stroke(chain(((Sx + 10, Sb[1] - 90), (Sx - 6, Sb[3] + 80))), W * 0.8, 109)), [0x24])
simple("logicalnot", stroke(chain(((60, 330), (430, 338)), ((430, 338), (428, 170))), W, 110), [0xAC])

# ─── Currency ────────────────────────────────────────────────────────────

cb = box(shape("c"))
cx_ = (cb[0] + cb[2]) / 2
simple("cent", union(shape("c"), stroke(chain(((cx_ + 10, cb[1] - 90), (cx_ - 4, cb[3] + 90))), W * 0.8, 111)), [0xA2])
simple("sterling", strokes(chain(((430, 560), (420, 680), (230, 710), (220, 500)), ((220, 500), (215, 300), (200, 120), (110, 50))), chain(((80, 40), (470, 46))), chain(((90, 330), (360, 338)))), [0xA3])
Cb = box(shape("C"))
C88 = moved(shape("C"), T(s=0.86, dx=90))
c88 = box(C88)
mid = (c88[1] + c88[3]) / 2
simple("Euro", union(C88, stroke(chain(((40, mid + 80), (c88[0] + 330, mid + 86))), W * 0.85, 112), stroke(chain(((40, mid - 70), (c88[0] + 300, mid - 66))), W * 0.85, 113)), [0x20AC])
Yb = box(shape("Y"))
Yx = stem_x("Y", Yb[1], Yb[1] + 150)
simple("yen", union(shape("Y"), stroke(chain(((Yx - 150, 250), (Yx + 150, 258))), W * 0.85, 114), stroke(chain(((Yx - 150, 120), (Yx + 150, 126))), W * 0.85, 115)), [0xA5])
cur = union(ring(270, 290, 150, 90, 116), *(stroke(chain(((270 + 170 * math.cos(a), 290 + 170 * math.sin(a)), (270 + 250 * math.cos(a), 290 + 250 * math.sin(a)))), 90, 117 + i) for i, a in enumerate((math.pi / 4, 3 * math.pi / 4, 5 * math.pi / 4, 7 * math.pi / 4))))
simple("currency", cur, [0xA4])

# ─── Signs and numbers ───────────────────────────────────────────────────


def enclosed(letter, cp, name, seed):
    lb = box(shape(letter))
    inner = moved(shape(letter), T(s=0.5))
    ib = box(inner)
    inner = moved(inner, T(dx=370 - (ib[0] + ib[2]) / 2, dy=330 - (ib[1] + ib[3]) / 2))
    simple(name, union(ring(370, 330, 320, 84, seed), inner), [cp])


enclosed("C", 0xA9, "copyright", 120)
enclosed("R", 0xAE, "registered", 121)
simple("degree", ring(150, 600, 82, 78, 122), [0xB0])


def ordinal(letter, cp, name, seed):
    lt = moved(shape(letter), T(s=0.56))
    lb = box(lt)
    lt = moved(lt, T(dy=400 - lb[1]))
    lb = box(lt)
    simple(name, union(lt, stroke(chain(((lb[0], 330), (lb[2], 336))), W * 0.8, seed)), [cp])


ordinal("a", 0xAA, "ordfeminine", 123)
ordinal("o", 0xBA, "ordmasculine", 124)

plus = shape("plus")
plb = box(plus)
pcx, pcy = (plb[0] + plb[2]) / 2, (plb[1] + plb[3]) / 2
simple("plusminus", union(moved(plus, T(dy=110)), stroke(chain(((plb[0], plb[1] + 30), (plb[2], plb[1] + 38))), W, 125)), [0xB1])
simple("multiply", moved(plus, T(rot=45, cx=pcx, cy=pcy)), [0xD7])
hy = shape("hyphen")
hb = box(hy)
hmid = (hb[0] + hb[2]) / 2
div = union(hy, moved(JDOT, T(s=0.85, dx=hmid, dy=hb[3] + 40)), moved(JDOT, T(s=0.85, dx=hmid, dy=hb[1] - 40 - (jy1 - jy0) * 0.85)))
simple("divide", div, [0xF7])


def numeral(ch, s, y):
    n = moved(shape(G[ch]), T(s=s))
    nb = box(n)
    return moved(n, T(dx=-nb[0], dy=y - nb[1]))


for ch, cp, nm in (("1", 0xB9, "onesuperior"), ("2", 0xB2, "twosuperior"), ("3", 0xB3, "threesuperior")):
    simple(nm, numeral(ch, 0.56, 360), [cp])
frac = moved(shape("slash"), T(s=0.72))
fb2 = box(frac)
for (a, b), cp, nm in ((("1", "4"), 0xBC, "onequarter"), (("1", "2"), 0xBD, "onehalf"), (("3", "4"), 0xBE, "threequarters")):
    top = numeral(a, 0.5, 330)
    tb = box(top)
    sl_ = moved(frac, T(dx=tb[2] + 10 - fb2[0], dy=-fb2[1] - 40))
    sb_ = box(sl_)
    bot = moved(numeral(b, 0.5, 0), T(dx=sb_[2] + 10))
    simple(nm, union(top, sl_, bot), [cp])

tm_t = numeral("T", 0.42, 400)
tb = box(tm_t)
tm_m = moved(numeral("M", 0.42, 400), T(dx=tb[2] + 15))
simple("trademark", union(tm_t, tm_m), [0x2122])

# Spacing accents, and combining ones that sit over the letter before them
for kind, cp in (("dieresis", 0xA8), ("macron", 0xAF), ("acute", 0xB4), ("circumflex", 0x2C6), ("tilde", 0x2DC), ("caron", 0x2C7), ("breve", 0x2D8), ("dotaccent", 0x2D9), ("ring", 0x2DA), ("hungarumlaut", 0x2DD)):
    composite(name_for(cp) if cp not in (0xA8, 0xAF, 0xB4) else {0xA8: "dieresis", 0xAF: "macron", 0xB4: "acute"}[cp], [(f"mk.{kind}", 160, 560)], 320, [cp])
composite("cedilla", [("mk.cedilla", 160, 0)], 320, [0xB8])
composite("ogonek", [("mk.ogonek", 200, 0)], 320, [0x2DB])
for cp, kind in COMBINING.items():
    above = kind in ABOVE
    composite(f"uni{cp:04X}", [(f"mk.{kind}", -250, 560 if above else 0)], 0, [cp])

# Spaces and hyphens that are other code points for what already exists
nb = Glyph()
put("uni00A0", nb, adv("space"), [0xA0])
for cp in (0xAD, 0x2010, 0x2011):
    NEW_CMAP[cp] = "hyphen"

# ─── Write ───────────────────────────────────────────────────────────────

order = font.getGlyphOrder()
for n in glyf.keys():
    if n not in order:
        order.append(n)
font.setGlyphOrder(order)
for table in font["cmap"].tables:
    if table.isUnicode():
        for cp, n in NEW_CMAP.items():
            if cp <= 0xFFFF or table.format in (12, 13):
                table.cmap[cp] = n

name = font["name"]
records = {
    0: "Copyright 2026 Ankit Bhandari (https://ankit404.com.np)",
    3: f"Ankit Hand Regular {VERSION:.1f}",
    5: f"Version {VERSION:.3f}",
    8: "Ankit Bhandari",
    9: "Ankit Bhandari",
    10: "My own handwriting, made into a font.",
    11: "https://ankit404.com.np",
    12: "https://ankit404.com.np",
    13: "This Font Software is licensed under the SIL Open Font License, Version 1.1. This license is available with a FAQ at: https://openfontlicense.org",
    14: "https://openfontlicense.org",
}
for nid, text in records.items():
    name.setName(text, nid, 3, 1, 0x409)
    name.setName(text, nid, 1, 0, 0)
font["head"].fontRevision = VERSION
if "DSIG" in font:
    del font["DSIG"]
os2 = font["OS/2"]
os2.recalcUnicodeRanges(font)
os2.recalcCodePageRanges(font)
os2.recalcAvgCharWidth(font)
cps = sorted(font.getBestCmap())
os2.usFirstCharIndex, os2.usLastCharIndex = cps[0], min(cps[-1], 0xFFFF)

font.save(OUT_TTF)
font.flavor = "woff2"
font.save(OUT_WOFF2)
print(f"{len(font.getBestCmap())} characters, {len(font.getGlyphOrder())} glyphs")
