"""Step 4 (numbers half): check the built model against parts.json.

    blender -b -P blender/assembly_check.py -- [--blend out/engine.blend] [--tol 0.004]

For every object it measures the real mesh, with the nozzle shut and fully open:
  * does it stay inside its section's envelope (length and radius)?
  * does it float (its box touches no other part's box)?
  * does its piece count match parts.json?
Writes out/assembly_report.json. Exit code 1 if anything fails.
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bpy  # noqa: E402
import kit  # noqa: E402
from mathutils import Vector  # noqa: E402


def measure(obj, root_inv):
    """x range and max radius of the object's mesh, in the engine's own frame."""
    m = root_inv @ obj.matrix_world
    xs, rmax = [], 0.0
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    for v in obj.data.vertices:
        p = m @ v.co
        xs.append(p.x)
        rmax = max(rmax, math.hypot(p.y, p.z))
        lo = Vector((min(lo.x, p.x), min(lo.y, p.y), min(lo.z, p.z)))
        hi = Vector((max(hi.x, p.x), max(hi.y, p.y), max(hi.z, p.z)))
    return min(xs), max(xs), rmax, lo, hi


def boxes_touch(a, b, tol):
    return all(a[0][i] - tol <= b[1][i] and b[0][i] - tol <= a[1][i] for i in range(3))


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=str(kit.ROOT / "out" / "engine.blend"))
    ap.add_argument("--parts", default=str(kit.PARTS_FILE))
    ap.add_argument("--tol", type=float, default=0.004)
    a = ap.parse_args(kit.script_args())
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    doc = kit.load_parts(a.parts)
    env = {s["id"]: s["envelope"] for s in doc["sections"]}
    expected = {f'{s["id"]}.{p["id"]}': kit_count(p) for s in doc["sections"] for p in s["parts"]}
    root = bpy.data.objects["ENGINE_ROOT"]
    nozzle = bpy.data.objects.get("NOZZLE_CTRL")
    objs = [o for o in bpy.data.objects if o.type == "MESH" and o.get("section") in env]

    problems = []
    for state in (0.0, 1.0):
        if nozzle:
            nozzle["nozzle_open"] = state
            nozzle.update_tag()  # a custom property change alone does not re-run the drivers
        bpy.context.view_layer.update()
        root_inv = root.matrix_world.inverted()
        boxes = {}
        for o in objs:
            dg = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
            x0, x1, r, lo, hi = measure(dg, root_inv)
            boxes[o.name] = (lo, hi)
            e = env[o["section"]]
            tag = "nozzle open" if state else "nozzle shut"
            if x0 < e["x_min"] - a.tol or x1 > e["x_max"] + a.tol:
                problems.append(f"{o.name} ({tag}): x {x0:.3f}-{x1:.3f} leaves {o['section']} {e['x_min']}-{e['x_max']}")
            if r > e["r_max"] + a.tol:
                problems.append(f"{o.name} ({tag}): radius {r:.3f} > {e['r_max']}")
        for name, b in boxes.items():
            if not any(boxes_touch(b, b2, a.tol) for n2, b2 in boxes.items() if n2 != name):
                problems.append(f"{name}: floats, touches nothing")

    got = {}
    for o in objs:
        key = f'{o["section"]}.{o["part_id"]}'
        got[key] = got.get(key, 0) + int(o.get("count", 1))
    for key, n in expected.items():
        if got.get(key, 0) != n:
            problems.append(f"{key}: parts.json says {n} pieces, model has {got.get(key, 0)}")

    tris = sum(len(p.vertices) - 2 for o in objs for p in o.data.polygons)
    report = {"objects": len(objs), "pieces": sum(got.values()), "triangles": tris, "problems": problems}
    out = Path(a.blend).parent / "assembly_report.json"
    out.write_text(json.dumps(report, indent=1))
    print(f"Assembly check: {len(objs)} objects, {sum(got.values())} pieces, {tris:,} triangles")
    if problems:
        print(f"{len(problems)} problem(s):")
        for p in problems:
            print("  - " + p)
        sys.exit(1)
    print("PASS: every object inside its envelope in both nozzle positions, nothing floats, counts match parts.json.")


def kit_count(p):
    if p["kind"] == "tube":
        return len(p["angles_deg"])
    return p.get("count", 1)


if __name__ == "__main__":
    main()
