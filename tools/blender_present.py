"""Make saved model .blend files readable when opened (run by Blender, not by CPython).

    blender --background --factory-startup --python-exit-code 1 \
        --python tools/blender_present.py -- FILE.blend [FILE.blend ...]

tools/build_models.py runs this on every .blend the Blender stage writes. It changes
only how the file looks in Blender, never the shipped data: the .DAE, texture and ZIP
are written from build/blender_stage/refined/ before this runs, so the plugin assets
stay byte-identical. Run it by hand to update .blend files that a build reused.

Per file it
  1. shows the shipped `Export` mesh (applied, baked texture) next to the editable
     `Source` objects, offset along +X so the two do not overlap;
  2. gives every `#rrggbb` material that colour as its viewport colour and makes the
     image texture node active, so the painted atlas shows in Solid mode;
  3. sets every 3D view to Solid shading with Texture colour (Material Preview in the
     Shading workspace stays as it is) and frames both models;
  4. saves compressed, without a .blend1 backup.
"""
from __future__ import annotations

import sys

import bpy
from mathutils import Vector

MARK = "tw_present"          # custom property; its value is the presentation version
VERSION = 1
GAP = 1.0                    # metres between the editable source and the Export mesh


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_colour(name: str):
    if len(name) == 7 and name[0] == "#":
        try:
            return tuple(srgb_to_linear(int(name[i:i + 2], 16) / 255) for i in (1, 3, 5))
        except ValueError:
            return None
    return None


def world_bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    if not pts:
        return None
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def present(path: str) -> None:
    bpy.ops.wm.open_mainfile(filepath=path)
    scene = bpy.context.scene
    exp = bpy.data.objects.get("Export")
    src = bpy.data.collections.get("Source")
    if exp is None or src is None:
        raise RuntimeError(f"{path}: no Export object or Source collection")
    sources = [o for o in src.all_objects if o.type == "MESH"]

    # 1. Export next to the editable source; applied once (the mark guards re-runs)
    if scene.get(MARK, 0) < 1:
        sb = world_bounds(sources)
        eb = world_bounds([exp])
        if sb and eb:
            exp.location.x += (sb[1].x - eb[0].x) + GAP
    exp.hide_set(False)
    exp.hide_viewport = False
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    exp.select_set(True)
    bpy.context.view_layer.objects.active = exp

    # 2. viewport colours and the active image node
    for m in bpy.data.materials:
        rgb = hex_colour(m.name)
        if rgb:
            m.diffuse_color = (*rgb, 1.0)
        if m.node_tree:
            tex = [n for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
            if tex:
                m.node_tree.nodes.active = tex[0]

    # 3. shading and framing
    lo, hi = world_bounds(sources + [exp])
    centre = (lo + hi) / 2
    size = max((hi - lo).length, 1.0)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            space = area.spaces.active
            if space.shading.type == "SOLID":
                space.shading.color_type = "TEXTURE"
            r3d = space.region_3d
            if r3d is not None:
                r3d.view_location = centre
                r3d.view_distance = size * 1.4
    scene[MARK] = VERSION

    # 4. save
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True, copy=False)
    print(f"PRESENTED {path}")


def main(argv: list[str]) -> None:
    if not argv:
        raise SystemExit("usage: blender ... --python blender_present.py -- FILE.blend ...")
    for p in argv:
        present(p)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
