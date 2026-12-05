# Build guide: from an idea to a jet engine on a web page

This guide follows the workflow in Chase AI's video *"The Secret Workflow That Makes Claude a 3D Genius"*
(YouTube, 15 min). In the video Claude builds a 252-part jet engine in Blender, renders a 22-second
test-fire film and puts the same engine live on a Three.js web page, without anyone modelling a part by hand.

This repository is a complete, working version of that workflow with our own original engine, **SPINE-1**,
an open-spine turbofan. Every step below has a file or script in this repo that does it, and every script
has been run end to end.

| Step | What happens | In this repo |
|---|---|---|
| 0 | Install the tools | this page |
| 1 | Inspiration and a gallery of concepts | `prompts/01_gallery.md` |
| 2 | Flat views and a parts file of real numbers, checked by arithmetic | `parts/parts.json`, `tools/check_parts.py` |
| 3 | A team builds it in Blender, one builder per section | `blender/build_engine.py`, `blender/kit.py`, `blender/sections/*.py` |
| 4 | Check it by numbers, judge it blind | `blender/assembly_check.py`, `tools/blind_sheet.py`, `prompts/04_blind_judge.md` |
| 5 | Light it, add the flame, render | `blender/scene_render.py` |
| 6 | Take it to the web | `blender/export_web.py`, `web/` |

The three rules that make it work: **the parts file is the source of truth**, **the lead never models**,
and **nobody marks their own work**. You will not one-shot something like this; you get there with the
steps and a few checkpoints where a person looks.

---

## Step 0: the tools

You need:

1. **Claude Code** (to run the lead and builder agents). Optional if you only want to run the scripts here.
2. **Blender 5.x** (free, blender.org). The video uses 5.2. The scripts were tested with Blender 5.3.
   You never need to open Blender's window: everything runs headless. If you cannot install Blender,
   `pip install bpy` gives you Blender as a Python module (Python 3.13), and every script runs with plain `python3`.
3. **Python 3.10+ with Pillow** (`pip install pillow`) for the checker and the judge sheets.
4. **ffmpeg** to turn the film frames into an mp4.
5. **Three.js**. Already in `web/vendor/` (version 0.170, MIT licence), so the page works offline with no install.
6. **Optional: the Higgsfield MCP**, which the video uses for two things: generating the concept images in
   step 1, and renting cloud GPUs (and a "Blender studio") when your own computer is too weak to build or render.
   Install it from the MCP link on higgsfield.ai and give Claude Code the link. Any image generator and any
   GPU you can reach will do the same job.
7. **Optional: the creator's own skills**, `blender-by-parts` and `blender-to-web`, at
   github.com/cth9191/blender-to-web (MIT). This repo does not depend on them, but they are the packaged
   version of the same method and are worth installing if you build more than one model.

Quick test that everything works (about one minute on a laptop):

    ./run_all.sh

That checks the numbers, builds the engine (single and twin), checks the build, renders preview stills
and a 5-second film, and exports the web files. Then serve the page:

    python3 -m http.server 8000 --directory web

and open http://localhost:8000.

---

## Step 1: inspiration and the gallery

Decide what you want to make and set the quality bar. In the video the inspiration was another artist's
engine render; the twist was "what if there were two engines, strapped to a plane, on a web page".

1. Find your inspiration. Keep it only as the bar for **level of finish**. Do not copy its design, do not
   upload it anywhere, and credit the artist if you show it.
2. Ask the image tool for a gallery of 8 concepts, one idea changed in each (prompt in `prompts/01_gallery.md`).
3. The key line in that prompt: *"tell me which one is easiest to build from measurable parts, and why"*.
   A concept made of rings, blades, tubes and plates is buildable from numbers; a melted organic shape is not.
4. Pick one. Iterate once more if you want a twist (the video went from one engine to a twin "open spine" concept).

**Checkpoint:** a person picks the concept.

## Step 2: flat views and the parts file

A 3D picture does not tell Claude how big anything is. So break the picture into flat views and numbers.

