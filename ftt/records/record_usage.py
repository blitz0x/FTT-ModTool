"""Known binary reference edges for saved project records, not a whole-game scan."""
from core import U,fields,string
from ftt.records.record_dependencies import layout
from ftt.projects.project_records import compile_draft,draft
from location_environment import assignments

def key_for_edit(e):
    return ('project',e['local']) if 'local' in e else tuple(e['identity'])

def labels(registry,index=None):
    types=registry.get('types',{})
    out=[]
    for e in registry.get('patch',{}).get('edits',[]):
        key=key_for_edit(e);cached=registry.get('catalog',{}).get(f'{key[0]}:{key[1]}',('', ''));row=__import__('ftt.records.record_defaults', fromlist=["*"]).edit_row(index,e) if index else None
        name=e.get('edid') or e.get('changes',{}).get('EDID') or (row.edid or row.name if row else '') or cached[1] or e.get('label') or f"{e.get('source','')}:{e.get('id',0):08X}"
        typ='GLOB' if e['kind']=='global' else row.typ if row else types.get(str(e.get('local')),'') or cached[0] or e.get('type','')
        out.append((key,name,typ,e['kind']))
    return out

def report(w,m,index,selected):
    records,ctx=compile_draft(draft(w.record_registry),index,m)
    def key(n):
        if n>>24==len(ctx):return ('project',n&0xffffff)
        if n>>24<len(ctx):return (ctx[n>>24],n&0xffffff)
        return None
    edges=set();opaque=set();names={k:(n,t) for k,n,t,_ in labels(w.record_registry,index)}
    for r in records:
        src=key(r.id);parts=list(fields(r.data()))
        if r.typ=='INFO' and len(r.path)==2 and r.path[1][0]==7:
            parent=key(U('<I',r.path[1][1])[0])
            if parent:edges.add((src,parent,'Parent topic'))
        for (tag,b),offsets in zip(parts,layout(r,parts)):
            if offsets is None:opaque.add(src);continue
            for off,_ in offsets:
                n=U('<I',b,off)[0];dst=key(n)
                if n and dst:edges.add((src,dst,tag))
    def label(k):
        if k in names:return ' · '.join(x for x in names[k] if x)
        row=index.winners.get(k)
        return ((row.edid or row.name or f'{k[1]:06X}')+' · '+row.typ) if row else f'{k[0]}:{k[1]:06X}'
    out=[]
    for src,dst,tag in sorted(edges):
        if src==selected:out.append(('Uses',label(dst),tag,dst))
        if dst==selected:out.append(('Used by',label(src),tag,src))
    for location,name,settings,schema in assignments(w):
        for field,n in settings.items():
            from location_environment import game_id
            from dlc import NAMES
            official=game_id(n);target=(NAMES[official>>24].lower(),official&0xffffff) if official is not None else ('project',n)
            if target==selected:out.append(('Used by',name,schema[field][0],('location',*location)))
    # Legacy materialized objects are keyed by the registry's stable origin.
    identity=w.record_registry.get('patch',{}).get('identity')
    if selected[0]=='project' and identity:
        from multiworld import worlds
        origin=f'{identity}:{selected[1]}'
        for slot,v in worlds(w).items():
            ids={int(k) for k,d in v.custom_records.items() if d.get('origin')==origin}
            from ftt.actors.actor_placement import BASE,ids as actor_ids
            n=BASE+selected[1]
            if n in actor_ids(v):ids.add(n)
            if not ids:continue
            count=sum(o['base'] in ids for o in v.objects)
            if count:out.append(('Used by',v.name,f'{count} placements',('location',slot,-1)))
            for c in v.interiors:
                count=sum(o['base'] in ids for o in c['objects'])
                if count:out.append(('Used by',c['name'],f'{count} placements',('location',slot,c['slot'])))
    if selected[0]=='project':
        from ftt.actors.npc_inventory import PROJECT_BASE
        n=PROJECT_BASE+selected[1]
        s=__import__('narrative').state(w)
        if str(n) in s.get('script_items',{}):
            from ftt.narrative.quest_actions import compile_topic
            for k,q in s['quests'].items():
                if n in compile_topic(q.get('script',{}),s,scope=k)[1].refs:out.append(('Used by',q['name'],'Gameplay script',('script',k)))
                for row in q['stages']:
                    if row.get('actions') and n in compile_topic(row,s)[1].refs:out.append(('Used by',q['name'],f"Stage {row['index']} result",('script',k)))
                for t,d in q['topics'].items():
                    if n in compile_topic(d,s)[1].refs:out.append(('Used by',q['name'],'Dialogue result',('script',k)))
            for k,d in s['npcs'].items():
                if any(n in compile_topic({'actions':r},s,attached=True)[1].refs for r in d.get('events',{}).values()):out.append(('Used by',d['name'],'Attached event',('npc',k)))
            for k,d in s.get('object_events',{}).items():
                if any(n in compile_topic({'actions':r},s,attached=True)[1].refs for r in d.get('events',{}).values()):
                    from object_events import objects,label as object_label
                    item=objects(w).get(k);out.append(('Used by',object_label(item) if item else k,'Object event',('object_event',k)))
        for k,d in w.narrative.get('npcs',{}).items():
            from ftt.actors.npc_record_links import edges as actor_edges
            for local,desc in actor_edges(d):
                if local==selected[1]:out.append(('Used by',d['name'],desc,('npc',k)))
            for row in d.get('inventory') or []:
                if row['item']==n:out.append(('Used by',d['name'],f"Inventory ×{row['count']}",('npc',k)))
            for row in (d.get('merchant') or {}).get('stock',[]):
                if row['item']==n:out.append(('Used by',d['name'],f"Merchant stock ×{row['count']}",('npc',k)))
    return out,len(opaque)
