"""Concept massing models from the same rectangles as the SVG plan sheets.

The script uses only Blender's Python (bpy) and the standard library, so it runs
inside Blender 4.2 LTS and Blender 5.x. Geometry is in layout.json (feet). The
blend file stays Z-up meters. The glTF exporter writes Y-up meters.

From the repo root on Windows:

    "C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe" -b -P architect\\blender\\build_3d.py -- --all
    "C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe" -b -P architect\\blender\\build_3d.py -- --project CPS25087
"""

from __future__ import annotations

import argparse
import colorsys
import json
import math
import sys
import time
import traceback
from pathlib import Path

try:
    import bpy
    from mathutils import Vector
except ImportError:
    sys.stderr.write("Run this script inside Blender: blender -b -P architect/blender/build_3d.py -- --all\n")
    raise

# architect/blender/build_3d.py -> repo root. pathlib works on Windows and Linux.
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "output" / "architecture"

FT = 0.3048  # feet to meters
HERO_TURNTABLES = {"CPS25087", "CPS25051"}
FALLBACK_PALETTE = {
    "Core Academic": "#F3EFE4",
    "Special Education": "#E4F0E8",
    "Art & Music": "#F8E8DA",
    "Vocations & Technology": "#E4EAF3",
    "Health & Physical Education": "#E3F1F4",
    "Media Center": "#F3E7F4",
    "Auditorium & Drama": "#F6E4EC",
    "Dining & Food Service": "#F7F0D8",
    "Medical": "#F8E4E4",
    "Administration & Guidance": "#EFEAE3",
    "Custodial & Maintenance": "#E6E6E4",
    "Other": "#F4F4E4",
}
FALLBACK_CIRCULATION = {
    "corridor": "#F4F4F2",
    "stair": "#D9D3C5",
    "elevator": "#D5D8DE",
    "lobby": "#E7EFEA",
    "toilet": "#E4E8F2",
}


def main() -> None:
    args = _parse_args()
    started = time.perf_counter()
    print(f"Blender {bpy.app.version_string}")
    ids = _project_ids(args)
    failures = []
    for project_id in ids:
        project_started = time.perf_counter()
        try:
            build_project(project_id, turntable=project_id in HERO_TURNTABLES and not args.skip_turntable)
        except Exception as exc:
            traceback.print_exc()
            failures.append(f"{project_id}: {exc}")
            print(f"FAILED {project_id}: {exc}")
        else:
            elapsed = time.perf_counter() - project_started
            print(f"OK {project_id} in {elapsed:.1f}s")
    total = time.perf_counter() - started
    print(f"Total runtime {total:.1f}s for {len(ids)} project(s), {len(failures)} failure(s)")
    if failures:
        for line in failures:
            print(" ", line)
        sys.exit(1)


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Build Relance concept models from layout.json")
    parser.add_argument("--project", action="append", default=[], help="Capital-plan project_number. Repeatable.")
    parser.add_argument("--all", action="store_true", help="Every project that has layout.json")
    parser.add_argument("--skip-turntable", action="store_true", help="Skip the hero turntable movies")
    args = parser.parse_args(argv)
    if not args.all and not args.project:
        parser.error("Pass --all or --project CPS25087")
    return args


def _project_ids(args: argparse.Namespace) -> list[str]:
    if args.all:
        ids = []
        if not OUT.is_dir():
            raise SystemExit(f"No output folder at {OUT}. Run: python architect/run.py --layouts-only")
        for folder in sorted(OUT.iterdir()):
            if (folder / "layout.json").is_file():
                ids.append(folder.name)
        if not ids:
            raise SystemExit(f"No layout.json files under {OUT}. Run: python architect/run.py --layouts-only")
        return ids
    return list(args.project)


