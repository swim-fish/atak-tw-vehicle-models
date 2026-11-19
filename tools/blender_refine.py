"""Blender refinement stage for one generated model (run by Blender, not by CPython).

    blender --background --factory-startup --python-exit-code 1 \
        --python tools/blender_refine.py -- \
        --raw RAW.json --source SOURCE.png --atlas ATLAS.png --out OUT_DIR \
        --blend MODEL.blend [--renders DIR] [--threads N]

Input is the construction record written by tools/build_models.py (Model.raw_export):
every primitive the generator emitted, its polygons and materials, plus two copies of
the painted atlas (the shipped 512 px one and a 4x one used only as bake source).

The stage
  1. rebuilds the model as editable Blender objects (Body, Wheels, Cylinders, Details)
     with the refinement rules below as live modifiers or rebuilt primitives;
  2. evaluates them into one Export mesh, gives it a unique UV layout and bakes the
     painted texture plus a subtle ambient-occlusion term into one diffuse texture;
  3. writes OUT_DIR/<id>.json (triangles, per-corner normals, UVs, statistics) and
     OUT_DIR/<id>.png (texture); tools/build_models.py turns these into the .DAE with
     the project's own COLLADA writer (tools/meshdata.py);
  4. saves the editable .blend and, optionally, three orthographic Cycles renders.

Coordinates: the shipped frame is x right, y up, z towards the tail (nose -Z).  In
Blender the model stands Z-up: Blender (X, Y, Z) = (x, -z, y), so the nose points +Y.
The .blend is regenerated on every build; edits made only in the .blend are lost.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from meshdata import CANVASES, atlas_uv, canvas_ab  # noqa: E402

MIN_BLENDER = (4, 2, 0)

# ---- refinement rules ---------------------------------------------------------------
# All widths in metres.  Per-model overrides follow in OVERRIDES.
RULES = {
    # Bevel modifier on the Body object (boxes and lofts).  An edge is bevelled when
    # both its faces belong to the same eligible part, it is a real corner and neither
    # face points downwards (underside edges are never seen).  The width is a fraction
    # of the part's smallest dimension, clamped, and stored as the edge's bevel weight
    # (modifier width = bevel_max, weight = width / bevel_max).
    "bevel_max": 0.06,
    "bevel_min_dim": 0.12,          # parts thinner than this keep hard edges
    "bevel_box": (0.10, 0.012, 0.05),    # (fraction, min, max) for boxes
    "bevel_loft": (0.08, 0.012, 0.06),   # cabs, bonnets, hulls
    "bevel_corner_angle": 25.0,     # only edges sharper than this are bevelled
    "bevel_segments": 1,
    "bevel_profile": 0.5,
    "smooth_angle": 35.0,           # Body: edges flatter than this shade smooth
    # Wheels are rebuilt: rounded tread shoulders, recessed rim, more segments.
    "wheel_seg": (12, 16),          # (radius < wheel_big_r, radius >= wheel_big_r)
    "wheel_big_r": 0.4,
    "wheel_centre": True,           # dished hub with a separate centre cap (+1 ring)
    # Cylinders are rebuilt with ~one segment per cyl_seg_len of circumference.
    "cyl_seg_len": 0.05,
    "cyl_seg_max": 16,
    "cyl_min_r": 0.05,              # thinner cylinders (antennas) are left as they are
    # Texture bake
    "ao": True,
    "ao_distance": 0.6,             # m; local contact shading only, no directional term
    "ao_strength": 0.45,            # final = paint * (1 - strength * (1 - ao))
    "ao_samples": 128,
    "emit_samples": 16,
    "ground_plane": True,           # AO receives occlusion from the ground (not boats)
    "texture_max": 512,             # shipped texture never exceeds this edge length
    "texel_density": 54.0,          # px/m: a larger texture only when 512 px would fall below
    "pack_efficiency": 0.6,
    "down_island_scale": 0.3,       # undersides get less texture space,
    "hidden_island_scale": 0.15,    # enclosed faces (e.g. behind the cab) even less,
    "swatch_island_scale": 0.5,     # flat-colour parts only carry the AO term
    "ao_blur_px": 1,                # box blur radius on the AO term (bake noise)
    "uv_margin_px": 4,
    "bake_margin_px": 8,
}

OVERRIDES: dict[str, dict] = {
    "tw-rescue-boat": {"ground_plane": False},
    "tw-coast-guard-boat": {"ground_plane": False},
    # The roof number sits on a large deck / roof face whose centre lies under roof
    # equipment, so the face counts as enclosed and its texture would be shrunk to a
    # blur.  Keep full density for those faces.
    "tw-police-swat": {"hidden_island_scale": 1.0},
    "tw-fire-ladder": {"hidden_island_scale": 1.0},
    "tw-fire-lighting": {"hidden_island_scale": 1.0},
    # Many-wheeled heavy vehicles: keep the plain hub so the detail pass stays under
    # build_models.PREFERRED_TRIANGLES.
    "tw-tractor-trailer": {"wheel_centre": False},
    "tw-fuel-tanker": {"wheel_centre": False},
}

RENDER_VIEWS = {                    # name: (width, height) in px
    "top": (300, 500),
    "side": (860, 500),
    "tq": (940, 500),
}


# ---- helpers ------------------------------------------------------------------------
def to_b(p):
    return Vector((p[0], -p[2], p[1]))


def to_s(v):
    return (v[0], v[2], -v[1])


def auto_canvas(n_ship, under, forced=None):
    """modelgen's dominant-normal rule for projected ('@') materials."""
    if forced:
        return forced
    ax, ay, az = abs(n_ship[0]), abs(n_ship[1]), abs(n_ship[2])
    if ay >= ax and ay >= az:
        return "top" if n_ship[1] > 0 else under
    if ax >= az:
        return "side"
    return "front" if n_ship[2] < 0 else "rear"


