# Prompt 2: flat views and the parts file (step 2)

First the flat views:

> From the concept I picked, make four flat orthographic views: front, side, top and rear,
> plain grey background, no perspective, same scale in every view.

Then the parts file:

> Write parts/parts.json. One entry per section of the engine. For each part give its position
> along the axis, its radii or size in metres, its material, its count, and what it attaches to.
> Give each section an envelope it must stay inside. Where the views disagree, pick one and say
> so in a "decisions" list. Use the schema already in parts/parts.json.

The file in this repo (`parts/parts.json`) is a finished example of that answer.

# Prompt 2b: the parts inspector (fresh agent, no history)

> You have not seen this project before. Read parts/parts.json only. By arithmetic alone:
> does every part fit inside its envelope? Do neighbours overlap? Does every part touch what it
> says it attaches to? List every problem with numbers. Do not fix anything.

`python tools/check_parts.py` does the same checks as a script. On its first run on this
engine it found 9 real clashes (spine beam through the fan vanes, bypass tubes through the
rear bolts, nozzle seals not touching anything, and more).
