"""Backward-compatible world record capacity and render-only identity ranges.

Legacy offsets retain their original plugin-local IDs. Overflow references
use a virtual canonical namespace mapped by world_allocation before emission.
"""
MAX_WORLD_SIZE = 64
LEGACY_EXTENDED_SIZE = 32
LEGACY_EXTERIOR_OBJECTS = 32768
LEGACY_INTERIORS = 48
LEGACY_INTERIOR_OBJECTS = 2048
# Editor identity bounds, not fixed reservations of actual plugin FormIDs.
# Ordinary exterior slots must remain below the generated-door render range.
MAX_EXTERIOR_OBJECTS = 100000
MAX_INTERIORS = 192
MAX_INTERIOR_OBJECTS = 4096
# These are virtual, world-local canonical offsets, never emitted directly.
# Persistent project allocations translate overflow pages into the shared pool.
VIRTUAL_EXTERIOR_BASE = 400000
VIRTUAL_INTERIOR_BASE = 500000
VIRTUAL_DOOR_BASE = 1300000
VIRTUAL_END = 2100000
EXTENDED_DOOR_RENDER_BASE = 200000
WORLD_STRIDE = 400000
PROJECT_RECORD_BASE = 0x700000
MAX_WORLDS = PROJECT_RECORD_BASE // WORLD_STRIDE  # 18 legacy ranges, not the project world ceiling
GENERATED_DOOR_BASE = 100000
GATE_RENDER_BASE = 1000000
PREFIX = 0x01000000


def _outer_cell_index(x, y):
    # Compact ring outside the preview.85 32x32 area (3,072 cells).
    return y*32+x-32 if y < 32 else 1024+(y-32)*64+x


def terrain_cell_id(x, y):
    if not (0 <= x < MAX_WORLD_SIZE and 0 <= y < MAX_WORLD_SIZE):
        raise ValueError('Invalid terrain cell coordinates')
    if x < 16 and y < 16:
        return PREFIX + 0x1000 + 2*(y*16+x)
    if x < LEGACY_EXTENDED_SIZE and y < LEGACY_EXTENDED_SIZE:
        return PREFIX + 0x31000 + 2*(y*32+x)
    return PREFIX + 0x59000 + 2*_outer_cell_index(x,y)


def terrain_nav_id(x, y):
    terrain_cell_id(x, y)
    if x < 16 and y < 16:
        return PREFIX + 0x30000 + y*16+x
    if x < LEGACY_EXTENDED_SIZE and y < LEGACY_EXTENDED_SIZE:
        return PREFIX + 0x31800 + y*32+x
    return PREFIX + 0x5A800 + _outer_cell_index(x,y)


def exterior_reference_id(slot):
    if type(slot) is not int or not 0 <= slot < MAX_EXTERIOR_OBJECTS:
        raise ValueError('Invalid exterior object slot')
    if slot >= LEGACY_EXTERIOR_OBJECTS:
        return PREFIX + VIRTUAL_EXTERIOR_BASE + slot-LEGACY_EXTERIOR_OBJECTS
    return PREFIX + (0x3000+slot if slot < 4096 else 0x32000+slot-4096)


def interior_reference_id(cell, slot, generated=False):
    if type(cell) is not int or type(slot) is not int or not (0 <= cell < MAX_INTERIORS and 0 <= slot < MAX_INTERIOR_OBJECTS):
        raise ValueError('Invalid interior object slot')
    if cell >= LEGACY_INTERIORS or slot >= LEGACY_INTERIOR_OBJECTS:
        return PREFIX + (VIRTUAL_DOOR_BASE if generated else VIRTUAL_INTERIOR_BASE) + cell*MAX_INTERIOR_OBJECTS+slot
    if cell < 32 and slot < 1024:
        return PREFIX + (0x20000 if generated else 0x10000) + cell*1024+slot
    index = cell*1024+slot-1024 if cell < 32 else 32768+(cell-32)*LEGACY_INTERIOR_OBJECTS+slot
    return PREFIX + (0x49000 if generated else 0x39000) + index


def generated_door_slot(cell, slot):
    interior_reference_id(cell,slot)  # validate both coordinates
    if cell < LEGACY_INTERIORS and slot < LEGACY_INTERIOR_OBJECTS:
        return GENERATED_DOOR_BASE + cell*LEGACY_INTERIOR_OBJECTS+slot
    return EXTENDED_DOOR_RENDER_BASE + cell*MAX_INTERIOR_OBJECTS+slot


def decode_generated_door(slot):
    if GENERATED_DOOR_BASE <= slot < GENERATED_DOOR_BASE+LEGACY_INTERIORS*LEGACY_INTERIOR_OBJECTS:
        return divmod(slot-GENERATED_DOOR_BASE, LEGACY_INTERIOR_OBJECTS)
    if EXTENDED_DOOR_RENDER_BASE <= slot < EXTENDED_DOOR_RENDER_BASE+MAX_INTERIORS*MAX_INTERIOR_OBJECTS:
        cell, obj = divmod(slot-EXTENDED_DOOR_RENDER_BASE, MAX_INTERIOR_OBJECTS)
        if cell >= LEGACY_INTERIORS or obj >= LEGACY_INTERIOR_OBJECTS:
            return cell, obj
    raise ValueError('Invalid generated door identity')


def parse_dimensions(value):
    """Accept a legacy square size or explicit width × height (cells)."""
    import re
    match=re.fullmatch(r'\s*(\d+)\s*(?:[xX×]\s*(\d+)\s*)?',str(value))
    if not match:raise ValueError('Enter a cell size such as 8 or 12 x 4.')
    x=int(match[1]);y=int(match[2] or match[1])
    if not 1<=x<=MAX_WORLD_SIZE or not 1<=y<=MAX_WORLD_SIZE:raise ValueError(f'Each axis must be 1–{MAX_WORLD_SIZE} cells.')
    return x,y


def expand_terrain(world, size, size_y=None):
    """Return a validated larger world, retaining every existing coordinate.

    Extend the north/east border by repeating edge heights (a seamless, flat
    extension along each outward axis). Existing paint, references, roads,
    navigation, arrival positions and IDs remain unchanged.
    """
    from copy import copy
    size_y=size if size_y is None else size_y
    if type(size) is not int or type(size_y) is not int or not (world.size<=size<=MAX_WORLD_SIZE and world.height_cells<=size_y<=MAX_WORLD_SIZE) or (size,size_y)==world.dimensions:
        raise ValueError(f'Increase at least one axis without shrinking either; maximum {MAX_WORLD_SIZE} cells per axis.')
    if world.draft_anchor:
        raise ValueError('Create an outdoor area first.')
    candidate = copy(world)
    candidate.size = size
    candidate.size_y = None if size_y==size else size_y
    n = candidate.n
    old = world.n
    candidate.heights = [list(world.heights[min(y, world.ny-1)]) + [world.heights[min(y, world.ny-1)][-1]]*(n-old) for y in range(candidate.ny)]
    # Paint and reversible road patches are indexed by the old vertex stride.
    # Translate them before validation; merely retaining the dictionaries shifts
    # paint and makes road editing affect unrelated terrain after expansion.
    def remap(index):
        y,x=divmod(int(index),old)
        return y*n+x
    candidate.paint={str(remap(k)):dict(v) for k,v in world.paint.items()}
    candidate.roads=[{**r, **{kind:[[remap(k),before,after] for k,before,after in r[kind]]
                            for kind in ('height_patch','paint_patch')}} for r in world.roads]
    candidate.validate_local()
    return candidate