def build_project(project_id: str, turntable: bool) -> None:
    folder = OUT / project_id
    layout_path = folder / "layout.json"
    if not layout_path.is_file():
        raise FileNotFoundError(f"Missing {layout_path}. Run: python architect/run.py --layouts-only")
    layout = json.loads(layout_path.read_text(encoding="utf-8"))
    _reset_scene()
    scene = bpy.context.scene
    engine = _pick_engine(scene)
    _configure_world(scene)
    _configure_still(scene, 1600, 1000)
    _tune_engine(scene, engine, samples=8)
    print(f"{project_id}: engine {engine}, {layout.get('stories')} stories")

    palette = layout.get("palette") or FALLBACK_PALETTE
    circulation_palette = layout.get("circulation_palette") or FALLBACK_CIRCULATION
    materials = _MaterialLibrary(palette, circulation_palette)
    collection = _collection(scene, project_id)
    ftf = float(layout["floor_to_floor_ft"])
    stories = int(layout["stories"])
    scene["project_id"] = project_id
    scene["floor_to_floor_ft"] = ftf
    scene["source"] = "layout.json"

    for level in layout["levels"]:
        _build_level(collection, materials, level, ftf)

    _build_roofs(collection, materials, layout, ftf, stories)
    _build_site(collection, materials, layout)
    _add_sun()

    meshes = [obj for obj in collection.objects if obj.type == "MESH"]
    if not meshes:
        raise RuntimeError("Layout produced no mesh")
    center, corners = _bounds(meshes)
    camera = _place_camera(scene, center, corners)

    still = folder / "render.png"
    _render_still(scene, still)

    if turntable:
        _render_turntable(scene, camera, center, folder / "turntable.mp4")
        scene.frame_set(1)

    blend_path = folder / "model.blend"
    glb_path = folder / "model.glb"
    if hasattr(bpy.context.preferences.filepaths, "save_version"):
        bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path.resolve()))
    _export_glb(glb_path)

    _cut_top_floor(collection, stories, center)
    cutaway = folder / "render_cutaway.png"
    _render_still(scene, cutaway)

    _update_index(
        project_id,
        {
            "model_glb": _repo_rel(glb_path),
            "model_blend": _repo_rel(blend_path),
            "render": _repo_rel(still),
            "render_cutaway": _repo_rel(cutaway),
        },
    )


def _reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _available_engines(scene) -> set[str]:
    prop = scene.render.bl_rna.properties["engine"]
    return {item.identifier for item in prop.enum_items}


def _pick_engine(scene) -> str:
    available = _available_engines(scene)
    for ident in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "BLENDER_WORKBENCH"):
        if ident in available:
            scene.render.engine = ident
            _tune_engine(scene, ident, samples=16)
            return ident
    raise RuntimeError(f"No supported render engine in {sorted(available)}")


def _tune_engine(scene, ident: str, samples: int) -> None:
    eevee = getattr(scene, "eevee", None)
    if eevee is not None and ident != "BLENDER_WORKBENCH":
        for attr, value in (
            ("taa_render_samples", samples),
            ("taa_samples", min(8, samples)),
            ("use_raytracing", False),
            ("use_shadows", True),
            ("use_gtao", True),
        ):
            if hasattr(eevee, attr):
                try:
                    setattr(eevee, attr, value)
                except (TypeError, AttributeError):
                    pass
    shading = scene.display.shading
    if hasattr(shading, "light"):
        shading.light = "STUDIO"
    if hasattr(shading, "color_type"):
        shading.color_type = "MATERIAL"
    if hasattr(shading, "show_shadows"):
        shading.show_shadows = True
    try:
        scene.view_settings.view_transform = "Standard"
    except (TypeError, ValueError):
        pass


def _configure_world(scene) -> None:
    world = bpy.data.worlds.new("Relance")
    world.use_nodes = True
    scene.world = world
    background = world.node_tree.nodes.get("Background") if world.node_tree else None
    if background is not None:
        background.inputs[0].default_value = (1.0, 1.0, 1.0, 1.0)
        background.inputs[1].default_value = 0.55
    elif hasattr(world, "color"):
        world.color = (1.0, 1.0, 1.0)


def _configure_still(scene, width: int, height: int) -> None:
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.use_file_extension = True
    image = scene.render.image_settings
    image.file_format = "PNG"
    image.color_mode = "RGB"


def _collection(scene, name: str):
    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)
    return collection


