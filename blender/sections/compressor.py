"""Section builder: compressor.

The compressor: open-spine casing with stiffener rings, five rotor stages and four stator rows.

One builder agent owns this file. It reads only its own section of parts.json and
never edits another section. Change numbers in parts.json, not here.
"""
import kit


def build(section, mats, parent_col):
    col, objs = kit.build_section(section, mats, parent_col)
    return objs
