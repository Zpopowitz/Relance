"""Deterministic double-loaded plans. Every program room's drawn area equals its NSF."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

# Clear dimensions in feet.
PARTITION = 0.5
COURT = 18.0
MAX_RUN = {"small": 150.0, "medium": 190.0, "standard": 210.0, "shop": 230.0}
CORRIDOR = {"elementary": 10.0, "secondary": 12.0, "vocational": 12.0}
BAND_ORDER = ("bar",)

FLOOR_TO_FLOOR = {"elementary": 14.0, "secondary": 14.5, "vocational": 15.0}


@dataclass
class Room:
    name: str
    category: str
    nsf: float
    notes: str
    prefer_level: int
    w: float = 0.0
    d: float = 0.0
    band: str = ""
    level: int = 1
    x: float = 0.0
    y: float = 0.0
    side: str = ""
    local_x: float = 0.0
    number: str = ""

    @property
    def area(self) -> float:
        return self.w * self.d


@dataclass
class Box:
    """Circulation or a grossing space, not part of program NSF."""

    name: str
    x: float
    y: float
    w: float
    d: float
    level: int
    kind: str  # corridor, stair, elevator, lobby, toilet, court


@dataclass
class Wing:
    north: list[Room] = field(default_factory=list)
    south: list[Room] = field(default_factory=list)
    length: float = 0.0
    south_depth: float = 0.0
    north_depth: float = 0.0
    corridor_w: float = 10.0
    band: str = ""


@dataclass
class FloorPlan:
    level: int
    rooms: list[Room]
    boxes: list[Box]
    wings: list[Wing]


def size_room(nsf: float, category: str, name: str) -> tuple[str, float, float]:
    """Return band, width along the corridor, and depth off the corridor. Product equals nsf."""
    lowered = name.lower()
    block_names = ("gymnasium", "cafeteria", "auditorium", "kitchen", "shop", "exploratory")
    is_block = nsf >= 2400 or any(token in lowered for token in block_names if token != "shop")
    if "shop" in lowered or "exploratory" in lowered:
        is_block = nsf >= 2000
    if is_block and nsf >= 2000:
        short = math.sqrt(nsf / 1.25)
        short = max(short, 50.0) if nsf >= 5000 else max(short, 36.0)
        long = nsf / short
        if long > 130:
            long = 130.0
            short = nsf / long
        # Width is the long side so the block reads as a hall, depth the short side.
        return "block", long, short
    if nsf >= 700:
        depth = 32.0
        width = nsf / depth
        if width > 42:
            width = 42.0
            depth = nsf / width
        if width < 18:
            width = 18.0
            depth = nsf / width
        return "standard", width, depth
    if nsf >= 320:
        depth = 20.0
        width = nsf / depth
        if width > 32:
            width = 32.0
            depth = nsf / width
        if width < 12:
            width = 12.0
            depth = nsf / width
        return "medium", width, depth
    depth = 12.0
    width = nsf / depth
    if width < 8:
        width = 8.0
        depth = nsf / width
    if width > 18:
        width = 18.0
        depth = nsf / width
    return "small", width, depth


def build_plans(school: dict, spaces: list[dict]) -> dict:
    level_name = school["level"]
    rooms = explode(spaces)
    for room in rooms:
        room.band, room.w, room.d = size_room(room.nsf, room.category, room.name)
    stories = choose_stories(level_name, rooms, school.get("site_acres"))
    floors = assign_floors(rooms, stories)
    while stories > 1 and not floors.get(stories):
        floors.pop(stories, None)
        stories -= 1
    corridor_w = CORRIDOR[level_name]
    packed = {level: pack_floor(floors[level], corridor_w) for level in range(1, stories + 1)}
    placed, boxes = align_and_place(packed, corridor_w, stories)
    number_rooms(placed)
    plans = []
    for level in range(1, stories + 1):
        level_rooms = [room for room in placed if room.level == level]
        level_boxes = [box for box in boxes if box.level == level]
        plans.append(FloorPlan(level=level, rooms=level_rooms, boxes=level_boxes, wings=packed[level]))
    audit = audit_plans(plans)
    bounds = overall_bounds(plans)
    return {
        "stories": stories,
        "floor_to_floor": FLOOR_TO_FLOOR[level_name],
        "corridor_width": corridor_w,
        "plans": plans,
        "audit": audit,
        "bounds": bounds,
        "level_name": level_name,
    }


def explode(spaces: list[dict]) -> list[Room]:
    rooms = []
    for space in spaces:
        for index in range(space["count"]):
            name = space["name"] if space["count"] == 1 else f"{space['name']} {index + 1}"
            rooms.append(
                Room(
                    name=name,
                    category=space["category"],
                    nsf=float(space["nsf_each"]),
                    notes=space["notes"],
                    prefer_level=int(space.get("prefer_level") or 0),
                )
            )
    rooms.sort(key=lambda room: (room.category, room.name))
    return rooms


def choose_stories(level_name: str, rooms: list[Room], site_acres: float | None) -> int:
    total = sum(room.nsf for room in rooms)
    if level_name == "elementary":
        stories = 2 if total < 60000 else 3
    elif level_name == "secondary":
        stories = 3 if total < 160000 else 4
    else:
        stories = 3 if total < 180000 else 4
    # A small urban lot cannot hold a two-story bar plus a gym. Add a story so the footprint shortens.
    if site_acres and site_acres < 2.5 and total > 32000 and stories < 3:
        stories = 3
    if site_acres and site_acres < 1.5 and total > 50000 and stories < 4:
        stories = min(4, stories + 1)
    return stories


def assign_floors(rooms: list[Room], stories: int) -> dict[int, list[Room]]:
    floors = {level: [] for level in range(1, stories + 1)}
    public = [room for room in rooms if room.prefer_level == 1 or room.band == "block"]
    academic = [room for room in rooms if room not in public]
    target = sum(room.nsf for room in rooms) / stories

    def load(level: int) -> float:
        return sum(room.nsf for room in floors[level])

    for room in public:
        # Keep grade-level program on level 1 until it is well above a typical floor, then spill up.
        if load(1) < target * 1.55 or all(load(level) >= target * 1.35 for level in floors):
            room.level = 1
        else:
            room.level = min(floors, key=load)
        floors[room.level].append(room)
    for room in academic:
        uppers = list(range(2, stories + 1)) or [1]
        under = [level for level in uppers if load(level) < target]
        if under:
            room.level = min(under, key=load)
        elif load(1) + room.nsf < target * 0.95:
            room.level = 1
        else:
            room.level = min(uppers, key=load)
        floors[room.level].append(room)
    # A story with no rooms still needs a plan only if we created it. Drop empty upper stories.
    return floors


def pack_floor(rooms: list[Room], corridor_w: float) -> list[Wing]:
    """One double-loaded bar for ordinary rooms. Large halls stay as blocks."""
    blocks = [room for room in rooms if room.band == "block"]
    ordinary = [room for room in rooms if room.band != "block"]
    wings: list[Wing] = []
    # Keep a floor to one bar unless that bar would run past 340 ft.
    for north, south in chunk(ordinary, 340.0):
        wings.append(
            Wing(
                north=north,
                south=south,
                length=max(_row_end(north), _row_end(south)),
                south_depth=max((room.d for room in south), default=0.0),
                north_depth=max((room.d for room in north), default=0.0),
                corridor_w=corridor_w,
                band="bar",
            )
        )
    for room in blocks:
        wings.append(
            Wing(
                north=[room],
                south=[],
                length=room.w,
                south_depth=0.0,
                north_depth=room.d,
                corridor_w=0.0,
                band="block",
            )
        )
    return wings


def chunk(rooms: list[Room], max_run: float) -> list[tuple[list[Room], list[Room]]]:
    rest = list(rooms)
    wings = []
    while rest:
        north: list[Room] = []
        south: list[Room] = []
        nx = sx = 0.0
        taken: list[Room] = []
        for room in rest:
            def fits(cursor: float, row: list[Room]) -> bool:
                return (not row) or (cursor + room.w <= max_run + 1e-6)

            placed = False
            if nx <= sx and fits(nx, north):
                room.local_x = nx
                room.side = "N"
                nx += room.w + PARTITION
                north.append(room)
                placed = True
            elif fits(sx, south):
                room.local_x = sx
                room.side = "S"
                sx += room.w + PARTITION
                south.append(room)
                placed = True
            elif fits(nx, north):
                room.local_x = nx
                room.side = "N"
                nx += room.w + PARTITION
                north.append(room)
                placed = True
            if placed:
                taken.append(room)
                continue
            if not taken:
                room.local_x = 0.0
                room.side = "N"
                north.append(room)
                taken.append(room)
            break
        taken_ids = {id(room) for room in taken}
        rest = [room for room in rest if id(room) not in taken_ids]
        wings.append((north, south))
        if not taken:
            break
    return wings


def _row_end(rows: list[Room]) -> float:
    return max((room.local_x + room.w for room in rows), default=0.0)


def align_and_place(packed: dict[int, list[Wing]], corridor_w: float, stories: int) -> tuple[list[Room], list[Box]]:
    """Give every band a shared north-south slot so floors stack, then drop blocks to the east."""
    non_block = [wing for wings in packed.values() for wing in wings if wing.band != "block"]
    slots: dict[str, list[dict]] = {band: [] for band in BAND_ORDER}
    cursor_y = 0.0
    for band in BAND_ORDER:
        count = 0
        for level in packed:
            count = max(count, sum(1 for wing in packed[level] if wing.band == band))
        for _ in range(count):
            slots[band].append({"base_y": cursor_y})
            # Depth is filled after we know which wings land in the slot.
            cursor_y += 1.0  # placeholder, rewritten below

    # Assign wings to slot indexes in pack order, then size each slot to the deepest wing in it.
    assignment: dict[int, list[tuple[Wing, dict]]] = {level: [] for level in packed}
    for level, wings in packed.items():
        seen = {band: 0 for band in BAND_ORDER}
        for wing in wings:
            if wing.band == "block":
                continue
            slot = slots[wing.band][seen[wing.band]]
            seen[wing.band] += 1
            assignment[level].append((wing, slot))
    for band in BAND_ORDER:
        for index, slot in enumerate(slots[band]):
            wings = [
                wing
                for level in assignment
                for wing, wing_slot in assignment[level]
                if wing_slot is slot
            ]
            slot["south_d"] = max((wing.south_depth for wing in wings), default=0.0)
            slot["north_d"] = max((wing.north_depth for wing in wings), default=0.0)
            slot["corridor"] = corridor_w
            slot["length"] = max((wing.length for wing in wings), default=0.0)

    cursor_y = 40.0  # leave the west spine a little south of y=0; actual base starts here
    # Restart bases now that depths are known.
    base = 0.0
    for band in BAND_ORDER:
        for slot in slots[band]:
            if slot["south_d"] == 0 and slot["north_d"] == 0:
                continue
            slot["base_y"] = base
            height = slot["south_d"] + PARTITION + slot["corridor"] + PARTITION + slot["north_d"]
            slot["height"] = height
            base += height + COURT

    rooms: list[Room] = []
    boxes: list[Box] = []
    corridors_by_level: dict[int, list[float]] = {level: [] for level in packed}
    max_length = max((slot["length"] for band in slots for slot in slots[band]), default=0.0)

    for level, pairs in assignment.items():
        for wing, slot in pairs:
            corridor_y = slot["base_y"] + slot["south_d"] + PARTITION
            for room in wing.south:
                room.x = room.local_x
                room.y = corridor_y - PARTITION - room.d
                room.level = level
                rooms.append(room)
            for room in wing.north:
                room.x = room.local_x
                room.y = corridor_y + slot["corridor"] + PARTITION
                room.level = level
                rooms.append(room)
            if slot["corridor"] > 0 and wing.length > 0:
                boxes.append(
                    Box(
                        name="Corridor",
                        x=0.0,
                        y=corridor_y,
                        w=wing.length,
                        d=slot["corridor"],
                        level=level,
                        kind="corridor",
                    )
                )
                corridors_by_level[level].append(corridor_y)
            if wing.band == "bar" and wing.length >= 70:
                boxes.append(
                    Box(
                        name="Stair",
                        x=wing.length + PARTITION,
                        y=corridor_y,
                        w=12.0,
                        d=slot["corridor"],
                        level=level,
                        kind="stair",
                    )
                )
    for level, ys in corridors_by_level.items():
        if len(ys) < 2:
            continue
        y0 = min(ys)
        y1 = max(ys) + corridor_w
        boxes.append(Box("Corridor", -14.0, y0, 14.0, y1 - y0, level, "corridor"))

    boxes.extend(_entry_core(slots, stories, corridor_w))

    # Large halls sit just east of the bar. A second column starts if the first would run past 220 ft.
    block_x0 = max_length + 20.0
    for level, wings in packed.items():
        x_cursor = block_x0
        y_cursor = 0.0
        column_width = 0.0
        level_blocks = [wing.north[0] for wing in wings if wing.band == "block"]
        for index, room in enumerate(level_blocks):
            if y_cursor > 0 and y_cursor + room.d > 220:
                x_cursor += column_width + 8.0
                y_cursor = 0.0
                column_width = 0.0
            room.x = x_cursor
            room.y = y_cursor
            room.level = level
            room.side = "block"
            rooms.append(room)
            column_width = max(column_width, room.w)
            y_cursor += room.d + 6.0
        if level_blocks and max_length > 0:
            # Link the bar's southern corridor to the first hall.
            link_y = _first_corridor_y(slots, corridor_w)
            boxes.append(
                Box(
                    name="Corridor",
                    x=max_length,
                    y=link_y,
                    w=max(8.0, level_blocks[0].x - max_length),
                    d=corridor_w,
                    level=level,
                    kind="corridor",
                )
            )
    return rooms, boxes


def _first_corridor_y(slots: dict, corridor_w: float) -> float:
    for band in BAND_ORDER:
        for slot in slots[band]:
            if slot.get("height"):
                return slot["base_y"] + slot["south_d"] + PARTITION
    return 0.0


def _entry_core(slots: dict, stories: int, corridor_w: float) -> list[Box]:
    """Stair, elevator, entry, and toilets at the west end of the south corridor. Same place on every floor."""
    corridor_y = _first_corridor_y(slots, corridor_w)
    if not any(slot.get("height") for band in slots for slot in slots[band]):
        return []
    boxes = []
    for level in range(1, stories + 1):
        boxes.append(Box("Entry", -22.0, corridor_y - 1.0, 22.0, corridor_w + 2.0, level, "lobby"))
        boxes.append(Box("Stair", -42.0, corridor_y - 4.0, 16.0, 22.0, level, "stair"))
        boxes.append(Box("Elevator", -42.0, corridor_y + 20.0, 10.0, 11.0, level, "elevator"))
        boxes.append(Box("Toilet", -60.0, corridor_y, 14.0, 14.0, level, "toilet"))
        boxes.append(Box("Toilet", -60.0, corridor_y + 16.0, 14.0, 14.0, level, "toilet"))
    return boxes


def number_rooms(rooms: list[Room]) -> None:
    ordered = sorted(rooms, key=lambda room: (room.level, -round(room.y, 2), round(room.x, 2), room.name))
    counters = {level: 0 for level in range(1, 6)}
    for room in ordered:
        counters[room.level] = counters.get(room.level, 0) + 1
        room.number = f"{room.level}{counters[room.level]:02d}"


def audit_plans(plans: list[FloorPlan]) -> dict:
    failures = []
    overlaps = []
    drawn = 0.0
    program = 0.0
    for plan in plans:
        for room in plan.rooms:
            program += room.nsf
            drawn += room.area
            if room.nsf <= 0 or abs(room.area - room.nsf) / room.nsf > 0.10:
                failures.append(f"{room.number} {room.name}: drawn {room.area:.1f} vs program {room.nsf:.0f}")
        rects = [(room.number, room.name, room.x, room.y, room.w, room.d) for room in plan.rooms]
        for box in plan.boxes:
            if box.kind in {"stair", "elevator", "toilet"}:
                rects.append((box.kind, box.name, box.x, box.y, box.w, box.d))
        for i, a in enumerate(rects):
            for b in rects[i + 1 :]:
                if _overlap(a[2:], b[2:]):
                    overlaps.append(f"Level {plan.level}: {a[0]} {a[1]} overlaps {b[0]} {b[1]}")
    return {
        "area_failures": failures,
        "overlaps": overlaps[:40],
        "overlap_count": len(overlaps),
        "program_nsf_drawn": round(program, 1),
        "drawn_nsf": round(drawn, 1),
        "max_area_error": max((0.0, *[abs(room.area - room.nsf) / room.nsf for plan in plans for room in plan.rooms]), default=0.0),
    }


def _overlap(a, b, eps: float = 0.4) -> bool:
    ax, ay, aw, ad = a
    bx, by, bw, bd = b
    return not (ax + aw <= bx + eps or bx + bw <= ax + eps or ay + ad <= by + eps or by + bd <= ay + eps)


def overall_bounds(plans: list[FloorPlan]) -> dict:
    xs, ys = [], []
    for plan in plans:
        for room in plan.rooms:
            xs.extend((room.x, room.x + room.w))
            ys.extend((room.y, room.y + room.d))
        for box in plan.boxes:
            xs.extend((box.x, box.x + box.w))
            ys.extend((box.y, box.y + box.d))
    if not xs:
        return {"x0": 0, "y0": 0, "x1": 100, "y1": 80}
    return {"x0": min(xs), "y0": min(ys), "x1": max(xs), "y1": max(ys)}


def level1_footprint(plans: list[FloorPlan]) -> list[tuple[float, float, float, float]]:
    """Rectangles (x, y, w, d) of level-1 rooms and circulation, for the site diagram."""
    plan = next(item for item in plans if item.level == 1)
    rects = [(room.x, room.y, room.w, room.d) for room in plan.rooms]
    rects.extend((box.x, box.y, box.w, box.d) for box in plan.boxes if box.kind != "court")
    return rects


def upper_footprint(plans: list[FloorPlan]) -> list[tuple[float, float, float, float]]:
    rects = []
    for plan in plans:
        if plan.level == 1:
            continue
        rects.extend((room.x, room.y, room.w, room.d) for room in plan.rooms)
    return rects