class _MaterialLibrary:
    def __init__(self, palette: dict, circulation: dict):
        self._cache = {}
        self.palette = palette
        self.circulation = circulation
        self.wall = self._make("Wall", (0.82, 0.81, 0.78, 1.0))
        self.glass = self._make("Glass", (0.62, 0.78, 0.86, 1.0), alpha=0.45)
        self.slab = self._make("Slab", (0.70, 0.68, 0.64, 1.0))
        self.roof = self._make("Roof", (0.45, 0.48, 0.52, 1.0))
        self.site = self._make("Site", (0.70, 0.76, 0.68, 1.0))

    def room(self, room_type: str):
        hex_color = self.palette.get(room_type) or FALLBACK_PALETTE.get(room_type) or "#E6E6E6"
        # Sheet fills are very light. The same hues are deepened here so the volumes
        # read against a white background.
        return self._make(room_type, _deepen(_hex(hex_color)))

    def circulation_kind(self, kind: str):
        hex_color = self.circulation.get(kind) or FALLBACK_CIRCULATION.get(kind) or "#E6E6E6"
        return self._make(f"circ-{kind}", _deepen(_hex(hex_color), value=0.72, saturation=0.12))

    def _make(self, name: str, rgba, alpha: float = 1.0):
        key = (name, alpha)
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        material = bpy.data.materials.new(name[:60])
        material.use_nodes = True
        material.diffuse_color = rgba
        principled = None
        if material.node_tree is not None:
            for node in material.node_tree.nodes:
                if node.type == "BSDF_PRINCIPLED":
                    principled = node
                    break
        if principled is not None:
            if "Base Color" in principled.inputs:
                principled.inputs["Base Color"].default_value = rgba
            if "Roughness" in principled.inputs:
                principled.inputs["Roughness"].default_value = 0.72
            # A little emission keeps the sheet color visible under the sun.
            # EEVEE Next calls this Emission Color; older builds use Emission.
            for socket_name in ("Emission Color", "Emission"):
                if socket_name in principled.inputs:
                    principled.inputs[socket_name].default_value = rgba
                    break
            if "Emission Strength" in principled.inputs:
                principled.inputs["Emission Strength"].default_value = 0.0
            if alpha < 1.0 and "Alpha" in principled.inputs:
                principled.inputs["Alpha"].default_value = alpha
        if alpha < 1.0:
            if hasattr(material, "blend_method"):
                try:
                    material.blend_method = "BLEND"
                except (TypeError, AttributeError):
                    pass
            if hasattr(material, "surface_render_method"):
                try:
                    material.surface_render_method = "BLENDED"
                except (TypeError, AttributeError):
                    pass
        self._cache[key] = material
        return material


def _build_level(collection, materials, level: dict, ftf: float) -> None:
    index = int(level["level"])
    slab_z = (index - 1) * ftf
    slab_t = 0.75
    room_z = slab_z + slab_t
    room_h = max(8.0, ftf - slab_t - 0.35)
    rooms = level.get("rooms") or []
    circulation = level.get("circulation") or []
    xs, ys = [], []
    for item in rooms + circulation:
        width = float(item["w"])
        depth = float(item["h"])
        if width <= 0 or depth <= 0:
            continue
        xs.extend((float(item["x"]), float(item["x"]) + width))
        ys.extend((float(item["y"]), float(item["y"]) + depth))
    if xs:
        _add_box(
            collection,
            f"L{index} slab",
            min(xs) - 0.6,
            min(ys) - 0.6,
            slab_z,
            (max(xs) - min(xs)) + 1.2,
            (max(ys) - min(ys)) + 1.2,
            slab_t,
            materials.slab,
            "slab",
            index,
        )
    for room in rooms:
        _build_room(collection, materials, room, room_z, room_h, index, rooms)
    for item in circulation:
        _build_circulation(collection, materials, item, room_z, room_h, index)


def _build_room(collection, materials, room: dict, z: float, height: float, level: int, rooms: list) -> None:
    x = float(room["x"])
    y = float(room["y"])
    w = float(room["w"])
    h = float(room["h"])
    if w <= 0 or h <= 0:
        return
    inset = 0.12 if w > 1.0 and h > 1.0 else 0.0
    number = room.get("number") or ""
    label = f"L{level} {number} {room['name']}".strip()
    _add_box(
        collection,
        label,
        x + inset,
        y + inset,
        z,
        w - 2 * inset,
        h - 2 * inset,
        height,
        materials.room(room.get("room_type") or ""),
        "room",
        level,
    )
    _add_empty(collection, label, x + w / 2, y + h / 2, z + height * 0.55, room)
    thickness = 0.4
    sides = _exposed_sides(room, rooms)
    for side in sides:
        _add_window_wall(collection, materials, room, side, z, height, thickness, level)


