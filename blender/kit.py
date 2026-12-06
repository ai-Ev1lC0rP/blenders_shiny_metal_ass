"""Shared building kit for every section builder.

Every builder turns entries of parts.json into Blender objects with this kit, so
the numbers in the file are the only thing that decides size and position.

Conventions (same as parts.json):
  * metres, engine axis is +X, inlet lip at x = 0
  * a point at radius r and angle a (degrees) sits at (x, r*cos a, r*sin a);
    a = 90 is the top of the engine
"""
import colorsys
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy  # import bpy before bmesh (needed when running the pip bpy module)
import bmesh
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parent.parent
PARTS_FILE = ROOT / "parts" / "parts.json"


# ----------------------------------------------------------------------------- args
def script_args():
    """Arguments after '--' when run by blender, or plain argv when run as a bpy module."""
    argv = sys.argv
    return argv[argv.index("--") + 1:] if "--" in argv else argv[1:]


def load_parts(path=None):
    return json.loads(Path(path or PARTS_FILE).read_text())


# ----------------------------------------------------------------------------- scene helpers
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    return scene


def collection(name, parent=None):
    col = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    parent = parent or bpy.context.scene.collection
    if col.name not in parent.children:
        parent.children.link(col)
    return col


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgb(h, linear=True):
    h = h.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [srgb_to_linear(c) for c in rgb] if linear else rgb


def part_color(key):
    """Stable, distinct colour for one part, used by the web page's 'by part' view."""
    d = hashlib.md5(key.encode()).digest()
    h = d[0] / 255
    s = 0.55 + d[1] / 255 * 0.35
    v = 0.75 + d[2] / 255 * 0.2
    return colorsys.hsv_to_rgb(h, s, v)


# ----------------------------------------------------------------------------- materials
def make_materials(doc):
    """One Principled material per entry, with a fine noise on roughness so metals read as worked metal."""
    mats = {}
    for name, m in doc["materials"].items():
        mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        r, g, b = hex_rgb(m["hex"])
        bsdf.inputs["Base Color"].default_value = (r, g, b, 1)
        bsdf.inputs["Metallic"].default_value = m["metallic"]
        bsdf.inputs["Roughness"].default_value = m["roughness"]
        if "Coat Weight" in bsdf.inputs and "paint" in name:
            bsdf.inputs["Coat Weight"].default_value = 0.6
            bsdf.inputs["Coat Roughness"].default_value = 0.08
        # brushed / worked variation on roughness
        tex = nt.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = 180.0
        tex.inputs["Detail"].default_value = 6.0
        ramp = nt.nodes.new("ShaderNodeMapRange")
        ramp.inputs["To Min"].default_value = max(0.0, m["roughness"] - 0.08)
        ramp.inputs["To Max"].default_value = min(1.0, m["roughness"] + 0.08)
        nt.links.new(tex.outputs["Fac"], ramp.inputs["Value"])
        nt.links.new(ramp.outputs["Result"], bsdf.inputs["Roughness"])
        mat.diffuse_color = (r, g, b, 1)
        mat.metallic = m["metallic"]
        mat.roughness = m["roughness"]
        mats[name] = mat
    return mats


# ----------------------------------------------------------------------------- geometry
def rot_x(angle_deg):
    """Rotation that carries the local +Z (the 'top', angle 90) to angle_deg round the X axis."""
    return Matrix.Rotation(math.radians(angle_deg - 90.0), 4, "X")


def segments_for(r, lo=48, hi=192):
    return max(lo, min(hi, int(r * 420)))


def lathe(bm, profile, arc_deg=360.0, gap_center_deg=90.0, segs=None):
    """Revolve a closed (x, r) profile round the X axis into bm.

    arc_deg < 360 leaves a window centred on gap_center_deg, with capped ends.
    """
    rmax = max(r for _, r in profile)
    full = arc_deg >= 360
    segs = segs or segments_for(rmax)
    if not full:
        segs = max(8, int(segs * arc_deg / 360))
    gap = 360 - arc_deg
    a0 = gap_center_deg + gap / 2
    steps = segs if full else segs + 1
    rings = []
    for i in range(steps):
        a = math.radians(a0 + (arc_deg * i / segs))
        ring = []
        for x, r in profile:
            ring.append(bm.verts.new((x, r * math.cos(a), r * math.sin(a))))
        rings.append(ring)
    n = len(profile)
    pairs = [(i, (i + 1) % steps) for i in range(steps)] if full else [(i, i + 1) for i in range(steps - 1)]
    for i, j in pairs:
        for k in range(n):
            k2 = (k + 1) % n
            v = [rings[i][k], rings[i][k2], rings[j][k2], rings[j][k]]
            if len({id(q) for q in v}) == 4:
                try:
                    bm.faces.new(v)
                except ValueError:
                    pass
    if not full:
        for ring in (rings[0], rings[-1]):
            try:
                bm.faces.new(ring)
            except ValueError:
                pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6)


