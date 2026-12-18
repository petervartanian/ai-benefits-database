"""Draw an original mockup of the highest banknote of each currency in Fructus.

    uv run --with fonttools --with brotli python scripts/note_mockups.py

Each currency has a design of its own, from the research notes of 4 November 2026: a
shape, a slant, a palette, zones, figures and one motif drawn here from formulas. The
figures are outlines of the site's own fonts, cut at build time, because an SVG shown
through an img element cannot load the page's fonts. No portrait appears, no building,
animal or plant traced from a note, no word in any script, no seal, emblem, flag, map,
signature, serial number or security feature, and none of a note's own patterns, so no
mockup reproduces a note. Every random choice comes from a seed taken from the currency
code, so a rerun writes the same files. The slant of each mockup goes to
data/note-tilts.json, where the site reads it.
"""

from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from fontTools.pens.basePen import BasePen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parents[1]
NOTES = json.loads((ROOT / "data" / "note-colors.json").read_text(encoding="utf-8"))
OUT = ROOT / "aibd" / "static" / "notes"
TILTS = ROOT / "data" / "note-tilts.json"
FONTS = ROOT / "aibd" / "static" / "fonts"
H = 120
# Figures and symbols read at 4.5:1 against the tint directly behind them.
CONTRAST = 4.5
# Where a motif would run into a figure, it stops this many pixels short of the figure.
CLEARANCE = 2.0
LAYERS = ("tint", "texture", "rule", "motif", "figure", "edge")
NEWS, SANS = "Newsreader", "PublicSans"

Point = tuple[float, float]
Box = tuple[float, float, float, float]


def _rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return tuple(int(color[i : i + 2], 16) for i in (0, 2, 4))


def _mix(a: str, b: str, share: float) -> str:
    """Mix two colors, with the share of the first."""
    ra, rb = _rgb(a), _rgb(b)
    return "#" + "".join(
        f"{round(x * share + y * (1 - share)):02x}" for x, y in zip(ra, rb)
    )


def _luminance(color: str) -> float:
    channels = []
    for value in _rgb(color):
        c = value / 255
        channels.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _seed(code: str) -> int:
    return sum((i + 1) * ord(c) for i, c in enumerate(code))


def _tenths(value: float) -> int:
    return round(value * 10)


def _num(tenths: int) -> str:
    """Tenths of a pixel written short: 15 is 1.5, 5 is .5 and 20 is 2."""
    sign = "-" if tenths < 0 else ""
    whole, part = divmod(abs(tenths), 10)
    if not part:
        return f"{sign}{whole}"
    return f"{sign}{whole or ''}.{part}"


def _n(value: float) -> str:
    """A length or a coordinate, rounded to one decimal."""
    return _num(_tenths(value))


