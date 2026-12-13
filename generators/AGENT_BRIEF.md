# Built to Last — brief for parallel model-building agents

Repo folder on the user's Windows PC: `C:\Users\jaine\OneDrive\built-to-last-3d` (GitHub: JaiGod/built-to-last-3d, live site https://jaigod.github.io/built-to-last-3d/).
The site reads `models.json`, which is merged from every `catalog/*.json`. Each model is one GLB plus one thumbnail plus one catalog entry.

## Quality bar (non-negotiable)
- **No AI slop.** Every shape must exist on the real object, at real scale. Every dimension must come from a published standard or a manufacturer/distributor spec sheet that you looked up (WebSearch/WebFetch) this session. Put 1–3 of those URLs in each entry's `sources`.
- No brand names, logos or trade dress on the models. Generic, honest materials (stainless, zinc-plated steel, black oxide, aluminium, plastic, etc.).
- Meshes must be closed and manifold wherever the real object is solid (check `e.is_manifold` with bmesh), with sensible polycount (typically 1k–40k tris), smooth shading with sharp edges at ≤25° (`me.set_sharp_from_angle(angle=radians(25))`).
- Units: metres in Blender/GLB (1 unit = 1 m). Build in mm and scale by 0.001.
- **Look at your output.** Stage a few thumbnails (largest, smallest, one middle) with `mcp__remote-devices__device_stage_files` and view them with Read before you finish. Fix anything wrong.

## How to run Blender (IMPORTANT — the user's interactive Blender is shared by many agents)
- Never build geometry or change the scene in the interactive Blender via `execute_blender_code`. Only use it to **launch a background Blender process** and return immediately:
```python
import subprocess, bpy
ROOT=r"C:\Users\jaine\OneDrive\built-to-last-3d"
NAME="<your-family-slug>"
log=open(ROOT+rf"\generators\logs\{NAME}.log","w")
p=subprocess.Popen([bpy.app.binary_path,"-b",ROOT+r"\generators\studio.blend","--python",ROOT+rf"\generators\{NAME}.py"],
                   stdout=log,stderr=subprocess.STDOUT,creationflags=0x08000000)
result={"pid":p.pid}
```
- Never call `subprocess.run`/`wait` inside `execute_blender_code` (it would freeze Blender for every other agent).
- Poll for completion by checking for `generators\logs\<NAME>.done.json` (call `G['mark_done'](NAME, {...})` at the end of your script) using `mcp__remote-devices__device_list_dir` / `device_stage_files`, and read your `.log` on failure. Wrap your script body in try/except and write the traceback into the done file so failures are visible.
- Write your generator to the PC with: write it in your sandbox under `/mnt/user-data/outputs/…`, then `mcp__remote-devices__device_commit_files` to `C:\Users\jaine\OneDrive\built-to-last-3d\generators\<NAME>.py` (force=true when overwriting your own file).
- Run only one background process at a time per agent (the GPU is shared by ~12 agents).

## Shared helpers
At the top of your script:
```python
import bpy, os, sys, math, json, bmesh
ROOT=r"C:\Users\jaine\OneDrive\built-to-last-3d"
G={}; exec(open(os.path.join(ROOT,"generators","btl_hardware.py"),encoding="utf-8").read(), G)
G['gpu_setup']()
```
`btl_hardware.py` (read it in the repo; do NOT edit it) gives you: `helix_surface`, `weld`, `ring_at`, `add_rings`, `hex_r`, `ext_thread` (true ISO 68-1 helical threads — see `build_shcs` / `build_nut` for usage), `finish(bm,name,mat)`, `material(name, rgb, metallic, roughness)`, `clear_scene_objects()`, `frame_and_render(obj, path, rest="upright"|"side", elev, azim)`, `export_glb(obj, path)`, `tri_count(obj)`, `save_catalog(name, entries)`, `mark_done(name, info)`. Studio objects (Backdrop, Key, Fill, Rim, Camera) are already in `studio.blend`; `clear_scene_objects()` keeps them.
For multi-material objects (batteries, bearings with seals, electronics), join parts into one object with multiple material slots before export/render, or parent parts under one empty and export the selection — the website loads one GLB per model.

## Outputs
- `models/<slug>.glb`, `thumbs/<slug>.jpg` (frame_and_render default 640×480), `catalog/<NAME>.json` (list of entries). Slugs must be unique and start with your family prefix.
- Catalog entry fields:
```json
{"slug":"...","name":"...","family":"Human family name","standard":"ISO xxxx / DIN yyy (or spec basis)","category":"Hardware|Bearings|Batteries|Electronics|Maker|Building|Plumbing|Tools|Kitchen",
 "key":"one-line key dims","keywords":"search words","summary":"1–2 honest sentences about what it is and what's modelled",
 "specs":[["Label","value"],...],"tris":12345,"glb":"models/<slug>.glb","thumb":"thumbs/<slug>.jpg",
 "orbit":"20deg 55deg auto","sources":[{"label":"...","url":"https://..."}],"reference":"Which table/spec the dims come from."}
```
- Commit your generator script too (it lives in `generators/`). **Do not run git** — the coordinator commits and pushes.
- Do not touch other agents' files, `index.html`, `models.json`, or anything outside the repo folder. Never edit files the user made.

## Finish
Report back: family name, number of models, slug prefix, catalog file name, which sizes, any sizes you skipped and why, and the source URLs used.
