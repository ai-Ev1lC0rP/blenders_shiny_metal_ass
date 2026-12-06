"""Section builder: externals.

The externals: spine beam and posts, six bypass tubes, front and rear mounts.

One builder agent owns this file. It reads only its own section of parts.json and
never edits another section. Change numbers in parts.json, not here.
"""
import kit


def build(section, mats, parent_col):
    col, objs = kit.build_section(section, mats, parent_col)
    return objs
