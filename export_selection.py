"""Non-destructive publication scope. IDs never get renumbered by filtering."""
from copy import deepcopy, copy


def excluded(w,key):
    off=set(w.export_exclusions)
    if key.startswith('npc:project:'):key='npcs:'+key.split(':')[-1]
    if key in off:return True
    if key.startswith('topics:'):return 'quests:'+key.split(':')[1] in off
    return False


def canonical(key):
    return 'npcs:'+key.split(':')[-1] if key.startswith('npc:project:') else key


def location_key(slot,cell=-1):
    return 'location:'+str(slot)+((':'+str(cell)) if cell!=-1 else '')


def connection_excluded(w,key,m=None):
    if not key.startswith(('pair:','cross:','generated:','gate:','home:')):return False
    from multiworld import worlds
    slot=int(key.split(':')[1]);ws=worlds(w);a=ws.get(slot)
    if a is None:return False
    parts=key.split(':');kind=parts[0]
    if kind=='home':
        from ftt.travel.door_network import resolve
        o=resolve(a,(int(parts[2]),int(parts[3])));l=(o or {}).get('original_home_link')
        if not l:return False
        grid=w.original_areas.get(str(l['cell']),{}).get('grid')
        original='original:mojave:'+':'.join(map(str,grid)) if grid is not None else 'original:cell:'+str(l['cell'])
        return excluded(w,location_key(slot,int(parts[2]))) or excluded(w,original)
    if kind=='generated':return excluded(w,location_key(slot)) or excluded(w,location_key(slot,int(parts[2])))
    if kind=='pair':
        l=next((l for l in a.door_links if l['a']==[int(parts[2]),int(parts[3])]),None)
        return bool(l and any(excluded(w,location_key(slot,x[0])) for x in (l['a'],l['b'])))
    if kind=='cross':
        l=next((l for l in w.cross_links if l['a']==[slot,int(parts[2]),int(parts[3])]),None)
        return bool(l and any(excluded(w,location_key(x[0],x[1])) for x in (l['a'],l['b'])))
    from original_locations import modified
    return excluded(w,location_key(slot)) or any((slot,int(parts[2])) in row['gates'] and excluded(w,'original:'+':'.join(map(str,k))) for k,row in modified(w,m).items())