def _exposed_sides(room: dict, rooms: list) -> list[str]:
    side = room.get("side") or ""
    exposed = []
    if side == "block":
        exposed.extend(("N", "S", "E", "W"))
    elif side == "N":
        exposed.append("N")
    elif side == "S":
        exposed.append("S")
    else:
        exposed.extend(("N", "S"))
    if "E" not in exposed and _edge_open(room, rooms, "E"):
        exposed.append("E")
    if "W" not in exposed and _edge_open(room, rooms, "W"):
        exposed.append("W")
    return exposed


def _edge_open(room: dict, rooms: list, side: str, tol: float = 1.0) -> bool:
    x = float(room["x"])
    y = float(room["y"])
    w = float(room["w"])
    h = float(room["h"])
    for other in rooms:
        if other is room:
            continue
        ox = float(other["x"])
        oy = float(other["y"])
        ow = float(other["w"])
        oh = float(other["h"])
        if side == "E" and abs(ox - (x + w)) < tol and _overlap(y, y + h, oy, oy + oh):
            return False
        if side == "W" and abs((ox + ow) - x) < tol and _overlap(y, y + h, oy, oy + oh):
            return False
        if side == "N" and abs(oy - (y + h)) < tol and _overlap(x, x + w, ox, ox + ow):
            return False
        if side == "S" and abs((oy + oh) - y) < tol and _overlap(x, x + w, ox, ox + ow):
            return False
    return True


def _overlap(a0: float, a1: float, b0: float, b1: float) -> bool:
    return min(a1, b1) - max(a0, b0) > 0.5


def _add_window_wall(collection, materials, room, side: str, z: float, height: float, thickness: float, level: int) -> None:
    x = float(room["x"])
    y = float(room["y"])
    w = float(room["w"])
    h = float(room["h"])
    if side == "N":
        origin = (x, y + h, w, thickness)
        along_x = True
    elif side == "S":
        origin = (x, y - thickness, w, thickness)
        along_x = True
    elif side == "E":
        origin = (x + w, y, thickness, h)
        along_x = False
    else:
        origin = (x - thickness, y, thickness, h)
        along_x = False
    wx, wy, ww, wd = origin
    name = f"L{level} wall {room.get('number') or room['name']} {side}"
    length = ww if along_x else wd
    sill = 3.0
    head = min(8.0, height - 0.8)
    if length < 7.0 or head < sill + 1.2:
        _add_box(collection, name, wx, wy, z, ww, wd, height, materials.wall, "wall", level)
        return
    margin = 1.1
    _add_box(collection, name + " sill", wx, wy, z, ww, wd, sill, materials.wall, "wall", level)
    _add_box(collection, name + " head", wx, wy, z + head, ww, wd, height - head, materials.wall, "wall", level)
    if along_x:
        _add_box(collection, name + " jamb L", wx, wy, z + sill, margin, wd, head - sill, materials.wall, "wall", level)
        _add_box(collection, name + " jamb R", wx + ww - margin, wy, z + sill, margin, wd, head - sill, materials.wall, "wall", level)
        _add_box(
            collection,
            name + " glass",
            wx + margin,
            wy,
            z + sill,
            ww - 2 * margin,
            wd,
            head - sill,
            materials.room(room.get("room_type") or ""),
            "window",
            level,
        )
    else:
        _add_box(collection, name + " jamb L", wx, wy, z + sill, ww, margin, head - sill, materials.wall, "wall", level)
        _add_box(collection, name + " jamb R", wx, wy + wd - margin, z + sill, ww, margin, head - sill, materials.wall, "wall", level)
        _add_box(
            collection,
            name + " glass",
            wx,
            wy + margin,
            z + sill,
            ww,
            wd - 2 * margin,
            head - sill,
            materials.room(room.get("room_type") or ""),
            "window",
            level,
        )


