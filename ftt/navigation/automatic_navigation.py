"""Non-destructive automatic project navigation finalization at every normal export entry.

Only project-owned meshes are enabled. Never regenerate a painted mesh or
modify an original-game NAVM/NAVI. Manual mode preserves explicit export choices.
"""
from copy import copy


def prepare(world, master):
    from multiworld import worlds
    from export_selection import excluded,connection_excluded
    from ftt.navigation.interior_nav_export import build
    from ftt.navigation.interior_navigation import unpack_draft,pack_draft,repair_layer_conflicts
    result=world; notes=[]; warnings=[]; count=0
    if not world.auto_navigation:return result,notes,warnings,count
    # Included project NPC placements require a floor even if no doors have been linked yet.
    actor_rooms={(p['world'],p['cell']) for key,d in world.narrative.get('npcs',{}).items()
                 if not excluded(world,'npcs:'+key) and (p:=d.get('placement')) and p['world']>=0 and p['cell']>=0}
    for slot,w in worlds(world).items():
        from ftt.navigation.auto_exterior_nav import prepare as prepare_exterior
        nav,ext_notes,ext_warnings,ext_count=prepare_exterior(world,w,master)
        notes.extend(ext_notes);warnings.extend(ext_warnings)
        if nav is not w.navigation:
            if result is world:result=copy(world);result.other_worlds=dict(world.other_worlds)
            if slot==world.world_slot:result.navigation=nav
            else:result.other_worlds[str(slot)]=dict(result.other_worlds[str(slot)],navigation=nav)
        rooms=None
        for i,c in enumerate(w.interiors):
            if excluded(world,f'location:{slot}:{c["slot"]}'):continue
            label=f'{w.name} / {c["name"]}'
            if not c.get('navigation'):
                def enabled(key):return not excluded(world,key) and not connection_excluded(world,key,master)
                linked=any((o.get('original_home_link') and enabled(f'home:{slot}:{c["slot"]}:{o["slot"]}')) or
                           (o.get('link') and enabled(f'generated:{slot}:{c["slot"]}:{o["slot"]}')) for o in c['objects'])
                linked=linked or any(any(k[0]==c['slot'] for k in (l['a'],l['b'])) and enabled(f'pair:{slot}:{l["a"][0]}:{l["a"][1]}') for l in w.door_links)
                linked=linked or any(any(tuple(k[:2])==(slot,c['slot']) for k in (l['a'],l['b'])) and enabled('cross:'+':'.join(map(str,l['a']))) for l in world.cross_links)
                if not (linked or (slot,c['slot']) in actor_rooms):continue
                # A creation-time timeout can leave no draft at all. Retry only
                # absent drafts on an isolated export snapshot, never painted ones.
                from ftt.navigation.auto_interior_nav import seed
                from multiworld import switch
                generated=dict(c)
                reason=seed(generated,master,switch(world,slot))
                if not generated.get('navigation') or not generated.get('navigation_export'):
                    warnings.append(label+': no exportable navigation draft. '+reason+' Open Navigation to generate or review the walkable floor.')
                    continue
                c=generated
                if rooms is None:rooms=list(w.interiors)
                rooms[i]=c
                notes.append(label+': generated missing interior navigation for export (saved project unchanged).')
            draft=unpack_draft(c['navigation'])
            if not c.get('navigation_export') and (draft['missing'] or not any(f[3] for f in draft['faces'])):
                missing=draft['missing']
                detail='no walkable triangles'
                if missing:
                    names=[getattr(master.entries.get(b),'edid','') or f'{b:08X}' for b in missing[:5]]
                    detail=f'{len(missing)} source model(s) unavailable: '+', '.join(names)+(' …' if len(missing)>5 else '')
                warnings.append(label+': navigation not exported — '+detail+'. Check game assets and regenerate in Navigation before relying on NPC movement.')
                continue
            candidate=c
            try:
                build(candidate,getattr(master,'nav_version',12))
            except (ValueError,KeyError,OverflowError) as exc:
                # Older prefab drafts can contain multiple sampled surfaces of
                # one floor. Repair only that known topology defect, on the
                # detached export snapshot. Do not bypass other validation.
                repaired=0
                if any(t in str(exc) for t in ('Non-manifold interior navigation edge','same-direction edge','Duplicate interior triangle after float32')):
                    fixed,repaired=repair_layer_conflicts(draft,conflicts_only=True)
                    if repaired:
                        candidate=dict(c,navigation=pack_draft(fixed))
                        try:build(candidate,getattr(master,'nav_version',12))
                        except (ValueError,KeyError,OverflowError):repaired=0
                if not repaired:
                    raise ValueError(label+': automatic navigation cannot finalize this draft. '+str(exc)+'. Open Navigation, use Repair overlapping floors or regenerate the mesh. Other invalid geometry must be corrected before export.') from exc
                notes.append(label+f': repaired {repaired} overlapping floor samples in export snapshot; saved draft unchanged.')
                warnings.append(label+f': resolved {repaired} overlapping floor samples for export. Use Repair overlapping floors in Navigation to update the saved overlay.')
            count+=1
            if candidate is c and c.get('navigation_export') and c.get('navigation_door_links'):continue
            if rooms is None:rooms=list(w.interiors)
            rooms[i]=dict(candidate,navigation_export=True,navigation_door_links=True)
            if not (c.get('navigation_export') and c.get('navigation_door_links')):notes.append(label+': enabled geometry, spatial grid and door links.')
        if rooms is not None:
            if result is world:result=copy(world);result.other_worlds=dict(world.other_worlds)
            if slot==world.world_slot:result.interiors=rooms
            else:result.other_worlds[str(slot)]=dict(result.other_worlds[str(slot)],interiors=rooms)
    return result,notes,warnings,count


def original_home_doors(blob, world):
    """Resolve final master-remapped IDs for home entrances added by scenery merge."""
    from core import walk,fields
    from ftt.travel.original_home_links import links
    from interiors import cell_id,object_id
    from world_allocation import local_id
    from ftt.navigation.nav_doors import annotate,verify
    head=next(walk(blob));own=sum(k=='MAST' for k,_ in fields(head.data()));prefix=own<<24
    cells={};doors=set()
    for slot,_,c,o,_ in links(world):
        if not(c.get('navigation_export') and c.get('navigation_door_links')):continue
        cells[prefix|local_id(world,slot,cell_id(c)&0xffffff)]=c
        doors.add(prefix|local_id(world,slot,object_id(c,o)&0xffffff))
    if not doors:return blob,[]
    blob,warnings=annotate(blob,set(),cells,only_doors=doors)
    verify(blob)
    return blob,warnings
