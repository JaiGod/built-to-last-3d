# Built to Last — true-scale 3D models of useful things

**Live catalog:** https://jaigod.github.io/built-to-last-3d/

Free 3D models of useful real objects: standard hardware (ISO screws, nuts, washers), IEC battery sizes, ball bearings, and hand-built pieces like cast-iron cookware.

Every model is **true scale** (1 glTF unit = 1 metre), and every dimension comes from a published standard or manufacturer spec sheet. The sources are listed on each model's page. There's no filler geometry: if a shape is there, the real object has it.

## What's in each model
- `models/<slug>.glb`: glTF binary with PBR materials. Works in three.js, Babylon, Unity (glTFast), Unreal, Godot, Blender, and AR on phones.
- `thumbs/` and `renders/`: Cycles renders.
- `blend/`: Blender source files (one per object or per family).
- `generators/`: Python (Blender) scripts that build the standards-based families straight from the dimension tables, so every size can be checked and regenerated.

## Families
The catalog site lists every model with search and category filters; the source tables live in `generators/`.

Modeled by **Jaineil Rana (JaKing)**.