def resolve_mat(spec, n_ship, under):
    """A part colour parameter ('#rrggbb', '@', '@top', ...) to a material key."""
    if spec.startswith("@"):
        return auto_canvas(n_ship, under, spec[1:] or None)
    return spec


def use_nodes(idblock):
    """Node trees are always on from Blender 5.0; earlier versions need the flag."""
    if bpy.app.version < (5, 0, 0):
        idblock.use_nodes = True
    return idblock.node_tree


def even(n):
    return n + (n % 2)


class Builder:
    """Collects faces (shipped coordinates) for one Blender object."""

    def __init__(self):
        self.faces = []            # (pts, mat, part, smooth, sharp_edges)

    def add(self, pts, mat, part, smooth=False):
        self.faces.append((pts, mat, part, smooth))


def make_mesh(name, builder, mat_index):
    """Mesh with vertices shared within each part only (parts stay separate islands)."""
    bm = bmesh.new()
    part_layer = bm.faces.layers.int.new("part")
    vmap = {}
    for pts, mat, part, smooth in builder.faces:
        vs = []
        for p in pts:
            key = (part, round(p[0], 5), round(p[1], 5), round(p[2], 5))
            v = vmap.get(key)
            if v is None:
                v = bm.verts.new(to_b(p))
                vmap[key] = v
            if not vs or vs[-1] is not v:
                vs.append(v)
        if len(vs) > 1 and vs[0] is vs[-1]:
            vs.pop()
        if len(set(vs)) < 3:
            continue
        try:
            f = bm.faces.new(vs)
        except ValueError:     # same face already exists in this part: keep it separate
            f = bm.faces.new([bm.verts.new(v.co) for v in vs])
        f.material_index = mat_index[mat]
        f.smooth = smooth
        f[part_layer] = part
    bm.normal_update()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return me


# ---- rebuilt primitives -------------------------------------------------------------
def ring_pts(axis, centre, r, seg, t_axis_pos):
    """Ring of `seg` points.  axis 'x': wheel (around x), 'y': vertical, 'z': along length.

    Angle phase matches modelgen so the lowest wheel vertex stays at y = 0.
    """
    out = []
    for k in range(seg):
        a = 2 * math.pi * k / seg
        if axis == "x":            # modelgen wheel: dy = r cos a, ds = r sin a
            out.append((t_axis_pos, centre[1] + r * math.cos(a), centre[2] + r * math.sin(a)))
        elif axis == "y":          # cyl_y: dx = r cos a, ds = r sin a
            out.append((centre[0] + r * math.cos(a), t_axis_pos, centre[2] + r * math.sin(a)))
        else:                      # cyl_s: dx = r cos a, dy = r sin a
            out.append((centre[0] + r * math.cos(a), centre[1] + r * math.sin(a), t_axis_pos))
    return out


def loft_rings(b, rings, part, cap_first=None, cap_last=None):
    """Quads between consecutive rings; rings = [(pts, mat_of_band_to_next, smooth)]."""
    seg = len(rings[0][0])
    for (r0, mat, smooth), (r1, _, _) in zip(rings, rings[1:]):
        for k in range(seg):
            k2 = (k + 1) % seg
            b.add([r0[k], r0[k2], r1[k2], r1[k]], mat, part, smooth)
    if cap_first:
        b.add(list(reversed(rings[0][0])), cap_first, part, False)
    if cap_last:
        b.add(list(rings[-1][0]), cap_last, part, False)


