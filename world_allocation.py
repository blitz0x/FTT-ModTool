"""Persistent plugin-local page reservations for new worlds and overflow references.

Pages preserve decimal cell grouping and adjacent LAND/marker pairs. Only
previously unused tails of legacy reservations and the gap below project records
are used. Allocated pages are never released on ordinary deletion. No global
state or export-time inference from plugin record ordering is required.
"""
from world_capacity import (MAX_WORLDS, WORLD_STRIDE, PROJECT_RECORD_BASE,
                            terrain_cell_id, terrain_nav_id, exterior_reference_id,
                            interior_reference_id, PREFIX, VIRTUAL_EXTERIOR_BASE, VIRTUAL_END,
                            LEGACY_EXTERIOR_OBJECTS, LEGACY_INTERIORS, LEGACY_INTERIOR_OBJECTS)
PAGE = 100
LEGACY_END = 0x5B400  # exclusive end of all preview.87 world-local records
POOL = tuple(p for s in range(MAX_WORLDS)
             for p in range(((s*WORLD_STRIDE+LEGACY_END+PAGE-1)//PAGE)*PAGE,
                            (s+1)*WORLD_STRIDE-PAGE+1,PAGE)) + tuple(
             range(MAX_WORLDS*WORLD_STRIDE,PROJECT_RECORD_BASE-PAGE+1,PAGE))
POOL_SET = frozenset(POOL)
MAX_WORLD_SLOTS = MAX_WORLDS + len(POOL)


def local_id(w, slot, local):
    """Convert a canonical world-local ID to a plugin-local ID."""
    if not (0 <= local < LEGACY_END or VIRTUAL_EXTERIOR_BASE <= local < VIRTUAL_END):
        raise ValueError(f'Invalid canonical world record ID {local:X}')
    if 0 <= slot < MAX_WORLDS and local < LEGACY_END:
        return slot*WORLD_STRIDE+local
    if w is None:
        raise ValueError('Extended world content requires its project allocation table')
    page,offset=divmod(local,PAGE)
    try: return w.world_allocations[str(slot)][str(page)]+offset
    except KeyError as exc:
        raise ValueError(f'Unallocated world record: world {slot}, ID {local:06X}. Save the project and retry.') from exc


def canonical_id(w,slot,n):
    return PREFIX|local_id(w,slot,n&0xffffff)


def validate(w):
    table=w.world_allocations
    if not isinstance(table,dict):raise ValueError('Invalid world allocation table')
    used=set()
    for slot,pages in table.items():
        if not isinstance(slot,str) or not slot.isdecimal() or str(int(slot))!=slot or not 0<=int(slot)<w.next_world_slot or not isinstance(pages,dict):
            raise ValueError('Invalid extended world allocation identity')
        for page,base in pages.items():
            if not isinstance(page,str) or not page.isdecimal() or str(int(page))!=page or not ((int(slot)>=MAX_WORLDS and 0<=int(page)*PAGE<LEGACY_END) or VIRTUAL_EXTERIOR_BASE<=int(page)*PAGE<VIRTUAL_END) or type(base) is not int or base not in POOL_SET or base in used:
                raise ValueError('Invalid or overlapping world FormID allocation')
            used.add(base)
    return used


def needed(v,markers):
    """Reserve IDs for all existing data, including potential automatic nav.

    Include LAND and marker pairs explicitly; preserve legacy generated door
    reservations. Overflow generated doors reserve pages only when linked.
    """
    from interiors import cell_id, marker_id
    from ftt.navigation.interior_nav_export import nav_id
    from world_gates import gate_ids,gates
    pages=set()
    def add(n):
        low=n&0xffffff
        if not (0<=low<LEGACY_END or VIRTUAL_EXTERIOR_BASE<=low<VIRTUAL_END):raise ValueError('World record outside supported canonical range')
        pages.add(low//PAGE)
    for n in (0x800,0x801,0x804):add(n)
    for y in range(v.height_cells):
        for x in range(v.size):
            cell=terrain_cell_id(x,y);add(cell);add(cell+1);add(terrain_nav_id(x,y))
    for o in v.objects:add(exterior_reference_id(o['slot']))
    for c in v.interiors:
        add(cell_id(c));add(marker_id(c));add(nav_id(c))
        for o in c['objects']:
            n=interior_reference_id(c['slot'],o['slot']);add(n)
            # Preserve old page allocation behavior. Overflow exterior door IDs
            # are reserved only if generated, and retained after disconnection.
            if n-PREFIX<LEGACY_END or o.get('link'):
                add(interior_reference_id(c['slot'],o['slot'],True))
    for slot,_,_ in gates(v):
        for n in gate_ids(slot):add(n)
    for key in markers:
        n=0xA00+2*int(key);add(n);add(n+1)
    return pages


def overflow_pages(v):
    """Only virtual reference pages, including generated entrances when used."""
    pages=set()
    for o in v.objects:
        if o['slot']>=LEGACY_EXTERIOR_OBJECTS:
            pages.add((exterior_reference_id(o['slot'])-PREFIX)//PAGE)
    for c in v.interiors:
        for o in c['objects']:
            if c['slot']>=LEGACY_INTERIORS or o['slot']>=LEGACY_INTERIOR_OBJECTS:
                pages.add((interior_reference_id(c['slot'],o['slot'])-PREFIX)//PAGE)
                if o.get('link'):
                    pages.add((interior_reference_id(c['slot'],o['slot'],True)-PREFIX)//PAGE)
    return pages


def needs_relocation(w):
    """A single legacy world uses the ordinary exporter unless it has overflow."""
    return bool(w.other_worlds or w.world_slot>=MAX_WORLDS or overflow_pages(w))


def ensure(w, *, strict=True):
    """Append missing reservations atomically; retain deleted-world/page history.

    The table belongs to the whole project, not to the active editor tab.
    Call on the full source before making export or save snapshots.
    """
    from multiworld import worlds
    used=validate(w)
    table={k:dict(v) for k,v in w.world_allocations.items()}
    free=iter(p for p in POOL if p not in used)
    marker_keys={}
    for key,d in w.map_markers.get('items',{}).items():marker_keys.setdefault(d['world'],[]).append(key)
    for slot,v in sorted(worlds(w).items()):
        required=overflow_pages(v) if slot<MAX_WORLDS else needed(v,marker_keys.get(slot,()))
        if not required:continue
        pages=table.setdefault(str(slot),{})
        for page in sorted(required):
            key=str(page)
            if key not in pages:
                try:pages[key]=next(free)
                except StopIteration as exc:
                    if not strict:return False
                    raise ValueError('Extended world FormID pool exhausted. Reduce new content or start another plugin; existing allocations were not changed.') from exc
    if table!=w.world_allocations:w.world_allocations=table
    return True


def stats(w):
    used=validate(w)
    return {'legacy_slots':MAX_WORLDS,'pages_used':len(used),'pages_available':len(POOL)-len(used),'page_size':PAGE}


def preserve_history(restored,current):
    """Undo must never free previously assigned extended world ID pages."""
    if not current.world_allocations:return
    table={k:dict(v) for k,v in restored.world_allocations.items()}
    for slot,pages in current.world_allocations.items():
        target=table.setdefault(slot,{})
        for key,value in pages.items():
            if key in target and target[key]!=value:raise ValueError('Conflicting world ID allocation history')
            target[key]=value
    restored.next_world_slot=max(restored.next_world_slot,current.next_world_slot)
    restored.world_allocations=table
    validate(restored)