def _o(value: float) -> str:
    """An opacity written short, as .85 for 85 percent."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text[1:] if text.startswith("0.") else text


class PathData:
    """Path data in tenths of a pixel, in relative commands with few separators."""

    def __init__(self) -> None:
        self.tokens: list[str] = []
        self.last = ""
        self.x = self.y = self.x0 = self.y0 = 0
        self.cx = self.cy = 0

    def __bool__(self) -> bool:
        return bool(self.tokens)

    def __str__(self) -> str:
        out: list[str] = []
        previous = ""
        for token in self.tokens:
            if token.isalpha():
                out.append(token)
                previous = ""
                continue
            if (
                previous
                and token[0] != "-"
                and not (token[0] == "." and "." in previous)
            ):
                out.append(" ")
            out.append(token)
            previous = token
        return "".join(out)

    def _put(self, command: str, *numbers: str) -> None:
        # A repeated command needs no letter, and pairs after a move are lines.
        implicit = command == self.last and command not in "mz"
        if command == "l" and self.last == "m":
            implicit = True
        if not implicit:
            self.tokens.append(command)
        self.tokens.extend(numbers)
        self.last = command

    def move(self, x: float, y: float) -> None:
        tx, ty = _tenths(x), _tenths(y)
        self._put("m", _num(tx - self.x), _num(ty - self.y))
        self.x, self.y = self.x0, self.y0 = tx, ty

    def line(self, x: float, y: float) -> None:
        tx, ty = _tenths(x), _tenths(y)
        dx, dy = tx - self.x, ty - self.y
        if dx == 0 and dy == 0:
            return
        if dy == 0:
            self._put("h", _num(dx))
        elif dx == 0:
            self._put("v", _num(dy))
        else:
            self._put("l", _num(dx), _num(dy))
        self.x, self.y = tx, ty

    def quad(self, cx: float, cy: float, x: float, y: float) -> None:
        tcx, tcy, tx, ty = (_tenths(v) for v in (cx, cy, x, y))
        mirror = (2 * self.x - self.cx, 2 * self.y - self.cy)
        if self.last in ("q", "t") and mirror == (tcx, tcy):
            # The control mirrors the last one, as at TrueType's implied points.
            self._put("t", _num(tx - self.x), _num(ty - self.y))
        else:
            deltas = (tcx - self.x, tcy - self.y, tx - self.x, ty - self.y)
            self._put("q", *(_num(v) for v in deltas))
        self.cx, self.cy = tcx, tcy
        self.x, self.y = tx, ty

    def cubic(
        self, ax: float, ay: float, bx: float, by: float, x: float, y: float
    ) -> None:
        values = [_tenths(v) for v in (ax, ay, bx, by, x, y)]
        deltas = [v - (self.x if i % 2 == 0 else self.y) for i, v in enumerate(values)]
        self._put("c", *(_num(v) for v in deltas))
        self.x, self.y = values[4], values[5]

    def arc(
        self,
        rx: float,
        ry: float,
        turn: int,
        large: int,
        sweep: int,
        x: float,
        y: float,
    ) -> None:
        tx, ty = _tenths(x), _tenths(y)
        parts = (_n(rx), _n(ry), str(turn % 180), str(large), str(sweep))
        self._put("a", *parts, _num(tx - self.x), _num(ty - self.y))
        self.x, self.y = tx, ty

    def close(self) -> None:
        self._put("z")
        self.x, self.y = self.x0, self.y0


def _polyline(path: PathData, points: Sequence[Point], closed: bool = False) -> None:
    path.move(*points[0])
    for point in points[1:]:
        path.line(*point)
    if closed:
        path.close()


def _rectangle(path: PathData, box: Box) -> None:
    x0, y0, x1, y1 = box
    _polyline(path, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], closed=True)


def _circle(
    path: PathData, cx: float, cy: float, r: float, closed: bool = True
) -> None:
    """A circle as one long arc from its leftmost point to a tenth of a pixel short.

    The arc ends along the tangent, so the circle keeps its centre, and the closing
    step, or the fill alone, covers the tenth. A shape that is only filled needs no
    closing step.
    """
    tcx, tcy, tr = _tenths(cx), _tenths(cy), _tenths(r)
    path.move((tcx - tr) / 10, tcy / 10)
    path.arc(tr / 10, tr / 10, 0, 1, 1, (tcx - tr) / 10, (tcy + 1) / 10)
    if closed:
        path.close()


def _ellipse(
    path: PathData,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    angle: float,
    closed: bool = True,
) -> None:
    """An ellipse turned by whole degrees, as one long arc from a vertex."""
    turn = math.radians(round(angle))
    sx, sy = _tenths(cx + rx * math.cos(turn)), _tenths(cy + rx * math.sin(turn))
    # The arc stops a quarter pixel short of its start, along the tangent there.
    ex, ey = sx + round(2.5 * math.sin(turn)), sy - round(2.5 * math.cos(turn))
    path.move(sx / 10, sy / 10)
    path.arc(rx, ry, round(angle), 1, 1, ex / 10, ey / 10)
    if closed:
        path.close()


def _simplify(points: Sequence[Point], tolerance: float = 0.05) -> list[Point]:
    """Drop the sampled points that lie within the tolerance of a straight run."""
    if len(points) < 3:
        return list(points)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        (ax, ay), (bx, by) = points[first], points[last]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        worst, index = 0.0, 0
        for i in range(first + 1, last):
            px, py = points[i]
            if length < 1e-9:
                distance = math.hypot(px - ax, py - ay)
            else:
                distance = abs(dy * (px - ax) - dx * (py - ay)) / length
            if distance > worst:
                worst, index = distance, i
        if worst > tolerance:
            keep[index] = True
            stack.extend(((first, index), (index, last)))
    return [point for point, kept in zip(points, keep) if kept]


def _runs(
    ring: Sequence[Point], low: float, high: float
) -> list[tuple[list[Point], bool]]:
    """The parts of a closed curve between two levels, with a point beyond each end."""
    within = [low <= y <= high for _, y in ring]
    if all(within):
        return [(list(ring) + [ring[0]], True)]
    start = within.index(False)
    order, flags = list(ring[start:] + ring[:start]), within[start:] + within[:start]
    runs: list[tuple[list[Point], bool]] = []
    current: list[Point] = []
    for i, (point, inside) in enumerate(zip(order, flags)):
        if inside:
            if not current:
                current.append(order[i - 1])
            current.append(point)
        elif current:
            current.append(point)
            runs.append((current, False))
            current = []
    if current:
        current.append(order[0])
        runs.append((current, False))
    return runs


def _hits(a: Point, b: Point, box: Box) -> bool:
    """Whether the segment from a to b passes through the box."""
    x0, y0, x1, y1 = box
    t0, t1 = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dy, a[1] - y0), (dy, y1 - a[1])):
        if p == 0:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def _grow(box: Box, margin: float) -> Box:
    return box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin


def _meets(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _quad_at(p0: Point, p1: Point, p2: Point, t: float) -> tuple[Point, Point]:
    """The point of a quadratic Bezier curve at t, and its unit tangent there."""
    u = 1 - t
    point = (
        u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
        u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1],
    )
    tx = 2 * u * (p1[0] - p0[0]) + 2 * t * (p2[0] - p1[0])
    ty = 2 * u * (p1[1] - p0[1]) + 2 * t * (p2[1] - p1[1])
    size = math.hypot(tx, ty)
    return point, (tx / size, ty / size)


def _turn(v: Point, degrees: float) -> Point:
    """A vector turned by the given degrees, clockwise on the screen."""
    cos, sin = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return v[0] * cos - v[1] * sin, v[0] * sin + v[1] * cos


def _along(a: Point, b: Point, t: float) -> Point:
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t


def _hatch(path: PathData, box: Box, angle: float, pitch: float) -> None:
    """Parallel lines one pitch apart, cut to a box.

    Angles turn clockwise from the x axis, because y runs down the screen.
    """
    x0, y0, x1, y1 = box
    dx, dy = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    nx, ny = -dy, dx
    offsets = [x * nx + y * ny for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    flip = False
    for k in range(
        math.floor(min(offsets) / pitch) - 1, math.ceil(max(offsets) / pitch)
    ):
        offset = (k + 0.5) * pitch
        bx, by = nx * offset, ny * offset
        t0, t1 = -math.inf, math.inf
        for base, step, low, high in ((bx, dx, x0, x1), (by, dy, y0, y1)):
            if abs(step) < 1e-9:
                if not low <= base <= high:
                    t0, t1 = 1.0, 0.0
            else:
                ta, tb = (low - base) / step, (high - base) / step
                t0, t1 = max(t0, min(ta, tb)), min(t1, max(ta, tb))
        if t1 - t0 < 0.2:
            continue
        ends = [(bx + dx * t0, by + dy * t0), (bx + dx * t1, by + dy * t1)]
        if flip:
            ends.reverse()
        path.move(*ends[0])
        path.line(*ends[1])
        flip = not flip


def _taper(points: Sequence[Point], start: float, end: float) -> list[Point]:
    """The outline of a stroke along a polyline, its width running from start to end."""
    lengths = [0.0]
    for a, b in zip(points, points[1:]):
        lengths.append(lengths[-1] + math.dist(a, b))
    normals = []
    for a, b in zip(points, points[1:]):
        size = math.dist(a, b)
        normals.append(((a[1] - b[1]) / size, (b[0] - a[0]) / size))
    left, right = [], []
    for i, (px, py) in enumerate(points):
        near = normals[max(0, i - 1) : i + 1]
        nx, ny = sum(v[0] for v in near), sum(v[1] for v in near)
        size = math.hypot(nx, ny)
        nx, ny = nx / size, ny / size
        miter = 1 / max(0.5, nx * near[0][0] + ny * near[0][1])
        half = (start + (end - start) * lengths[i] / lengths[-1]) / 2 * miter
        left.append((px + nx * half, py + ny * half))
        right.append((px - nx * half, py - ny * half))
    return left + right[::-1]


def _singles(font: TTFont, tag: str) -> dict[str, str]:
    """The single substitutions of a GSUB feature, such as the swaps of rvrn."""
    if "GSUB" not in font:
        return {}
    table = font["GSUB"].table
    indices = {
        index
        for record in table.FeatureList.FeatureRecord
        if record.FeatureTag == tag
        for index in record.Feature.LookupListIndex
    }
    mapping: dict[str, str] = {}
    for index in sorted(indices):
        lookup = table.LookupList.Lookup[index]
        for sub in lookup.SubTable:
            if lookup.LookupType == 7:
                sub = sub.ExtSubTable
            mapping.update(getattr(sub, "mapping", None) or {})
    return mapping


def _kerning(font: TTFont) -> Callable[[str, str], int]:
    """The GPOS kern adjustment between two glyphs, in font units."""
    lookups: list[list] = []
    if "GPOS" in font:
        table = font["GPOS"].table
        indices = {
            index
            for record in table.FeatureList.FeatureRecord
            if record.FeatureTag == "kern"
            for index in record.Feature.LookupListIndex
        }
        for index in sorted(indices):
            lookup = table.LookupList.Lookup[index]
            subtables = []
            for sub in lookup.SubTable:
                kind = lookup.LookupType
                if kind == 9:
                    kind, sub = sub.ExtensionLookupType, sub.ExtSubTable
                if kind == 2:
                    subtables.append(
                        (sub, {g: i for i, g in enumerate(sub.Coverage.glyphs)})
                    )
            lookups.append(subtables)

    def pair(left: str, right: str) -> int:
        total = 0
        for subtables in lookups:
            for sub, covered in subtables:
                if left not in covered:
                    continue
                if sub.Format == 1:
                    records = sub.PairSet[covered[left]].PairValueRecord
                    found = next((r for r in records if r.SecondGlyph == right), None)
                    if found is None:
                        continue
                    total += getattr(found.Value1, "XAdvance", 0) or 0
                else:
                    first = sub.ClassDef1.classDefs.get(left, 0)
                    second = sub.ClassDef2.classDefs.get(right, 0)
                    value = sub.Class1Record[first].Class2Record[second].Value1
                    total += getattr(value, "XAdvance", 0) or 0
                break
        return total

    return pair


class Face:
    """A static instance of one of the site's variable fonts, cut at the given axes."""

    def __init__(self, family: str, axes: dict[str, float]) -> None:
        font = TTFont(FONTS / f"{family}.woff2")
        self.font = instancer.instantiateVariableFont(font, axes)
        self.glyphs = self.font.getGlyphSet()
        self.cmap = self.font.getBestCmap()
        self.metrics = self.font["hmtx"].metrics
        self.upem = self.font["head"].unitsPerEm
        # Glyphs that the font swaps at these axes, as a browser's shaper would.
        self.swaps = _singles(self.font, "rvrn")
        self.kern = _kerning(self.font)
        self._bounds: dict[str, Box] = {}

    def glyph(self, char: str) -> str:
        name = self.cmap.get(ord(char))
        if name is None:
            raise KeyError(f"{char!r} has no glyph in this face")
        return self.swaps.get(name, name)

    def advance(self, name: str) -> float:
        return self.metrics[name][0]

    def bounds(self, name: str) -> Box:
        if name not in self._bounds:
            pen = BoundsPen(self.glyphs)
            self.glyphs[name].draw(pen)
            self._bounds[name] = pen.bounds or (0, 0, 0, 0)
        return self._bounds[name]


_FACES: dict[tuple, Face] = {}


def _face(family: str, weight: float, size: float | None = None) -> Face:
    axes = {"wght": weight} if size is None else {"wght": weight, "opsz": size}
    key = (family, tuple(sorted(axes.items())))
    if key not in _FACES:
        _FACES[key] = Face(family, axes)
    return _FACES[key]


class _Outline(BasePen):
    """Writes glyph outlines into path data, placing font units through a function."""

    def __init__(
        self,
        glyphs,
        path: PathData,
        place: Callable[[float, float], Point],
        points: list[Point],
    ) -> None:
        super().__init__(glyphs)
        self.path, self.place, self.points = path, place, points

    def _moveTo(self, pt) -> None:
        point = self.place(*pt)
        self.points.append(point)
        self.path.move(*point)

    def _lineTo(self, pt) -> None:
        point = self.place(*pt)
        self.points.append(point)
        self.path.line(*point)

    def _qCurveToOne(self, pt1, pt2) -> None:
        control, point = self.place(*pt1), self.place(*pt2)
        self.points.append(point)
        self.path.quad(*control, *point)

    def _curveToOne(self, pt1, pt2, pt3) -> None:
        a, b, point = self.place(*pt1), self.place(*pt2), self.place(*pt3)
        self.points.append(point)
        self.path.cubic(*a, *b, *point)

    def _closePath(self) -> None:
        self.path.close()

    def _endPath(self) -> None:
        pass


@dataclass(frozen=True)
class Piece:
    """Part of a figure's run, set at a share of the run's size, and raised if asked."""

    text: str
    size: float = 1.0
    raised: bool = False


# A glyph of a run: its name, pen position, share of the size and lift, in font units.
Placed = tuple[str, float, float, float]


