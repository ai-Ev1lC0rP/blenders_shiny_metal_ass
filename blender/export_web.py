"""Step 6 (Blender half): cut the model for the browser and export it with a manifest.

    blender -b -P blender/export_web.py -- [--blend out/engine.blend] [--out web/assets]

Writes:
  engine_heavy.glb   every part, real materials, for desktops with a graphics card
  engine_light.glb   fasteners under 2 cm dropped, the rest decimated, for laptops
  manifest.json      sections, labels, piece and triangle counts, colours, explode order

Each section becomes two named nodes: <section> (still parts) and <section>__rotor
(parts that spin), so the page can colour, spin and pull apart by section.
Every vertex carries its part's colour (COLOR_0) for the page's "by part" view.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bpy  # noqa: E402
import bmesh  # noqa: E402
import kit  # noqa: E402

SECTION_COLOURS = {  # brand palette and its tints, used by the page's "by section" view
    "inlet": "#002269", "fan": "#768693", "compressor": "#a8a8aa", "combustor": "#d75f00",
    "turbine": "#79853c", "nozzle": "#3d5a99", "externals": "#c9a27a",
}
SMALL_PART_M = 0.02  # light build drops fasteners smaller than this


def baked_copy(obj, root_inv, rgb):
    """Mesh copy with drivers and transforms applied, in the engine frame, painted with the part colour."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev)
    me.transform(root_inv @ obj.matrix_world)
    attr = me.color_attributes.new("Color", "BYTE_COLOR", "CORNER")
    for d in attr.data:
        d.color = (rgb[0], rgb[1], rgb[2], 1.0)
    me.color_attributes.active_color = attr
    return me


def join_meshes(name, meshes, col):
    objs = []
    for me in meshes:
        o = bpy.data.objects.new(me.name, me)
        col.objects.link(o)
        objs.append(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    out = bpy.context.view_layer.objects.active
    out.name = name
    out.data.name = name
    return out


def tris(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


def build_set(doc, light, col):
    root = bpy.data.objects["ENGINE_ROOT"]
    root_inv = root.matrix_world.inverted()
    made = {}
    for s in doc["sections"]:
        sid = s["id"]
        groups = {"": [], "__rotor": []}
        for o in bpy.data.objects:
            if o.type != "MESH" or o.get("section") != sid:
                continue
            dims = o.dimensions
            if light and o.get("kind") == "bolt_ring":
                part = next(p for p in s["parts"] if p["id"] == o["part_id"])
                if part["size"] < SMALL_PART_M:
                    continue
            rgb = o.get("part_rgb", (0.7, 0.7, 0.7))
            groups["__rotor" if o.get("spins") else ""].append(baked_copy(o, root_inv, rgb))
        for suffix, meshes in groups.items():
            if not meshes:
                continue
            ob = join_meshes(sid + suffix, meshes, col)
            if light:
                mod = ob.modifiers.new("cut", "DECIMATE")
                mod.ratio = 0.45
                mod.use_collapse_triangulate = True
                bpy.context.view_layer.objects.active = ob
                bpy.ops.object.modifier_apply(modifier=mod.name)
            ob["section"] = sid
            ob["label"] = s["label"]
            ob["rotor"] = bool(suffix)
            made[ob.name] = ob
    return made


def export(path, objs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", use_selection=True, export_extras=True,
        export_vertex_color="ACTIVE", export_all_vertex_colors=False, export_apply=True,
        export_yup=True, export_animations=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=str(kit.ROOT / "out" / "engine.blend"))
    ap.add_argument("--parts", default=str(kit.PARTS_FILE))
    ap.add_argument("--out", default=str(kit.ROOT / "web" / "assets"))
    a = ap.parse_args(kit.script_args())
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    doc = kit.load_parts(a.parts)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    for name, prop in (("NOZZLE_CTRL", "nozzle_open"), ("ROTOR_CTRL", "spin_deg")):
        c = bpy.data.objects.get(name)
        if c:
            c[prop] = 0.0
            c.update_tag()
    bpy.context.view_layer.update()

    sizes = {}
    counts = {}
    for variant, light in (("heavy", False), ("light", True)):
        col = kit.collection(f"WEB_{variant}")
        made = build_set(doc, light, col)
        path = out / f"engine_{variant}.glb"
        export(path, list(made.values()))
        sizes[variant] = path.stat().st_size
        for n, o in made.items():
            counts.setdefault(o["section"], {}).setdefault(variant, 0)
            counts[o["section"]][variant] += tris(o)
        for o in list(made.values()):
            bpy.data.objects.remove(o)
        print(f"  {path.name}: {sum(c[variant] for c in counts.values()):,} triangles, {sizes[variant] / 1e6:.1f} MB")

    manifest = {
        "name": doc["meta"]["name"],
        "units": "metres; the glTF is Y-up, so the engine axis is +X and its top is +Y",
        "files": {"heavy": "engine_heavy.glb", "light": "engine_light.glb"},
        "bytes": sizes,
        "sections": [],
    }
    for i, s in enumerate(doc["sections"]):
        parts = [{"id": p["id"], "pieces": (len(p["angles_deg"]) if p["kind"] == "tube" else p.get("count", 1)),
                  "material": p["material"], "rgb": [round(c, 3) for c in kit.part_color(f'{s["id"]}.{p["id"]}')]}
                 for p in s["parts"]]
        manifest["sections"].append({
            "id": s["id"], "label": s["label"], "blurb": s.get("blurb", ""),
            "colour": SECTION_COLOURS.get(s["id"], "#a8a8aa"),
            "x_min": s["envelope"]["x_min"], "x_max": s["envelope"]["x_max"],
            "explode_order": i, "pieces": sum(p["pieces"] for p in parts),
            "triangles": counts.get(s["id"], {}), "parts": parts,
        })
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print("Wrote", out / "manifest.json")


if __name__ == "__main__":
    main()
