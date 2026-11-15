"""Mesh output shared by the generator, the build driver and the Blender stage.

Standard library only, so that it can also be imported by Blender's bundled Python
(which has no Pillow).  Contains:

  * atlas_uv / canvas_ab: where a material and position land in a generated atlas;
  * dae_bytes:            the project's COLLADA 1.4.1 writer (Blender 4.2+ has no
                          COLLADA exporter, and this writer produces exactly the subset
                          ATAK's loader is known to accept);
  * zip_bytes:            the model archive (one upper-case .DAE plus PNG at the root).
"""
from __future__ import annotations

import io
import zipfile
from xml.sax.saxutils import escape

ZIP_DATE = (2026, 1, 1, 0, 0, 0)
CANVASES = ("top", "side", "front", "rear")


def canvas_ab(canvas: str, x: float, y: float, z: float, length: float) -> tuple[float, float]:
    """Drawing coordinates of a point (shipped frame) on one of the four elevations."""
    s = z + length / 2.0
    if canvas == "top":
        return x, s
    if canvas == "side":
        return s, y
    return x, y                       # front, rear


def atlas_uv(mapping: dict, mat: str, a: float, b: float) -> tuple[float, float]:
    """UV of drawing coordinates (a, b) on material `mat` (canvas or swatch colour)."""
    atlas = mapping["atlas"]
    if mat in CANVASES:
        u0, u1, v0, v1, flip, w, h, rx, ry, rot = mapping["canvas"][mat]
        px = (a - u0) / (u1 - u0) * w
        py = ((v1 - b) if flip else (b - v0)) / (v1 - v0) * h
        px = min(max(px, 0.5), w - 0.5)
        py = min(max(py, 0.5), h - 0.5)
        ax, ay = (rx + py, ry + px) if rot else (rx + px, ry + py)
    else:
        cell, cols = mapping["cell"], mapping["cols"]
        i = mapping["swatch"][mat]
        ax = (i % cols + 0.5) * cell
        ay = (i // cols + 0.5) * cell
    return round(ax / atlas, 5), round(1.0 - ay / atlas, 5)


def dae_bytes(model_id: str, positions, normals, uvs, tris,
              tool: str = "atak-tw-vehicle-models modelgen") -> bytes:
    """COLLADA 1.4.1, Y_UP, metres, one mesh, one material, one diffuse texture.

    positions / normals / uvs are per-vertex lists (one index addresses all three);
    tris is a list of vertex index triples.  The texture is `<model_id>.png`.
    """
    tex = f"{model_id}.png"
    pos = " ".join(f"{p[0]:.4f} {p[1]:.4f} {p[2]:.4f}" for p in positions)
    nor = " ".join(f"{q[0]:.3f} {q[1]:.3f} {q[2]:.3f}" for q in normals)
    uvt = " ".join(f"{u:.5f} {t:.5f}" for u, t in uvs)
    idx = " ".join(f"{a} {b} {c}" for a, b, c in tris)
    n = len(positions)
    g = escape(model_id)
    return f"""<?xml version="1.0" encoding="utf-8"?>
<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">
  <asset>
    <contributor><authoring_tool>{escape(tool)}</authoring_tool></contributor>
    <created>2026-01-01T00:00:00Z</created>
    <modified>2026-01-01T00:00:00Z</modified>
    <unit name="meter" meter="1"/>
    <up_axis>Y_UP</up_axis>
  </asset>
  <library_images>
    <image id="tex" name="tex"><init_from>file://{tex}</init_from></image>
  </library_images>
  <library_effects>
    <effect id="fx">
      <profile_COMMON>
        <newparam sid="surf"><surface type="2D"><init_from>tex</init_from></surface></newparam>
        <newparam sid="samp"><sampler2D><source>surf</source></sampler2D></newparam>
        <technique sid="common">
          <lambert>
            <diffuse><texture texture="samp" texcoord="UV0"/></diffuse>
          </lambert>
        </technique>
      </profile_COMMON>
    </effect>
  </library_effects>
  <library_materials>
    <material id="mat" name="mat"><instance_effect url="#fx"/></material>
  </library_materials>
  <library_geometries>
    <geometry id="{g}-mesh" name="{g}">
      <mesh>
        <source id="{g}-pos">
          <float_array id="{g}-pos-a" count="{n * 3}">{pos}</float_array>
          <technique_common><accessor source="#{g}-pos-a" count="{n}" stride="3">
            <param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/>
          </accessor></technique_common>
        </source>
        <source id="{g}-nor">
          <float_array id="{g}-nor-a" count="{n * 3}">{nor}</float_array>
          <technique_common><accessor source="#{g}-nor-a" count="{n}" stride="3">
            <param name="X" type="float"/><param name="Y" type="float"/><param name="Z" type="float"/>
          </accessor></technique_common>
        </source>
        <source id="{g}-uv">
          <float_array id="{g}-uv-a" count="{n * 2}">{uvt}</float_array>
          <technique_common><accessor source="#{g}-uv-a" count="{n}" stride="2">
            <param name="S" type="float"/><param name="T" type="float"/>
          </accessor></technique_common>
        </source>
        <vertices id="{g}-vtx"><input semantic="POSITION" source="#{g}-pos"/></vertices>
        <triangles material="mat" count="{len(tris)}">
          <input semantic="VERTEX" source="#{g}-vtx" offset="0"/>
          <input semantic="NORMAL" source="#{g}-nor" offset="0"/>
          <input semantic="TEXCOORD" source="#{g}-uv" offset="0" set="0"/>
          <p>{idx}</p>
        </triangles>
      </mesh>
    </geometry>
  </library_geometries>
  <library_visual_scenes>
    <visual_scene id="scene" name="scene">
      <node id="{g}" name="{g}">
        <instance_geometry url="#{g}-mesh">
          <bind_material><technique_common>
            <instance_material symbol="mat" target="#mat">
              <bind_vertex_input semantic="UV0" input_semantic="TEXCOORD" input_set="0"/>
            </instance_material>
          </technique_common></bind_material>
        </instance_geometry>
      </node>
    </visual_scene>
  </library_visual_scenes>
  <scene><instance_visual_scene url="#scene"/></scene>
</COLLADA>
""".encode("utf-8")


def zip_bytes(model_id: str, dae: bytes, png: bytes) -> bytes:
    """Deterministic model archive: <id>.DAE and <id>.png at the root."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        # Upper-case .DAE on purpose: ATAK's ASSIMPSceneSpi does a case-sensitive
        # strstr(uri, ".dae") and applies an extra Google-Earth axis conversion when it
        # matches, which stands the model on its end.  All built-in models use .DAE.
        for name, data in ((f"{model_id}.DAE", dae), (f"{model_id}.png", png)):
            zi = zipfile.ZipInfo(name, ZIP_DATE)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            z.writestr(zi, data)
    return buf.getvalue()