def _layout(
    face: Face, pieces: Sequence[Piece], space: float | None
) -> tuple[list[Placed], Box]:
    """The glyphs of a run, kerned within each piece, and the ink box of the run."""
    rows: list[tuple[str, float, Piece]] = []
    pen = 0.0
    for piece in pieces:
        previous = None
        for char in piece.text:
            if char == " " and space is not None:
                pen += space * face.upem * piece.size
                previous = None
                continue
            name = face.glyph(char)
            if previous is not None:
                pen += face.kern(previous, name) * piece.size
            rows.append((name, pen, piece))
            pen += face.advance(name) * piece.size
            previous = name
    top = max(face.bounds(name)[3] for name, _, piece in rows if not piece.raised)
    placed: list[Placed] = []
    for name, x, piece in rows:
        lift = 0.0
        if piece.raised:
            own = max(face.bounds(other)[3] for other, _, p in rows if p is piece)
            lift = top - piece.size * own
        placed.append((name, x, piece.size, lift))
    ink = []
    for name, x, size, lift in placed:
        b = face.bounds(name)
        ink.append(
            (x + size * b[0], lift + size * b[1], x + size * b[2], lift + size * b[3])
        )
    box = (min(i[0] for i in ink), min(i[1] for i in ink))
    return placed, box + (max(i[2] for i in ink), max(i[3] for i in ink))


@dataclass
class Tint:
    """A flat tint laid over the paper, with the share of it at each point."""

    color: str
    opacity: float
    share: Callable[[float, float], float]


def _ramp(stops: Sequence[tuple[float, float]], x: float) -> float:
    """The opacity of a blend across x, between stops of position and opacity."""
    if x <= stops[0][0]:
        return stops[0][1]
    for (xa, va), (xb, vb) in zip(stops, stops[1:]):
        if x <= xb:
            return va if xb == xa else va + (vb - va) * (x - xa) / (xb - xa)
    return stops[-1][1]


def _inside(points: Sequence[Point], x: float, y: float) -> bool:
    """Whether a point lies inside a polygon."""
    inside = False
    for (ax, ay), (bx, by) in zip(points, list(points[1:]) + [points[0]]):
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            inside = not inside
    return inside


def _stroke(edge: tuple[str, float, float] | None) -> str:
    if not edge:
        return ""
    color, width, opacity = edge
    fade = f' stroke-opacity="{_o(opacity)}"' if opacity < 1 else ""
    return f' stroke="{color}" stroke-width="{_n(width)}"{fade}'


def _rect(box: Box, attrs: str) -> str:
    x0, y0, x1, y1 = (_tenths(v) for v in box)
    return (
        f'<rect x="{_num(x0)}" y="{_num(y0)}" width="{_num(x1 - x0)}"'
        f' height="{_num(y1 - y0)}"{attrs}/>'
    )


