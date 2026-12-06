"""Section builder: combustor.

The combustor: casing, ceramic flame tube, 18 fuel nozzles on a copper manifold, two igniters.

One builder agent owns this file. It reads only its own section of parts.json and
never edits another section. Change numbers in parts.json, not here.
"""
import kit


def build(section, mats, parent_col):
    col, objs = kit.build_section(section, mats, parent_col)
    return objs
