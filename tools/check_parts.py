"""Parts inspector: checks parts/parts.json by arithmetic only, before anything is built.

Step 2 of the workflow. It answers four questions for every part:
  1. Does it stay inside its section's envelope?
  2. Does it clash with any neighbour (overlap in length, radius and angle)?
  3. Does it actually touch the parts it says it attaches to (nothing floats)?
  4. Do the references in the file point at parts that exist?

Usage:  python tools/check_parts.py [parts/parts.json] [--tol 0.002] [--json report.json]
Exit code is 0 when the file is clean, 1 when there are problems.
"""
import argparse
import json
import math
import sys
from pathlib import Path

DEFAULT_PARTS = Path(__file__).resolve().parent.parent / "parts" / "parts.json"
FULL = None  # marker: part covers every angle
STATES = ("closed", "open")  # nozzle positions every check is run in


# ----------------------------------------------------------------- geometry model
def lerp(a, b, t):
    return a + (b - a) * t


def x_range(p):
    k = p["kind"]
    if k == "lathe":
        xs = [pt[0] for pt in p["profile"]]
        return min(xs), max(xs)
    if k == "tube":
        xs = [pt[0] for pt in p["path"]]
        return min(xs), max(xs)
    if k == "radial_rod":
        return p["x"] - p["size"] / 2, p["x"] + p["size"] / 2
    if k == "petal_array":
        return p["x"], p["x"] + p["length"]
    return p["x"], p["x"] + p["length"]


def lathe_band(profile, x):
    """Inner and outer radius where a vertical line at x cuts the closed profile."""
    hits = []
    n = len(profile)
    for i in range(n):
        (x0, r0), (x1, r1) = profile[i], profile[(i + 1) % n]
        if x0 == x1:
            if abs(x - x0) < 1e-9:
                hits += [r0, r1]
            continue
        lo, hi = min(x0, x1), max(x0, x1)
        if lo - 1e-9 <= x <= hi + 1e-9:
            hits.append(lerp(r0, r1, (x - x0) / (x1 - x0)))
    return (min(hits), max(hits)) if hits else None


def bands(p, x, state="closed"):
    """List of (r_lo, r_hi, angle_ranges) the part occupies at axial station x.

    angle_ranges is FULL (all angles) or a list of (a_lo, a_hi) in degrees.
    """
    k = p["kind"]
    x0, x1 = x_range(p)
    if x < x0 - 1e-9 or x > x1 + 1e-9:
        return []
    t = 0.0 if x1 == x0 else (x - x0) / (x1 - x0)
    if k == "ring":
        ri = lerp(p["r_inner"], p.get("r_inner_end", p["r_inner"]), t)
        ro = lerp(p["r_outer"], p.get("r_outer_end", p["r_outer"]), t)
        return [(ri, ro, arc_ranges(p))]
    if k == "lathe":
        b = lathe_band(p["profile"], x)
        return [(b[0], b[1], arc_ranges(p))] if b else []
    if k == "blade_array":
        return [(p["r_root"], p["r_tip"], FULL)]
    if k == "bolt_ring":
        return [(p["radius"] - p["size"] / 2, p["radius"] + p["size"] / 2, FULL)]
    if k == "axial_rod":
        return [(p["radius"] - p["size"] / 2, p["radius"] + p["size"] / 2, array_angles(p, p["radius"], p["size"]))]
    if k == "radial_rod":
        mid = (p["r_inner"] + p["r_outer"]) / 2
        return [(p["r_inner"], p["r_outer"], array_angles(p, mid, p["size"]))]
    if k == "box":
        mid = (p["r_inner"] + p["r_outer"]) / 2
        half = math.degrees(math.atan2(p["width"] / 2, mid))
        a = p["angle_deg"]
        return [(p["r_inner"], p["r_outer"], [(a - half, a + half)])]
    if k == "petal_array":
        r = lerp(p["r_start"], p["r_end"] if state == "closed" else p["r_end_open"], t)
        h = p["thickness"] / 2
        return [(r - h, r + h, FULL)]
    if k == "tube":
        path = p["path"]
        for (xa, ra), (xb, rb) in zip(path, path[1:]):
            if xa - 1e-9 <= x <= xb + 1e-9:
                r = ra if xb == xa else lerp(ra, rb, (x - xa) / (xb - xa))
                tr = p["tube_radius"]
                half = math.degrees(math.asin(min(1.0, tr / max(r, 1e-6))))
                return [(r - tr, r + tr, [(a - half, a + half) for a in p["angles_deg"]])]
        return []
    raise ValueError(f"unknown kind {k}")


def arc_ranges(p):
    arc = p.get("arc_deg", 360)
    if arc >= 360:
        return FULL
    gap = 360 - arc
    c = p.get("gap_center_deg", 90)
    start = c + gap / 2
    return [(start, start + arc)]


def array_angles(p, r, size):
    count = p.get("count", 1)
    if count >= 6:
        return FULL
    half = math.degrees(math.atan2(size / 2, r))
    off = p.get("angle_offset_deg", 0)
    return [(off + i * 360 / count - half, off + i * 360 / count + half) for i in range(count)]


def angles_meet(a, b, slack=0.0):
    if a is FULL or b is FULL:
        return True
    for lo1, hi1 in a:
        for lo2, hi2 in b:
            for shift in (-360, 0, 360):
                if lo1 - slack < hi2 + shift and lo2 + shift < hi1 + slack:
                    return True
    return False