class Note:
    """One mockup, with its canvas, its layers and the tints behind its figures."""

    def __init__(self, code: str, ratio: float, tilt: int) -> None:
        self.code, self.tilt = code, tilt
        self.w = round(H * ratio)
        self.paper = "#ffffff"
        self.corner = 0.0
        self.defs: list[str] = []
        self.layers: dict[str, list[str]] = {layer: [] for layer in LAYERS}
        self.motifs: list[tuple[str, bool, Box | None]] = []
        self.tints: list[Tint] = []
        self.keepouts: list[Box] = []
        # A motif that gives way to the figures stops short of each figure's box, or of
        # its glyphs where the motif should show between them.
        self.clearing = "box"
        self.outlines: list[tuple[str, float]] = []
        self.report: list[str] = []
        self.contrasts: list[tuple[str, float]] = []
        self.rng = random.Random(_seed(code))
        self._ids = 0
        self._shapes: dict[tuple, tuple[str, float, float]] = {}
        self._clear = ""

    def x(self, share: float) -> float:
        return self.w * share / 100

    def y(self, share: float) -> float:
        return H * share / 100

    def box(self, x0: float, y0: float, x1: float, y1: float) -> Box:
        return self.x(x0), self.y(y0), self.x(x1), self.y(y1)

    def uniform(self, low: float, high: float) -> float:
        return low + (high - low) * self.rng.random()

    def new_id(self) -> str:
        self._ids += 1
        letter = "abcdefghijklmnopqrstuvwxyz"[(self._ids - 1) % 26]
        return letter + (str((self._ids - 1) // 26) if self._ids > 26 else "")

    def tint_at(self, x: float, y: float) -> str:
        color = self.paper
        for tint in self.tints:
            share = tint.share(x, y) * tint.opacity
            if share > 0:
                color = _mix(tint.color, color, share)
        return color

    def tint(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        color: str,
        opacity: float = 1.0,
        ramp: Sequence[tuple[float, float]] | None = None,
        edge: tuple[str, float, float] | None = None,
    ) -> None:
        """A tint over a box, flat or blended across x by stops of x and opacity."""
        fill = color
        if ramp:
            gid = self.new_id()
            start, end = ramp[0][0], ramp[-1][0]
            stops = "".join(
                f'<stop offset="{(x - start) / (end - start):.3f}" stop-color="{color}"'
                f' stop-opacity="{_o(v)}"/>'
                for x, v in ramp
            )
            self.defs.append(
                f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse"'
                f' x1="{_n(start)}" x2="{_n(end)}">{stops}</linearGradient>'
            )
            fill = f"url(#{gid})"
        fade = f' fill-opacity="{_o(opacity)}"' if opacity < 1 else ""
        self.layers["tint"].append(
            _rect((x0, y0, x1, y1), f' fill="{fill}"{fade}{_stroke(edge)}')
        )

        def share(px: float, py: float) -> float:
            if not (x0 <= px <= x1 and y0 <= py <= y1):
                return 0.0
            return _ramp(ramp, px) if ramp else 1.0

        self.tints.append(Tint(color, opacity, share))

    def disc(
        self, cx: float, cy: float, rx: float, ry: float, color: str, opacity=1.0
    ) -> None:
        fade = f' fill-opacity="{_o(opacity)}"' if opacity < 1 else ""
        self.layers["tint"].append(
            f'<ellipse cx="{_n(cx)}" cy="{_n(cy)}" rx="{_n(rx)}" ry="{_n(ry)}"'
            f' fill="{color}"{fade}/>'
        )

        def share(px: float, py: float) -> float:
            return 1.0 if ((px - cx) / rx) ** 2 + ((py - cy) / ry) ** 2 <= 1 else 0.0

        self.tints.append(Tint(color, opacity, share))

    def band(self, points: Sequence[Point], color: str, opacity: float = 1.0) -> None:
        path = PathData()
        _polyline(path, points, closed=True)
        self.layers["tint"].append(
            f'<path d="{path}" fill="{color}" fill-opacity="{_o(opacity)}"/>'
        )

        def share(px: float, py: float) -> float:
            return 1.0 if _inside(points, px, py) else 0.0

        self.tints.append(Tint(color, opacity, share))

    def hatch(
        self,
        box: Box,
        angles: float | tuple[float, ...],
        pitch: float,
        color: str,
        opacity: float,
        width: float = 0.4,
    ) -> None:
        """The note's one hairline texture, in one or more directions."""
        path = PathData()
        for angle in angles if isinstance(angles, tuple) else (angles,):
            _hatch(path, box, angle, pitch)
        self.layers["texture"].append(
            f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{_n(width)}"'
            f' stroke-opacity="{_o(opacity)}"/>'
        )

    def rule(self, a: Point, b: Point, color: str, width: float, opacity=1.0) -> None:
        path = PathData()
        path.move(*a)
        path.line(*b)
        self.layers["rule"].append(
            f'<path d="{path}"{_stroke((color, width, opacity))}/>'
        )

    def frame(self, inset: float, width: float, color: str, opacity: float) -> None:
        box = self.box(inset, inset, 100 - inset, 100 - inset)
        self.layers["edge"].append(
            _rect(box, f' fill="none"{_stroke((color, width, opacity))}')
        )

    def motif(self, svg: str, clear: bool = False, clip: Box | None = None) -> None:
        """A motif, clipped to a box and kept clear of the figures when asked."""
        self.motifs.append((svg, clear, clip))

    def figure(
        self,
        text: str | Sequence[Piece],
        face: tuple,
        box: Box,
        anchor: str,
        color: str | None = None,
        *,
        outline: tuple[str, float] | None = None,
        shadow: tuple[float, float, str] | None = None,
        space: float | None = None,
        height: float | None = None,
        turn: float = 0.0,
        avoid: Sequence[tuple[Point, Point]] = (),
    ) -> Box:
        """Set a figure as outlines, as large as its box allows, and return its ink box.

        The run is scaled to fit the width and height of its box and set against the
        corner or side that the anchor names. A figure whose box crosses lines that it
        must avoid is set smaller, against the same corner.
        """
        pieces = [Piece(text)] if isinstance(text, str) else list(text)
        label = "".join(piece.text for piece in pieces)
        family, weight, *rest = face
        size = rest[0] if rest else None
        hollow = outline is not None and color is None
        pad = (outline[1] if hollow else outline[1] / 2) if outline else 0.0
        dx, dy = (shadow[0], shadow[1]) if shadow else (0.0, 0.0)

        def fit(chosen: Face) -> tuple[list[Placed], Box, float]:
            placed, ink = _layout(chosen, pieces, space)
            iw, ih = ink[2] - ink[0], ink[3] - ink[1]
            if height is not None:
                return placed, ink, height / ih
            across = (box[2] - box[0] - 2 * pad - abs(dx)) / iw
            down = (box[3] - box[1] - 2 * pad - abs(dy)) / ih
            return placed, ink, min(across, down)

        if family == NEWS and size is None:
            # The optical size follows the size of the figure, as a browser sets it.
            probe = _face(family, weight, 18)
            size = min(72, max(6, round(fit(probe)[2] * probe.upem)))
        chosen = _face(family, weight, size)
        placed, ink, scale = fit(chosen)

        def corner(s: float) -> tuple[float, float, float, float]:
            iw, ih = (ink[2] - ink[0]) * s, (ink[3] - ink[1]) * s
            x0, y0, x1, y1 = box
            left = {
                "l": x0 + pad,
                "r": x1 - pad - max(dx, 0) - iw,
                "c": (x0 + x1 - iw) / 2,
            }
            top = {
                "t": y0 + pad,
                "b": y1 - pad - max(dy, 0) - ih,
                "m": (y0 + y1 - ih) / 2,
            }
            return left[anchor[0]], top[anchor[1]], iw, ih

        share = 1.0
        while avoid and share > 0.3:
            left, top, iw, ih = corner(scale * share)
            reach = _grow((left, top, left + iw, top + ih), pad + CLEARANCE)
            if not any(_hits(a, b, reach) for a, b in avoid):
                break
            share -= 0.01
        if share < 1:
            self.report.append(f"{label} at {share:.0%} of its box, clear of the motif")
        scale *= share
        left, top, iw, ih = corner(scale)
        cx, cy = left + iw / 2, top + ih / 2
        cos_t, sin_t = math.cos(math.radians(turn)), math.sin(math.radians(turn))

        def spin(px: float, py: float) -> Point:
            if not turn:
                return px, py
            rx, ry = px - cx, py - cy
            return cx + rx * cos_t - ry * sin_t, cy + rx * sin_t + ry * cos_t

        path, points = PathData(), []
        for name, x, piece_size, lift in placed:

            def place(
                gx: float, gy: float, x=x, piece_size=piece_size, lift=lift
            ) -> Point:
                px = left + scale * (x + piece_size * gx - ink[0])
                py = top + scale * (ink[3] - lift - piece_size * gy)
                return spin(px, py)

            chosen.glyphs[name].draw(_Outline(chosen.glyphs, path, place, points))
        corners = [spin(left, top), spin(left + iw, top + ih)]
        corners += [spin(left + iw, top), spin(left, top + ih)]
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        visible = (min(xs) - pad, min(ys) - pad, max(xs) + pad + max(dx, 0))
        visible += (max(ys) + pad + max(dy, 0),)
        self.keepouts.append(visible)

        # The ink of the figure reads at 4.5:1 against every tint behind its outline.
        ink_color = outline[0] if outline else color
        behind = {self.tint_at(px, py) for px, py in points}
        before = min(_contrast(ink_color, tint) for tint in behind)
        legible = ink_color
        while min(_contrast(legible, tint) for tint in behind) < CONTRAST:
            legible = _mix(legible, "#000000", 0.88)
        if legible != ink_color:
            self.report.append(
                f"{label} darkened from {ink_color} to {legible}"
                f" ({before:.2f}:1 before)"
            )
        after = min(_contrast(legible, tint) for tint in behind)
        self.contrasts.append((label, after))

        key = (tuple(pieces), family, weight, size, space, round(scale, 9), turn)
        if key in self._shapes:
            pid, ox, oy = self._shapes[key]
            at = (left - ox, top - oy)
        else:
            pid = self.new_id()
            self.defs.append(f'<path id="{pid}" d="{path}"/>')
            self._shapes[key] = (pid, left, top)
            at = (0.0, 0.0)

        def use(ox: float, oy: float) -> str:
            shift = (f' x="{_n(ox)}"' if _tenths(ox) else "") + (
                f' y="{_n(oy)}"' if _tenths(oy) else ""
            )
            return f'<use href="#{pid}"{shift}'

        self.outlines.append((use(*at), pad))
        if hollow:
            # Only the outer half of a doubled stroke shows, so the outline follows the
            # union of the glyphs' contours and never their overlaps.
            mid = self.new_id()
            self.defs.append(
                f'<mask id="{mid}" maskUnits="userSpaceOnUse" x="0" y="0"'
                f' width="{self.w}" height="{H}"><rect width="{self.w}" height="{H}"'
                f' fill="#fff"/>{use(*at)}/></mask>'
            )
            self.layers["figure"].append(
                f'{use(*at)} fill="none" stroke="{legible}"'
                f' stroke-width="{_n(2 * outline[1])}" stroke-linejoin="round"'
                f' mask="url(#{mid})"/>'
            )
            return visible
        if shadow:
            self.layers["figure"].append(
                f'{use(at[0] + dx, at[1] + dy)} fill="{shadow[2]}"/>'
            )
        if outline:
            self.layers["figure"].append(
                f'{use(*at)} fill="{color}" stroke="{legible}"'
                f' stroke-width="{_n(outline[1])}" stroke-linejoin="round"/>'
            )
        else:
            self.layers["figure"].append(f'{use(*at)} fill="{legible}"/>')
        return visible

    def _clear_mask(self) -> str:
        """A mask that hides a motif within the clearance around every figure."""
        if not self._clear:
            self._clear = self.new_id()
            if self.clearing == "glyph":
                holes = "".join(
                    f'{use} stroke="#000" stroke-width="{_n(2 * (CLEARANCE + pad))}"'
                    ' stroke-linejoin="round"/>'
                    for use, pad in self.outlines
                )
            else:
                holes = "".join(
                    _rect(_grow(box, CLEARANCE), "") for box in self.keepouts
                )
            self.defs.append(
                f'<mask id="{self._clear}" maskUnits="userSpaceOnUse" x="0" y="0"'
                f' width="{self.w}" height="{H}"><rect width="{self.w}" height="{H}"'
                f' fill="#fff"/>{holes}</mask>'
            )
        return self._clear

    def render(self) -> str:
        body = [f'<rect width="{self.w}" height="{H}" fill="{self.paper}"/>']
        for layer in LAYERS:
            if layer != "motif":
                body.extend(self.layers[layer])
                continue
            for svg, clear, clip in self.motifs:
                if clear and self.keepouts:
                    svg = f'<g mask="url(#{self._clear_mask()})">{svg}</g>'
                if clip:
                    cid = self.new_id()
                    self.defs.append(
                        f'<clipPath id="{cid}">{_rect(clip, "")}</clipPath>'
                    )
                    svg = f'<g clip-path="url(#{cid})">{svg}</g>'
                body.append(svg)
        if self.corner:
            cid = self.new_id()
            self.defs.append(
                f'<clipPath id="{cid}"><rect width="{self.w}" height="{H}"'
                f' rx="{_n(self.corner)}"/></clipPath>'
            )
            body = [f'<g clip-path="url(#{cid})">', *body, "</g>"]
        defs = f"<defs>{''.join(self.defs)}</defs>\n" if self.defs else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {H}"'
            f' width="{self.w}" height="{H}">\n{defs}' + "\n".join(body) + "\n</svg>\n"
        )


def _usd(n: Note) -> None:
    field, wash, oval, ink = "#b7c5c8", "#e6d9c3", "#f1e8d8", "#3c3f3d"
    copper, quill = "#74502f", "#8c5f3c"
    n.paper = field
    # The wash and the hairlines stay inside the outer rule of the frame.
    n.tint(*n.box(62, 3, 97, 97), wash)
    n.hatch(n.box(6, 3, 60, 97), 0, 1.6, ink, 0.12)
    oval_at = (n.x(86), n.y(44), n.x(8), n.y(28))
    n.disc(*oval_at, oval)
    face = (NEWS, 700, 72)
    for box, anchor in (((7, 8, 19, 20), "lt"), ((81, 8, 93, 20), "rt")):
        n.figure("100", face, n.box(*box), anchor, ink)
    n.figure("100", face, n.box(7, 80, 19, 92), "lb", ink)
    # The big figure keeps to the wash, where its copper reads at 5.1:1. Over the field
    # at the left of its box it would read at 4.0:1.
    big = [Piece("$", 0.45, raised=True), Piece("100")]
    n.figure(big, face, n.box(62, 66, 92, 92), "rb", copper)
    # The rim of the oval stops short of the corner figure above it.
    cx, cy, rx, ry = (_n(v) for v in oval_at)
    n.motif(
        f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none"'
        f"{_stroke((ink, 0.4, 0.35))}/>",
        clear=True,
    )
    # A quill: a quadratic rachis, with two vanes of barbs that leave it at 38 degrees.
    p0, p1, p2 = (n.x(50), n.y(90)), (n.x(60), n.y(40)), (n.x(80), n.y(9))
    rachis, barbs = PathData(), PathData()
    rachis.move(*p0)
    rachis.quad(*p1, *p2)
    for step in range(57):
        t = 0.12 + 0.015 * step
        (bx, by), tangent = _quad_at(p0, p1, p2, t)
        length = n.y(13) * math.sin(math.pi * (t - 0.08) / 0.92) ** 0.6
        for angle, share in ((38, 1.0), (-38, 0.6)):
            ux, uy = _turn(tangent, angle)
            barbs.move(bx, by)
            barbs.line(bx + ux * length * share, by + uy * length * share)
    n.motif(
        f'<g fill="none" stroke="{quill}" opacity=".85">'
        f'<path d="{rachis}" stroke-width=".9"/>'
        f'<path d="{barbs}" stroke-width=".45"/></g>'
    )
    n.frame(3, 0.7, ink, 0.5)
    n.frame(5, 0.4, ink, 0.5)


def _gbp(n: Note) -> None:
    paper, field, red, ink = "#f8f6f3", "#e2c3c7", "#c96b75", "#5c3446"
    n.paper, n.corner = paper, n.y(4)
    n.tint(*n.box(29, 0, 100, 100), field)
    n.tint(*n.box(27, 0, 29, 100), red)
    n.hatch(n.box(29, 0, 100, 100), 60, 2.2, red, 0.18)
    n.rule((n.x(27), 0), (n.x(27), H), ink, 0.5)
    n.figure("50", (NEWS, 400, 72), n.box(72, 7, 96, 40), "rt", ink)
    n.figure("£50", (NEWS, 600, 36), n.box(5, 80, 21, 92), "lb", ink)
    # Three rotor drums on one shaft, each with its index at a different turn.
    r = n.y(19)
    bold, fine, solid = PathData(), PathData(), PathData()
    centres = [(n.x(43), n.y(66)), (n.x(61), n.y(66)), (n.x(79), n.y(66))]
    for (cx, cy), index in zip(centres, (0, 137.5, 275)):
        _circle(bold, cx, cy, r)
        _circle(fine, cx, cy, 0.84 * r)
        _circle(bold, cx, cy, 0.40 * r)
        _circle(solid, cx, cy, 0.12 * r, closed=False)
        for i in range(26):
            a = 2 * math.pi * i / 26
            inner = 0.80 if i % 5 == 0 else 0.86
            fine.move(cx + inner * r * math.cos(a), cy + inner * r * math.sin(a))
            fine.line(cx + 0.98 * r * math.cos(a), cy + 0.98 * r * math.sin(a))
        ux, uy = math.cos(math.radians(index)), math.sin(math.radians(index))
        base, tip, half = 0.78 * r, 0.62 * r, 0.07 * r
        solid.move(cx + ux * base - uy * half, cy + uy * base + ux * half)
        solid.line(cx + ux * base + uy * half, cy + uy * base - ux * half)
        solid.line(cx + ux * tip, cy + uy * tip)
        solid.close()
    fine.move(*centres[0])
    fine.line(*centres[-1])
    n.motif(
        f'<g opacity=".85">'
        f'<path d="{bold}" fill="none" stroke="{ink}" stroke-width=".7"/>'
        f'<path d="{fine}" fill="none" stroke="{ink}" stroke-width=".4"/>'
        f'<path d="{solid}" fill="{ink}"/></g>'
    )


def _eur(n: Note) -> None:
    field, band, ink, light = "#bdb3d3", "#6a5294", "#4b2f63", "#ece7ee"
    n.paper = field
    n.tint(*n.box(0, 0, 100, 14), band)
    n.rule((n.x(36), n.y(88)), (n.w, n.y(88)), ink, 0.6)
    n.figure("500", (SANS, 800), n.box(6, 30, 46, 64), "lm", ink)
    n.figure("€", (SANS, 600), n.box(5, 2, 12, 12), "lm", light)
    # Two crossing fans of cable stays, with no bridge drawn, from the band to the base.
    stays = PathData()
    for anchor in (60, 86):
        for k in range(14):
            stays.move(n.x(anchor), n.y(14))
            stays.line(n.x(40 + k * 58 / 13), n.y(88))
    n.motif(
        f'<path d="{stays}" fill="none" stroke="{ink}" stroke-width=".45"'
        f' stroke-opacity=".65"/>'
    )


def _inr(n: Note) -> None:
    field, band, ink, accent = "#e7c3e2", "#c06a9a", "#6a1e4c", "#b856af"
    n.paper = field
    n.tint(*n.box(0, 84, 100, 100), band)
    n.hatch(n.box(0, 0, 100, 84), 30, 2, accent, 0.12)
    n.figure("₹2000", (SANS, 700), n.box(58, 7, 95, 29), "rt", ink)
    # Orbits raised step by step around one focus, the whole set turned by 10 degrees.
    fx, fy, near = n.x(30), n.y(58), n.y(10)
    rings = []
    for k in range(1, 6):
        far = n.x(14) + (k - 1) * n.x(9)
        a, b, cx = (near + far) / 2, math.sqrt(near * far), fx + (far - near) / 2
        dash = ' stroke-dasharray="3 2"' if k == 5 else ""
        rings.append(
            f'<ellipse cx="{_n(cx)}" cy="{_n(fy)}" rx="{_n(a)}" ry="{_n(b)}"{dash}/>'
        )
    craft = (cx + a * math.cos(2.3), fy + b * math.sin(2.3))
    rings.append(
        f'<circle cx="{_n(craft[0])}" cy="{_n(craft[1])}" r="1.4" fill="{ink}"'
        f' stroke="none"/>'
    )
    n.motif(
        f'<g transform="rotate(-10 {_n(fx)} {_n(fy)})" fill="none" stroke="{ink}"'
        f' stroke-width=".5">{"".join(rings)}</g><circle cx="{_n(fx)}" cy="{_n(fy)}"'
        f' r="{_n(n.y(7))}" fill="{band}" stroke="{ink}" stroke-width=".5"/>',
        clear=True,
    )


def _dkk(n: Note) -> None:
    paper, panel, ink, blue, red = "#ecf3f5", "#dce5e9", "#385368", "#0053a4", "#c8414b"
    n.paper = paper
    n.tint(*n.box(95.5, 0, 98.5, 100), blue)
    n.tint(*n.box(38, 12, 92, 82), panel, edge=(ink, 0.5, 1))
    n.rule((n.x(70), n.y(88)), (n.x(91), n.y(88)), red, 1)
    for level in (41, 44):
        n.rule((n.x(4), n.y(level)), (n.x(30), n.y(level)), blue, 0.6)
    n.figure("500", (SANS, 900), n.box(4, 8, 37, 35), "lt", blue)
    n.figure("kr.", (SANS, 600), n.box(4, 47, 12, 55), "lt", ink)
    # A tied arch in the panel: a parabolic rib, a deck, hangers, piers and water.
    mid, span, rise, deck = n.x(66), n.x(19), n.y(40), n.y(66)
    inner = rise - n.y(2.4)
    water, piers, road, rib, hangers = (PathData() for _ in range(5))
    for i in range(5):
        water.move(n.x(38), n.y(70 + 2.5 * i))
        water.line(n.x(92), n.y(70 + 2.5 * i))
    for side in (-1, 1):
        x = mid + side * span
        _rectangle(piers, (x - n.x(0.8), deck, x + n.x(0.8), n.y(82)))
    road.move(n.x(38), deck)
    road.line(n.x(92), deck)
    for height in (rise, inner):
        rib.move(mid - span, deck)
        rib.quad(mid, deck - 2 * height, mid + span, deck)
    for i in range(-5, 6):
        x = mid + span * i / 6
        hangers.move(x, deck - inner * (1 - (i / 6) ** 2))
        hangers.line(x, deck)
    n.motif(
        f'<path d="{water}" fill="none" stroke="{ink}" stroke-width=".4"'
        f' stroke-opacity=".4" stroke-dasharray="3 2"/>'
        f'<path d="{piers}" fill="{ink}" fill-opacity=".6"/>'
        f'<g fill="none" stroke="{ink}"><path d="{road}" stroke-width=".8"/>'
        f'<path d="{rib}" stroke-width=".6"/>'
        f'<path d="{hangers}" stroke-width=".35"/></g>'
    )


def _brl(n: Note) -> None:
    field, clear, ink = "#cfcdd6", "#eeedf1", "#5b6273"
    sepia, tone = "#8e7a74", "#66534d"
    n.paper, n.clearing = field, "glyph"
    n.hatch(n.box(0, 0, 46, 100), 90, 1.8, ink, 0.10)
    soft = ((n.x(46), 0), (n.x(47), 1), (n.x(56), 1), (n.x(57), 0))
    n.tint(*n.box(46, 0, 57, 100), clear, ramp=soft)
    n.figure("200", (SANS, 600), n.box(5, 8, 40, 40), "lt", tone)
    n.figure("R$200", (SANS, 500), n.box(76, 84, 95, 93), "rb", ink)
    # Cerrado grass: nine tufts of seven curved blades on one baseline. Each blade rises
    # to its height along its angle, and the control of its curve stands 55% of the way
    # up, moved sideways from the root by the droop, so that the blade bends out near
    # its tip.
    base = n.y(93)
    thin, bold, seeds = PathData(), PathData(), PathData()
    thin.move(n.x(58), base)
    thin.line(n.x(98), base)
    tips = []
    for j in range(9):
        root = n.x(60 + 4.4 * j) + n.x(n.uniform(-1, 1))
        blades = []
        for i in range(7):
            angle = math.radians(-90 + (i - 3) * 11 + n.uniform(-4, 4))
            blades.append((i, angle, n.y(n.uniform(20, 48))))
        tallest = {
            blade[0] for blade in sorted(blades, key=lambda blade: blade[2])[-3:]
        }
        for i, angle, tall in blades:
            tip = (root - tall * math.cos(angle) / math.sin(angle), base - tall)
            bend = (root + 0.25 * tall * (i - 3) / 3, base - 0.55 * tall)
            path = bold if i in tallest else thin
            path.move(root, base)
            path.quad(*bend, *tip)
            if i in tallest:
                along = math.degrees(math.atan2(tip[1] - bend[1], tip[0] - bend[0]))
                tips.append((tip, along))
    chosen = sorted(range(len(tips)), key=lambda _: n.rng.random())[:4]
    for index in sorted(chosen):
        (x, y), along = tips[index]
        _ellipse(seeds, x, y, 1.1, 0.5, along, closed=False)
    # The outer blades of the end tufts would lean into the band, which stays clear.
    n.motif(
        f'<path d="{thin}" fill="none" stroke="{sepia}" stroke-width=".55"/>'
        f'<path d="{bold}" fill="none" stroke="{ink}" stroke-width=".6"/>'
        f'<path d="{seeds}" fill="{ink}"/>',
        clear=True,
        clip=n.box(57, 0, 100, 100),
    )


def _twd(n: Note) -> None:
    paper, field, ink = "#fbf8fa", "#d9c1d6", "#5e3f66"
    accent, rules = "#875477", "#6d5488"
    n.paper = paper
    inside = n.box(0, 9.5, 100, 90.5)
    n.tint(*inside, field)
    n.hatch(inside, 15, 2, ink, 0.10)
    for level in (8, 9.5, 90.5, 92):
        n.rule((0, n.y(level)), (n.w, n.y(level)), rules, 0.5)
    n.figure("2000", (NEWS, 600, 36), n.box(60, 58, 94, 88), "rb", ink)
    n.figure("NT$", (NEWS, 500), n.box(5, 12, 15, 22), "lt", ink)
    # Contours of a peak: ten wavy closed curves that drift down and to the right.
    px, py = n.x(30), n.y(34)
    thin, index = PathData(), PathData()
    for k in range(1, 11):
        cx, cy = px + n.x(1.1) * k, py + n.y(2.2) * k
        ring = []
        for step in range(180):
            th = math.radians(2 * step)
            wave = 0.10 * math.sin(3 * th + 0.6) + 0.06 * math.sin(5 * th + 2.1)
            r = n.y(7) * k * (1 + wave + 0.03 * math.sin(8 * th + 0.4 * k))
            ring.append((cx + r * math.cos(th), cy + r * math.sin(th)))
        for run, closed in _runs(ring, inside[1] - 1, inside[3] + 1):
            _polyline(index if k in (5, 10) else thin, _simplify(run), closed)
    tall = n.y(2.4)
    peak = PathData()
    _polyline(
        peak,
        [
            (px, py - 2 * tall / 3),
            (px + tall / math.sqrt(3), py + tall / 3),
            (px - tall / math.sqrt(3), py + tall / 3),
        ],
        closed=True,
    )
    n.motif(
        f'<path d="{thin}" fill="none" stroke="{ink}" stroke-width=".45"/>'
        f'<path d="{index}" fill="none" stroke="{ink}" stroke-width=".9"/>'
        f'<path d="{peak}" fill="{accent}"/>',
        clear=True,
        clip=inside,
    )


def _krw(n: Note) -> None:
    field, moon, ring, ink, tone = "#e9c968", "#fbf3e2", "#cc8e47", "#4a3518", "#6e4419"
    n.paper = field
    n.hatch(n.box(0, 0, 100, 100), 120, 2.4, ring, 0.14)
    stem = [
        (n.x(a), n.y(b)) for a, b in ((6, 96), (20, 70), (30, 58), (44, 40), (58, 30))
    ]
    twigs = [[stem[2], (n.x(48), n.y(64))], [stem[3], (n.x(46), n.y(22))]]
    n.figure("50000", (SANS, 500), n.box(56, 6, 96, 28), "rt", tone)
    # The symbol keeps to the top of its box, where the foot of the branch is farthest.
    foot = list(zip(stem, stem[1:]))
    n.figure("₩", (SANS, 600), n.box(4, 80, 12, 92), "lt", ink, avoid=foot)
    # The moon, with two faint rings inside its rim.
    cx, cy, r = n.x(32), n.y(46), n.y(30)
    faint = PathData()
    _circle(faint, cx, cy, 0.85 * r)
    _circle(faint, cx, cy, 0.7 * r)
    # A plum branch that tapers from 1.1 to 0.5 pixels, with two twigs.
    wood = PathData()
    _polyline(wood, _taper(stem, 1.1, 0.5), closed=True)
    for twig in twigs:
        _polyline(wood, _taper(twig, 0.7, 0.4), closed=True)
    # Seven blossoms r = a cos 5θ along the branch and twigs, clear of the figures.
    rose_points = []
    for step in range(180):
        th = math.pi * step / 180
        rose_points.append(
            (10 * math.cos(5 * th) * math.cos(th), 10 * math.cos(5 * th) * math.sin(th))
        )
    rose = PathData()
    _polyline(rose, _simplify(rose_points + [rose_points[0]], 0.03), closed=True)
    rid = n.new_id()
    n.defs.append(f'<path id="{rid}" d="{rose}"/>')
    spots = [
        stem[1],
        stem[2],
        twigs[0][1],
        _along(*twigs[0], 0.5),
        stem[3],
        twigs[1][1],
    ]
    spots += [_along(stem[3], stem[4], t) for t in (0.8, 0.6)]
    spots += [_along(stem[0], stem[1], 0.6), _along(stem[1], stem[2], 0.5)]
    blossoms, centres = [], PathData()
    for x, y in spots:
        if len(blossoms) == 7:
            break
        a, spin = n.y(n.uniform(4.5, 6.5)), n.uniform(0, 72)
        if any(
            _meets((x - a, y - a, x + a, y + a), _grow(k, CLEARANCE))
            for k in n.keepouts
        ):
            continue
        s = a / 10
        blossoms.append(
            f'<use href="#{rid}" transform="translate({_n(x)} {_n(y)})'
            f' rotate({spin:.0f}) scale({s:.3f})" stroke-width="{0.4 / s:.3f}"/>'
        )
        _circle(centres, x, y, 0.8, closed=False)
    n.motif(
        f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r)}" fill="{moon}" stroke="{ring}"'
        f' stroke-width=".6"/><path d="{faint}" fill="none" stroke="{ring}"'
        f' stroke-width=".4" stroke-opacity=".45"/><path d="{wood}" fill="{ink}"/>'
        f'<g fill="#fff8ee" stroke="{ink}">{"".join(blossoms)}</g>'
        f'<path d="{centres}" fill="{ring}"/>'
    )