def fix_winding(b, start, centre_fn):
    """Orient faces added since `start` away from centre_fn(face centroid)."""
    for i in range(start, len(b.faces)):
        pts, mat, part, smooth = b.faces[i]
        p = [Vector(q) for q in pts]
        n = (p[1] - p[0]).cross(p[2] - p[0])
        if n.length < 1e-12 and len(p) > 3:
            n = (p[2] - p[0]).cross(p[3] - p[0])
        c = sum(p, Vector()) / len(p)
        if n.dot(c - Vector(centre_fn(c))) < 0:
            b.faces[i] = (list(reversed(pts)), mat, part, smooth)


def build_wheel(b, part_id, w, rules):
    z, x, R, W = w["z"], w["x"], w["radius"], w["width"]
    sg = 1 if x >= 0 else -1
    seg = even(max(w["seg"], rules["wheel_seg"][1 if R >= rules["wheel_big_r"] else 0]))
    tyre, rim, hub = w["color"], w["rim"], w["hub"]
    # sidewall tone and hub centre cap (older construction records have neither)
    wall, centre_cap = w.get("wall", tyre), w.get("centre", hub)
    centred = (x - sg * W) * x <= 0

    def X(t):                       # t: depth from the outer face, inwards positive
        return x - sg * t

    sh = min(0.07 * W, 0.04 * R + 0.01)
    if not rules["wheel_centre"]:
        centre_cap = hub
    outer = [  # (r, t, material of the band towards the next ring, smooth)
        (0.30 * R, -0.006, hub, False),     # centre cap edge -> dished hub face
        (0.50 * R, -0.012, rim, False),     # hub cap edge -> hub side
        (0.50 * R, 0.015, rim, False),      # recessed rim face
        (0.64 * R, 0.015, tyre, True),      # bead
        (0.68 * R, 0.0, wall, True),        # sidewall
        (0.93 * R, 0.0, tyre, True),        # shoulder
        (R, sh, tyre, True),                # tread
    ]
    if centred:
        inner = [(R, W - sh, tyre, True), (0.93 * R, W, wall, True),
                 (0.68 * R, W, tyre, True), (0.64 * R, W - 0.015, rim, False),
                 (0.50 * R, W - 0.015, rim, False), (0.50 * R, W + 0.012, hub, False),
                 (0.30 * R, W + 0.006, hub, False)]
    else:
        inner = [(R, W - sh, tyre, True), (0.93 * R, W, tyre, True),
                 (0.68 * R, W, tyre, True)]
    if not rules["wheel_centre"]:
        outer, inner = outer[1:], [r for r in inner if r[0] != 0.30 * R]
    profile = outer[:]
    if W > 0.45:                    # dual tyres: groove between the two
        mid = W / 2
        profile += [(R, mid - 0.025, tyre, True), (0.9 * R, mid, tyre, True),
                    (R, mid + 0.025, tyre, True)]
    profile += inner
    centre = (x, R, z)
    rings = [(ring_pts("x", centre, r, seg, X(t)), mat, sm) for r, t, mat, sm in profile]
    start = len(b.faces)
    loft_rings(b, rings, part_id, cap_first=centre_cap, cap_last=centre_cap if centred else tyre)
    fix_winding(b, start, lambda c: (x - sg * W / 2, R, z))
    # outward caps: the first cap faces outwards (+sg x), the last one inwards
    return seg


def build_cyl(b, part_id, c, under, rules):
    r = c["radius"]
    seg = even(max(c["seg"], min(rules["cyl_seg_max"],
                                 math.ceil(2 * math.pi * r / rules["cyl_seg_len"]))))
    start = len(b.faces)
    if c["kind"] == "cyl_y":
        centre = (c["x"], 0.0, c["z"])
        r0 = ring_pts("y", centre, r, seg, c["y0"])
        r1 = ring_pts("y", centre, r, seg, c["y1"])
        for k in range(seg):
            k2 = (k + 1) % seg
            a = 2 * math.pi * (k + 0.5) / seg
            n = (math.cos(a), 0.0, math.sin(a))
            b.add([r0[k], r0[k2], r1[k2], r1[k]], resolve_mat(c["color"], n, under), part_id, True)
        b.add(r1, resolve_mat(c["top"], (0, 1, 0), under), part_id, False)
        mid = lambda _c: (c["x"], (c["y0"] + c["y1"]) / 2, c["z"])  # noqa: E731
    else:
        centre = (c["x"], c["y"], 0.0)
        r0 = ring_pts("z", centre, r, seg, c["z0"])
        r1 = ring_pts("z", centre, r, seg, c["z1"])
        for k in range(seg):
            k2 = (k + 1) % seg
            a = 2 * math.pi * (k + 0.5) / seg
            n = (math.cos(a), math.sin(a), 0.0)
            b.add([r0[k], r0[k2], r1[k2], r1[k]], resolve_mat(c["color"], n, under), part_id, True)
        if c["caps"]:
            b.add(r0, resolve_mat(c["cap"], (0, 0, -1), under), part_id, False)
            b.add(r1, resolve_mat(c["cap"], (0, 0, 1), under), part_id, False)
        mid = lambda _c: (c["x"], c["y"], (c["z0"] + c["z1"]) / 2)  # noqa: E731
    fix_winding(b, start, mid)
    return seg