def ring_profile(p):
    x0, x1 = p["x"], p["x"] + p["length"]
    ri0, ro0 = p["r_inner"], p["r_outer"]
    ri1, ro1 = p.get("r_inner_end", ri0), p.get("r_outer_end", ro0)
    return [(x0, ri0), (x0, ro0), (x1, ro1), (x1, ri1)]


def blade(bm, x_center, r_root, r_tip, chord, thick, twist_deg, stagger_deg, matrix, span_steps=6):
    """One cambered, twisted blade standing on the +Z axis, then moved by matrix."""
    # lens-shaped section (chord along X, thickness along Y)
    sec = [(-0.5, 0.0), (-0.3, 0.42), (0.05, 0.5), (0.5, 0.0), (0.05, -0.28), (-0.3, -0.3)]
    rings = []
    for i in range(span_steps + 1):
        t = i / span_steps
        r = r_root + (r_tip - r_root) * t
        ang = math.radians(stagger_deg + twist_deg * (t - 0.5))
        taper = 1.0 - 0.18 * t
        ring = []
        for u, v in sec:
            px, py = u * chord * taper, v * thick * (1.0 - 0.35 * t)
            rx = px * math.cos(ang) - py * math.sin(ang)
            ry = px * math.sin(ang) + py * math.cos(ang)
            ring.append(bm.verts.new(matrix @ Vector((x_center + rx, ry, r))))
        rings.append(ring)
    n = len(sec)
    for a, b in zip(rings, rings[1:]):
        for k in range(n):
            bm.faces.new([a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]])
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])


def axial_extent(chord, twist_deg, stagger_deg):
    """How long a twisted blade is along X, so builders can scale chord to fit 'length'."""
    worst = 0.0
    for t in (0.0, 0.5, 1.0):
        ang = math.radians(stagger_deg + twist_deg * (t - 0.5))
        worst = max(worst, abs(math.cos(ang)) * chord)
    return worst


def cylinder(bm, start, end, radius, verts=12):
    """Capped cylinder between two points."""
    start, end = Vector(start), Vector(end)
    axis = end - start
    length = axis.length
    rot = axis.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    m = Matrix.Translation((start + end) / 2) @ rot
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=verts,
                          radius1=radius, radius2=radius, depth=length, matrix=m)


def box(bm, center, size, matrix=Matrix()):
    m = matrix @ Matrix.Translation(center) @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)


def plate(bm, length, w0, w1, thick, curve_r, nu=5, nv=5):
    """Curved trapezoid plate in local space: hinge at origin, runs along +X, outer face +Z."""
    top, bot = [], []
    for i in range(nu):
        u = i / (nu - 1)
        x = length * u
        w = w0 + (w1 - w0) * u
        rt, rb = [], []
        for j in range(nv):
            v = j / (nv - 1) - 0.5
            y = v * w
            z = -(y * y) / (2 * curve_r)
            rt.append(bm.verts.new((x, y, z + thick / 2)))
            rb.append(bm.verts.new((x, y, z - thick / 2)))
        top.append(rt)
        bot.append(rb)
    for i in range(nu - 1):
        for j in range(nv - 1):
            bm.faces.new([top[i][j], top[i + 1][j], top[i + 1][j + 1], top[i][j + 1]])
            bm.faces.new([bot[i][j], bot[i][j + 1], bot[i + 1][j + 1], bot[i + 1][j]])
    for i in range(nu - 1):  # side walls
        bm.faces.new([top[i][0], bot[i][0], bot[i + 1][0], top[i + 1][0]])
        bm.faces.new([top[i][-1], top[i + 1][-1], bot[i + 1][-1], bot[i][-1]])
    for j in range(nv - 1):  # hinge end and tip end
        bm.faces.new([top[0][j], top[0][j + 1], bot[0][j + 1], bot[0][j]])
        bm.faces.new([top[-1][j], bot[-1][j], bot[-1][j + 1], top[-1][j + 1]])


def array_angles(p):
    count = p.get("count", 1)
    off = p.get("angle_offset_deg", 90.0 if count == 1 else 0.0)
    return [off + i * 360.0 / count for i in range(count)]