def _build_circulation(collection, materials, item: dict, z: float, height: float, level: int) -> None:
    kind = item.get("kind") or "corridor"
    x = float(item["x"])
    y = float(item["y"])
    w = float(item["w"])
    h = float(item["h"])
    if w <= 0 or h <= 0:
        return
    material = materials.circulation_kind(kind)
    if kind in {"stair", "elevator"}:
        _add_box(collection, f"L{level} {item['name']}", x, y, z, w, h, height, material, kind, level)
    elif kind == "toilet":
        _add_box(collection, f"L{level} {item['name']}", x, y, z, w, h, min(height, 9.0), material, kind, level)
    else:
        # Corridor and lobby read as floor, not as a solid that hides the rooms.
        _add_box(collection, f"L{level} {item['name']}", x, y, z, w, h, 0.12, material, kind, level)


def _build_roofs(collection, materials, layout: dict, ftf: float, stories: int) -> None:
    levels = layout["levels"]
    top = next((level for level in levels if int(level["level"]) == stories), None)
    if top is None:
        return
    top_bounds = _rect_bounds((top.get("rooms") or []) + (top.get("circulation") or []))
    if top_bounds is not None:
        x0, y0, x1, y1 = top_bounds
        overhang = 1.4
        _add_box(
            collection,
            "Roof",
            x0 - overhang,
            y0 - overhang,
            stories * ftf,
            (x1 - x0) + 2 * overhang,
            (y1 - y0) + 2 * overhang,
            0.7,
            materials.roof,
            "roof",
            stories,
        )
    for level in levels:
        index = int(level["level"])
        if index >= stories:
            continue
        for room in level.get("rooms") or []:
            if room.get("side") != "block":
                continue
            if top_bounds is not None and _inside(room, top_bounds, margin=6.0):
                continue
            x = float(room["x"])
            y = float(room["y"])
            w = float(room["w"])
            h = float(room["h"])
            _add_box(
                collection,
                f"L{index} roof {room.get('number') or room['name']}",
                x - 0.8,
                y - 0.8,
                index * ftf,
                w + 1.6,
                h + 1.6,
                0.55,
                materials.roof,
                "roof",
                index,
            )


def _build_site(collection, materials, layout: dict) -> None:
    bounds = layout.get("bounds_ft") or {}
    if not bounds:
        return
    margin = 28.0
    x0 = float(bounds["x0"]) - margin
    y0 = float(bounds["y0"]) - margin
    x1 = float(bounds["x1"]) + margin
    y1 = float(bounds["y1"]) + margin
    _add_box(
        collection,
        "Site",
        x0,
        y0,
        -0.35,
        x1 - x0,
        y1 - y0,
        0.3,
        materials.site,
        "site",
        0,
    )


def _rect_bounds(items: list) -> tuple[float, float, float, float] | None:
    xs, ys = [], []
    for item in items:
        w = float(item["w"])
        h = float(item["h"])
        if w <= 0 or h <= 0:
            continue
        xs.extend((float(item["x"]), float(item["x"]) + w))
        ys.extend((float(item["y"]), float(item["y"]) + h))
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def _inside(room: dict, bounds: tuple[float, float, float, float], margin: float) -> bool:
    x0, y0, x1, y1 = bounds
    cx = float(room["x"]) + float(room["w"]) / 2
    cy = float(room["y"]) + float(room["h"]) / 2
    return (x0 - margin) <= cx <= (x1 + margin) and (y0 - margin) <= cy <= (y1 + margin)