# ---- scene setup --------------------------------------------------------------------
def setup_scene(threads):
    import addon_utils
    bpy.ops.wm.read_factory_settings(use_empty=True)
    addon_utils.enable("cycles", default_set=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.seed = 0
    sc.cycles.use_animated_seed = False
    sc.render.threads_mode = "FIXED"
    sc.render.threads = threads
    sc.unit_settings.system = "METRIC"
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    world = bpy.data.worlds.new("World")
    sc.world = world
    use_nodes(world)
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (1, 1, 1, 1)
    bg.inputs["Strength"].default_value = 0.6
    return sc


def collection(name, hide=False):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    c.hide_render = hide
    return c


def atlas_material(key, image):
    m = bpy.data.materials.new(key)
    use_nodes(m)
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.8
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "atlas"
    nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return m


def assign_atlas_uvs(me, mapping, length, keys, layer_name):
    """Per-corner UVs by re-projection onto the generator's drawings."""
    uvl = me.uv_layers.get(layer_name) or me.uv_layers.new(name=layer_name)
    for poly in me.polygons:
        key = keys[poly.material_index]
        for li in poly.loop_indices:
            co = to_s(me.vertices[me.loops[li].vertex_index].co)
            a, b = canvas_ab(key, *co, length) if key in CANVASES else (0.0, 0.0)
            uvl.data[li].uv = atlas_uv(mapping, key, a, b)
    return uvl


# ---- UV unwrap, bake ----------------------------------------------------------------
def uv_islands(bm, uvl):
    parent = list(range(len(bm.faces)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    bm.faces.index_update()
    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        f1, f2 = e.link_faces
        ok = True
        for v in e.verts:
            u1 = [l[uvl].uv for l in f1.loops if l.vert is v][0]
            u2 = [l[uvl].uv for l in f2.loops if l.vert is v][0]
            if (u1 - u2).length > 1e-6:
                ok = False
        if ok:
            parent[find(f1.index)] = find(f2.index)
    groups = {}
    for f in bm.faces:
        groups.setdefault(find(f.index), []).append(f)
    return list(groups.values())


def enclosed_faces(ob):
    """Faces that cannot be seen: every probe ray from the face hits geometry nearby."""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(ob, dg)
    out = set()
    for f in ob.data.polygons:
        n = f.normal
        t = n.orthogonal().normalized()
        b = n.cross(t)
        dirs = [n] + [(n + d).normalized() for d in (t, -t, b, -b)]
        c = f.center + n * 0.002
        if all(tree.ray_cast(c, d, 0.5)[0] is not None for d in dirs):
            out.add(f.index)
    return out


def unwrap(ob, rules, keys):
    """Unique layout: Smart UV Project, then texture space by importance, then pack.

    Islands that are hidden (enclosed), face downwards or carry only flat swatch
    colours are scaled down before packing; painted surfaces keep full density.
    Returns (texture size, effective full-density area in m2).
    """
    me = ob.data
    hidden = enclosed_faces(ob)
    bake_uv = me.uv_layers.new(name="bake")
    me.uv_layers.active = bake_uv
    with bpy.context.temp_override(active_object=ob, object=ob,
                                   selected_editable_objects=[ob], selected_objects=[ob]):
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.0,
                                 area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
        bpy.ops.object.mode_set(mode="OBJECT")
    bm = bmesh.new()
    bm.from_mesh(me)
    uvl = bm.loops.layers.uv["bake"]
    area_vis = 0.0
    for isl in uv_islands(bm, uvl):
        areas = [f.calc_area() for f in isl]
        a = max(sum(areas), 1e-12)
        nz = sum(f.normal.z * fa for f, fa in zip(isl, areas)) / a
        hid = sum(fa for f, fa in zip(isl, areas) if f.index in hidden) / a
        painted = any(keys[f.material_index] in CANVASES for f in isl)
        s = 1.0
        if hid > 0.7:
            s = rules["hidden_island_scale"]
        elif nz < -0.5:
            s = rules["down_island_scale"]
        elif not painted:
            s = rules["swatch_island_scale"]
        if s != 1.0:
            pts = [l[uvl].uv.copy() for f in isl for l in f.loops]
            c = sum(pts, Vector((0, 0))) / len(pts)
            for f in isl:
                for l in f.loops:
                    l[uvl].uv = c + (l[uvl].uv - c) * s
        area_vis += a * s * s
    bm.to_mesh(me)
    bm.free()
    need = area_vis * rules["texel_density"] ** 2 / rules["pack_efficiency"]
    size = 512 if need <= 512 * 512 else min(1024, rules["texture_max"])
    with bpy.context.temp_override(active_object=ob, object=ob,
                                   selected_editable_objects=[ob], selected_objects=[ob]):
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.select_all(action="SELECT")
        bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method="FRACTION",
                                margin=rules["uv_margin_px"] / size, shape_method="CONCAVE")
        bpy.ops.object.mode_set(mode="OBJECT")
    return size, area_vis


def bake(ob, kind, image, samples, rules):
    sc = bpy.context.scene
    sc.cycles.samples = samples
    sc.render.bake.margin = rules["bake_margin_px"]
    sc.render.bake.margin_type = "EXTEND"
    sc.render.bake.use_clear = True
    nt = ob.active_material.node_tree
    target = nt.nodes["bake_target"]
    target.image = image
    nt.nodes.active = target
    for o in bpy.context.view_layer.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.bake(type=kind, uv_layer="bake", margin=rules["bake_margin_px"],
                        margin_type="EXTEND", use_clear=True)


def pixels(img):
    a = np.empty(img.size[0] * img.size[1] * 4, dtype=np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(img.size[1], img.size[0], 4)


# ---- renders ------------------------------------------------------------------------
def render_views(ob, out_dir, model_id, studio):
    sc = bpy.context.scene
    sc.render.film_transparent = True
    sc.cycles.samples = 24
    sc.cycles.use_denoising = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sun_data = bpy.data.lights.new("Sun", "SUN")
    sun_data.energy = 0.4 * math.pi
    sun_data.angle = math.radians(2)
    sun_data.use_shadow = False
    sun = bpy.data.objects.new("Sun", sun_data)
    studio.objects.link(sun)
    light = Vector(to_b((-0.35, 0.8, -0.48))).normalized()
    sun.rotation_euler = (-light).to_track_quat("-Z", "Y").to_euler()
    cam_data = bpy.data.cameras.new("Camera")
    cam_data.type = "ORTHO"
    cam = bpy.data.objects.new("Camera", cam_data)
    studio.objects.link(cam)
    sc.camera = cam
    verts = [ob.matrix_world @ v.co for v in ob.data.vertices]
    ya, pa = math.radians(45.0), math.radians(30.0)
    views = {   # direction from the model towards the camera (shipped frame), up hint
        "top": ((0.0, 1.0, 0.0), (0.0, 0.0, -1.0)),
        "side": ((-1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
        "tq": ((-math.sin(ya) * math.cos(pa), math.sin(pa), -math.cos(ya) * math.cos(pa)),
               (0.0, 1.0, 0.0)),
    }
    for name, (d_s, up_s) in views.items():
        d = to_b(d_s).normalized()
        up = to_b(up_s)
        right = up.cross(d).normalized() if name != "top" else Vector((1, 0, 0))
        upv = d.cross(right).normalized()
        xs = [v.dot(right) for v in verts]
        ys = [v.dot(upv) for v in verts]
        zs = [v.dot(d) for v in verts]
        w, h = RENDER_VIEWS[name]
        sc.render.resolution_x, sc.render.resolution_y = w, h
        sc.render.resolution_percentage = 100
        ext_x, ext_y = max(xs) - min(xs), max(ys) - min(ys)
        # ortho_scale spans the larger image dimension
        if w >= h:
            cam_data.ortho_scale = max(ext_x, ext_y * w / h) * 1.06
        else:
            cam_data.ortho_scale = max(ext_y, ext_x * h / w) * 1.06
        cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        cam.location = right * cx + upv * cy + d * (max(zs) + 20.0)
        cam_data.clip_end = max(zs) - min(zs) + 60.0
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        if name == "top":   # looking straight down, nose (+Y) up in the image
            cam.matrix_world = Matrix.Translation(cam.location)
        sc.render.filepath = str(Path(out_dir) / f"{model_id}_{name}.png")
        bpy.ops.render.render(write_still=True)


# ---- main ---------------------------------------------------------------------------
def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--source", required=True, help="4x atlas, bake source")
    ap.add_argument("--atlas", required=True, help="shipped-resolution atlas, .blend preview")
    ap.add_argument("--out", required=True)
    ap.add_argument("--blend", required=True)
    ap.add_argument("--renders")
    ap.add_argument("--threads", type=int, default=4)
    args = ap.parse_args(argv)
    if bpy.app.version < MIN_BLENDER:
        raise SystemExit(f"Blender {'.'.join(map(str, MIN_BLENDER))}+ required, "
                         f"found {bpy.app.version_string}")

    raw = json.loads(Path(args.raw).read_text(encoding="utf-8"))
    mid, L, under = raw["id"], raw["length"], raw["under"]
    rules = dict(RULES, **OVERRIDES.get(mid, {}))
    sc = setup_scene(args.threads)
    sc.name = mid
    sc["generator"] = "tools/blender_refine.py (regenerated on every build)"

    src_col = collection("Source")
    exp_col = collection("Export")
    studio = collection("Studio")
    helpers = collection("Bake helpers")

    # materials: one per material key, all showing the shipped atlas
    atlas_img = bpy.data.images.load(args.atlas)
    atlas_img.name = f"{mid}_atlas"
    atlas_img.pack()
    keys = []
    for p in raw["polys"]:
        if p["mat"] not in keys:
            keys.append(p["mat"])
    for part in raw["parts"]:
        for k in ("color", "hub", "rim", "top", "cap", "wall", "centre"):
            spec = part.get(k)
            if spec and not spec.startswith("@") and spec not in keys:
                keys.append(spec)
    for c in CANVASES + (under,):
        if c not in keys and (c in raw["mapping"]["canvas"] or c in raw["mapping"]["swatch"]):
            keys.append(c)
    mat_index = {k: i for i, k in enumerate(keys)}
    mats = [atlas_material(k, atlas_img) for k in keys]

    # sort parts into objects
    body, wheels, cyls, details = Builder(), Builder(), Builder(), Builder()
    part_info = {}
    rebuilt = set()
    for pid, part in enumerate(raw["parts"]):
        kind = part["kind"]
        if kind == "wheel":
            build_wheel(wheels, pid, part, rules)
            rebuilt.add(pid)
        elif kind in ("cyl_y", "cyl_s") and part["radius"] >= rules["cyl_min_r"]:
            c = dict(part)
            if kind == "cyl_y":
                c["y0"], c["y1"] = part["y0"], part["y1"]
            build_cyl(cyls, pid, c, under if under in mat_index else "side", rules)
            rebuilt.add(pid)
        part_info[pid] = kind
    for p in raw["polys"]:
        pid = p["part"]
        if pid in rebuilt:
            continue
        kind = part_info[pid]
        (body if kind in ("box", "loft") else details).add(p["pts"], p["mat"], pid, kind in ("box", "loft"))

    objs = {}
    for name, b in (("Body", body), ("Wheels", wheels), ("Cylinders", cyls), ("Details", details)):
        if not b.faces:
            continue
        me = make_mesh(name, b, mat_index)
        for m in mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(name, me)
        src_col.objects.link(ob)
        objs[name] = ob

    # Body: bevel weights per part, smooth by angle, Bevel + Weighted Normal modifiers
    stats_bevel = {"parts": 0, "edges": 0}
    if "Body" in objs:
        ob = objs["Body"]
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        part_l = bm.faces.layers.int["part"]
        bw = bm.edges.layers.float.get("bevel_weight_edge") or bm.edges.layers.float.new("bevel_weight_edge")
        faces_by_part = {}
        for f in bm.faces:
            faces_by_part.setdefault(f[part_l], []).append(f)
        width = {}
        for pid, fs in faces_by_part.items():
            co = [v.co for f in fs for v in f.verts]
            dims = [max(c[i] for c in co) - min(c[i] for c in co) for i in range(3)]
            mn = min(dims)
            if mn < rules["bevel_min_dim"]:
                continue
            frac, lo, hi = rules["bevel_loft" if part_info[pid] == "loft" else "bevel_box"]
            width[pid] = min(hi, max(lo, frac * mn))
        corner = math.radians(rules["bevel_corner_angle"])
        smooth = math.radians(rules["smooth_angle"])
        used_parts = set()
        for e in bm.edges:
            lf = e.link_faces
            if len(lf) != 2:
                e.smooth = False
                continue
            ang = lf[0].normal.angle(lf[1].normal, 0.0)
            e.smooth = ang <= smooth
            pid = lf[0][part_l]
            if (pid == lf[1][part_l] and pid in width and ang > corner
                    and lf[0].normal.z > -0.7 and lf[1].normal.z > -0.7):
                e[bw] = width[pid] / rules["bevel_max"]
                stats_bevel["edges"] += 1
                used_parts.add(pid)
        stats_bevel["parts"] = len(used_parts)
        bm.to_mesh(ob.data)
        bm.free()
        bev = ob.modifiers.new("Bevel", "BEVEL")
        bev.limit_method = "WEIGHT"
        bev.edge_weight = "bevel_weight_edge"
        bev.width = rules["bevel_max"]
        bev.segments = rules["bevel_segments"]
        bev.profile = rules["bevel_profile"]
        bev.use_clamp_overlap = True
        bev.harden_normals = True
        bev.miter_outer = "MITER_ARC"
        bev.face_strength_mode = "FSTR_AFFECTED"
        wn = ob.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
        wn.keep_sharp = True
        wn.use_face_influence = True
    for name in ("Wheels", "Cylinders"):
        if name in objs:
            me = objs[name].data
            bm = bmesh.new()
            bm.from_mesh(me)
            for e in bm.edges:
                lf = e.link_faces
                e.smooth = len(lf) == 2 and lf[0].smooth and lf[1].smooth and \
                    lf[0].normal.angle(lf[1].normal, 0.0) < math.radians(60)
            bm.to_mesh(me)
            bm.free()

    for ob in objs.values():
        assign_atlas_uvs(ob.data, raw["mapping_1x"], L, keys, "atlas")
    for ob in objs.values():
        ob.data.calc_loop_triangles()
    base_tris = sum(len(ob.data.loop_triangles) for ob in objs.values())

    # ---- Export mesh: evaluated objects joined -----------------------------------
    dg = bpy.context.evaluated_depsgraph_get()
    parts = []
    for name, ob in objs.items():
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True,
                                             depsgraph=dg)
        o = bpy.data.objects.new(f"Export_{name}", me)
        exp_col.objects.link(o)
        parts.append(o)
    exp = parts[0]
    if len(parts) > 1:
        with bpy.context.temp_override(active_object=exp, object=exp,
                                       selected_editable_objects=parts, selected_objects=parts):
            bpy.ops.object.join()
    exp.name = "Export"
    exp.data.name = "Export"
    me = exp.data
    slot_keys = [s.material.name if s.material else keys[0] for s in exp.material_slots]
    # material keys may have gained ".001" suffixes on join; map back by original name
    slot_keys = [k.split(".")[0] if k not in mat_index else k for k in slot_keys]
    for uvl in list(me.uv_layers):
        if uvl.name != "atlas":
            me.uv_layers.remove(uvl)
    assign_atlas_uvs(me, raw["mapping"], L, slot_keys, "source")

    # the sources coincide with the export mesh: keep them out of the bake rays
    for o in src_col.objects:
        o.hide_render = True
    for o in bpy.context.view_layer.objects:
        o.select_set(o is exp)
    bpy.context.view_layer.objects.active = exp
    size, area_vis = unwrap(exp, rules, slot_keys)

    # bake material: emission of the 4x atlas through the "source" UVs
    src_img = bpy.data.images.load(args.source)
    src_img.name = f"{mid}_bake_source"
    bake_mat = bpy.data.materials.new("Bake")
    use_nodes(bake_mat)
    nt = bake_mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emi = nt.nodes.new("ShaderNodeEmission")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = src_img
    tex.interpolation = "Linear"
    tex.extension = "EXTEND"
    uvn = nt.nodes.new("ShaderNodeUVMap")
    uvn.uv_map = "source"
    nt.links.new(uvn.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], emi.inputs["Color"])
    nt.links.new(emi.outputs["Emission"], out.inputs["Surface"])
    target = nt.nodes.new("ShaderNodeTexImage")
    target.name = "bake_target"
    me.materials.clear()
    me.materials.append(bake_mat)
    for poly in me.polygons:
        poly.material_index = 0
    exp.active_material_index = 0

    col_img = bpy.data.images.new(f"{mid}_paint", size, size, alpha=False)
    bake(exp, "EMIT", col_img, rules["emit_samples"], rules)
    paint = pixels(col_img)
    ao_val = np.ones(paint.shape[:2], dtype=np.float32)
    if rules["ao"]:
        if rules["ground_plane"]:
            bpy.ops.mesh.primitive_plane_add(size=200.0, location=(0, 0, 0))
            plane = bpy.context.active_object
            plane.name = "AO ground"
            for c in plane.users_collection:
                c.objects.unlink(plane)
            helpers.objects.link(plane)
        ao_img = bpy.data.images.new(f"{mid}_ao", size, size, alpha=False, float_buffer=True)
        ao_img.colorspace_settings.name = "Non-Color"
        sc.world.light_settings.distance = rules["ao_distance"]
        bake(exp, "AO", ao_img, rules["ao_samples"], rules)
        ao_val = pixels(ao_img)[:, :, 0]
        r = rules["ao_blur_px"]
        if r:
            pad = np.pad(ao_val, r, mode="edge")
            acc = np.zeros_like(ao_val)
            for dy in range(2 * r + 1):
                for dx in range(2 * r + 1):
                    acc += pad[dy:dy + ao_val.shape[0], dx:dx + ao_val.shape[1]]
            ao_val = acc / float((2 * r + 1) ** 2)
        if rules["ground_plane"]:
            plane.hide_render = True
    factor = 1.0 - rules["ao_strength"] * (1.0 - np.clip(ao_val, 0.0, 1.0))
    final = paint.copy()
    final[:, :, :3] = np.clip(paint[:, :, :3] * factor[:, :, None], 0.0, 1.0)
    final[:, :, 3] = 1.0
    final = np.round(final * 255.0) / 255.0
    tex_img = bpy.data.images.new(f"{mid}_texture", size, size, alpha=False)
    tex_img.pixels.foreach_set(final.astype(np.float32).ravel())
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    png_path = out_dir / f"{mid}.png"
    tex_img.filepath_raw = str(png_path)
    tex_img.file_format = "PNG"
    tex_img.save()
    tex_img.pack()

    # final material on the export object (what ATAK shows: diffuse texture only)
    fin = bpy.data.materials.new(f"{mid}_shipped")
    use_nodes(fin)
    nt = fin.node_tree
    nt.nodes.clear()
    o_n = nt.nodes.new("ShaderNodeOutputMaterial")
    d_n = nt.nodes.new("ShaderNodeBsdfDiffuse")
    t_n = nt.nodes.new("ShaderNodeTexImage")
    t_n.image = tex_img
    u_n = nt.nodes.new("ShaderNodeUVMap")
    u_n.uv_map = "bake"
    nt.links.new(u_n.outputs["UV"], t_n.inputs["Vector"])
    nt.links.new(t_n.outputs["Color"], d_n.inputs["Color"])
    nt.links.new(d_n.outputs["BSDF"], o_n.inputs["Surface"])
    me.materials.clear()
    me.materials.append(fin)
    me.uv_layers.active = me.uv_layers["bake"]
    me.uv_layers["bake"].active_render = True

    # ---- export data ------------------------------------------------------------
    me.calc_loop_triangles()
    cn = me.corner_normals
    uvd = me.uv_layers["bake"].data
    vidx, positions, normals, uvs, tris = {}, [], [], [], []
    for lt in me.loop_triangles:
        tri = []
        for li in lt.loops:
            p = to_s(me.vertices[me.loops[li].vertex_index].co)
            n = to_s(cn[li].vector)
            u = uvd[li].uv
            key = (round(p[0], 4), round(p[1], 4), round(p[2], 4),
                   round(n[0], 3), round(n[1], 3), round(n[2], 3),
                   round(u[0], 5), round(u[1], 5))
            i = vidx.get(key)
            if i is None:
                i = len(positions)
                vidx[key] = i
                positions.append(key[0:3])
                normals.append(key[3:6])
                uvs.append(key[6:8])
            tri.append(i)
        if len(set(tri)) == 3:
            tris.append(tri)
    lo = [min(p[i] for p in positions) for i in range(3)]
    hi = [max(p[i] for p in positions) for i in range(3)]
    stats = {
        "blender": bpy.app.version_string,
        "base_triangles": base_tris,
        "raw_triangles": raw["triangles"],
        "export_triangles": len(tris),
        "objects": {n: {"base_triangles": len(o.data.loop_triangles),
                        "modifiers": [m.type for m in o.modifiers]} for n, o in objs.items()},
        "bevel": stats_bevel,
        "rebuilt_parts": len(rebuilt),
        "texture": size,
        "texel_density_px_m": round(math.sqrt(size * size * rules["pack_efficiency"]
                                              / max(area_vis, 1e-9)), 1),
        "ao": rules["ao"],
        "bounds": [lo, hi],
        "rules": rules,
    }
    (out_dir / f"{mid}.json").write_text(json.dumps(
        {"id": mid, "positions": positions, "normals": normals, "uvs": uvs, "tris": tris,
         "stats": stats}, separators=(",", ":")), encoding="utf-8")

    # ---- .blend and renders -------------------------------------------------------
    bpy.data.images.remove(src_img)
    bpy.data.images.remove(col_img)
    if rules["ao"]:
        bpy.data.images.remove(ao_img)
    bpy.data.materials.remove(bake_mat)
    if args.renders:
        Path(args.renders).mkdir(parents=True, exist_ok=True)
        render_views(exp, args.renders, mid, studio)
    exp.hide_set(True)
    for o in src_col.objects:
        o.hide_render = False
    Path(args.blend).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(args.blend).resolve()), compress=True,
                                copy=False)
    print(f"REFINED {mid} tris {raw['triangles']} -> {len(tris)} tex {size}")


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    main(argv)
