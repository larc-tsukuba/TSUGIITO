"""Draw the TSUGIITO logo in the style of the TSUMUGI logo.

Wordmark: Sitka (variable font, Banner Bold instance) converted to outlines, colour #241f31 as in TSUMUGI.
Mark: two genes as beads, the underexplored gene (orange #ff7800, the TSUMUGI bead colour) and the
known gene, each on its own grey thread (#9a9996); the two threads are spliced in the middle
(tsugi-ito, a joining thread). Outputs: image/tsugiito-logo-<variant>.svg (text as paths, no font needed).
Helper module for build_logo.py (wordmark outlines from a font file).
"""
import math
import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

HERE = Path(__file__).resolve().parent
NAVY, ORANGE, GREY, BLUE, WHITE = "#241f31", "#ff7800", "#9a9996", "#0072b2", "#ffffff"
VARIANTS = {  # name: (known-gene colour, underexplored bead drawn as ring)
    "navy": (NAVY, False),
    "blue": (BLUE, False),
    "ring": (BLUE, True),
}


def wordmark(font_path, text, x_center, baseline, cap_height, axes=None, tracking=0.0, max_width=172.0, custom=None):
    """Outlined wordmark. custom maps a letter index to an SVG fragment drawn in place of that glyph,
    in font units with y up (the fragment keeps the glyph's advance width)."""
    custom = custom or {}
    font = TTFont(font_path)
    if "fvar" in font and axes:
        names = {a.axisTag for a in font["fvar"].axes}
        font = instantiateVariableFont(font, {k: v for k, v in axes.items() if k in names})
    cmap, glyphs, hmtx = font.getBestCmap(), font.getGlyphSet(), font["hmtx"]
    cap = font["OS/2"].sCapHeight or 0.7 * font["head"].unitsPerEm
    scale = cap_height / cap
    names = [cmap[ord(c)] for c in text]
    width = sum(hmtx[n][0] for n in names) * scale + tracking * (len(names) - 1)
    if width > max_width:  # wide faces are scaled down so that the wordmark matches the mark below
        shrink = max_width / width
        scale, tracking, width = scale * shrink, tracking * shrink, max_width
        baseline -= (1 - shrink) * cap_height / 2
    x, parts, extra = x_center - width / 2, [], []
    for k, n in enumerate(names):
        if k in custom:
            extra.append(f'<g fill="{NAVY}" transform="matrix({scale:.6f} 0 0 {-scale:.6f} {x:.3f} {baseline:.3f})">{custom[k]}</g>')
        else:
            pen = SVGPathPen(glyphs)
            glyphs[n].draw(TransformPen(pen, (scale, 0, 0, -scale, x, baseline)))
            parts.append(pen.getCommands())
        x += hmtx[n][0] * scale + tracking
    return f'<path fill="{NAVY}" d="{" ".join(parts)}"/>' + "".join(extra), width


def wave(points):
    """Smooth path through points (Catmull-Rom to cubic Bezier)."""
    d = f"M{points[0][0]:.2f},{points[0][1]:.2f}"
    for i in range(len(points) - 1):
        p0 = points[max(i - 1, 0)]; p1 = points[i]; p2 = points[i + 1]; p3 = points[min(i + 2, len(points) - 1)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f" C{c1[0]:.2f},{c1[1]:.2f} {c2[0]:.2f},{c2[1]:.2f} {p2[0]:.2f},{p2[1]:.2f}"
    return d


def braid(x0, x1, yc, amp, half_periods, sign):
    n = 24 * half_periods
    return [(x0 + (x1 - x0) * k / n, yc + sign * amp * math.sin(math.pi * half_periods * k / n)) for k in range(n + 1)]


def mark(known, ring, cx=100, cy=67, width=126, line=3.4, bead=8.6, amp=6.5):
    left, right = cx - width / 2, cx + width / 2
    b0, b1, hp = cx - 17, cx + 17, 2                       # spliced section and number of half-twists
    strand_a = [(left, cy + 6), (left + 12, cy - 10), (left + 30, cy + 9), (b0, cy)] + braid(b0, b1, cy, amp, hp, 1)[1:]
    strand_b = [(right, cy - 5), (right - 12, cy + 10), (right - 30, cy - 9), (b1, cy)] + [(x, y) for x, y in reversed(braid(b0, b1, cy, amp, hp, -1))][1:]
    out = [f'<path d="{wave(strand_a)}" fill="none" stroke="{GREY}" stroke-width="{line}" stroke-linecap="round"/>',
           f'<path d="{wave(strand_b)}" fill="none" stroke="{GREY}" stroke-width="{line}" stroke-linecap="round"/>']
    # the one crossing inside the splice: strand B passes over strand A
    over = [(x, y) for x, y in braid(b0, b1, cy, amp, hp, -1) if abs(x - cx) <= 4.5]
    out.append(f'<path d="{wave(over)}" fill="none" stroke="{WHITE}" stroke-width="{line + 2.8}" stroke-linecap="butt"/>')
    out.append(f'<path d="{wave(over)}" fill="none" stroke="{GREY}" stroke-width="{line}" stroke-linecap="butt"/>')
    if ring:
        out.append(f'<circle cx="{left}" cy="{cy + 6}" r="{bead - 1.4}" fill="{WHITE}" stroke="{ORANGE}" stroke-width="2.8"/>')
    else:
        out.append(f'<circle cx="{left}" cy="{cy + 6}" r="{bead}" fill="{ORANGE}"/>')
    out.append(f'<circle cx="{right}" cy="{cy - 5}" r="{bead}" fill="{known}"/>')
    return "\n".join(out)


def main():
    font = sys.argv[1] if len(sys.argv) > 1 else "/mnt/c/Windows/Fonts/SitkaVF.ttf"
    text, _ = wordmark(font, "TSUGIITO", 100, 38, 27, {"opsz": 27.5, "wght": 700})
    for name, (known, ring) in VARIANTS.items():
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="180" viewBox="0 0 200 90">\n'
               f'<rect width="200" height="90" fill="{WHITE}"/>\n{text}\n{mark(known, ring)}\n</svg>\n')
        (HERE / f"tsugiito-logo-{name}.svg").write_text(svg)
        icon = (f'<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="34 34 132 64">\n'
                f'{mark(known, ring)}\n</svg>\n')
        (HERE / f"tsugiito-icon-{name}.svg").write_text(icon)
    print("wrote", ", ".join(f"tsugiito-logo-{n}.svg" for n in VARIANTS))


if __name__ == "__main__":
    main()
