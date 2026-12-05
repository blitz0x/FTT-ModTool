"""Project NPC patrols. Stops use placement coordinates and stable narrative IDs."""
import math
from copy import copy, deepcopy
from core import P, fid, record, PERSIST
from narrative import allocate, state, validate
from multiworld import worlds
from world_allocation import local_id
from multiworld_export import Group, find_group
from ftt.actors.npc_placement import placement_record
from ftt.travel.map_markers import heading_base


def checked(world, actor, route, identity, master=None):
    p = actor.get('placement')
    if not (actor.get('clone') or actor.get('owner')) or not p or route['location'] != [p['world'], p['cell']]:
        raise ValueError('Remove the patrol before moving this actor to another location.')
    identity(route['id'])
    if not 2 <= len(route['stops']) <= 128:
        raise ValueError('A patrol needs 2 to 128 stops.')
    for stop in route['stops']:
        identity(stop['id'])
        xyz = stop['xyz']
        if p['world'] >= 0 or master:
            placement_record(world, route['location'], xyz, master=master)
        elif len(xyz) != 3 or not all(math.isfinite(v) for v in xyz):
            raise ValueError('Invalid patrol position.')


def updated(world, key, points, master):
    data = deepcopy(state(world))
    from ftt.actors.placed_population import resident
    original=key.startswith('resident:')
    actor=resident(world,master,key) if original else data['npcs'][key]
    if not actor:raise ValueError('The selected actor is missing from the loaded location.')
    if points:
        p = actor['placement']
        old = actor.get('patrol') or {}
        route = dict(id=old.get('id') or allocate(data), location=[p['world'], p['cell']],
                     stops=[dict(id=s.get('id') or allocate(data), xyz=list(s['xyz'])) for s in points])
        checked(world, actor, route, lambda k: None, master)
        if original:data.setdefault('resident_patrols',{})[key]=route
        else:actor['patrol'] = route
    else:
        if original:data.get('resident_patrols',{}).pop(key,None)
        else:actor.pop('patrol', None)
    draft = copy(world)
    draft.narrative = data
    validate(draft)
    return data


def emit(nodes, route, world, master, lookup, form, add, add_name, reference_condition=None):
    from narrative import empty_script
    from core import z as encode_name
    from original_locations import ensure_cell, ensure_persistent_cell
    slot, cell = route['location']
    points = route['stops']
    x,y,z = points[0]['xyz']
    if slot == -1:
        target = (ensure_cell(nodes, master, cell, x,y,z,0,lookup) if cell in master.interiors
                  else ensure_persistent_cell(nodes, master, cell, lookup))
    else:
        cid = form(local_id(world,slot,0x801 if cell == -1 else 0x4000+cell))
        target = find_group(nodes,6,cid)
        if target is None and cell == -1:
            parent = find_group(nodes,1,form(local_id(world,slot,0x800)))
            if parent:
                target = Group(6,fid(cid))
                parent.children.insert(1,target)
    if target is None:
        raise ValueError('Missing patrol destination cell.')
    persistent = next((g for g in target.children if isinstance(g,Group) and g.kind == 8),None)
    if persistent is None:
        persistent = Group(8,target.label)
        target.children.insert(0,persistent)
    base = heading_base(master)
    for i, stop in enumerate(points):
        x,y,z = stop['xyz']
        if slot >= 0 and cell == -1:
            z += worlds(world)[slot].height(x,y)
        next_id = form(points[(i+1)%len(points)]['id'])
        parts = [('NAME',fid(base)),('XLKR',fid(next_id)),('DATA',P('<6f',x,y,z,0,0,0))]
        persistent.children.append(record('REFR',form(stop['id']),parts,PERSIST,master.version))
    name = f"FTT_Patrol_{int(route['id']):06X}"
    add_name({'edid':name})
    parts = [('EDID',encode_name(name)),('PKDT',P('<IBxHH2x',0,13,0,0)),
             ('PLDT',P('<IIi',0,form(points[0]['id']),32)),('PSDT',P('<bbbbI',-1,-1,0,-1,0)),
             ('IDLF',bytes(1)),('IDLC',bytes(4)),('IDLT',P('<f',0)),('PKPT',bytes((1,0)))]
    if reference_condition:parts.insert(4,('CTDA',reference_condition))
    for event in ('POBA','POEA','POCA'):
        parts.extend([(event,b''),('INAM',fid(0)),*empty_script(),('TNAM',fid(0))])
    pid = form(route['id'])
    add('PACK',[record('PACK',pid,parts,0,master.version)])
    return ('PKID',fid(pid))