def _cny(n: Note) -> None:
    paper, field, red = "#f5e3df", "#e2a0a3", "#c9485c"
    ink, accent = "#7e1f2e", "#e3826c"
    n.paper = paper
    n.tint(*n.box(26, 0, 100, 100), field, ramp=((n.x(26), 0), (n.x(30), 1)))
    n.hatch(n.box(30, 0, 86, 100), (45, 135), 2.6, red, 0.10)
    n.rule((n.x(30), n.y(96)), (n.x(84), n.y(96)), accent, 0.8)
    # The figure stands in a column of three digits at the right edge, each 16% H tall.
    slot, gap = n.y(16), (n.y(54) - 3 * n.y(16)) / 2
    for i, digit in enumerate("100"):
        top = n.y(6) + i * (slot + gap)
        n.figure(
            digit,
            (NEWS, 700, 72),
            (n.x(88), top, n.x(97), top + slot),
            "cm",
            ink,
            height=slot,
        )
    n.figure("¥100", (NEWS, 600), n.box(4, 82, 22, 93), "lb", ink)
    # A colonnade: entablature, dentils between capitals, nine fluted columns, steps.
    lines = PathData()
    for level, widen in ((86, 0), (89.5, 1.5), (93, 3)):
        lines.move(n.x(30 - widen), n.y(level))
        lines.line(n.x(84 + widen), n.y(level))
    _rectangle(lines, n.box(29, 22, 85, 30))
    capitals = [(31 + 6 * i, 35 + 6 * i) for i in range(9)]
    for i in range(28):
        left = 29.5 + 2 * i
        if left + 1 <= 85 and not any(a < left + 1 and left < b for a, b in capitals):
            _rectangle(lines, n.box(left, 30, left + 1, 32))
    for a, b in capitals:
        centre = (a + b) / 2
        _rectangle(lines, n.box(a, 30, b, 32))
        _rectangle(lines, n.box(a, 84, b, 86))
        _rectangle(lines, n.box(centre - 1.4, 32, centre + 1.4, 84))
        for third in (-1, 1):
            lines.move(n.x(centre + third * 2.8 / 6), n.y(32))
            lines.line(n.x(centre + third * 2.8 / 6), n.y(84))
    n.motif(
        f'<path d="{lines}" fill="none" stroke="{ink}" stroke-width=".5"'
        f' stroke-opacity=".8"/>'
    )