1. Generate front, side, top and rear flat (orthographic) views of the chosen concept.
2. Have Claude write `parts/parts.json`: one entry per section; for each part its position along the axis,
   its radii or size in metres, material, count and what it attaches to; an **envelope** per section that
   every part must stay inside; and a list of **decisions** where the views disagreed.
3. Have a **fresh agent** (no shared history) check the file by arithmetic only. In this repo that is also a script:

       python3 tools/check_parts.py

   It checks envelopes, clashes between neighbours (in length, radius and angle, with the nozzle both shut and
   open), and that every part really touches what it says it attaches to.

What SPINE-1's file contains: 7 sections (inlet, fan, compressor, combustor, turbine, nozzle, externals),
68 part entries, **870 physical pieces** when every blade, bolt and petal is counted, 12 materials taken
from the brand palette plus real metals, and three written decisions.

On its first run the checker found **9 real problems** in a file that looked fine: the spine beam ran through
the fan's guide vanes, the front post did the same, the bypass tubes went through the rear bolt ring, the
nozzle seals overlapped the petals and touched nothing, the fuel nozzles stopped 13 mm short of the dome, and more.
Each was fixed in the numbers, not in the model. That is the point of this step: a mistake in a text file
costs seconds; the same mistake found in a render costs hours.

**Checkpoint:** the checker passes and a person reads the summary.

## Step 3: build it in Blender with a team

Two ways to drive Blender: the Blender MCP (you watch it happen) or Python scripts run headless. The video
uses scripts because they are faster; so does this repo.

How the team is set up (prompts in `prompts/03_lead_and_builders.md`):

- **One lead agent** reads the parts file and hands out work. It never models.
- **One builder agent per section**, all working at once. Each owns exactly one file in `blender/sections/`
  and reads only its own section of `parts.json`. In the video: a lead plus six builders; the nozzle alone was 145 parts.
- **Shared kit** (`blender/kit.py`) turns each kind of part into geometry: `ring`, `lathe` (any revolved profile,
  including the open-spine casings with a 60 degree window on top), `blade_array` (twisted, cambered blades),
  `bolt_ring`, `radial_rod`, `axial_rod`, `tube` (bent bypass tubes), `box` and `petal_array`.
  Builders change numbers in `parts.json`, never sizes in code.

Run it:

    python3 blender/build_engine.py                 # one engine  -> out/engine.blend
    python3 blender/build_engine.py --twin --out out/engine_twin.blend   # two engines under a pylon
    python3 blender/build_engine.py --only nozzle   # one builder testing its own section

(With a Blender install use `blender -b -P blender/build_engine.py -- --twin` instead of `python3 ...`.)

What you get per engine: 107 objects, 870 pieces, about 100,000 triangles, 12 materials, built in under a second.
Moving parts are rigged: `ROTOR_CTRL["spin_deg"]` turns the fan, compressor and turbine; `NOZZLE_CTRL["nozzle_open"]`
(0 to 1) swings all 36 petals and seals and pushes the actuator rods.

If your computer is weak, this is where the video moves to rented GPUs / the Higgsfield Blender studio. These
scripts need no GPU to build; only rendering is heavy.

## Step 4: check it by numbers, judge it blind

The video's lesson: verification agents must be **blind** (their own context, not part of the build
conversation) and must have a **clear reference** to compare against: the numbers, a picture, ideally both.
The video ran 28 judge agents over the build.

**Numbers.** After every build:

    python3 blender/assembly_check.py

It measures the real meshes (nozzle shut and fully open) and fails if anything leaves its section's envelope,
floats without touching anything, or if the piece count differs from `parts.json`.

**Eyes.** Render the four judge views, then make an A/B sheet against your reference:

    python3 blender/scene_render.py --mode views
    python3 tools/blind_sheet.py renders/views/q_front.png my_reference.jpg --out judge/round1

