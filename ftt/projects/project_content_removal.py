"""Remove authored locations without deleting the project's reserved identity."""
from copy import deepcopy
from multiworld import worlds, switch, local_data, prune
from export_selection import location_key


def remove_location(world, slot, cell=-1):
    from narrative import require_empty_location, state
    from ftt.travel.door_network import prune as prune_local
    from core import World
    source=worlds(world).get(slot)
    if source is None or (cell==-1 and source.draft_anchor):
        raise ValueError('This location no longer exists.')
    if cell!=-1 and not any(c['slot']==cell for c in source.interiors):
        raise ValueError('This interior no longer exists.')
    require_empty_location(world,slot,cell)
    # Exterior schedules target grid coordinates, not an interior slot.
    if cell==-1:
        assigned=[n['name'] for n in state(world)['npcs'].values() if any(r['target'][0]=='exterior' and r['target'][1]==slot for r in n.get('schedule',[]) if r.get('target'))]
        if assigned:raise ValueError('Move or clear these NPC routines before removing the outdoor area: '+', '.join(assigned))
    candidate=deepcopy(world)
    v=worlds(candidate)[slot]
    removed=set()
    for link in v.door_links:
        if any(link[k][0]==cell for k in ('a','b')):
            removed.add('pair:'+':'.join(map(str,(slot,*link['a']))))
    for link in candidate.cross_links:
        if any(link[k][:2]==[slot,cell] for k in ('a','b')):
            removed.add('cross:'+':'.join(map(str,link['a'])))
    if cell==-1:
        from world_gates import gates
        removed.update(f'gate:{slot}:{i}' for i,_,_ in gates(v))
        if candidate.map_markers:
            candidate.map_markers["items"]={k:d for k,d in candidate.map_markers.get("items",{}).items() if d["world"]!=slot or d["cell"] is not None}
        # Preserve the namespace, interior identities and shared base definitions.
        # This also preserves the legacy root plugin name and project identity.
        blank=World(name=v.name,edid=v.edid,size=1,relief=0,draft_anchor=True)
        for k in ('size','seed','relief','heights','objects','texture','route','paint','roads','water','navigation','arrival','extra_gates','environment','draft_anchor'):
            setattr(v,k,getattr(blank,k))
        for c in v.interiors:
            for o in c['objects']:
                if o.pop('link',None):removed.add(f"generated:{slot}:{c['slot']}:{o['slot']}")
    else:
        v.interiors=[c for c in v.interiors if c['slot']!=cell]
        removed.update(k for k in candidate.export_exclusions if k.startswith(f'generated:{slot}:{cell}:'))
    prune_local(v)
    if slot!=candidate.world_slot:candidate.other_worlds[str(slot)]=local_data(v)
    prune(candidate)
    off=set(candidate.export_exclusions)-removed-{location_key(slot,cell)}
    if cell==-1:off.add(location_key(slot))
    candidate.export_exclusions=sorted(off)
    candidate.validate()
    return candidate
