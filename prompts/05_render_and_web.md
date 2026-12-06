# Prompt 5: render (step 5)

> Light the engine for a 22-second test-fire film: spool up, nozzle opens, flame lights.
> Time one frame first and tell me the full cost before you rent any GPU. No spending without my yes.

Here: `blender/scene_render.py --mode film`. To share across rented GPU boxes, give each box a
slice with `--start` and `--end`, then join the frames with ffmpeg.

# Prompt 6: to the web (step 6)

> Take out/engine.blend to a Three.js page. Measure the model by section and show me the numbers.
> Cut only what cannot be seen, keep one named piece per section, store a colour for every part,
> and make a light version for laptops. Show me the Blender render and the web model side by
> side before you build the page. The page: a film hero you can ignite, the live engine you can
> turn, colour by material / section / part, and pull apart section by section.

Here: `blender/export_web.py` then serve the `web/` folder.