def _jpy(n: Note) -> None:
    paper, wash, ink, green = "#eee2c6", "#d6d9c6", "#4f4434", "#4f5a49"
    brick, stretcher, header = "#8e6446", "#d9b48e", "#b98a64"
    n.paper = paper
    n.tint(*n.box(0, 0, 42, 100), wash, opacity=0.6)
    n.figure("10000", (SANS, 500), n.box(6, 34, 54, 64), "lm", ink)
    n.figure("¥", (SANS, 500), n.box(6, 9, 12, 19), "lt", green)
    n.figure("10000", (SANS, 500), n.box(78, 84, 95, 93), "rb", green)
    # Flemish bond: each course alternates stretcher and header, and every other course
    # moves by half a period so that its headers centre on the stretchers around them.
    zone = n.box(54, 10, 96, 90)
    course, joint = n.y(4.4), 0.5
    head = 1.1 * course
    stretch = 2 * head + joint
    period, tall = stretch + head + 2 * joint, course - joint
    sid, hid, gid, mid = n.new_id(), n.new_id(), n.new_id(), n.new_id()
    fade = _rect(zone, f' fill="url(#{gid})"')
    n.defs.append(
        f'<rect id="{sid}" width="{_n(stretch)}" height="{_n(tall)}" rx=".3"/>'
        f'<rect id="{hid}" width="{_n(head)}" height="{_n(tall)}" rx=".3"/>'
        f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{_n(n.x(54))}"'
        f' x2="{_n(n.x(62))}"><stop offset="0" stop-color="#000"/>'
        f'<stop offset="1" stop-color="#fff"/></linearGradient>'
        f'<mask id="{mid}" maskUnits="userSpaceOnUse" x="0" y="0" width="{n.w}"'
        f' height="{H}">{fade}</mask>'
    )
    levels = (0.25, 0.30, 0.35, 0.40, 0.45)
    groups: dict[tuple[str, float], list[str]] = {}
    row = 0
    # A course that the edge of the zone would cut below half its height is left out.
    while zone[3] - (zone[1] + row * course) >= tall / 2:
        y = zone[1] + row * course
        x = zone[0] - period + (period / 2 if row % 2 else 0)
        while x < zone[2]:
            for kind, width in ((sid, stretch), (hid, head)):
                level = levels[min(4, int(n.rng.random() * 5))]
                shape = (x, y, x + width, y + tall)
                seen = x + width > zone[0] and x < zone[2]
                if seen and not any(
                    _meets(shape, _grow(k, CLEARANCE)) for k in n.keepouts
                ):
                    groups.setdefault((kind, level), []).append(
                        f'<use href="#{kind}" x="{_n(x)}" y="{_n(y)}"/>'
                    )
                x += width + joint
        row += 1
    parts = []
    for (kind, level), uses in sorted(groups.items()):
        fill = stretcher if kind == sid else header
        parts.append(f'<g fill="{fill}" fill-opacity="{_o(level)}">{"".join(uses)}</g>')
    n.motif(
        f'<g mask="url(#{mid})" stroke="{brick}" stroke-width=".4">{"".join(parts)}</g>'
    )
    n.frame(3.5, 0.5, green, 0.55)


