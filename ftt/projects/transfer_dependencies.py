"""Dependency planning for detached transfers. Only typed, authored references are relocated."""
from copy import deepcopy
from uuid import uuid4
import re
from narrative import state,allocate
from multiworld import worlds
from ftt.actors.npc_inventory import is_project,PROJECT_BASE
from world_records import is_custom
from core import fields,walk,record,string,COMP


def plan(source,selection):
    from ftt.narrative.quest_actions import compile_topic
    from ftt.actors.npc_record_links import edges
    s=state(source);ws=worlds(source);keys=dict.fromkeys(selection);refs=set();records=set();origins={}
    from asset_variants import items as variant_items
    variants=variant_items(source)
    prefix=source.record_registry.get('patch',{}).get('identity','')+':'
    for v in ws.values():
        for n,d in v.custom_records.items():
            if d['origin'].startswith(prefix):origins[int(n)]=int(d['origin'].split(':')[-1])
    def add(k):keys[k]=None
    def loc(t):
        if t[0]=='interior':add(('location',t[1],t[2]))
        elif t[0]=='exterior':add(('location',t[1],-1))
    def ref(n):
        if is_project(n):add(('record',n-PROJECT_BASE))
        elif isinstance(n,str):
            for kind,table in [('npc','npcs'),('quest','quests'),('faction','factions'),('quest_item','quest_items')]:
                if n in s.get(table,{}):add((kind,n));return
            if n in s.get('visit_cells',{}):refs.add(n);loc(s['visit_cells'][n]['target'])
            elif n.startswith('FTT_Npc_'):
                key=str(int(n[8:],16));add(('npc',key));p=s['npcs'][key].get('placement')
                if p and p['world']>=0:add(('location',p['world'],p['cell']))
            elif n.startswith('FTT_Ref_'):
                from ftt.gameplay.script_references import index
                hit=index(source).get(n)
                if not hit:raise ValueError('Missing placed-object dependency: '+n)
                if hit[0]==-1:raise ValueError('Scripts with private arrival points in original locations cannot be transferred yet. Recreate the script and destination in the receiving project.')
                add(('location',hit[0],hit[1]))
    def conditions(d):
        for g in d.get('conditions',[]):
            for r in g:ref(r['ref'])
    def actions(d,scope=None,attached=False):
        for n in compile_topic(d,s,scope=scope,attached=attached)[1].refs:ref(n)
    done=set()
    while pending:= [k for k in keys if k not in done]:
        for k in pending:
            done.add(k);kind=k[0]
            if kind=='record':
                records.add(k[1])
                for base,local in origins.items():
                    if local==k[1] and str(base) in s.get('object_events',{}):
                        for rows in s['object_events'][str(base)]['events'].values():actions({'actions':rows},attached=True)
                continue
            if kind=='location':
                v=ws[k[1]];data=vars(v) if k[2]==-1 else next(c for c in v.interiors if c['slot']==k[2])
                for n in data.get('environment',{}).values():
                    if type(n)==int:add(('record',n))
                for o in data['objects']:
                    n=o['base']
                    if n in origins:add(('record',origins[n]))
                    elif str(n) in variants:add(('variant',n))
                    elif is_project(n):ref(n)
                    if str(n) in s.get('object_events',{}) and n not in origins:raise ValueError('This object gameplay attachment uses an unsupported legacy record.')
            elif kind=='npc':
                d=s['npcs'][k[1]]
                for n,_ in edges(d):add(('record',n))
                for row in (d.get('inventory') or [])+(d.get('merchant') or {}).get('stock',[]):ref(row['item'])
                for row in d.get('factions',[]):ref(row['faction'])
                conditions(d.get('companion') or {})
                for row in d.get('schedule',[]):loc(row['target']);ref(row['quest'])
                for rows in d.get('events',{}).values():actions({'actions':rows},attached=True)
                for qid,q in s['quests'].items():
                    if any(t['speaker']==k[1] for t in q['topics'].values()):add(('quest',qid))
            elif kind=='quest':
                q=s['quests'][k[1]]
                for t in q['topics'].values():
                    ref(t['speaker']);conditions(t);actions(t)
                    p=s['npcs'][t['speaker']].get('placement')
                    if p and p['world']>=0:add(('location',p['world'],p['cell']))
                for row in q['stages']:actions(row)
                for row in q['objectives']:
                    for n in row.get('targets',[]):
                        ref(n)
                        if n in s['npcs']:
                            p=s['npcs'][n].get('placement')
                            if p and p['world']>=0:add(('location',p['world'],p['cell']))
                if 'script' in q:actions(q['script'],k[1])
            elif kind=='faction':
                for r in s['factions'][k[1]]['relations']:ref(r['faction'])
    return list(keys),refs,records,origins