def samples(lo, hi, n=11):
    if hi <= lo:
        return [lo]
    return [lerp(lo, hi, i / (n - 1)) for i in range(n)]


# ----------------------------------------------------------------- checks
def check(doc, tol):
    parts = {}
    problems, notes = [], []
    for s in doc["sections"]:
        for p in s["parts"]:
            key = f'{s["id"]}.{p["id"]}'
            if key in parts:
                problems.append(f"duplicate part id {key}")
            parts[key] = (s, p)
            if p["material"] not in doc["materials"]:
                problems.append(f"{key}: unknown material {p['material']}")

    # references
    for key, (s, p) in parts.items():
        for ref in p.get("attaches_to", []) + p.get("embeds_in", []):
            if ref not in parts:
                problems.append(f"{key}: refers to missing part {ref}")

    # envelopes
    for key, (s, p) in parts.items():
        env = s["envelope"]
        x0, x1 = x_range(p)
        if x0 < env["x_min"] - tol or x1 > env["x_max"] + tol:
            problems.append(f"{key}: x {x0:.3f}-{x1:.3f} leaves section {s['id']} ({env['x_min']}-{env['x_max']})")
        rmax = max((b[1] for st in STATES for x in samples(x0, x1) for b in bands(p, x, st)), default=0)
        if rmax > env["r_max"] + tol:
            problems.append(f"{key}: reaches r={rmax:.3f}, section {s['id']} allows {env['r_max']}")

    # clashes
    keys = list(parts)
    clashes = 0
    for i, ka in enumerate(keys):
        pa = parts[ka][1]
        ax0, ax1 = x_range(pa)
        for kb in keys[i + 1:]:
            pb = parts[kb][1]
            if kb in pa.get("embeds_in", []) or ka in pb.get("embeds_in", []):
                continue
            bx0, bx1 = x_range(pb)
            lo, hi = max(ax0, bx0), min(ax1, bx1)
            if hi - lo <= tol:
                continue
            worst = 0.0
            # moving parts are compared in the same state (nozzle shut, nozzle open)
            for st, x in ((st, x) for st in STATES for x in samples(lo + tol / 2, hi - tol / 2, 9)):
                for ra0, ra1, aa in bands(pa, x, st):
                    for rb0, rb1, ab in bands(pb, x, st):
                        ov = min(ra1, rb1) - max(ra0, rb0)
                        if ov > tol and angles_meet(aa, ab):
                            worst = max(worst, ov)
            if worst:
                clashes += 1
                problems.append(f"clash: {ka} and {kb} overlap by {worst * 1000:.1f} mm")

    # attachments (does it touch what it claims to touch?)
    for key, (s, p) in parts.items():
        for ref in p.get("attaches_to", []):
            if ref not in parts:
                continue
            q = parts[ref][1]
            if not touches(p, q, tol):
                problems.append(f"floating: {key} says it attaches to {ref} but they never touch")

    total = 0
    per_section = {}
    for s in doc["sections"]:
        n = sum(part_count(p) for p in s["parts"])
        per_section[s["id"]] = n
        total += n
    notes.append(f"{len(parts)} part entries, {total} physical pieces (every blade, bolt and petal counted)")
    return problems, notes, per_section, total


def part_count(p):
    if p["kind"] == "tube":
        return len(p["angles_deg"])
    return p.get("count", 1)


def touches(p, q, tol):
    px0, px1 = x_range(p)
    qx0, qx1 = x_range(q)
    lo, hi = max(px0, qx0), min(px1, qx1)
    if lo > hi + tol:
        return False
    if hi < lo:  # end to end within tolerance: compare at the shared face
        xs_p, xs_q = [px1 if px1 <= qx0 else px0], [qx0 if px1 <= qx0 else qx1]
        pairs = [(xs_p[0], xs_q[0])]
    else:
        xs = samples(lo, hi, 15)
        pairs = [(x, x) for x in xs]
    for st, (xp, xq) in ((st, pr) for st in STATES for pr in pairs):
        for ra0, ra1, aa in bands(p, xp, st):
            for rb0, rb1, ab in bands(q, xq, st):
                gap = max(rb0 - ra1, ra0 - rb1)
                if gap <= tol and angles_meet(aa, ab, slack=1.0):
                    return True
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("parts", nargs="?", default=str(DEFAULT_PARTS))
    ap.add_argument("--tol", type=float, default=0.002, help="metres of slack for touching / overlapping (default 2 mm)")
    ap.add_argument("--json", help="also write the report as JSON to this path")
    a = ap.parse_args()
    doc = json.loads(Path(a.parts).read_text())
    problems, notes, per_section, total = check(doc, a.tol)
    print(f"Parts inspector: {a.parts}")
    for s, n in per_section.items():
        print(f"  {s:<11} {n:>4} pieces")
    for n in notes:
        print("  " + n)
    if problems:
        print(f"\n{len(problems)} problem(s):")
        for pr in problems:
            print("  - " + pr)
    else:
        print("\nPASS: every part is inside its envelope, nothing clashes, nothing floats.")
    if a.json:
        Path(a.json).write_text(json.dumps({"problems": problems, "pieces": per_section, "total": total}, indent=1))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