def _add_box(collection, name, x, y, z, w, d, h, material, kind: str, level: int):
    """x, y, z, w, d, h are feet. The mesh is stored in meters, Z up."""
    if w == 0 or d == 0 or h == 0:
        return None
    x_m, y_m, z_m = x * FT, y * FT, z * FT
    w_m, d_m, h_m = w * FT, d * FT, h * FT
    mesh = bpy.data.meshes.new(name[:60])
    verts = [
        (x_m, y_m, z_m),
        (x_m + w_m, y_m, z_m),
        (x_m + w_m, y_m + d_m, z_m),
        (x_m, y_m + d_m, z_m),
        (x_m, y_m, z_m + h_m),
        (x_m + w_m, y_m, z_m + h_m),
        (x_m + w_m, y_m + d_m, z_m + h_m),
        (x_m, y_m + d_m, z_m + h_m),
    ]
    faces = [
        (0, 1, 2, 3),
        (4, 7, 6, 5),
        (0, 4, 5, 1),
        (1, 5, 6, 2),
        (2, 6, 7, 3),
        (3, 7, 4, 0),
    ]
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    if material is not None:
        mesh.materials.append(material)
    obj = bpy.data.objects.new(name[:60], mesh)
    obj["relance_kind"] = kind
    obj["relance_level"] = int(level)
    obj["relance_name"] = name
    collection.objects.link(obj)
    return obj


def _add_empty(collection, name: str, x: float, y: float, z: float, room: dict) -> None:
    empty = bpy.data.objects.new(name[:60], None)
    empty.empty_display_type = "PLAIN_AXES"
    empty.empty_display_size = 0.35
    empty.location = (x * FT, y * FT, z * FT)
    empty["room_name"] = room.get("name") or ""
    empty["room_number"] = room.get("number") or ""
    empty["room_type"] = room.get("room_type") or ""
    empty["net_sf"] = float(room.get("net_sf") or 0)
    collection.objects.link(empty)


def _add_sun() -> None:
    light = bpy.data.lights.new("Sun", "SUN")
    light.energy = 3.2
    if hasattr(light, "angle"):
        light.angle = math.radians(8)
    sun = bpy.data.objects.new("Sun", light)
    sun.rotation_euler = (math.radians(48), math.radians(6), math.radians(32))
    bpy.context.scene.collection.objects.link(sun)


def _bounds(objects) -> tuple[Vector, list[Vector]]:
    xs, ys, zs = [], [], []
    objects = [obj for obj in objects if obj.get("relance_kind") != "site"]
    if not objects:
        raise RuntimeError("No building mesh to frame")
    for obj in objects:
        for corner in obj.bound_box:
            point = obj.matrix_world @ Vector(corner)
            xs.append(point.x)
            ys.append(point.y)
            zs.append(point.z)
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    min_z, max_z = min(zs), max(zs)
    center = Vector(((min_x + max_x) / 2, (min_y + max_y) / 2, (min_z + max_z) / 2))
    corners = []
    for x in (min_x, max_x):
        for y in (min_y, max_y):
            for z in (min_z, max_z):
                corners.append(Vector((x, y, z)))
    return center, corners