def copy_records(source,dest,selected,origins,master):
    if not selected:return dest,{}, {},{}
    from ftt.projects.project_records import draft,prepare,official_paths
    from records import Index
    from ftt.records.record_defaults import edit_row
    from ftt.records.record_schema import typed_properties
    from ftt.records.record_lists import specs_for
    paths=official_paths(master);order=list(dict.fromkeys([n.lower() for n in getattr(master,'loaded_masters',[]) if n.lower() in paths]+list(paths)))
    index=Index([paths[n] for n in order]);sp=draft(source.record_registry);dp=draft(dest.record_registry)
    byid={e['local']:e for e in sp.data['edits'] if 'local' in e}
    # Only reference-bearing properties / collections, never names or descriptions.
    pattern=re.compile(r'project:([0-9a-f]{6})',re.I)
    def reference_fields(e):
        if e['kind']=='global':return []
        row=edit_row(index,e)
        if row is None:raise ValueError('Missing game template for custom record.')
        r=index.read(row);return [k for k,p in typed_properties(r).items() if p.types and k in e['changes']]+[x.key for x in specs_for(r) if x.key in e['changes']]
    needed=set(selected);done=set()
    while pending:=needed-done:
        for n in sorted(pending):
            if n not in byid:raise ValueError('Missing project record dependency: '+str(n))
            e=byid[n];done.add(n)
            for k in reference_fields(e):needed.update(int(x,16) for x in pattern.findall(e['changes'][k]))
    mapping={n:dp.allocate() for n in sorted(needed)};names={}
    for n,new in mapping.items():
        e=deepcopy(byid[n]);e['local']=new;original=e.get('edid') or e.get('changes',{}).get('EDID') or 'FTT_Record';ed=original[:42]+'_Copy_'+uuid4().hex[:10];names[n]=ed
        if e['kind']=='global':e['edid']=ed
        else:
            for k in reference_fields(e):e['changes'][k]=pattern.sub(lambda m:'project:%06X'%mapping[int(m[1],16)],e['changes'][k])
            e['changes']['EDID']=ed
        dp.data['edits'].append(e)
    result=prepare(dest,master,index,dp);neworig={d['origin']:int(n) for n,d in result.custom_records.items()};prefix=dp.data['identity']+':'
    base_map={old:neworig[prefix+str(mapping[n])] for old,n in origins.items() if n in mapping and prefix+str(mapping[n]) in neworig}
    return result,mapping,names,base_map


def appearance(source,dest,old,new,d):
    from ftt.projects.project_npc_characters import key,design
    from ftt.projects.project_characters import dec,enc
    from multiworld_export import parse,Group,encode
    a=source.project_characters.get(key(old))
    if a is None:return
    a=deepcopy(a)
    if any(v['token']==a['token'] for v in dest.project_characters.values()):raise ValueError('This customized appearance is already in the receiving project. A second copy needs a new appearance variant.')
    for v in dest.project_characters.values():
        if any(p in v['assets'] and v['assets'][p]!=b for p,b in a['assets'].items()):raise ValueError('Conflicting character asset paths; copy into a separate project.')
    if a.get('bundle') and a.get('clone_bundle_version')==2:
        nodes=parse(dec(a['bundle']));found=[]
        def visit(nodes):
            for i,node in enumerate(nodes):
                if isinstance(node,Group):visit(node.children);continue
                r=next(walk(node))
                if r.typ=='NPC_':
                    if r.id&0xffffff!=int(old):raise ValueError('Saved appearance has an unexpected actor identity.')
                    nodes[i]=record(r.typ,(r.id&0xff000000)|int(new),list(fields(r.data())),r.flags&~COMP,r.version);found.append(i)
        visit(nodes)
        if len(found)!=1:raise ValueError('Saved appearance must contain exactly one actor.')
        a['bundle']=enc(b''.join(encode(n) for n in nodes))
    a['project_design']=design(d);dest.project_characters[key(new)]=a


def copy_variants(source,dest,selected,master):
    """Copy owned NIF, texture and PBR data into a new private resource namespace."""
    from asset_variants import items
    from asset_workshop import ModelCopy
    from asset_materials import decoded,encoded
    from meshes import normalize
    from ftt.materials.pbr_materials import stem
    from world_records import decode,MIN_ID,attach
    from core import sub,z
    from multiworld import local_data
    from hashlib import sha256
    variants=items(source);mapping={}
    for key in sorted(selected):
        item=deepcopy(variants[str(key)]);old=item['variant_token'];new=uuid4().hex[:16]
        if item.get('project_reference_ids') or item.get('project_inventory_refs'):raise ValueError('This model variant has custom binary record references; copy is not supported yet.')
        def path(p):return p.replace('/'+old+'/', '/'+new+'/')
        modelpath=f'meshes/ftt_variants/{old}/model.nif';model=ModelCopy(decoded(source.variant_assets[modelpath]));replacements={}
        for slot,p in model.slots():
            if p:
                p=normalize(p)
                if '/'+old+'/' not in p:raise ValueError('Model variant contains an unowned texture path.')
                replacements[slot]=path(p)
        for p,data in source.variant_assets.items():
            if '/'+old+'/' in p and p!=modelpath:dest.variant_assets[path(p)]=data
        dest.variant_assets[path(modelpath)]=encoded(model.build(replacements))
        for p in item['variant_colors']:
            entry=deepcopy(source.pbr_materials[stem(p)]);entry['diffuse']=path(p)
            if 'paint_layers' in entry:entry['paint_layers']['base']['diffuse']=path(p)
            dest.pbr_materials[stem(path(p))]=entry
        item['variant_colors']=[path(p) for p in item['variant_colors']];item['variant_token']=new;item['origin']='transferred-variant:'+new
        _,parts,_=decode(str(key),variants[str(key)])
        item['raw']=b''.join(sub(k,z('FTT_Copy_'+new) if k=='EDID' else z(f'ftt_variants\\{new}\\model.nif') if k=='MODL' else b) for k,b in parts).hex()
        base=MIN_ID+int.from_bytes(sha256(item['origin'].encode()).digest()[:4],'little')%0x700000
        if any(str(base) in v.custom_records for v in worlds(dest).values()):raise ValueError('Custom object identity collision. Retry transfer.')
        for slot,v in worlds(dest).items():
            v.custom_records[str(base)]=deepcopy(item);attach(v,master)
            if slot!=dest.world_slot:dest.other_worlds[str(slot)]=local_data(v)
        mapping[key]=base
    return mapping