# ----------------------------------------------------------------------------- object output
def finish(name, bm, mat, col, section_id, part, smooth_angle=35.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    for poly in me.polygons:
        poly.use_smooth = True
    try:
        me.set_sharp_from_angle(angle=math.radians(smooth_angle))
    except AttributeError:
        pass
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    tag(obj, section_id, part)
    return obj


def tag(obj, section_id, part):
    obj["section"] = section_id
    obj["part_id"] = part["id"]
    obj["material_name"] = part["material"]
    obj["count"] = part.get("count", len(part.get("angles_deg", [])) or 1)
    obj["kind"] = part["kind"]
    obj["part_rgb"] = list(part_color(f"{section_id}.{part['id']}"))


# ----------------------------------------------------------------------------- the dispatcher
def build_part(part, section_id, col, mats):
    """Build one parts.json entry. Returns the list of objects made."""
    k = part["kind"]
    name = f"{section_id}.{part['id']}"
    mat = mats[part["material"]]
    bm = bmesh.new()

    if k == "ring":
        lathe(bm, ring_profile(part), part.get("arc_deg", 360), part.get("gap_center_deg", 90))
        return [finish(name, bm, mat, col, section_id, part)]

    if k == "lathe":
        prof = [tuple(pt) for pt in part["profile"]]
        lathe(bm, prof, part.get("arc_deg", 360), part.get("gap_center_deg", 90))
        return [finish(name, bm, mat, col, section_id, part)]

    if k == "blade_array":
        ext = axial_extent(part["chord"], part["twist_deg"], part["stagger_deg"])
        chord = part["chord"] * min(1.0, part["length"] / ext) if ext > 0 else part["chord"]
        xc = part["x"] + part["length"] / 2
        for a in array_angles(part):
            blade(bm, xc, part["r_root"], part["r_tip"], chord, part["thickness"],
                  part["twist_deg"], part["stagger_deg"], rot_x(a))
        return [finish(name, bm, mat, col, section_id, part, smooth_angle=60)]

    if k == "bolt_ring":
        for a in array_angles(part):
            m = rot_x(a)
            r = part["radius"]
            s = part["size"]
            cylinder(bm, m @ Vector((part["x"], 0, r)), m @ Vector((part["x"] + part["length"], 0, r)), s / 2, verts=6)
        return [finish(name, bm, mat, col, section_id, part, smooth_angle=20)]

    if k == "axial_rod":
        for a in array_angles(part):
            m = rot_x(a)
            r = part["radius"]
            cylinder(bm, m @ Vector((part["x"], 0, r)), m @ Vector((part["x"] + part["length"], 0, r)), part["size"] / 2, verts=16)
        return [finish(name, bm, mat, col, section_id, part)]

    if k == "radial_rod":
        for a in array_angles(part):
            m = rot_x(a)
            cylinder(bm, m @ Vector((part["x"], 0, part["r_inner"])), m @ Vector((part["x"], 0, part["r_outer"])), part["size"] / 2, verts=12)
        return [finish(name, bm, mat, col, section_id, part)]

    if k == "box":
        rc = (part["r_inner"] + part["r_outer"]) / 2
        h = part["r_outer"] - part["r_inner"]
        box(bm, (part["x"] + part["length"] / 2, 0, rc), (part["length"], part["width"], h), rot_x(part["angle_deg"]))
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(0.006, h / 6), segments=2, affect="EDGES", profile=0.5)
        return [finish(name, bm, mat, col, section_id, part, smooth_angle=40)]

    if k == "tube":
        bm.free()
        objs = []
        for i, a in enumerate(part["angles_deg"]):
            objs.append(tube(f"{name}_{i + 1}", part, a, mat, col, section_id))
        return objs

    if k == "petal_array":
        bm.free()
        return petals(name, part, mat, col, section_id)

    raise ValueError(f"{name}: unknown kind {k}")


def tube(name, part, angle, mat, col, section_id):
    m = rot_x(angle)
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = part["tube_radius"]
    cu.bevel_resolution = 3
    cu.use_fill_caps = True
    sp = cu.splines.new("NURBS")
    pts = part["path"]
    sp.points.add(len(pts) - 1)
    for p, (x, r) in zip(sp.points, pts):
        v = m @ Vector((x, 0, r))
        p.co = (v.x, v.y, v.z, 1.0)
    sp.order_u = 3
    sp.use_endpoint_u = True
    sp.resolution_u = 16
    tmp = bpy.data.objects.new(name + "_curve", cu)
    col.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp)
    bpy.data.curves.remove(cu)
    me.name = name
    me.materials.clear()
    me.materials.append(mat)
    for poly in me.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    tag(obj, section_id, part)
    obj["count"] = 1
    return obj


def petals(name, part, mat, col, section_id):
    """Each petal is its own object, hinged at its front edge so a controller can swing it."""
    L = part["length"]
    beta = math.degrees(math.atan((part["r_start"] - part["r_end"]) / L))
    objs = []
    for i, a in enumerate(array_angles(part)):
        bm = bmesh.new()
        plate(bm, L, part["width_start"], part["width_end"], part["thickness"], curve_r=part["r_start"])
        obj = finish(f"{name}_{i + 1:02d}", bm, mat, col, section_id, part)
        obj["count"] = 1
        obj.rotation_mode = "YXZ"  # tilt about the hinge (local Y) first, then roll into place round X
        ar = math.radians(a)
        obj.location = (part["x"], part["r_start"] * math.cos(ar), part["r_start"] * math.sin(ar))
        obj.rotation_euler = (math.radians(a - 90.0), math.radians(beta), 0.0)
        obj["closed_tilt_deg"] = beta
        obj["open_deg"] = part["open_deg"]
        objs.append(obj)
    return objs


def build_section(section, mats, parent_col):
    col = collection(f"SEC_{section['id']}", parent_col)
    made = []
    for part in section["parts"]:
        made += build_part(part, section["id"], col, mats)
    return col, made