def _place_camera(scene, center: Vector, corners: list[Vector]):
    camera_data = bpy.data.cameras.new("Camera")
    camera_data.type = "ORTHO"
    camera_data.clip_start = 0.1
    camera_data.clip_end = 5000.0
    camera = bpy.data.objects.new("Camera", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    # Southeast, looking northwest, so the south and east walls face the camera.
    # +X is east and +Y is north, matching the plan sheets.
    # Steeper than a street-level view so the floor plates and the plan colors both read.
    direction = Vector((0.72, -0.78, 1.15)).normalized()
    span = 40.0
    if corners:
        span = max((corner - center).length for corner in corners)
    camera.location = center + direction * (span * 3.0)
    _look_at(camera, center)
    camera.data.ortho_scale = _ortho_scale(scene, camera, corners)
    return camera


def _look_at(obj, target: Vector) -> None:
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _ortho_scale(scene, camera, corners: list[Vector]) -> float:
    inverse = camera.matrix_world.inverted()
    xs, ys = [], []
    for corner in corners:
        local = inverse @ corner
        xs.append(local.x)
        ys.append(local.y)
    width = max(xs) - min(xs)
    height = max(ys) - min(ys)
    aspect = scene.render.resolution_x / scene.render.resolution_y
    # ortho_scale is the visible width when the frame is wider than it is tall.
    return max(width, height * aspect) * 1.18


def _render_still(scene, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(path.resolve())
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.frame_set(scene.frame_start)
    try:
        bpy.ops.render.render(write_still=True)
    except Exception as exc:
        if scene.render.engine == "BLENDER_WORKBENCH":
            raise
        print(f"Render with {scene.render.engine} failed ({exc}); falling back to Workbench")
        scene.render.engine = "BLENDER_WORKBENCH"
        _tune_engine(scene, "BLENDER_WORKBENCH", samples=1)
        bpy.ops.render.render(write_still=True)
    if not path.is_file():
        raise RuntimeError(f"Render was not written to {path}")
    _flatten_on_white(path)


def _flatten_on_white(path: Path) -> None:
    """EEVEE's world is the backdrop. Composite the transparent render onto white."""
    image = bpy.data.images.load(str(path.resolve()), check_existing=False)
    pixels = list(image.pixels)
    for index in range(0, len(pixels), 4):
        alpha = pixels[index + 3]
        pixels[index] = pixels[index] * alpha + (1.0 - alpha)
        pixels[index + 1] = pixels[index + 1] * alpha + (1.0 - alpha)
        pixels[index + 2] = pixels[index + 2] * alpha + (1.0 - alpha)
        pixels[index + 3] = 1.0
    image.pixels = pixels
    image.filepath_raw = str(path.resolve())
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)


def _render_turntable(scene, camera, center: Vector, path: Path) -> None:
    frames = 24 * 7  # 7 seconds at 24 fps, inside the 6-8 second request
    scene.frame_start = 1
    scene.frame_end = frames
    scene.render.fps = 24
    scene.render.fps_base = 1.0
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    _tune_engine(scene, scene.render.engine, samples=4)
    camera.data.ortho_scale = _ortho_scale(scene, camera, _mesh_corners(scene))

    pivot = bpy.data.objects.new("Turntable", None)
    pivot.location = center
    scene.collection.objects.link(pivot)
    world = camera.matrix_world.copy()
    camera.parent = pivot
    camera.matrix_world = world
    pivot.rotation_euler = (0.0, 0.0, 0.0)
    pivot.keyframe_insert(data_path="rotation_euler", frame=1)
    pivot.rotation_euler = (0.0, 0.0, math.tau)
    pivot.keyframe_insert(data_path="rotation_euler", frame=frames)
    _linear_keys(pivot)

    scene.render.filepath = str(path.with_suffix("").resolve())
    scene.render.use_file_extension = True
    image = scene.render.image_settings
    image.file_format = "FFMPEG"
    ffmpeg = scene.render.ffmpeg
    if hasattr(ffmpeg, "format"):
        ffmpeg.format = "MPEG4"
    if hasattr(ffmpeg, "codec"):
        ffmpeg.codec = "H264"
    if hasattr(ffmpeg, "constant_rate_factor"):
        ffmpeg.constant_rate_factor = "MEDIUM"
    if hasattr(ffmpeg, "ffmpeg_preset"):
        try:
            ffmpeg.ffmpeg_preset = "REALTIME"
        except (TypeError, ValueError):
            pass
    # The movie cannot be flattened frame by frame cheaply, so the world itself is white.
    scene.render.film_transparent = False
    background = None
    if scene.world and scene.world.node_tree:
        background = scene.world.node_tree.nodes.get("Background")
    if background is not None:
        background.inputs[0].default_value = (1.0, 1.0, 1.0, 1.0)
        background.inputs[1].default_value = 1.0
    print(f"Turntable {frames} frames with {scene.render.engine}")
    bpy.ops.render.render(animation=True)
    written = path if path.is_file() else path.with_suffix(".mp4")
    if written != path and written.is_file():
        written.replace(path)
    if not path.is_file():
        # Blender sometimes appends the container even when the stem already had it.
        matches = list(path.parent.glob(path.stem + "*.mp4"))
        if len(matches) == 1:
            matches[0].replace(path)
    if not path.is_file():
        raise RuntimeError(f"Turntable was not written to {path}")
    # Restore the still-image size for the cutaway that follows.
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1000
    scene.frame_set(1)


def _mesh_corners(scene) -> list[Vector]:
    meshes = [obj for obj in scene.objects if obj.type == "MESH" and not obj.hide_render]
    _center, corners = _bounds(meshes)
    return corners


def _linear_keys(obj) -> None:
    animation = obj.animation_data
    action = animation.action if animation is not None else None
    if action is None:
        return
    fcurves = []
    if hasattr(action, "fcurves"):
        fcurves.extend(action.fcurves)
    # Blender 4.4+ slotted actions. 5.x keeps the layer strip channelbag.
    for layer in getattr(action, "layers", []) or []:
        for strip in getattr(layer, "strips", []) or []:
            bag = getattr(strip, "channelbag", None)
            if bag is not None and hasattr(bag, "fcurves"):
                fcurves.extend(bag.fcurves)
            for channel in getattr(strip, "channels", []) or []:
                bag = getattr(channel, "bag", None) or getattr(channel, "channelbag", None)
                if bag is not None and hasattr(bag, "fcurves"):
                    fcurves.extend(bag.fcurves)
    for curve in fcurves:
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"


def _cut_top_floor(collection, stories: int, center: Vector) -> None:
    """Hide the top roof and cut away the camera-facing half of the top floor."""
    normal = Vector((1.0, -1.0, 0.0)).normalized()
    plane_co = center.copy()
    # Cut through the top-floor plan center, not the whole-building center, so a
    # one-story gym off to the side does not slide the section off the classrooms.
    top = [obj for obj in collection.objects if obj.get("relance_level") == stories and obj.type == "MESH"]
    if top:
        top_center, _corners = _bounds(top)
        plane_co = top_center
    for obj in list(collection.objects):
        kind = obj.get("relance_kind")
        level = obj.get("relance_level")
        if kind == "roof" and level == stories:
            obj.hide_render = True
            continue
        if obj.type != "MESH" or level != stories:
            continue
        if kind == "site":
            continue
        _bisect_away(obj, plane_co, normal)


def _bisect_away(obj, plane_co: Vector, plane_no: Vector) -> None:
    import bmesh

    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
    if not geom:
        bm.free()
        return
    local_co = obj.matrix_world.inverted() @ plane_co
    local_no = (obj.matrix_world.inverted().to_3x3() @ plane_no).normalized()
    bmesh.ops.bisect_plane(
        bm,
        geom=geom,
        plane_co=local_co,
        plane_no=local_no,
        clear_outer=True,
        clear_inner=False,
    )
    bm.to_mesh(mesh)
    mesh.update()
    bm.free()


def _export_glb(path: Path) -> None:
    operator = bpy.ops.export_scene.gltf
    properties = {prop.identifier for prop in operator.get_rna_type().properties}
    kwargs = {
        "filepath": str(path.resolve()),
        "export_format": "GLB",
        "export_yup": True,
        "use_selection": False,
        "export_apply": True,
        "export_animations": False,
        "export_cameras": False,
        "export_lights": False,
        "export_materials": "EXPORT",
        "export_image_format": "NONE",
        "export_texcoords": True,
    }
    accepted = {key: value for key, value in kwargs.items() if key in properties or key == "filepath"}
    # filepath is always accepted as an operator argument even if RNA lists it.
    accepted["filepath"] = kwargs["filepath"]
    operator(**accepted)
    if not path.is_file():
        raise RuntimeError(f"glTF was not written to {path}")


def _update_index(project_id: str, fields: dict) -> None:
    index_path = OUT / "index.json"
    if not index_path.is_file():
        print(f"No index.json at {index_path}; model files were still written")
        return
    payload = json.loads(index_path.read_text(encoding="utf-8"))
    for project in payload.get("projects", []):
        if project.get("project_id") == project_id:
            project.update(fields)
            break
    else:
        print(f"{project_id} is not in index.json")
        return
    index_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _repo_rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT).as_posix()


def _hex(value: str) -> tuple[float, float, float, float]:
    text = value.lstrip("#")
    red = int(text[0:2], 16) / 255
    green = int(text[2:4], 16) / 255
    blue = int(text[4:6], 16) / 255
    return (red, green, blue, 1.0)


def _deepen(color, value: float = 0.58, saturation: float = 0.34):
    hue, _sat, _val = colorsys.rgb_to_hsv(color[0], color[1], color[2])
    red, green, blue = colorsys.hsv_to_rgb(hue, saturation, value)
    return (red, green, blue, 1.0)


if __name__ == "__main__":
    main()
