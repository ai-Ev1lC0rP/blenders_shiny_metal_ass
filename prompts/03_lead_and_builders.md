# Prompt 3: the lead and the builders (step 3)

Lead (orchestrator) prompt:

> You are the lead. You do not model. Read parts/parts.json and the flat views.
> Start one builder sub-agent per section (inlet, fan, compressor, combustor, turbine, nozzle,
> externals), all at once. Each builder owns one file, blender/sections/<section>.py, and may only
> read its own section of parts.json. When all are back, run blender/build_engine.py and
> blender/assembly_check.py, then send the failures back to the builder that owns them.
> Stop and show me the first full preview before any judging round.

Builder prompt (the lead fills in the section):

> Build blender/sections/nozzle.py from the "nozzle" section of parts/parts.json.
> 18 petals and 18 seals, each its own object, hinged at the front edge; one controller
> NOZZLE_CTRL["nozzle_open"] 0..1 swings them all. Nine actuators with orange rods.
> Use blender/kit.py for geometry. Change numbers in parts.json only, never in code.
> When done, run: python blender/build_engine.py --only nozzle, then blender/assembly_check.py.
> Report what you built, triangle count, and anything in parts.json you think is wrong.
