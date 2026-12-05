"""Step 5: light the engine, add the flame, animate the test fire and render.

    blender -b -P blender/scene_render.py -- --mode still
    blender -b -P blender/scene_render.py -- --mode views            # front-quarter, side, top, rear (for the blind judges)
    blender -b -P blender/scene_render.py -- --mode film --seconds 22 # PNG frames + film.mp4 (needs ffmpeg)
    blender -b -P blender/scene_render.py -- --mode film --start 1 --end 66   # one slice, for one rented GPU box

Options: --blend out/engine.blend  --out renders  --engine cycles|eevee  --samples 128
         --res 1920x1080  --gpu (use the GPU in Cycles if Blender can find one)
The test-fire timeline (as a share of the film): fan spools up from the start,
nozzle opens 30-55 %, flame lights at 40 % and is full at 50 %.
"""
import argparse
import math
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bpy  # noqa: E402
import bmesh  # noqa: E402
import kit  # noqa: E402
from mathutils import Vector  # noqa: E402

VIEWS = {  # name: (camera position relative to engine centre, lens mm)
    "q_front": ((-4.2, -5.4, 2.2), 45),
    "side": ((0.0, -8.5, 0.25), 45),
    "top": ((0.0, -0.4, 8.5), 45),
    "rear": ((5.6, -4.4, 1.6), 45),
    "hero": ((-4.0, -5.6, 2.9), 40),
}


def args():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=str(kit.ROOT / "out" / "engine.blend"))
    ap.add_argument("--out", default=str(kit.ROOT / "renders"))
    ap.add_argument("--mode", choices=["still", "views", "film"], default="still")
    ap.add_argument("--engine", choices=["cycles", "eevee"], default="cycles")
    ap.add_argument("--samples", type=int, default=128)
    ap.add_argument("--res", default="1920x1080")
    ap.add_argument("--seconds", type=float, default=8.0)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--start", type=int, default=0, help="film: first frame to render (0 = whole film)")
    ap.add_argument("--end", type=int, default=0, help="film: last frame to render")
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--save-scene", default="", help="also save the lit scene to this .blend")
    return ap.parse_args(kit.script_args())


# ----------------------------------------------------------------------------- scene dressing
def engine_centre():
    has_twin = bpy.data.objects.get("ENGINE_RIGHT") is not None
    return Vector((2.3, 0.0, 0.0)), has_twin


def world():
    w = bpy.data.worlds.new("Studio")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    sky = nt.nodes.new("ShaderNodeTexGradient")
    coord = nt.nodes.new("ShaderNodeTexCoord")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.006, 0.008, 0.014, 1)
    ramp.color_ramp.elements[1].color = (0.05, 0.06, 0.085, 1)
    nt.links.new(coord.outputs["Generated"], sky.inputs["Vector"])
    nt.links.new(sky.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0


def area_light(name, loc, target, power, size, color):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = power
    data.size = size
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = loc
    direction = Vector(target) - Vector(loc)
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return obj


def floor(z):
    bpy.ops.mesh.primitive_plane_add(size=60, location=(2, 0, z))
    pl = bpy.context.active_object
    pl.name = "Floor"
    mat = bpy.data.materials.new("floor_concrete")
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.012, 0.013, 0.016, 1)
    b.inputs["Roughness"].default_value = 0.45
    pl.data.materials.append(mat)