def _zar(n: Note) -> None:
    light, field, orange, ink = "#f6e1d2", "#e9a27a", "#d9773f", "#6b302b"
    n.paper = light
    n.tint(*n.box(46, 0, 100, 100), field, ramp=((n.x(46), 0), (n.x(52), 1)))
    n.figure("200", (SANS, 800), n.box(14, 60, 50, 94), "lb", outline=(ink, 1.1))
    n.figure("R200", (SANS, 600), n.box(76, 6, 95, 16), "rt", ink)
    # A jittered grid: in each cell a broken ring of blobs round a disc, or a spot.
    cell = n.y(13)
    x0, y0, x1, y1 = n.box(50, 4, 98, 96)
    cols, rows = int((x1 - x0) // cell), int((y1 - y0) // cell)
    ox, oy = x0 + (x1 - x0 - cols * cell) / 2, y0 + (y1 - y0 - rows * cell) / 2
    discs, blobs, spots = PathData(), PathData(), PathData()
    for row in range(rows):
        for col in range(cols):
            cx = ox + (col + 0.5 + n.uniform(-0.2, 0.2)) * cell
            cy = oy + (row + 0.5 + n.uniform(-0.2, 0.2)) * cell
            rosette = n.rng.random() < 0.8
            ring = n.y(4.2) * n.uniform(0.85, 1.15)
            count = 4 + min(2, int(n.rng.random() * 3))
            start = n.uniform(0, 2 * math.pi)
            dropped = min(count - 1, int(n.rng.random() * count))
            reach = ring + n.y(0.95) if rosette else n.y(0.9)
            cx = min(max(cx, x0 + reach), x1 - reach)
            cy = min(max(cy, y0 + reach), y1 - reach)
            area = (cx - reach, cy - reach, cx + reach, cy + reach)
            if any(_meets(area, _grow(k, CLEARANCE)) for k in n.keepouts):
                continue
            if not rosette:
                _circle(spots, cx, cy, n.y(0.9), closed=False)
                continue
            _circle(discs, cx, cy, 0.7 * ring, closed=False)
            for m in range(count):
                if m == dropped:
                    continue
                angle = start + 2 * math.pi * m / count
                bx, by = cx + ring * math.cos(angle), cy + ring * math.sin(angle)
                turn = math.degrees(angle) + 90
                _ellipse(blobs, bx, by, n.y(0.95), n.y(0.6), turn, closed=False)
    n.motif(
        f'<path d="{discs}" fill="{orange}" fill-opacity=".35"/>'
        f'<path d="{blobs}" fill="{ink}" fill-opacity=".85"/>'
        f'<path d="{spots}" fill="{ink}"/>'
    )


def _ghs(n: Note) -> None:
    field, salmon, lavender = "#f0d2cb", "#e7b3a9", "#b9a7cf"
    ink, red = "#8a4345", "#a3242e"
    n.paper = field
    n.band([(0, n.y(66)), (n.w, n.y(18)), (n.w, n.y(36)), (0, n.y(84))], lavender, 0.55)
    cx, cy, big = n.x(27), n.y(48), n.y(36)
    n.disc(cx, cy, n.y(40), n.y(40), salmon, opacity=0.6)
    # Ten pentagrams, each smaller and turned 3 degrees further than the last.
    stars = []
    for k in range(10):
        radius, turn = big * (1 - 0.085 * k), math.radians(-90 + 3 * k)
        corners = [
            (
                cx + radius * math.cos(turn + 2 * math.pi * m / 5),
                cy + radius * math.sin(turn + 2 * math.pi * m / 5),
            )
            for m in range(5)
        ]
        stars.append([corners[m] for m in (0, 2, 4, 1, 3)])
    edges = [(star[i], star[(i + 1) % 5]) for star in stars for i in range(5)]
    n.figure(
        "GH¢200",
        (NEWS, 700, 36),
        n.box(4, 5, 36, 19),
        "lt",
        outline=(red, 0.6),
        avoid=edges,
    )
    n.figure("GH¢", (SANS, 900), n.box(62, 56, 74, 64), "lb", red)
    n.figure("200", (SANS, 900), n.box(64, 66, 96, 92), "lb", red)
    outer, inner = PathData(), PathData()
    for k, star in enumerate(stars):
        _polyline(outer if k == 0 else inner, star, closed=True)
    n.motif(
        f'<path d="{outer}" fill="none" stroke="{ink}" stroke-width=".8"/>'
        f'<path d="{inner}" fill="none" stroke="{ink}" stroke-width=".45"/>'
    )


def _sgd(n: Note) -> None:
    clear, field, ink = "#ece8ee", "#cdbfd6", "#46335e"
    wine, shadow = "#74384f", "#c0506a"
    n.paper = clear
    n.tint(*n.box(20, 0, 100, 100), field, ramp=((n.x(20), 0), (n.x(24), 1)))
    n.hatch(n.box(24, 84, 100, 96), 0, 1.2, ink, 0.22)
    n.figure(
        "1000",
        (NEWS, 700, 72),
        n.box(24, 32, 58, 62),
        "lm",
        clear,
        outline=(ink, 0.8),
        shadow=(1.4, 1.4, shadow),
    )
    n.figure("S$1000", (NEWS, 600), n.box(76, 86, 96, 94), "rb", wine)
    # A cowrie: an egg-shaped outline, two inner outlines, and a toothed aperture.
    cx, cy, a, b = n.x(75), n.y(48), n.y(15), n.y(34)

    def shell(scale: float) -> list[Point]:
        points = []
        for step in range(180):
            t = math.radians(2 * step)
            x = cx + scale * a * math.cos(t) * (1 - 0.12 * math.sin(t))
            points.append((x, cy + scale * b * math.sin(t)))
        return _simplify(points + [points[0]])

    outer, inner, slit, teeth = PathData(), PathData(), PathData(), PathData()
    _polyline(outer, shell(1), closed=True)
    _polyline(inner, shell(0.86), closed=True)
    _polyline(inner, shell(0.72), closed=True)
    aperture = []
    for i in range(61):
        s = i / 60
        aperture.append(
            (cx + 0.08 * a * math.sin(math.pi * s), cy - 0.92 * b + 1.84 * b * s)
        )
    _polyline(slit, _simplify(aperture))
    for i in range(15):
        s = (i + 0.5) / 15
        x, y = cx + 0.08 * a * math.sin(math.pi * s), cy - 0.92 * b + 1.84 * b * s
        tx, ty = 0.08 * a * math.pi * math.cos(math.pi * s), 1.84 * b
        size = math.hypot(tx, ty)
        for side in (-1, 1):
            teeth.move(x, y)
            teeth.line(x - side * ty / size * 0.18 * a, y + side * tx / size * 0.18 * a)
    n.motif(
        f'<path d="{outer}" fill="#f2eaf0" fill-opacity=".7" stroke="{wine}"'
        f' stroke-width=".55"/><g fill="none" stroke="{wine}"><path d="{inner}"'
        f' stroke-width=".3"/><path d="{slit}" stroke-width=".55"/><path d="{teeth}"'
        f' stroke-width=".4"/></g>'
    )


def _aud(n: Note) -> None:
    lane, field, orange, ink = "#f1ece8", "#9dc4a1", "#d69874", "#3a3c39"
    gold, leaf = "#e2b54a", "#4f8a57"
    n.paper, n.corner = field, n.y(4)
    flanks = ((n.x(50), 0), (n.x(56), 1), (n.x(66), 1), (n.x(72), 0))
    n.tint(*n.box(50, 0, 72, 100), orange, ramp=flanks)
    n.tint(*n.box(56, 0, 66, 100), lane)
    n.figure("100", (SANS, 400), n.box(70, 60, 97, 92), "rb", ink)
    n.figure("$100", (SANS, 500), n.box(4, 6, 16, 15), "lt", ink)
    # Golden wattle: three curved stems with alternate flower heads and lens phyllodes.
    stems = (((8, 90), (22, 70), (24, 20)), ((20, 92), (30, 62), (44, 34)))
    stems += (((32, 94), (36, 78), (46, 70)),)
    wood, stalks, heads, dots, phyllodes = (PathData() for _ in range(5))
    for start, bend, end in stems:
        p0, p1, p2 = ((n.x(a), n.y(b)) for a, b in (start, bend, end))
        wood.move(*p0)
        wood.quad(*p1, *p2)
        for i, t in enumerate((0.26, 0.5, 0.74)):
            (bx, by), tangent = _quad_at(p0, p1, p2, t)
            ux, uy = _turn(tangent, 35 * (-1 if i % 2 else 1))
            tip = (bx + ux * n.y(16), by + uy * n.y(16))
            half = (bx + ux * n.y(8), by + uy * n.y(8))
            wide = n.y(2.4)
            phyllodes.move(bx, by)
            phyllodes.quad(half[0] - uy * wide, half[1] + ux * wide, *tip)
            phyllodes.quad(half[0] + uy * wide, half[1] - ux * wide, bx, by)
            phyllodes.close()
        for i in range(7):
            t = 0.2 + 0.12 * i
            (bx, by), tangent = _quad_at(p0, p1, p2, t)
            ux, uy = _turn(tangent, 50 * (1 if i % 2 == 0 else -1))
            end_x, end_y = bx + ux * n.y(5), by + uy * n.y(5)
            stalks.move(bx, by)
            stalks.line(end_x, end_y)
            radius = n.y(n.uniform(3.2, 4.6))
            hx, hy = end_x + ux * radius, end_y + uy * radius
            _circle(heads, hx, hy, radius)
            spin = n.uniform(0, 2 * math.pi / 5)
            for m in range(5):
                angle = spin + 2 * math.pi * m / 5
                dx, dy = math.cos(angle), math.sin(angle)
                _circle(
                    dots, hx + radius * dx / 2, hy + radius * dy / 2, 0.45, closed=False
                )
    n.motif(
        f'<path d="{wood}" fill="none" stroke="{leaf}" stroke-width=".6"/>'
        f'<path d="{phyllodes}" fill="{leaf}" fill-opacity=".7"/>'
        f'<path d="{stalks}" fill="none" stroke="{leaf}" stroke-width=".4"/>'
        f'<path d="{heads}" fill="{gold}" fill-opacity=".9" stroke="#b88a2a"'
        f' stroke-width=".35"/><path d="{dots}" fill="#f5d778"/>'
    )


def _nok(n: Note) -> None:
    field, band, ink = "#c6bbe3", "#6f5fae", "#394478"
    violet, light = "#886baf", "#f6eef8"
    n.paper = field
    n.tint(*n.box(66, 0, 78, 100), band)
    n.rule((n.x(80), 0), (n.x(80), H), ink, 0.4)
    n.figure("1000", (SANS, 600), n.box(4, 8, 39, 32), "lt", ink)
    n.figure("kr", (SANS, 600), n.box(30, 34, 38, 42), "rt", ink)
    n.figure(
        "1000",
        (SANS, 300),
        n.box(66, 0, 78, 100),
        "cm",
        light,
        height=0.6 * n.x(12),
        turn=-90,
    )
    # A Gerstner swell: trochoids whose crests sharpen as the lines go down.
    wave = n.x(22)
    top, thin, bold = PathData(), PathData(), PathData()
    for k in range(14):
        level, lift, phase = n.y(48) + n.y(3.6) * k, n.y(0.6) + n.y(0.45) * k, 0.35 * k

        def at(s: float) -> Point:
            angle = 2 * math.pi * s / wave + phase
            return s - lift * math.sin(angle), level - lift * math.cos(angle)

        def solve(target: float) -> float:
            low, high = target - lift - 1, target + lift + 1
            for _ in range(60):
                middle = (low + high) / 2
                low, high = (middle, high) if at(middle)[0] < target else (low, middle)
            return (low + high) / 2

        first, last = solve(0), solve(n.x(64))
        steps = math.ceil((last - first) / 0.5)
        points = [at(first + (last - first) * i / steps) for i in range(steps + 1)]
        _polyline(top if k < 3 else bold if k >= 10 else thin, _simplify(points))
    n.motif(
        f'<g fill="none"><path d="{top}" stroke="{violet}" stroke-width=".5"/>'
        f'<path d="{thin}" stroke="{ink}" stroke-width=".5"/>'
        f'<path d="{bold}" stroke="{ink}" stroke-width=".7"/></g>',
        clip=n.box(0, 46, 64, 98),
    )


def _ars(n: Note) -> None:
    green, celeste, ink, gold = "#e1e8cb", "#d3e3ec", "#3f5c86", "#b1a56d"
    n.paper = green
    n.tint(*n.box(40, 0, 100, 100), celeste, ramp=((n.x(40), 0), (n.x(46), 1)))
    n.rule((n.x(4), n.y(35)), (n.x(36), n.y(35)), gold, 0.8)
    # The BCRA groups the figure as 20 000, with a gap of a quarter em.
    n.figure("20 000", (SANS, 700), n.box(4, 8, 40, 28), "lt", ink, space=0.25)
    n.figure("$20 000", (SANS, 700), n.box(74, 86, 96, 94), "rb", ink, space=0.25)
    # Roof tiles: rows of half circles that bulge downward, every other row moved by r.
    r = n.y(5.5)
    zone = n.box(44, 12, 97, 90)
    paths: dict[tuple[float, float], PathData] = {}
    row = 0
    while n.y(12) + 1.05 * r * row <= zone[3]:
        y = n.y(12) + 1.05 * r * row
        width = 0.7 if row % 3 == 2 else 0.45
        col = 0
        while True:
            x = n.x(44) + 2 * r * col + (row % 2) * r
            if x - r > zone[2]:
                break
            opacity = (0.3, 0.55, 0.8)[col] if col < 3 else 1.0
            path = paths.setdefault((opacity, width), PathData())
            if col <= 3:
                path.move(x - r, y)
            path.arc(r, r, 0, 0, 0, x + r, y)
            col += 1
        row += 1
    parts = []
    for (opacity, width), path in sorted(paths.items()):
        fade = f' stroke-opacity="{_o(opacity)}"' if opacity < 1 else ""
        parts.append(f'<path d="{path}" stroke-width="{_n(width)}"{fade}/>')
    n.motif(
        f'<g fill="none" stroke="{ink}">{"".join(parts)}</g>', clear=True, clip=zone
    )


# Each currency's ratio of width to height, its slant in degrees and its drawing.
DESIGNS: dict[str, tuple[float, int, Callable[[Note], None]]] = {
    "USD": (2.35, -22, _usd),
    "GBP": (1.90, 22, _gbp),
    "EUR": (1.72, -22, _eur),
    "INR": (2.28, 22, _inr),
    "DKK": (2.15, -22, _dkk),
    "BRL": (2.18, -22, _brl),
    "TWD": (2.36, -22, _twd),
    "KRW": (1.95, 22, _krw),
    "CNY": (2.01, 22, _cny),
    "JPY": (2.11, -22, _jpy),
    "ZAR": (2.17, 22, _zar),
    "GHS": (1.92, -22, _ghs),
    "SGD": (2.05, -22, _sgd),
    "AUD": (2.43, -22, _aud),
    "NOK": (2.20, -22, _nok),
    "ARS": (2.38, -22, _ars),
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tilts = {}
    for code in NOTES:
        ratio, tilt, draw = DESIGNS[code]
        note = Note(code, ratio, tilt)
        draw(note)
        svg = note.render()
        (OUT / f"{code}.svg").write_text(svg, encoding="utf-8")
        tilts[code] = tilt
        weakest = min(value for _, value in note.contrasts)
        notes = "; ".join(note.report)
        print(
            f"{code} {note.w}x{H} {len(svg.encode()):,} bytes, figures at least"
            f" {weakest:.2f}:1" + (f"; {notes}" if notes else "")
        )
    TILTS.write_text(json.dumps(tilts, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(tilts)} mockups to {OUT} and their slants to {TILTS}")


if __name__ == "__main__":
    main()
