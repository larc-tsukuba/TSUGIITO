"""Mark for the TSUGIITO logo: two threads joined by a sheet bend (hitoe-tsugi), as in the photograph of the knot.
A bead at the standing end of each thread is the gene: orange, the underexplored gene; blue, the known gene.

The thread of the known gene (blue) forms the bight; the thread of the underexplored gene (orange) comes up through
the bight, goes round behind both legs and tucks under itself. Each thread is ONE path. Where a thread passes under,
its own stroke is interrupted (stroke-dasharray), so the crossing shows as a plain white gap and nothing is drawn on top.
The drawing is mirrored so that the orange thread is on the left.
"""
import math

ORANGE, BLUE = "#ff7800", "#0072b2"
KNOWN = [(22, 66), (34, 57), (48, 64), (62, 59), (76, 58), (86, 58), (94, 58), (100, 58), (105, 58), (110, 58),
         (112.59, 58.34), (115.0, 59.34), (117.07, 60.93), (118.66, 63.0), (119.66, 65.41), (120.0, 68.0),
         (119.66, 70.59), (118.66, 73.0), (117.07, 75.07), (115.0, 76.66), (112.59, 77.66), (110, 78),
         (105, 78), (100, 78), (94, 78), (86, 78), (76, 78), (68, 80)]
UNKNOWN = [(178, 70), (167, 80), (153, 72), (139, 71.5), (126, 72.5), (110, 71.5), (102, 66), (98, 58), (95, 52),
           (89, 47.5), (81, 47.5), (75.5, 53), (74.5, 68), (75.5, 83), (81, 88.5), (89, 88.5), (95, 84), (98, 76),
           (103, 69), (109, 65.2), (115, 63.8), (122, 63.4), (131, 62.8)]
# over/under of the orange thread at its crossings with the blue one, in order from its free end on the right
# (before mirroring): closed end of the bight, top leg, top leg, bottom leg, bottom leg, closed end (the tail)
PLAN = ["under", "over", "under", "under", "over", "under"]


def catmull(points, steps=16):
    out = []
    for i in range(len(points) - 1):
        p0 = points[max(i - 1, 0)]; p1 = points[i]; p2 = points[i + 1]; p3 = points[min(i + 2, len(points) - 1)]
        for s in range(steps):
            t = s / steps; t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * p1[k] + (-p0[k] + p2[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                                    + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3) for k in (0, 1)))
    out.append(points[-1])
    return out


def cumulative(pts):
    acc = [0.0]
    for a, b in zip(pts, pts[1:]):
        acc.append(acc[-1] + math.dist(a, b))
    return acc


def crossings(a, b, same=False):
    """(position on a, position on b, sine of the crossing angle), positions as fractional point indices."""
    hits = []
    for i in range(len(a) - 1):
        for j in range(i + 3 if same else 0, len(b) - 1):
            (x1, y1), (x2, y2), (x3, y3), (x4, y4) = a[i], a[i + 1], b[j], b[j + 1]
            d = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3)
            if abs(d) < 1e-12:
                continue
            t = ((x3 - x1) * (y4 - y3) - (y3 - y1) * (x4 - x3)) / d
            u = ((x3 - x1) * (y2 - y1) - (y3 - y1) * (x2 - x1)) / d
            if 0 <= t <= 1 and 0 <= u <= 1:
                sine = abs(d) / (math.dist(a[i], a[i + 1]) * math.dist(b[j], b[j + 1]))
                hits.append((i + t, j + u, sine))
    unique = []  # a crossing at a shared vertex is found on two segments; keep it once
    for h in sorted(hits):
        if not unique or abs(h[0] - unique[-1][0]) > 0.5:
            unique.append(h)
    return unique


def at(acc, pos):
    i = min(int(pos), len(acc) - 2)
    return acc[i] + (acc[i + 1] - acc[i]) * (pos - i)


def dashes(length, gaps):
    """stroke-dasharray drawing the whole path except the given (centre, width) gaps."""
    out, cursor = [], 0.0
    for centre, width in sorted(gaps):
        start, end = centre - width / 2, centre + width / 2
        out += [max(start - cursor, 0.01), width]
        cursor = end
    out += [max(length - cursor, 0.01), 0.01]
    return " ".join(f"{v:.3f}" for v in out)


def around(pts, pos, half):
    """Points of a polyline within `half` units of arc length of fractional index pos."""
    k = int(round(pos)); lo = hi = k; acc = 0.0
    while lo > 0 and acc < half:
        acc += math.dist(pts[lo], pts[lo - 1]); lo -= 1
    acc = 0.0
    while hi < len(pts) - 1 and acc < half:
        acc += math.dist(pts[hi], pts[hi + 1]); hi += 1
    return pts[lo:hi + 1]


def mark(line=3.6, clearance=0.8, mirror=True, uid="k", bead=7.0):
    fx = (lambda x: 200 - x) if mirror else (lambda x: x)
    a = [(fx(x), y) for x, y in catmull(KNOWN)]
    b = [(fx(x), y) for x, y in catmull(UNKNOWN)]
    hits = crossings(b, a)
    if len(hits) != len(PLAN):
        raise ValueError(f"expected {len(PLAN)} crossings of the two threads, found {len(hits)}")
    # where one thread passes under the other, a mask removes from it a band that follows the upper thread,
    # one thread-width plus a clearance on each side wide: the gap edges run parallel to the upper thread
    cut_a, cut_b = [], []
    for (pb, pa, _), how in zip(hits, PLAN):
        (cut_b if how == "under" else cut_a).append(around(a, pa, 7) if how == "under" else around(b, pb, 7))
    # the tuck: the later part of the orange thread passes under its earlier part; a mask cannot tell the two parts
    # of one path apart, so this one gap is a break in the stroke itself (stroke-dasharray)
    acc_b = cumulative(b)
    tuck = [(at(acc_b, late), (line + 2 * clearance) / max(sine, 0.35) + line) for early, late, sine in crossings(b, b, same=True)]  # + line: the round caps reach into the gap

    def poly(pts):
        return "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts)

    def mask(name, bands):
        return (f'<mask id="{uid}-{name}" maskUnits="userSpaceOnUse" x="0" y="0" width="200" height="110">'
                f'<rect x="0" y="0" width="200" height="110" fill="#fff"/>'
                + "".join(f'<path d="{poly(p)}" fill="none" stroke="#000" stroke-width="{line + 2 * clearance}" stroke-linecap="butt"/>' for p in bands)
                + '</mask>')

    dash = f' stroke-dasharray="{dashes(acc_b[-1], tuck)}" pathLength="{acc_b[-1]:.3f}"' if tuck else ""
    return (f'<defs>{mask("a", cut_a)}{mask("b", cut_b)}</defs>\n'
            f'<path d="{poly(a)}" fill="none" stroke="{BLUE}" stroke-width="{line}" stroke-linecap="round" stroke-linejoin="round" mask="url(#{uid}-a)"/>\n'
            f'<path d="{poly(b)}" fill="none" stroke="{ORANGE}" stroke-width="{line}" stroke-linecap="round" stroke-linejoin="round" mask="url(#{uid}-b)"{dash}/>'
            + (f'\n<circle cx="{b[0][0]:.2f}" cy="{b[0][1]:.2f}" r="{bead}" fill="{ORANGE}"/>'   # the genes, at the standing ends
               f'\n<circle cx="{a[0][0]:.2f}" cy="{a[0][1]:.2f}" r="{bead}" fill="{BLUE}"/>' if bead else ""))
