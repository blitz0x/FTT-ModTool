"""Conservative authoring checks and explicit, undoable repairs."""
from multiworld import worlds


def terrain_issues(world, master):
    if master is None:return []
    from location_creation import ground_materials
    _,suggested=ground_materials(master)
    rows=[]
    for slot,w in sorted(worlds(world).items()):
        if w.draft_anchor:continue
        from landscape import validate_paint
        for tex in sorted(validate_paint(w)):
            entry=master.entries.get(tex)
            if not entry or entry.typ!='LTEX':
                rows.append(dict(level='Error',area='Landscape',name=w.name,message=f'Painted ground material {tex:08X} is missing from game data. Check the installed DLC and material selections.',kind='location',key=[slot,-1]))
        entry=master.entries.get(w.texture)
        if not w.texture or not entry or entry.typ!='LTEX':
            message=('No explicit base ground texture is selected.' if not w.texture else 'The selected base ground texture is not available in the loaded game data.')
            row=dict(level='Warning' if not w.texture else 'Error',area='Landscape',name=w.name,message=message+' Choose a base material before painting.',kind='location',key=[slot,-1])
            if not w.texture and suggested:row.update(repair='base_ground',repair_value=suggested.id,repair_label=suggested.name or suggested.edid or str(suggested.id))
            rows.append(row)
    return rows


def repair_ground(app,issue):
    """Only fill a missing choice. Never replace a selected texture or paint."""
    from edit_history import local
    slot,cell=issue['key'];master=app.game_master
    if cell!=-1 or issue.get('repair')!='base_ground' or master is None:raise ValueError('No safe repair available.')
    w=worlds(app.world).get(slot)
    t=issue.get('repair_value');entry=master.entries.get(t)
    if w is None or w.draft_anchor or w.texture or not entry or entry.typ!='LTEX':raise ValueError('The location or suggested material changed. Refresh checks.')
    app.snapshot_project_fields('Mod Doctor: set base ground',{slot:('texture',)})
    local(app.world,slot)['texture']=t
    app.finish_edit()
    if app.world.world_slot==slot:
        app.texture_text.set(entry.label());app.refresh_paint_panel();app.view.invalidate_terrain();app.redraw()
    return t


def travel_issues(world):
    """Known authored door network only: scripts/teleports are not analyzed."""
    from collections import defaultdict, deque
    from world_gates import gates
    locations={};adj=defaultdict(set);starts=set()
    def connect(a,b):adj[a].add(b);adj[b].add(a)
    for slot,w in sorted(worlds(world).items()):
        ext=(slot,-1)
        if not w.draft_anchor:
            locations[ext]=w.name
            if any(gates(w)):starts.add(ext)
        for cell in w.interiors:
            key=(slot,cell['slot']);locations[key]=cell['name']
            if any(o.get('original_home_link') for o in cell['objects']):starts.add(key)
            if not w.draft_anchor and any(o.get('link') for o in cell['objects']):connect(ext,key)
        for link in w.door_links:connect((slot,link['a'][0]),(slot,link['b'][0]))
    for link in world.cross_links:connect(tuple(link['a'][:2]),tuple(link['b'][:2]))
    reached=set(starts);queue=deque(starts)
    while queue:
        for key in adj[queue.popleft()]:
            if key in locations and key not in reached:reached.add(key);queue.append(key)
    return [dict(level='Warning',area='Travel',name=name,message='No authored door route from the original game was found. Use World Builder → Travel to connect an entrance, or verify your scripted travel separately.',kind='location',key=list(key)) for key,name in locations.items() if key not in reached]


def navigation_issues(world):
    """Read-only draft coverage and provenance checks, not runtime certification."""
    from ftt.navigation.navigation import authored_count, provenance
    from ftt.navigation.interior_navigation import unpack_draft, signature
    from export_selection import excluded
    rows=[]
    def add(slot,cell,name,message):
        rows.append(dict(level='Warning',area='Navigation',name=name,message=message,kind='location',key=[slot,cell],action='navigation'))
    for slot,w in sorted(worlds(world).items()):
        n=w.navigation
        if not w.draft_anchor and not excluded(world,f'location:{slot}'):
            cells=n.get('cells',{});missing=(w.size*w.height_cells)-len(cells)
            blocked=sum(not authored_count(n,*map(int,k.split(','))) for k in cells)
            stale,legacy=provenance(w)
            if missing:add(slot,-1,w.name,f'{missing} of {(w.size*w.height_cells)} outdoor cells have no navigation draft. Generate missing cells without replacing your existing edits.')
            if blocked:add(slot,-1,w.name,f'{blocked} outdoor cells have no walkable triangles. Review whether these areas are intentionally blocked.')
            if stale:add(slot,-1,w.name,f'{len(stale)} outdoor drafts are stale after scene changes. Regenerate or review and accept the existing draft.')
            if legacy:add(slot,-1,w.name,f'{len(legacy)} outdoor drafts have no recorded scene provenance. Review clearance before accepting them.')
            if len(cells)>blocked and not n.get('export'):add(slot,-1,w.name,'Walkable drafts exist but are not included in the plugin. Use Finalize project to rehearse and enable export.')
        for c in w.interiors:
            if excluded(world,f'location:{slot}:{c["slot"]}'):continue
            def note(msg):add(slot,c['slot'],c['name'],msg)
            if not c.get('navigation'):
                note('No indoor navigation draft. Generate it from the room geometry after placing floors and obstacles.');continue
            d=unpack_draft(c['navigation'])
            if d['source']!=signature(c):note('Indoor navigation is stale after object changes. Regenerate and review it before publishing.')
            if d['missing']:note(f'{len(d["missing"])} source models were missing during generation. Check game assets before regenerating.')
            if not any(f[3] for f in d['faces']):note('No walkable indoor triangles. Check that the room has floors and review generation settings.')
            elif not world.auto_navigation and not c.get('navigation_export'):note('Walkable indoor draft is not included in the plugin. Use Finalize project to rehearse and enable export.')
    return rows
