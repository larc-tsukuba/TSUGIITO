"""Mark for the TSUGIITO logo: a butterfly bow (cho-musubi), drawn like mizuhiki with one line per cord.

The orange cord (underexplored gene) forms the left loop and tail; the blue cord (known gene) forms the right loop
and tail; a bead at the end of each tail is the gene. The left/right order is layout only and carries no direction
(as in red-and-white mizuhiki, the darker colour sits on the right).
A butterfly bow can be untied and tied again as often as needed: it stands for discoveries that lead from one study
to the next.
"""

ORANGE, BLUE = "#ff7800", "#0072b2"
LEFT, RIGHT = ORANGE, BLUE
LOOP_L = [(97, 26), (86, 10), (62, 6), (57, 17), (53, 27), (74, 32), (96, 30)]   # M p0 C p1 p2 p3 C p4 p5 p6
TAIL_L = [(98, 32), (92, 40), (82, 47), (70, 53)]                                 # M p0 C p1 p2 p3


def _path(points, mirror=False):
    pts = [(200 - x if mirror else x, y) for x, y in points]
    d = f"M{pts[0][0]:g},{pts[0][1]:g}"
    for i in range(1, len(pts), 3):
        d += " C" + " ".join(f"{x:g},{y:g}" for x, y in pts[i:i + 3])
    return d


def mark(line=4.0, bead=5.0):
    """SVG fragment of the mark in a 200-wide box (x 53 to 147, y about 6 to 58 with beads)."""
    tail_end = TAIL_L[-1]
    s = (f'<g fill="none" stroke-linecap="round" stroke-linejoin="round" stroke-width="{line}">\n'
         f'<path stroke="{LEFT}" d="{_path(TAIL_L)}"/>\n<path stroke="{RIGHT}" d="{_path(TAIL_L, True)}"/>\n'
         f'<path stroke="{LEFT}" d="{_path(LOOP_L)}"/>\n<path stroke="{RIGHT}" d="{_path(LOOP_L, True)}"/>\n'
         # centre knot: a solid rounded block, orange half on the left and blue half on the right
         # (each half is its own shape, so neither colour shows at the edge of the other)
         f'<path d="M100,23 H96 A2,2 0 0 0 94,25 V32 A2,2 0 0 0 96,34 H100 Z" fill="{LEFT}" stroke="none"/>\n'
         f'<path d="M100,23 H104 A2,2 0 0 1 106,25 V32 A2,2 0 0 1 104,34 H100 Z" fill="{RIGHT}" stroke="none"/>\n</g>')
    if bead:
        s += (f'\n<circle cx="{tail_end[0]}" cy="{tail_end[1]}" r="{bead}" fill="{LEFT}"/>'
              f'\n<circle cx="{200 - tail_end[0]}" cy="{tail_end[1]}" r="{bead}" fill="{RIGHT}"/>')
    return s
