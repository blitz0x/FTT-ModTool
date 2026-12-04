"""Snapshot-only automatic navigation for authored exterior worldspaces.
Never edits master meshes or replaces saved tile/vertex painting.
"""
from math import floor
import struct


def prepare(project, world, master, cancel=lambda:False):
    from ftt.navigation.navigation import key, authored_count, provenance
    from ftt.navigation.nav_doors import endpoints
    from ftt.travel.arrival import landing
    from export_selection import excluded, location_key
    from multiworld import switch
    from ftt.navigation.nav_geometry import CollisionTiles
    from pathlib import Path
    if excluded(project, location_key(world.world_slot)) or world.draft_anchor:
        return world.navigation, [], [], 0
    n=world.navigation
    # Explicit legacy/manual choices remain authoritative. The exterior editor
    # can remove them to return to automatic mode.
    if 'export' in n:
        return n, [], [], 0
    view=switch(project,world.world_slot)
    points=[p for _,_,p in endpoints(view)]
    from ftt.travel.map_markers import active
    points.extend((d["x"],d["y"],d["z"]) for _,d in active(project) if d["cell"] is None and d["world"]==world.world_slot)
    for k,d in project.narrative.get('npcs',{}).items():
        p=d.get('placement')
        if p and (p['world'],p['cell'])==(world.world_slot,-1) and not excluded(project,'npcs:'+k):
            points.append((p['x'],p['y'],p['z']))
        if not excluded(project,'npcs:'+k):
            for row in d.get('schedule',[]):
                t=row.get('target',[]) if isinstance(row,dict) else []
                if isinstance(t,list) and len(t)==4 and t[0]=='exterior' and t[1]==world.world_slot and all(type(i)==int and 0<=i<bound for i,bound in zip(t[2:],world.dimensions)):
                    points.append(((t[2]+.5)*4096,(t[3]+.5)*4096,0))
    from ftt.actors.actor_placement import catalog
    actor_ids=set(catalog(project.record_registry))
    for o in world.objects:
        if o.get('arrival_marker'):continue
        if o.get('disabled'):continue
        typ=getattr(master.entries.get(o['base']),'typ',None)
        if typ in ('NPC_','CREA','LVLN','LVLC') or o['base'] in actor_ids:points.append((o['x'],o['y'],0))
    cells=dict(n.get('cells',{}));targets=set()
    if points:
        points.append(landing(world)[:3])
        seeds=[(floor(p[0]/4096),floor(p[1]/4096)) for p in points]
        # Fill a connected rectangle around occupied/arrival cells, with one
        # surrounding cell where available. Unused distant land is not meshed.
        xs,ys=zip(*seeds)
        targets={(x,y) for x in range(max(0,min(xs)-1),min(world.size,max(xs)+2))
                       for y in range(max(0,min(ys)-1),min(world.height_cells,max(ys)+2))}
    missing={p for p in targets if key(*p) not in cells}
    notes=[];warnings=[];label=world.name
    if missing:
        from meshes import MeshLibrary,parse_nif,model_path
        from world_records import attach
        m=attach(world,master)
        library=MeshLibrary(getattr(m,'data_dir',Path(m.path).parent),project.variant_assets,project.pbr_materials)
        def load(base):
            e=m.entries.get(base)
            try:return parse_nif(library.read_asset(model_path(e.model))) if e and e.model else None
            except (ValueError,OSError,KeyError,EOFError,TypeError,struct.error):return None
        from ftt.travel.door_network import pairs
        linked={k[1] for k in pairs(view) if k[0]==-1}
        linked.update(k[2] for l in view.cross_links for k in (l['a'],l['b']) if tuple(k[:2])==(view.world_slot,-1))
        objects=list(world.objects)
        def ignore(o):
            typ=getattr(m.entries.get(o['base']),'typ',None)
            return o.get('disabled',False) or typ in ('LIGH','NPC_','CREA','LVLN','LVLC') or (typ=='DOOR' and o['slot'] in linked)
        # Generated travel doors are intentionally absent from obstacle input.
        geometry=CollisionTiles(world,objects,load,22,missing,ignore,cancel)
        for x,y in sorted(missing):
            if cancel():raise InterruptedError("Exterior generation canceled")
            cells[key(x,y)]=geometry.generate(x,y)
        notes.append(f'{label}: generated {len(missing)} missing exterior cells for travel/NPC coverage (export snapshot only).')
        if geometry.missing:warnings.append(f'{label}: {len(geometry.missing)} missing exterior model types use approximate obstacle clearance.')
    if not cells:return n,notes,warnings,0
    candidate=dict(n,cells=cells)
    active=sum(bool(authored_count(candidate,*map(int,k.split(',')))) for k in cells)
    if not active:
        warnings.append(f'{label}: no walkable exterior navigation; review terrain and obstacle clearance in Navigation.')
        return n,notes,warnings,0
    stale,_=provenance(world)
    if stale:warnings.append(f'{label}: {len(stale)} saved exterior navigation drafts are stale after scene changes; review them in Navigation. Painting has been preserved.')
    candidate.update(export=True,spatial_grid=True,door_links=True)
    notes.append(f'{label}: finalized {active} exterior cells with spatial grids and door links; {(world.size*world.height_cells)-active} cells have no exported mesh.')
    return candidate,notes,warnings,active
