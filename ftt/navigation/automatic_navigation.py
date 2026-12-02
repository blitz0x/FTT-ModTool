"""Non-destructive automatic project navigation finalization at every normal export entry.

Only project-owned meshes are enabled. Never regenerate a painted mesh or
modify an original-game NAVM/NAVI. Manual mode preserves explicit export choices.
"""
from copy import copy


def prepare(world, master):
    from multiworld import worlds
    from export_selection import excluded
    from ftt.navigation.interior_nav_export import build
    from ftt.navigation.interior_navigation import unpack_draft,pack_draft,repair_layer_conflicts
    result=world; notes=[]; warnings=[]; count=0
    if not world.auto_navigation:return result,notes,warnings,count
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
                if any(o.get('original_home_link') or o.get('link') for o in c['objects']) or any(k[0]==c['slot'] for l in w.door_links for k in (l['a'],l['b'])) or any(k[:2]==[slot,c['slot']] for l in world.cross_links for k in (l['a'],l['b'])):
                    warnings.append(label+': no navigation draft; open Navigation and generate a walkable floor for NPCs.')
                continue
            draft=unpack_draft(c['navigation'])
            if not c.get('navigation_export') and (draft['missing'] or not any(f[3] for f in draft['faces'])):
                warnings.append(label+': navigation not exported — '+('source models are missing' if draft['missing'] else 'no walkable triangles')+'. Generate or correct the draft in Navigation before relying on NPC movement.')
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
    from multiworld import STRIDE
    from ftt.navigation.nav_doors import annotate,verify
    head=next(walk(blob));own=sum(k=='MAST' for k,_ in fields(head.data()));prefix=own<<24
    cells={};doors=set()
    for slot,_,c,o,_ in links(world):
        if not(c.get('navigation_export') and c.get('navigation_door_links')):continue
        cells[prefix|((cell_id(c)&0xffffff)+slot*STRIDE)]=c
        doors.add(prefix|((object_id(c,o)&0xffffff)+slot*STRIDE))
    if not doors:return blob,[]
    blob,warnings=annotate(blob,set(),cells,only_doors=doors)
    verify(blob)
    return blob,warnings
