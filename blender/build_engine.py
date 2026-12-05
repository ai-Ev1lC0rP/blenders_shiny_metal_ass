"""Step 3: build the engine in Blender from parts/parts.json, one section builder at a time.

Run headless with Blender:
    blender -b -P blender/build_engine.py -- [--twin] [--only fan,nozzle] [--out out/engine.blend]
or with the bpy module (pip install bpy):
    python blender/build_engine.py [--twin] ...

Writes the .blend file and out/build_report.json (pieces, objects, triangles per section).
"""
import argparse
import importlib
import json
import math
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "sections")]

import bpy  # noqa: E402  (bpy first: with the pip module it is what makes bmesh importable)
import bmesh  # noqa: E402
import kit  # noqa: E402


def tri_count(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons) if obj.type == "MESH" else 0


def add_rotor_controller(objs, root):
    """ROTOR_CTRL["spin_deg"] turns every part marked spins:true round the engine axis."""
    ctrl = bpy.data.objects.new("ROTOR_CTRL", None)
    ctrl.empty_display_type = "CIRCLE"
    ctrl.empty_display_size = 0.25
    ctrl.location = (-0.3, 0, 0)
    ctrl.rotation_euler = (0, math.radians(90), 0)
    ctrl["spin_deg"] = 0.0
    root.users_collection[0].objects.link(ctrl)
    ctrl.parent = root
    for o in objs:
        if not o.get("spins"):
            continue
        fc = o.driver_add("rotation_euler", 0)
        d = fc.driver
        d.type = "SCRIPTED"
        v = d.variables.new()
        v.name = "s"
        v.type = "SINGLE_PROP"
        v.targets[0].id = ctrl
        v.targets[0].data_path = '["spin_deg"]'
        # the turbine and fan share the low-pressure shaft here; all spin as one
        d.expression = "s * 0.0174533"
    return ctrl


def add_pylon(doc, mats, col, spacing):
    bm = bmesh.new()
    kit.box(bm, (2.5, 0.0, 0.61), (1.0, spacing + 0.1, 0.1))
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.012, segments=2, affect="EDGES", profile=0.5)
    part = {"id": "pylon", "material": "spine_paint", "kind": "box"}
    obj = kit.finish("airframe.pylon", bm, mats["spine_paint"], col, "airframe", part)
    return obj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parts", default=str(kit.PARTS_FILE))
    ap.add_argument("--out", default=str(kit.ROOT / "out" / "engine.blend"))
    ap.add_argument("--only", default="", help="comma list of section ids to build (default: all)")
    ap.add_argument("--twin", action="store_true", help="two engines side by side under a shared pylon")
    a = ap.parse_args(kit.script_args())

    t0 = time.time()
    doc = kit.load_parts(a.parts)
    kit.reset_scene()
    mats = kit.make_materials(doc)
    engine_col = kit.collection("ENGINE")
    root = bpy.data.objects.new("ENGINE_ROOT", None)
    engine_col.objects.link(root)

    only = {s for s in a.only.split(",") if s}
    report = {"sections": {}, "parts_file": a.parts}
    all_objs = []
    for section in doc["sections"]:
        sid = section["id"]
        if only and sid not in only:
            continue
        builder = importlib.import_module(sid) if (HERE / "sections" / f"{sid}.py").exists() else None
        if builder is None:
            col, objs = kit.build_section(section, mats, engine_col)
        else:
            objs = builder.build(section, mats, engine_col)
        spins = {p["id"] for p in section["parts"] if p.get("spins")}
        for o in objs:
            o["spins"] = o.get("part_id") in spins
            o.parent = root
        all_objs += objs
        report["sections"][sid] = {
            "label": section["label"],
            "objects": len(objs),
            "pieces": sum(int(o.get("count", 1)) for o in objs),
            "triangles": sum(tri_count(o) for o in objs),
        }
        print(f"  built {sid:<11} {len(objs):>3} objects  {report['sections'][sid]['triangles']:>8} tris")

    for o in bpy.data.objects:  # controllers made by section builders follow the engine too
        if o.type == "EMPTY" and o.name != "ENGINE_ROOT" and o.parent is None:
            o.parent = root
    add_rotor_controller(all_objs, root)

    if a.twin:
        spacing = doc["meta"]["twin"]["spacing_y"]
        root.location.y = -spacing / 2
        inst = bpy.data.objects.new("ENGINE_RIGHT", None)
        inst.instance_type = "COLLECTION"
        inst.instance_collection = engine_col
        inst.location.y = spacing
        air = kit.collection("AIRFRAME")
        air.objects.link(inst)
        add_pylon(doc, mats, air, spacing)
        report["twin"] = True

    totals = {k: sum(s[k] for s in report["sections"].values()) for k in ("objects", "pieces", "triangles")}
    report["engine_totals"] = totals
    report["seconds"] = round(time.time() - t0, 1)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out))
    (out.parent / "build_report.json").write_text(json.dumps(report, indent=1))
    print(f"Saved {out}  |  {totals['objects']} objects, {totals['pieces']} pieces, "
          f"{totals['triangles']:,} triangles per engine  |  {report['seconds']} s")


if __name__ == "__main__":
    main()
