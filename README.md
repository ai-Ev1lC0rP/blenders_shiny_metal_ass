# blenders_shiny_metal_ass

An original jet engine, **SPINE-1**, built in Blender entirely from a file of numbers, rendered as a
test-fire film, and put live on a Three.js web page. Nobody modelled a part by hand.

It is a working, end-to-end version of the six-step workflow from Chase AI's video
*"The Secret Workflow That Makes Claude a 3D Genius"* (youtube.com/watch?v=H5YzNSF2j0U).

![SPINE-1 twin engines](web/assets/hero.jpg)

**Start here: [docs/BUILD_GUIDE.md](docs/BUILD_GUIDE.md)**, the full soup-to-nuts guide.

## Quick start

You need Blender 5.x on your PATH (or `pip install bpy` on Python 3.13), Python with Pillow, and ffmpeg.

    ./run_all.sh                                   # check, build, check, render, export (preview quality)
    python3 -m http.server 8000 --directory web    # then open http://localhost:8000

`QUALITY=final ./run_all.sh` renders full-HD stills and a 22-second film (use a GPU for that).

## What is where

| Path | What it is |
|---|---|
| `parts/parts.json` | The source of truth: 7 sections, 68 part entries, 870 pieces, every size in metres |
| `tools/check_parts.py` | Step 2 inspector: envelopes, clashes and attachments checked by arithmetic before building |
| `blender/kit.py` | Shared geometry kit: rings, revolved profiles, twisted blades, bolts, rods, bent tubes, petals |
| `blender/sections/` | One builder file per section, as in the video's team build |
| `blender/build_engine.py` | Step 3: builds one engine or the twin, rigs the rotors and the nozzle |
| `blender/assembly_check.py` | Step 4: measures the built model against the parts file |
| `tools/blind_sheet.py` | Step 4: A/B sheets for blind judge agents |
| `blender/scene_render.py` | Step 5: lights, flame, test-fire animation, stills, judge views and film |
| `blender/export_web.py` | Step 6: heavy and light GLB files plus a manifest for the page |
| `web/` | The page: film hero, live engine, colour modes, pull-apart, click-to-inspect |
| `prompts/` | The prompts for the gallery, parts file, inspector, lead, builders, blind judge and web port |

## Numbers

| | |
|---|---|
| Pieces per engine (every blade, bolt, petal) | 870 |
| Objects per engine | 107 |
| Triangles per engine | about 100,000 (web light version: about 44,000) |
| Problems the parts inspector caught before building | 9 |
| Parts modelled by hand | 0 |

SPINE-1 is an original design for learning the workflow, not a real engine.
Three.js (in `web/vendor/`) is MIT licensed.
