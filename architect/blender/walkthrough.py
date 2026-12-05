"""Walkthrough movies for Relance concept models.

Open the project blend, then this script. From the repo root on Windows:

    "C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe" -b output\\architecture\\CPS25087\\model.blend -P architect\\blender\\walkthrough.py -- --project CPS25087

Blender 4.2 LTS uses the same flags. The camera rides a bezier curve (follow-path)
and aims with a track-to empty. Interior samples stay on corridor centerlines.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import traceback
from pathlib import Path

try:
    import bpy
    from mathutils import Vector
except ImportError:
    sys.stderr.write(
        "Run inside Blender: blender -b model.blend -P architect/blender/walkthrough.py -- --project CPS25087\n"
    )
    raise

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "output" / "architecture"
FT = 0.3048
FPS = 24
EYE_M = 1.6


def main() -> None:
    args = _parse_args()
    print(f"Blender {bpy.app.version_string}")
    try:
        build_walkthrough(args.project, seconds=args.seconds, samples=args.samples, engine=args.engine)
    except Exception:
        traceback.print_exc()
        sys.exit(1)


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser(description="Render a Relance walkthrough")
    parser.add_argument("--project", required=True, help="Capital-plan project_number, for example CPS25087")
    parser.add_argument("--seconds", type=float, default=40.0, help="Length of the movie")
    parser.add_argument("--samples", type=int, default=1, help="EEVEE samples per frame")
    parser.add_argument("--engine", default="", help="Force a render engine identifier")
    return parser.parse_args(argv)


def build_walkthrough(project_id: str, seconds: float, samples: int, engine: str = "") -> None:
    folder = OUT / project_id
    layout = json.loads((folder / "layout.json").read_text(encoding="utf-8"))
    program = json.loads((folder / "program.json").read_text(encoding="utf-8"))
    cost = _planning_cost(project_id)
    scene = bpy.context.scene
    _stop_existing_animation(scene)
    engine = _pick_engine(scene, samples, forced=engine)
    _white_world(scene)
    frames = max(int(round(seconds * FPS)), FPS * 8)
    scene.render.fps = FPS
    scene.render.fps_base = 1.0
    scene.frame_start = 1
    scene.frame_end = frames
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.use_motion_blur = False
    print(f"{project_id}: {engine}, {frames} frames, {layout.get('school_name')}", flush=True)

    camera = _prepare_camera(scene)
    points, phases = _waypoints(layout)
    _assert_inside(points, layout)
    curve_obj = _build_curve(points)
    target = _track_target(camera, curve_obj)
    _key_offsets(camera, target, curve_obj, points, phases, frames, layout)
    _title_card(camera, layout, program, cost, frames)
    _room_labels(layout, camera)
    groups = _group_meshes()
    groups["base"] = _join_group(groups["base"], "WalkBase")
    groups["upper"] = _join_group(groups["upper"], "WalkUpper")
    groups["roof"] = _join_group(groups["roof"], "WalkRoofs")
    _key_visibility(groups, phases, frames, layout)
    _aim_overrides(target, points, phases, frames, layout)

    poster = folder / "walkthrough_poster.png"
    movie = folder / "walkthrough.mp4"
    _render_poster(scene, poster, frame=max(12, int(FPS * 1.2)))
    _render_movie(scene, movie)
    _update_index(project_id, _repo_rel(movie))
    print(f"Wrote {movie} ({movie.stat().st_size / 1_048_576:.1f} MB)")


def _planning_cost(project_id: str):
    path = ROOT / "output" / "projects.json"
    if not path.is_file():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    for project in payload.get("projects", []):
        if project.get("project_id") == project_id:
            cost = project.get("cost") or {}
            return cost.get("total_usd")
    return None


def _stop_existing_animation(scene) -> None:
    camera = scene.camera
    if camera is not None and camera.parent is not None:
        world = camera.matrix_world.copy()
        camera.parent = None
        camera.matrix_world = world
    for obj in bpy.data.objects:
        if obj.animation_data is not None:
            obj.animation_data_clear()


def _available_engines(scene) -> set[str]:
    prop = scene.render.bl_rna.properties["engine"]
    return {item.identifier for item in prop.enum_items}


def _pick_engine(scene, samples: int, forced: str = "") -> str:
    available = _available_engines(scene)
    chosen = "BLENDER_WORKBENCH"
    if forced and forced in available:
        chosen = forced
    else:
        for ident in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "BLENDER_WORKBENCH"):
            if ident in available:
                chosen = ident
                break
    scene.render.engine = chosen
    eevee = getattr(scene, "eevee", None)
    if eevee is not None and chosen != "BLENDER_WORKBENCH":
        for attr, value in (
            ("taa_render_samples", max(1, samples)),
            ("taa_samples", 1),
            ("use_raytracing", False),
            ("use_shadows", False),
            ("use_gtao", False),
            ("use_bloom", False),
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
    return chosen


def _white_world(scene) -> None:
    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("Walkthrough")
        scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background") if world.node_tree else None
    if background is not None:
        background.inputs[0].default_value = (1.0, 1.0, 1.0, 1.0)
        background.inputs[1].default_value = 1.0
    scene.render.film_transparent = False


def _prepare_camera(scene):
    camera = scene.camera
    if camera is None:
        data = bpy.data.cameras.new("Walkthrough")
        camera = bpy.data.objects.new("Walkthrough", data)
        scene.collection.objects.link(camera)
        scene.camera = camera
    camera.data.type = "PERSP"
    camera.data.lens = 22
    camera.data.clip_start = 0.05
    camera.data.clip_end = 2000.0
    for constraint in list(camera.constraints):
        camera.constraints.remove(constraint)
    return camera


def _waypoints(layout: dict) -> tuple[list[Vector], list[tuple[str, int]]]:
    """Return meter points and (phase, point_index) markers. Phases sum to the whole path."""
    ftf = float(layout["floor_to_floor_ft"])
    bounds = layout["bounds_ft"]
    level1 = layout["levels"][0]
    level2 = layout["levels"][1] if len(layout["levels"]) > 1 else None
    corridor = _main_corridor(level1)
    lobby = _first(level1, "lobby")
    eye1 = _eye_ft(1, ftf)
    eye2 = _eye_ft(2, ftf)
    along = _centerline(corridor)
    start, end = along
    # Walk from the end nearer the lobby toward the far end, then back to a rise point.
    if lobby is not None:
        lobby_center = _center_ft(lobby)
        if (start - _xy(lobby_center)).length > (end - _xy(lobby_center)).length:
            start, end = end, start
    entrance = _entrance_ft(level1, lobby, start)
    gym = _feature_room(level1, ("gymnasium",))
    center = Vector(((float(bounds["x0"]) + float(bounds["x1"])) / 2, (float(bounds["y0"]) + float(bounds["y1"])) / 2, 0.0))
    span = max(float(bounds["x1"]) - float(bounds["x0"]), float(bounds["y1"]) - float(bounds["y0"]))
    radius = span * 0.55 + 24.0
    orbit_z = max(eye1 + 8.0, float(layout["stories"]) * ftf * 0.42)
    orbit = []
    # Approach the west entrance from the south, staying outside the footprint.
    for step in range(9):
        angle = math.radians(250 - step * 9)
        orbit.append(Vector((center.x + math.cos(angle) * radius, center.y + math.sin(angle) * radius, orbit_z)))
    orbit.append(Vector((entrance.x, entrance.y, orbit_z)))
    door = _center_ft(lobby) if lobby is not None else Vector((start.x, start.y, 0.0))
    orbit.append(Vector((door.x, door.y, eye1)))

    outbound = _march(start, end, 18.0, eye1)
    if gym is not None and _can_enter(gym, level1):
        gym_center = _center_ft(gym)
        outbound.append(Vector((gym_center.x, gym_center.y, eye1)))
    inbound_end = start.lerp(end, 0.28)
    inbound_end.z = eye1
    back = _march(outbound[-1], inbound_end, 22.0, eye1)
    rise_top = Vector((inbound_end.x, inbound_end.y, eye2 if level2 is not None else eye1 + ftf))
    rise = [inbound_end, inbound_end.lerp(rise_top, 0.5), rise_top]
    if level2 is not None:
        corridor2 = _matching_corridor(level2, corridor)
        line2 = _centerline(corridor2)
        a, b = line2
        if (a - inbound_end).length > (b - inbound_end).length:
            a, b = b, a
        level2_pts = _march(Vector((inbound_end.x, inbound_end.y, eye2)), b, 24.0, eye2)
    else:
        level2_pts = [rise_top, Vector((rise_top.x + 12.0, rise_top.y, rise_top.z))]
    pull_z = float(layout["stories"]) * ftf + 18.0
    pullback = [
        Vector((rise_top.x, rise_top.y, pull_z)),
        Vector((center.x, float(bounds["y0"]) - 48.0, pull_z)),
        Vector((float(bounds["x1"]) + 28.0, float(bounds["y0"]) - 36.0, float(layout["stories"]) * ftf * 0.72)),
    ]
    labeled = [
        ("exterior", orbit),
        ("walk", outbound + back[1:]),
        ("rise", rise[1:]),
        ("level2", level2_pts[1:] if len(level2_pts) > 1 else level2_pts),
        ("pullback", pullback),
    ]
    points: list[Vector] = []
    phases: list[tuple[str, int]] = []
    for name, pts in labeled:
        phases.append((name, len(points)))
        for point in pts:
            points.append(Vector((point.x * FT, point.y * FT, point.z * FT)))
    phases.append(("end", len(points)))
    return points, phases


def _eye_ft(level: int, ftf: float) -> float:
    return (level - 1) * ftf + 0.75 + EYE_M / FT


def _center_ft(rect: dict) -> Vector:
    return Vector((float(rect["x"]) + float(rect["w"]) / 2, float(rect["y"]) + float(rect["h"]) / 2, 0.0))


def _xy(point: Vector) -> Vector:
    return Vector((point.x, point.y, 0.0))


def _main_corridor(level: dict) -> dict:
    corridors = [item for item in level["circulation"] if item["kind"] == "corridor"]
    if not corridors:
        raise RuntimeError("Layout has no corridor")
    lobby = _first(level, "lobby")

    def score(item: dict) -> float:
        length = max(float(item["w"]), float(item["h"]))
        if lobby is None:
            return length
        return length - 2.0 * _distance_to_rect(_center_ft(lobby), item)

    return max(corridors, key=score)


def _matching_corridor(level: dict, reference: dict) -> dict:
    corridors = [item for item in level["circulation"] if item["kind"] == "corridor"]
    if not corridors:
        return reference
    ref = _center_ft(reference)
    return min(corridors, key=lambda item: _distance_to_rect(ref, item) - max(float(item["w"]), float(item["h"])) * 0.01)


def _gap(a: Vector, b: Vector) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def _distance_to_rect(point: Vector, rect: dict) -> float:
    x = min(max(point.x, float(rect["x"])), float(rect["x"]) + float(rect["w"]))
    y = min(max(point.y, float(rect["y"])), float(rect["y"]) + float(rect["h"]))
    return math.hypot(point.x - x, point.y - y)


def _centerline(corridor: dict) -> tuple[Vector, Vector]:
    x = float(corridor["x"])
    y = float(corridor["y"])
    w = float(corridor["w"])
    h = float(corridor["h"])
    inset = 6.0
    if w >= h:
        cy = y + h / 2
        return Vector((x + inset, cy, 0.0)), Vector((x + w - inset, cy, 0.0))
    cx = x + w / 2
    return Vector((cx, y + inset, 0.0)), Vector((cx, y + h - inset, 0.0))


def _march(start: Vector, end: Vector, step: float, z: float) -> list[Vector]:
    delta = end - start
    length = math.hypot(delta.x, delta.y) or 1.0
    count = max(2, int(math.ceil(length / step)) + 1)
    points = []
    for index in range(count):
        mix = index / (count - 1)
        point = start.lerp(end, mix)
        point.z = z
        points.append(point)
    return points


def _first(level: dict, kind: str):
    for item in level["circulation"]:
        if item["kind"] == kind:
            return item
    return None


def _entrance_ft(level: dict, lobby: dict | None, corridor_start: Vector) -> Vector:
    eye = corridor_start.z or 6.0
    if lobby is None:
        return Vector((corridor_start.x, corridor_start.y, eye))
    blockers = [item for item in level["circulation"] if item["kind"] in {"stair", "elevator"}]
    y = float(lobby["y"]) + float(lobby["h"]) / 2
    x = float(lobby["x"]) - 2.0
    for _ in range(8):
        if not any(_inside(x, y, item, pad=0.4) for item in blockers):
            break
        x += 2.0
    return Vector((x, y, eye))


def _inside(x: float, y: float, rect: dict, pad: float = 0.0) -> bool:
    return (
        float(rect["x"]) - pad <= x <= float(rect["x"]) + float(rect["w"]) + pad
        and float(rect["y"]) - pad <= y <= float(rect["y"]) + float(rect["h"]) + pad
    )


def _feature_room(level: dict, names: tuple[str, ...]):
    for room in level["rooms"]:
        label = room["name"].lower()
        if any(name in label for name in names) and "stor" not in label and "teaching" not in label:
            return room
    return None


def _can_enter(room: dict, level: dict) -> bool:
    pad = 3.0
    for item in level["circulation"]:
        if item["kind"] != "corridor":
            continue
        separated = (
            float(room["x"]) > float(item["x"]) + float(item["w"]) + pad
            or float(item["x"]) > float(room["x"]) + float(room["w"]) + pad
            or float(room["y"]) > float(item["y"]) + float(item["h"]) + pad
            or float(item["y"]) > float(room["y"]) + float(room["h"]) + pad
        )
        if not separated:
            return True
    return False


def _assert_inside(points: list[Vector], layout: dict) -> None:
    """Interior points (after the approach) must sit in a corridor, lobby, or gym."""
    walkable = []
    for level in layout["levels"]:
        for item in level["circulation"]:
            if item["kind"] in {"corridor", "lobby"}:
                walkable.append(item)
        for room in level["rooms"]:
            if "gymnasium" in room["name"].lower() and "stor" not in room["name"].lower():
                walkable.append(room)
    # The first points are the exterior orbit, in meters. Check only the low eye-height ones
    # that claim to be indoors: z under two stories and x,y inside the site bounds.
    bounds = layout["bounds_ft"]
    bad = []
    for point in points:
        x_ft = point.x / FT
        y_ft = point.y / FT
        z_ft = point.z / FT
        ftf = float(layout["floor_to_floor_ft"])
        if not any(abs(z_ft - _eye_ft(level, ftf)) < 1.2 for level in (1, 2, 3)):
            continue
        if x_ft < float(bounds["x0"]) - 4 or x_ft > float(bounds["x1"]) + 4:
            continue
        if y_ft < float(bounds["y0"]) - 4 or y_ft > float(bounds["y1"]) + 4:
            continue
        if any(_inside(x_ft, y_ft, rect, pad=1.5) for rect in walkable):
            continue
        bad.append((x_ft, y_ft, z_ft))
    if bad:
        print("off-path", ["({:.1f},{:.1f},{:.1f})".format(*item) for item in bad[:12]], "count", len(bad))
        raise RuntimeError(f"Camera would leave the walkable space at ({bad[0][0]:.1f}, {bad[0][1]:.1f}, {bad[0][2]:.1f}) ft")


def _build_curve(points: list[Vector]):
    curve = bpy.data.curves.new("WalkthroughPath", "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 8
    curve.use_path = True
    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for index, point in enumerate(points):
        knot = spline.bezier_points[index]
        knot.co = point
        previous = points[index - 1] if index else point
        nxt = points[index + 1] if index < len(points) - 1 else point
        knot.handle_left_type = "FREE"
        knot.handle_right_type = "FREE"
        # Short handles keep the bend inside a corridor-width fillet.
        knot.handle_left = point + (previous - point) * 0.2
        knot.handle_right = point + (nxt - point) * 0.2
    obj = bpy.data.objects.new("WalkthroughPath", curve)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _track_target(camera, curve_obj):
    follow = camera.constraints.new("FOLLOW_PATH")
    follow.target = curve_obj
    follow.use_curve_follow = False
    if hasattr(follow, "use_fixed_location"):
        follow.use_fixed_location = True
    if hasattr(follow, "forward_axis"):
        follow.forward_axis = "FORWARD_Y"
    if hasattr(follow, "up_axis"):
        follow.up_axis = "UP_Z"
    target = bpy.data.objects.new("LookTarget", None)
    target.empty_display_type = "SPHERE"
    target.empty_display_size = 0.2
    bpy.context.scene.collection.objects.link(target)
    track = camera.constraints.new("TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"
    return target


def _key_offsets(camera, target, curve_obj, points, phases, frames: int, layout: dict) -> None:
    follow = camera.constraints["Follow Path"]
    if hasattr(follow, "use_fixed_location"):
        follow.use_fixed_location = False
    curve = curve_obj.data
    curve.use_path = True
    curve.path_duration = frames
    # The curve's eval_time is what the Follow Path constraint travels in 4.x and 5.x.
    curve.eval_time = 0
    curve.keyframe_insert("eval_time", frame=1)
    curve.eval_time = frames
    curve.keyframe_insert("eval_time", frame=frames)
    # Time each phase. Exterior and pullback ease; the walk is even.
    weights = {"exterior": 8.0, "walk": 16.0, "rise": 4.0, "level2": 6.0, "pullback": 6.0}
    total = sum(weights[name] for name, _index in phases if name in weights)
    cursor = 1
    keys = [(1, 0.0)]
    samples = _sample_curve(curve_obj, 240)
    for phase_index, (name, index) in enumerate(phases):
        if name not in weights:
            continue
        span = max(1, int(round(frames * weights[name] / total)))
        next_index = phases[phase_index + 1][1]
        factor = next_index / max(1, len(points) - 1)
        keys.append((min(frames, cursor + span), min(1.0, factor)))
        cursor += span
    keys.append((frames, 1.0))
    # Drop duplicate frames.
    cleaned = []
    for frame, factor in keys:
        if cleaned and cleaned[-1][0] == frame:
            cleaned[-1] = (frame, factor)
        else:
            cleaned.append((frame, factor))
    for frame, factor in cleaned:
        follow.offset_factor = factor
        follow.keyframe_insert("offset_factor", frame=frame)
    _ease_fcurves(follow.id_data if False else camera)
    _key_look(target, samples, cleaned, frames, layout)
    # Follow Path's offset does not move the camera in this background session, so the
    # same curve is baked onto the camera. The constraint stays in the file.
    follow.influence = 0.0
    follow.keyframe_insert("influence", frame=1)
    _bake_location(camera, samples, cleaned, frames)


def _bake_location(camera, samples: list[Vector], keys, frames: int) -> None:
    for frame in range(1, frames + 1, 2):
        factor = _factor_at(keys, frame)
        index = int(round(factor * (len(samples) - 1)))
        index = max(0, min(len(samples) - 1, index))
        camera.location = samples[index]
        camera.keyframe_insert("location", frame=frame)
    camera.location = samples[-1]
    camera.keyframe_insert("location", frame=frames)


def _sample_curve(curve_obj, count: int) -> list[Vector]:
    from mathutils.geometry import interpolate_bezier

    spline = curve_obj.data.splines[0]
    knots = spline.bezier_points
    dense: list[Vector] = []
    for index in range(len(knots) - 1):
        a = knots[index]
        b = knots[index + 1]
        segment = interpolate_bezier(a.co, a.handle_right, b.handle_left, b.co, 8)
        dense.extend(segment[:-1])
    dense.append(Vector(knots[-1].co))
    return dense


def _key_look(target, samples: list[Vector], keys, frames: int, layout: dict) -> None:
    # Aim a few samples ahead so turns start before the corner.
    ahead = max(4, len(samples) // 40)
    bounds = layout["bounds_ft"]
    building = Vector(
        (
            (float(bounds["x0"]) + float(bounds["x1"])) / 2 * FT,
            (float(bounds["y0"]) + float(bounds["y1"])) / 2 * FT,
            float(layout["stories"]) * float(layout["floor_to_floor_ft"]) * FT * 0.35,
        )
    )

    def at(factor: float) -> Vector:
        if factor >= 0.82:
            return building
        index = int(round(factor * (len(samples) - 1)))
        index = max(0, min(len(samples) - 1, index + ahead))
        return samples[index]

    for frame in range(1, frames + 1, 3):
        target.location = at(_factor_at(keys, frame))
        target.keyframe_insert("location", frame=frame)
    target.location = building
    target.keyframe_insert("location", frame=frames)


def _factor_at(keys, frame: int) -> float:
    previous = keys[0]
    for nxt in keys[1:]:
        if frame <= nxt[0]:
            span = max(1, nxt[0] - previous[0])
            mix = (frame - previous[0]) / span
            return previous[1] + (nxt[1] - previous[1]) * mix
        previous = nxt
    return 1.0


def _ease_fcurves(camera) -> None:
    action = camera.animation_data.action if camera.animation_data else None
    if action is None:
        return
    for curve in _fcurves(action):
        if "offset_factor" not in curve.data_path:
            continue
        points = curve.keyframe_points
        for index, key in enumerate(points):
            if index == 0 or index == len(points) - 1:
                key.interpolation = "BEZIER"
                key.easing = "EASE_IN_OUT"
            else:
                key.interpolation = "LINEAR"


def _fcurves(action):
    found = []
    if hasattr(action, "fcurves"):
        found.extend(action.fcurves)
    for layer in getattr(action, "layers", []) or []:
        for strip in getattr(layer, "strips", []) or []:
            bag = getattr(strip, "channelbag", None)
            if bag is not None and hasattr(bag, "fcurves"):
                found.extend(bag.fcurves)
    return found


def _aim_overrides(target, points, phases, frames: int, layout: dict) -> None:
    """During the pullback, look at the building instead of down the path."""
    center = Vector((0.0, 0.0, float(layout["stories"]) * float(layout["floor_to_floor_ft"]) * FT * 0.35))
    bounds = layout["bounds_ft"]
    center.x = (float(bounds["x0"]) + float(bounds["x1"])) / 2 * FT
    center.y = (float(bounds["y0"]) + float(bounds["y1"])) / 2 * FT
    pull_index = next(index for name, index in phases if name == "pullback")
    # Approximate the frame the pullback starts from the last quarter.
    start = int(frames * 0.82)
    target.location = center
    target.keyframe_insert("location", frame=start)
    target.keyframe_insert("location", frame=frames)


def _title_card(camera, layout: dict, program: dict, cost, frames: int) -> None:
    gsf = int(program.get("gross_sf") or 0)
    money = f"${int(cost):,}" if cost else "Planning cost not on file"
    body = f"{layout.get('school_name')}\n{layout.get('project_id')}\n{gsf:,} GSF\n{money}"
    card = _text_object("TitleCard", body, 0.085)
    card.parent = camera
    # Text lies in its local XY plane and faces +Z. The camera looks down its -Z,
    # so an unrotated card sits in the view and faces the lens.
    card.location = (0.0, -0.05, -1.15)
    card.rotation_euler = (0.0, 0.0, 0.0)
    _dark_material(card, (0.12, 0.13, 0.15, 1.0))
    hide_at = FPS * 2
    card.hide_render = False
    card.keyframe_insert("hide_render", frame=1)
    card.hide_render = False
    card.keyframe_insert("hide_render", frame=max(1, hide_at - 1))
    card.hide_render = True
    card.keyframe_insert("hide_render", frame=hide_at)


def _room_labels(layout: dict, camera) -> None:
    corridor = _main_corridor(layout["levels"][0])
    line = _centerline(corridor)
    made = 0
    for level in layout["levels"][:2]:
        for room in level["rooms"]:
            if float(room["net_sf"]) < 100:
                continue
            center = _center_ft(room)
            if _distance_to_segment(center, line[0], line[1]) > 28:
                continue
            label = f"{room['name']}\n{float(room['net_sf']):,.0f} sf"
            obj = _text_object(f"Label {room.get('number') or made}", label, 0.18)
            z = _eye_ft(int(level["level"]), float(layout["floor_to_floor_ft"]))
            obj.location = (center.x * FT, center.y * FT, z * FT)
            track = obj.constraints.new("TRACK_TO")
            track.target = camera
            track.track_axis = "TRACK_Z"
            track.up_axis = "UP_Y"
            _dark_material(obj, (0.16, 0.17, 0.19, 1.0))
            made += 1
            if made >= 28:
                return


def _distance_to_segment(point: Vector, start: Vector, end: Vector) -> float:
    axis = end - start
    length2 = axis.x * axis.x + axis.y * axis.y or 1.0
    mix = ((point.x - start.x) * axis.x + (point.y - start.y) * axis.y) / length2
    mix = max(0.0, min(1.0, mix))
    nearest = start.lerp(end, mix)
    return math.hypot(point.x - nearest.x, point.y - nearest.y)


def _text_object(name: str, body: str, size: float):
    curve = bpy.data.curves.new(name, "FONT")
    curve.body = body
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    curve.size = size
    curve.extrude = 0.002
    curve.resolution_u = 2
    if hasattr(curve, "space_line"):
        curve.space_line = 0.85
    obj = bpy.data.objects.new(name, curve)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _dark_material(obj, rgba) -> None:
    material = bpy.data.materials.new(obj.name[:50])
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
        for socket_name in ("Emission Color", "Emission"):
            if socket_name in principled.inputs:
                principled.inputs[socket_name].default_value = rgba
                break
        if "Emission Strength" in principled.inputs:
            principled.inputs["Emission Strength"].default_value = 0.8
    if obj.data.materials:
        obj.data.materials[0] = material
    else:
        obj.data.materials.append(material)


def _group_meshes() -> dict:
    groups = {"roof": [], "top": [], "upper": [], "base": []}
    levels = [int(obj.get("relance_level") or 0) for obj in bpy.data.objects if obj.type == "MESH"]
    top = max(levels) if levels else 1
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        kind = obj.get("relance_kind") or ""
        level = int(obj.get("relance_level") or 0)
        if kind == "roof":
            groups["roof"].append(obj)
        elif level >= top and kind != "site":
            groups["top"].append(obj)
        elif level > 1:
            groups["upper"].append(obj)
        else:
            groups["base"].append(obj)
    return groups


def _join_group(objects: list, name: str) -> list:
    """One mesh per visibility group. EEVEE is much faster with fewer objects."""
    meshes = [obj for obj in objects if obj.type == "MESH"]
    if len(meshes) < 2:
        return meshes
    verts = []
    faces = []
    material_slots = []
    material_index = []
    known = {}
    offset = 0
    for obj in meshes:
        mesh = obj.data
        slot = mesh.materials[0] if mesh.materials else None
        if slot not in known:
            known[slot] = len(material_slots)
            material_slots.append(slot)
        index = known[slot]
        for vertex in mesh.vertices:
            verts.append(obj.matrix_world @ vertex.co)
        for poly in mesh.polygons:
            faces.append(tuple(offset + vertex for vertex in poly.vertices))
            material_index.append(index)
        offset += len(mesh.vertices)
        obj.hide_render = True
    combined = bpy.data.meshes.new(name)
    combined.from_pydata(verts, [], faces)
    for material in material_slots:
        if material is not None:
            combined.materials.append(material)
    for poly, index in zip(combined.polygons, material_index):
        poly.material_index = index
    combined.update()
    obj = bpy.data.objects.new(name, combined)
    bpy.context.scene.collection.objects.link(obj)
    return [obj]


def _key_visibility(groups: dict, phases, frames: int, layout: dict) -> None:
    interior = int(frames * 0.20)
    level2 = int(frames * 0.70)
    pull = int(frames * 0.82)
    for obj in groups["roof"]:
        _hide_between(obj, interior, frames)
    for obj in groups["upper"]:
        _hide_between(obj, interior, level2)
    # Cut away the camera-facing half of the top floor at the pullback.
    bounds = layout["bounds_ft"]
    split_x = (float(bounds["x0"]) + float(bounds["x1"])) / 2 * FT
    split_y = (float(bounds["y0"]) + float(bounds["y1"])) / 2 * FT
    for obj in groups["top"]:
        center = obj.matrix_world.translation
        near = center.x > split_x and center.y < split_y
        if near:
            _hide_between(obj, pull, frames)


def _hide_between(obj, start: int, end: int) -> None:
    obj.hide_render = False
    obj.keyframe_insert("hide_render", frame=1)
    obj.keyframe_insert("hide_render", frame=max(1, start - 1))
    obj.hide_render = True
    obj.keyframe_insert("hide_render", frame=start)
    if end < bpy.context.scene.frame_end:
        obj.keyframe_insert("hide_render", frame=end)
        obj.hide_render = False
        obj.keyframe_insert("hide_render", frame=end + 1)


def _render_poster(scene, path: Path, frame: int) -> None:
    scene.frame_set(frame)
    path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(path.resolve())
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.use_file_extension = True
    bpy.ops.render.render(write_still=True)


def _render_movie(scene, path: Path) -> None:
    for old in path.parent.glob(path.stem + "*.mp4"):
        old.unlink()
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
        ffmpeg.constant_rate_factor = "HIGH"
    if hasattr(ffmpeg, "ffmpeg_preset"):
        try:
            ffmpeg.ffmpeg_preset = "REALTIME"
        except (TypeError, ValueError):
            pass
    if hasattr(ffmpeg, "audio_codec"):
        try:
            ffmpeg.audio_codec = "NONE"
        except (TypeError, ValueError):
            pass
    scene.frame_set(1)
    bpy.ops.render.render(animation=True)
    produced = sorted(path.parent.glob(path.stem + "*.mp4"), key=lambda item: item.stat().st_mtime)
    if not produced:
        raise RuntimeError(f"Walkthrough was not written to {path}")
    newest = produced[-1]
    if newest != path:
        if path.exists():
            path.unlink()
        newest.replace(path)


def _update_index(project_id: str, relative: str) -> None:
    index_path = OUT / "index.json"
    if not index_path.is_file():
        return
    payload = json.loads(index_path.read_text(encoding="utf-8"))
    for project in payload.get("projects", []):
        if project.get("project_id") == project_id:
            project["walkthrough"] = relative
            break
    index_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _repo_rel(path: Path) -> str:
    return path.resolve().relative_to(ROOT).as_posix()


if __name__ == "__main__":
    main()