def flame(exit_x, exit_r, centre_y_list):
    """Afterburner plume: a soft emissive cone with shock diamonds, lit by a point light."""
    mat = bpy.data.materials.new("flame")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "X"
    wave.inputs["Scale"].default_value = 3.2
    wave.inputs["Distortion"].default_value = 1.5
    ramp = nt.nodes.new("ShaderNodeValToRGB")  # white-blue core to orange tail
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.0, (0.75, 0.85, 1.0, 1)
    e[1].position, e[1].color = 1.0, (1.0, 0.25, 0.02, 1)
    mid = ramp.color_ramp.elements.new(0.35)
    mid.color = (1.0, 0.62, 0.18, 1)
    fade = nt.nodes.new("ShaderNodeMapRange")
    fade.inputs["From Min"].default_value = 0.0
    fade.inputs["From Max"].default_value = 1.0
    fade.inputs["To Min"].default_value = 1.0
    fade.inputs["To Max"].default_value = 0.0
    mult = nt.nodes.new("ShaderNodeMath")
    mult.operation = "MULTIPLY"
    em = nt.nodes.new("ShaderNodeEmission")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(coord.outputs["Generated"], wave.inputs["Vector"])
    nt.links.new(sep.outputs["X"], ramp.inputs["Fac"])
    nt.links.new(sep.outputs["X"], fade.inputs["Value"])
    nt.links.new(ramp.outputs["Color"], em.inputs["Color"])
    nt.links.new(fade.outputs["Result"], mult.inputs[0])
    soft = nt.nodes.new("ShaderNodeMapRange")  # shock diamonds as a gentle ripple, not stripes
    soft.inputs["To Min"].default_value = 0.6
    soft.inputs["To Max"].default_value = 1.0
    nt.links.new(wave.outputs["Fac"], soft.inputs["Value"])
    nt.links.new(soft.outputs["Result"], mult.inputs[1])
    edge = nt.nodes.new("ShaderNodeLayerWeight")  # soft edges: fade where the cone turns away from camera
    edge.inputs["Blend"].default_value = 0.35
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    nt.links.new(edge.outputs["Facing"], inv.inputs[1])
    mult2 = nt.nodes.new("ShaderNodeMath")
    mult2.operation = "MULTIPLY"
    nt.links.new(mult.outputs["Value"], mult2.inputs[0])
    nt.links.new(inv.outputs["Value"], mult2.inputs[1])
    nt.links.new(mult2.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(tr.outputs["BSDF"], mix.inputs[1])
    nt.links.new(em.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    strength = em.inputs["Strength"]

    flames = []
    for y in centre_y_list:
        bm = bmesh.new()
        kit.lathe(bm, [(exit_x, 0.0), (exit_x, exit_r), (exit_x + 0.6, exit_r * 0.8),
                       (exit_x + 1.8, exit_r * 0.35), (exit_x + 2.4, 0.0)], segs=48)
        me = bpy.data.meshes.new("flame")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat)
        for p in me.polygons:
            p.use_smooth = True
        ob = bpy.data.objects.new("Flame", me)
        ob.location.y = y
        ob.visible_shadow = False
        bpy.context.scene.collection.objects.link(ob)
        glow = bpy.data.lights.new("FlameGlow", "POINT")
        glow.color = (1.0, 0.45, 0.12)
        glow.shadow_soft_size = 0.4
        g = bpy.data.objects.new("FlameGlow", glow)
        g.location = (exit_x + 0.7, y, 0)
        bpy.context.scene.collection.objects.link(g)
        flames.append((ob, glow))
    return strength, flames


# ----------------------------------------------------------------------------- animation
def key(obj_or_socket, path, frame, value, idx=-1):
    if isinstance(path, str) and path.startswith('["'):
        obj_or_socket[path[2:-2]] = value
    else:
        setattr(obj_or_socket, path, value)
    obj_or_socket.keyframe_insert(path, frame=frame, index=idx) if idx >= 0 else obj_or_socket.keyframe_insert(path, frame=frame)


def animate(frames, flame_strength, flames):
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, frames
    rot = bpy.data.objects["ROTOR_CTRL"]
    noz = bpy.data.objects["NOZZLE_CTRL"]
    f = lambda share: max(1, int(round(frames * share)))
    # spool-up: slow turn, then fast (the motion blur and the eye read it as spin)
    key(rot, '["spin_deg"]', 1, 0.0)
    key(rot, '["spin_deg"]', f(0.4), 360.0 * 3)
    key(rot, '["spin_deg"]', frames, 360.0 * 3 + 360.0 * 0.6 * 24 * (frames - f(0.4)) / 24)
    key(noz, '["nozzle_open"]', 1, 0.0)
    key(noz, '["nozzle_open"]', f(0.30), 0.0)
    key(noz, '["nozzle_open"]', f(0.55), 1.0)
    flame_strength.default_value = 0.0
    flame_strength.keyframe_insert("default_value", frame=f(0.40))
    flame_strength.default_value = 14.0
    flame_strength.keyframe_insert("default_value", frame=f(0.50))
    flame_strength.keyframe_insert("default_value", frame=frames)
    for ob, glow in flames:
        glow.energy = 0.0
        glow.keyframe_insert("energy", frame=f(0.40))
        glow.energy = 900.0
        glow.keyframe_insert("energy", frame=f(0.50))
        # tiny flicker
        for fr in range(f(0.5), frames, 3):
            glow.energy = 900.0 * (0.85 + 0.3 * ((fr * 7919) % 13) / 13)
            glow.keyframe_insert("energy", frame=fr)


def camera(centre, view, has_twin):
    cam_data = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    target = bpy.data.objects.new("CamTarget", None)
    target.location = centre
    bpy.context.scene.collection.objects.link(target)
    c = cam.constraints.new("TRACK_TO")
    c.target = target
    c.track_axis = "TRACK_NEGATIVE_Z"
    c.up_axis = "UP_Y"
    set_view(cam, centre, view, has_twin)
    return cam


def set_view(cam, centre, view, has_twin):
    off, lens = VIEWS[view]
    scale = 1.45 if has_twin else 1.0
    cam.location = centre + Vector(off) * scale
    cam.data.lens = lens


def animate_camera(cam, centre, frames, has_twin):
    """Slow orbit round the engine for the test fire."""
    scale = 1.45 if has_twin else 1.0
    for fr, ang, h in [(1, -125, 1.2), (int(frames * 0.45), -95, 0.7), (frames, -40, 0.9)]:
        a = math.radians(ang)
        cam.location = centre + Vector((5.6 * math.cos(a) * -1, 5.6 * math.sin(a), h)) * scale
        cam.keyframe_insert("location", frame=fr)


def render_settings(a):
    sc = bpy.context.scene
    w, h = (int(v) for v in a.res.lower().split("x"))
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.fps = a.fps
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Punchy" if "AgX - Punchy" in [i.identifier for i in sc.view_settings.bl_rna.properties["look"].enum_items] else "None"
    if a.engine == "cycles":
        sc.render.engine = "CYCLES"
        sc.cycles.samples = a.samples
        sc.cycles.use_denoising = True
        sc.cycles.max_bounces = 8
        if a.gpu:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for backend in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
                try:
                    prefs.compute_device_type = backend
                    prefs.get_devices()
                    if any(d.type != "CPU" for d in prefs.devices):
                        for d in prefs.devices:
                            d.use = True
                        sc.cycles.device = "GPU"
                        print("Cycles GPU backend:", backend)
                        break
                except TypeError:
                    continue
    else:
        sc.render.engine = "BLENDER_EEVEE"
        sc.eevee.taa_render_samples = a.samples


def main():
    a = args()
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    centre, has_twin = engine_centre()
    if has_twin:
        sp = 2.6
        ys = [-sp / 2, sp / 2]
    else:
        ys = [0.0]
    world()
    floor(-0.95)
    key_l = area_light("Key", centre + Vector((-2.5, -4.0, 4.0)), centre, 2200, 4.0, (1.0, 0.96, 0.9))
    area_light("Rim", centre + Vector((3.5, 4.5, 2.5)), centre, 2600, 3.0, (0.7, 0.82, 1.0))
    area_light("Fill", centre + Vector((-5.0, 2.0, 0.5)), centre, 500, 6.0, (0.9, 0.95, 1.0))
    area_light("Top", centre + Vector((0, 0, 4.0)), centre, 350, 3.0, (1, 1, 1))
    strength, flames = flame(4.04, 0.27, ys)
    render_settings(a)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sc = bpy.context.scene
    frames = int(a.seconds * a.fps)
    animate(frames, strength, flames)

    if a.mode == "still":
        cam = camera(centre, "hero", has_twin)
        sc.frame_set(int(frames * 0.7))
        sc.render.filepath = str(out / ("hero_twin.png" if has_twin else "hero.png"))
        bpy.ops.render.render(write_still=True)
    elif a.mode == "views":
        cam = camera(centre, "q_front", has_twin)
        sc.frame_set(1)
        for v in ("q_front", "side", "top", "rear"):
            set_view(cam, centre, v, has_twin)
            sc.render.filepath = str(out / "views" / f"{v}.png")
            bpy.ops.render.render(write_still=True)
    else:
        cam = camera(centre, "q_front", has_twin)
        animate_camera(cam, centre, frames, has_twin)
        sc.render.use_motion_blur = True
        s, e = (a.start or 1), (a.end or frames)
        sc.frame_start, sc.frame_end = s, e
        sc.render.filepath = str(out / "film" / "frame_")
        bpy.ops.render.render(animation=True)
        if a.start == 0 and a.end == 0 and shutil.which("ffmpeg"):
            subprocess.run(["ffmpeg", "-y", "-framerate", str(a.fps), "-i", str(out / "film" / "frame_%04d.png"),
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(out / "film.mp4")], check=False)
    if a.save_scene:
        bpy.ops.wm.save_as_mainfile(filepath=a.save_scene)
    print("Rendered to", out)


if __name__ == "__main__":
    main()
