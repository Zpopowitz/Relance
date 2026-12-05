# Concept models in Blender

The models use the same room rectangles as the SVG sheets. Those rectangles are in `output/architecture/<project_id>/layout.json` (feet). Generate that file first, from the repo root:

```
python architect\run.py --layouts-only
```

Then build every model with Blender 5.3. The command is run from the repo root:

```
"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b -P architect\blender\build_3d.py -- --all
```

One project:

```
"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b -P architect\blender\build_3d.py -- --project CPS25087
```

Blender 4.2 LTS uses the same command with that version's `blender.exe`. The script picks `BLENDER_EEVEE_NEXT`, then `BLENDER_EEVEE`, then `BLENDER_WORKBENCH`.

Each project gets `model.blend` (Z-up meters), `model.glb` (Y-up meters, no external textures), `render.png`, and `render_cutaway.png`. Allston (`CPS25087`) and Madison Park (`CPS25051`) also get a 7 second `turntable.mp4`. Room colors use the same hues as the plan sheets, deepened so the volumes read on a white background. These are concept massing models for planning, not construction documents.

A walkthrough is a separate pass. It opens the blend, flies around the outside, walks the main corridor at eye height, rises to level 2, and pulls back to a cutaway. From the repo root:

```
"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b output\architecture\CPS25087\model.blend -P architect\blender\walkthrough.py -- --project CPS25087
```

That writes `walkthrough.mp4` and `walkthrough_poster.png`. The same command works in Blender 4.2 LTS.