Give a fresh agent only `judge/round1/sheet.png` and the prompt in `prompts/04_blind_judge.md`: *which one was made
by a professional, how sure are you, and what three things gave it away?* The answer key stays in `key.json`.
The three giveaways go back to the builders as the next round of fixes. Write the pass rule down before round one.

A blind pass means "ready to show the person", not "approved". Judges see stills, so motion and sound are yours to judge.

## Step 5: light it and render

`blender/scene_render.py` opens the built model and adds: a dark studio world, a floor, four area lights (key,
cool rim, fill, top), an afterburner plume with shock-diamond ripples and a flickering glow light, and the
test-fire timeline: the rotors spool up from the start, the nozzle opens from 30 to 55 percent of the film, the
flame lights at 40 percent and is full at 50 percent. The camera makes a slow orbit round the engine while it fires.

    python3 blender/scene_render.py --blend out/engine_twin.blend --mode still       # renders/hero_twin.png
    python3 blender/scene_render.py --blend out/engine_twin.blend --mode film --seconds 22   # frames + renders/film.mp4
    python3 blender/scene_render.py --mode film --gpu --samples 256 --res 1920x1080  # final quality on a GPU

Time one frame before committing to a full film. On a 4-core cloud CPU, a 960x540 preview frame with 12 samples
takes about 4.5 seconds; a full-HD final frame at 256 samples is many times that. The video rented eight GPU boxes
for a little over an hour. To split a film across boxes, give each one a slice (`--start 1 --end 66`,
`--start 67 --end 132`, and so on), copy the frames back into one folder, and join them with ffmpeg.
Always get the cost before renting anything.

## Step 6: take it to the web

A film model does not go into a browser as it is: browsers cannot run Blender's shader nodes, and millions of
triangles may be a poor experience. The video compares the Blender original, a heavy web version (about 2 million
triangles) and a light one.

    python3 blender/export_web.py

It bakes every part into its final position, joins the parts into one named piece per section (plus a separate
spinning piece per section where parts rotate), stores each part's colour in the vertices, and writes:

- `web/assets/engine_heavy.glb`: every part, about 100,000 triangles, 3.5 MB
- `web/assets/engine_light.glb`: small fasteners dropped, the rest decimated, about 44,000 triangles, 1.4 MB
- `web/assets/manifest.json`: sections, labels, descriptions, piece and triangle counts, colours, explode order

The page in `web/` is plain HTML, CSS and JavaScript with Three.js vendored, no build step:

1. **Film hero**: the Blender test-fire film with the hero still as its poster. "Ignite" plays it.
2. **Live engine**: orbit and zoom; colour by **material**, **section** or **part**; **pull apart** section by section;
   **spin** the rotors; click any section (on the engine or in the list) for what it does and every part in it.
3. **Light / Full** switch: phones and weak laptops start on the light model automatically.
4. **By the numbers** from the manifest.

The page uses a fixed brand palette (PANTONE 280 navy, Cool Grey 6, 7491 olive, 7544 slate and
717 orange) for its interface and its section colours.

To change the page's story (the video turned it into a launch and recruiting page for a fictional engine
company), edit `web/index.html`; the 3D part reads everything it needs from the manifest.

---

## What it cost in the video, and what to expect here

The video's build: 252 parts per engine, about 3 million triangles per engine (6.7 million for the whole jet
scene), 650 objects, 109 materials; about $776 if paid as API usage (about 20 percent of a week on a Claude Max 20
plan) and about 2,900 Higgsfield credits for images and rented GPUs.

This repo is the same pipeline at a lighter detail level so that it runs anywhere in about a minute. To push
toward film quality: add parts and detail in `parts.json` (more blade stations, bolts on every flange, fillets),
raise lathe segment counts in `kit.py`, render at 256+ samples on a GPU, and keep running the checker, the assembly
check and blind judges after every round.

## Changing the engine

Everything comes from `parts/parts.json`. To change a size, move a part or add one, edit the file, then run
`tools/check_parts.py` before building. A new kind of part needs a builder for it in `blender/kit.py`
and the matching geometry rule in `tools/check_parts.py`, so the checker and the model never disagree.