def plan(w,m=None):
    """Return isolated filtered project, warnings and blocking dependency errors.
    Slot zero is reserved as the exporter's structural root even when omitted.
    """
    from multiworld import worlds,switch,local_data
    from narrative import state
    from original_locations import modified
    from world_gates import put,gates
    from ftt.travel.door_network import disconnect
    off=set(w.export_exclusions);v=deepcopy(w);v.export_exclusions=[]
    warnings=[];errors=[]
    from ftt.projects.project_start import implicit_exclusions
    explicit=off-implicit_exclusions(w)
    if not off:return v,warnings,errors
    if any(not k.startswith(('npc:','shared:')) or k.startswith('npc:project:') for k in explicit):warnings.append('Selective publishing of locations, quests or project NPCs can invalidate existing saves. Never load a save inside an omitted location.')
    s=state(v);v.narrative=s
    for collection in ('npcs','quests','factions','quest_items'):
        if collection in s:s[collection]={k:d for k,d in s[collection].items() if collection+':'+k not in off}
    for k,q in s['quests'].items():q['topics']={t:d for t,d in q['topics'].items() if f'topics:{k}:{t}' not in off}
    v.project_characters={k:d for k,d in v.project_characters.items() if not excluded(w,'npc:'+k)}
    v.shared_bodies={k:d for k,d in v.shared_bodies.items() if 'shared:'+k not in off}
    from ftt.characters.character_exclusion import describe
    warnings.extend(describe(w,m))
    if any(k.startswith('shared:') for k in off):warnings.append('Excluded shared body/outfit resources revert to the winning installed meshes; NPC-specific fitted resources are retained.')
    original=modified(w,m);original_off=set();gate_off=set()
    for key,row in original.items():
        if 'original:'+':'.join(map(str,key)) in off:
            if row.get('cell') is not None:original_off.add(row['cell'])
            gate_off.update(tuple(x) for x in row['gates'])
    if s.get("resident_patrols"):
        s["resident_patrols"]={k:r for k,r in s["resident_patrols"].items() if r["location"][1] not in original_off}
    v.original_areas={k:d for k,d in v.original_areas.items() if int(k) not in original_off}
    from ftt.travel.map_markers import active as active_markers
    if w.map_markers:v.map_markers={**v.map_markers,"items":dict(active_markers(w))}
    for k,d in s['npcs'].items():
        p=d.get('placement')
        if p and (p['world']==-1 and p['cell'] in original_off or p['world']>=0 and excluded(w,location_key(p['world'],p['cell']))):errors.append(f"{d['name']}: placement is excluded. Include its location or exclude the NPC.")
        for r in d.get('schedule',[]):
            t=r['target']
            if t[0] in ('interior','exterior') and excluded(w,location_key(t[1],t[2] if t[0]=='interior' else -1)):errors.append(f"{d['name']}: AI schedule targets an excluded location.")
    from ftt.narrative.quest_targets import used_cells
    try:
        for key in used_cells(s):
            t=s['visit_cells'][key]['target']
            if t[0]=='interior' and excluded(w,location_key(t[1],t[2])):errors.append(f"Quest visit/marker uses excluded interior {s['visit_cells'][key]['edid']}.")
    except Exception as e:errors.append(str(e))
    for q in s['quests'].values():
        for d in q['topics'].values():
            if d['speaker'] not in s['npcs']:errors.append(f"{q['name']}: dialogue '{d['name']}' requires an excluded NPC.")
            if any(t not in q['topics'] for t in d.get('choices',[])):errors.append(f"{q['name']}: dialogue '{d['name']}' links to an excluded topic.")
    # Preserve the project root and its ID namespace; remove its world records
    # from the final plugin if requested. Keep custom base records, which may
    # be referenced from other worlds.
    v=switch(v,0);ws=worlds(v);all_custom={k:d for a in ws.values() for k,d in a.custom_records.items()}
    disconnected=0
    for slot,a in ws.items():
        root_off=excluded(w,location_key(slot))
        for l in list(a.door_links):
            x,y=l['a'],l['b'];key=f'pair:{slot}:{x[0]}:{x[1]}'
            if key in off or any(excluded(w,location_key(slot,c[0])) for c in (x,y)):
                disconnect(a,x);disconnected+=1
        for c in a.interiors:
            for o in c['objects']:
                if o.get('original_home_link') and (f"home:{slot}:{c['slot']}:{o['slot']}" in off or connection_excluded(w,f"home:{slot}:{c['slot']}:{o['slot']}",m)):
                    o.pop('original_home_link');disconnected+=1
                if o.get('link') and (f"generated:{slot}:{c['slot']}:{o['slot']}" in off or root_off or excluded(w,location_key(slot,c['slot']))):o.pop('link');disconnected+=1
        for g,q,arr in list(gates(a)):
            if root_off or (slot,g) in gate_off or f'gate:{slot}:{g}' in off:put(a,g,None,arr);disconnected+=1
        a.interiors=[c for c in a.interiors if not excluded(w,location_key(slot,c['slot']))]
        if root_off:
            a.objects=[];a.size=1;a.size_y=None;a.heights=[[64]*33 for _ in range(33)];a.paint={};a.roads=[];a.water={};a.navigation={};a.arrival={};a.texture=0
        if slot and (not root_off or a.interiors):v.other_worlds[str(slot)]=local_data(a)
        elif slot:v.other_worlds.pop(str(slot),None)
    v.custom_records=all_custom
    keep=[]
    for l in v.cross_links:
        a,b=l['a'],l['b'];key=f'cross:{a[0]}:{a[1]}:{a[2]}'
        if key in off or any(excluded(w,location_key(x[0],x[1])) for x in (a,b)):disconnected+=1
        else:keep.append(l)
    v.cross_links=keep
    from ftt.travel.original_home_links import prune_missing
    prune_missing(v)
    if disconnected:warnings.append(f'{disconnected} travel connection(s) will be omitted; surviving doors may no longer lead anywhere. Verify access routes.')
    if any(k.startswith('location:') for k in explicit):warnings.append('Interiors have independent inclusion. Verify access to retained locations when excluding exteriors.')
    if not errors:
        try:v.validate()
        except Exception as e:errors.append(str(e))
    return v,warnings,errors


def selected(w,m=None):
    v,warnings,errors=plan(w,m)
    if errors:raise ValueError('Export selection has unresolved dependencies:\n'+'\n'.join(errors))
    return v,warnings


def strip_exteriors(blob,report,slots,w=None):
    """Remove omitted worldspaces while retaining independently included CELL groups."""
    from core import walk,fields,record,P,U,node_count,fid
    from multiworld_export import parse,Group,encode
    from collections import Counter
    nodes=parse(blob);head=next(walk(blob));slot=sum(k=='MAST' for k,b in fields(head.data()));from world_allocation import local_id
    forms={(slot<<24)|local_id(w,s,0x800) for s in slots}
    for n in nodes[1:]:
        if isinstance(n,Group) and n.kind==0 and n.label==b'WRLD':
            n.children=[x for x in n.children if not (isinstance(x,Group) and x.kind==1 and x.label in {fid(form) for form in forms}) and not (not isinstance(x,Group) and U('<I',x,12)[0] in forms)]
    body=b''.join(encode(n) for n in nodes[1:] if not isinstance(n,Group) or n.children)
    parts=[(k,P('<fII',U('<f',b)[0],node_count(body),U('<I',b,8)[0]) if k=='HEDR' else b) for k,b in fields(head.data())]
    out=record('TES4',0,parts,head.flags,head.version)+body
    report.update(bytes=len(out),records=dict(Counter(r.typ for r in walk(out))),groups_and_records=node_count(out)-1,arrival=None)
    report.pop('arrival_marker',None)
    if 'navigation_preflight' in report:
        from ftt.navigation.nav_finalize import audit_plugin
        report['navigation_preflight']=audit_plugin(out)
    if 'worlds' in report:
        report['worlds']=[r for r in report['worlds'] if r['slot'] not in slots];report['world_count']=len(report['worlds'])
        if report['worlds']:report['arrival']=report['worlds'][0]['arrival']
    return out


def strip_primary(blob,report):return strip_exteriors(blob,report,{0})
