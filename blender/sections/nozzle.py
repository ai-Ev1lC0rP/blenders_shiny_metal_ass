"""Section builder: nozzle.

18 hinged petals and 18 seals, nine actuators with orange rods and linkages, and
the tail cone. Every petal and seal is driven by one controller, NOZZLE_CTRL,
whose custom property "nozzle_open" runs from 0 (shut) to 1 (fully open).

One builder agent owns this file. It reads only its own section of parts.json.
"""
import math

import bpy
import kit


def _drive(obj, index, expr, ctrl, prop):
    fc = obj.driver_add("rotation_euler" if index < 3 else "location", index % 3)
    drv = fc.driver
    drv.type = "SCRIPTED"
    var = drv.variables.new()
    var.name = "o"
    var.type = "SINGLE_PROP"
    var.targets[0].id = ctrl
    var.targets[0].data_path = f'["{prop}"]'
    drv.expression = expr


def build(section, mats, parent_col):
    col, objs = kit.build_section(section, mats, parent_col)

    ctrl = bpy.data.objects.new("NOZZLE_CTRL", None)
    ctrl.empty_display_type = "SINGLE_ARROW"
    ctrl.empty_display_size = 0.3
    ctrl.location = (section["envelope"]["x_max"] + 0.2, 0, 0)
    ctrl["nozzle_open"] = 0.0
    ui = ctrl.id_properties_ui("nozzle_open")
    ui.update(min=0.0, max=1.0, soft_min=0.0, soft_max=1.0, description="0 = shut, 1 = fully open")
    col.objects.link(ctrl)

    for obj in objs:
        pid = obj.get("part_id")
        if pid in ("petals", "seals"):
            b0 = math.radians(obj["closed_tilt_deg"])
            rng = math.radians(obj["open_deg"])
            _drive(obj, 1, f"{b0:.6f} - o * {rng:.6f}", ctrl, "nozzle_open")
        elif pid in ("actuator_rods", "linkages"):
            # rods push back as the petals open; the linkages ride with them
            _drive(obj, 3, "o * 0.03", ctrl, "nozzle_open")
    return objs
