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
        for k in ('size','size_y','seed','relief','heights','objects','texture','route','paint','roads','water','navigation','arrival','extra_gates','environment','draft_anchor'):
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


def original_exterior_reset(world, master, cid):
    """Plan an atomic reset of one original exterior, retaining authored definitions.

    The installed master is read-only. Other original cells and custom locations
    are preserved; dependent placements and door links are detached, not deleted
    as NPC/quest/interior definitions. Validate before the caller commits.
    """
    from original_locations import modified
    from narrative import state
    from world_gates import gates, put
    from ftt.travel.original_home_links import links
    rows=modified(world,master)
    match=next(((key,row) for key,row in rows.items() if row['kind']=='Exterior' and row['cell']==cid),None)
    if cid is None or match is None:raise ValueError('This original exterior is no longer available.')
    key,row=match
    area=world.original_areas.get(str(cid),{})
    candidate=deepcopy(world)
    notices=[];removed_keys={'original:'+':'.join(map(str,key))}
    counts=[]
    for field,label in (('objects','placed objects'),('overrides','original object overrides')):
        if area.get(field):counts.append(f'{len(area[field])} {label}')
    if area.get('landscape'):counts.append('landscape edits')
    if area.get('environment'):counts.append('environment edits')
    if counts:notices.append('Discard: '+', '.join(counts)+'.')
    # Preserve an allocator high-water mark on a remaining area, if available.
    old_high=max((a.get('next_object',0x700000) for a in candidate.original_areas.values()),default=0x700000)
    candidate.original_areas.pop(str(cid),None)
    if candidate.original_areas:
        a=next(iter(candidate.original_areas.values()));a['next_object']=max(a.get('next_object',0x700000),old_high)
    table=candidate.map_markers.get('items',{})
    markers=[d['name'] for d in table.values() if d['cell']==cid]
    if markers:
        notices.append('Remove fast-travel markers: '+', '.join(markers)+'.')
        candidate.map_markers['items']={k:d for k,d in table.items() if d['cell']!=cid}
    gate_set=set(map(tuple,row['gates']))
    for slot,v in worlds(candidate).items():
        changed=False
        for g,q,arrival in list(gates(v)):
            if (slot,g) in gate_set:
                notices.append(f'Disconnect entrance {g+1} to {v.name}. The outdoor area remains.')
                put(v,g,None,arrival);removed_keys.add(f'gate:{slot}:{g}');changed=True
        for c in v.interiors:
            for o in c['objects']:
                if o.get('original_home_link',{}).get('cell')==cid:
                    o.pop('original_home_link');removed_keys.add(f"home:{slot}:{c['slot']}:{o['slot']}");changed=True
                    notices.append(f"Disconnect entrance to {c['name']}. The interior remains.")
        if changed and slot!=candidate.world_slot:candidate.other_worlds[str(slot)]=local_data(v)
    s=state(candidate)
    for n,d in s['npcs'].items():
        p=d.get('placement')
        if p and p['world']==-1 and p['cell']==cid:
            d.pop('placement',None)
            notices.append(f"Unplace NPC: {d['name']}. Its design, dialogue and equipment remain; place it again before relying on it in gameplay.")
        if any(r.get('target')==['original',cid] for r in d.get('schedule',[])):
            notices.append(f"NPC routine for {d['name']} still targets this original game location. The routine is retained.")
    if candidate.narrative:candidate.narrative=s
    candidate.export_exclusions=[k for k in candidate.export_exclusions if k not in removed_keys]
    try:candidate.validate()
    except ValueError as exc:raise ValueError('Reset would invalidate dependent project content. Move or edit the dependent content first.\n'+str(exc)) from exc
    return candidate,notices
