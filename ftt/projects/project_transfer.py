"""Detached cross-project copies. Never modify the source or reuse its local IDs."""
from copy import deepcopy
from uuid import uuid4
from multiworld import worlds, local_data, add, switch
from narrative import state, allocate
from interiors import new_cell
from dlc import NAMES


def items(w):
    result=[]
    for slot,v in sorted(worlds(w).items()):
        if not v.draft_anchor:result.append((('location',slot,-1),v.name,'Outdoor area'))
        result.extend((('location',slot,c['slot']),c['name'],'Indoor area') for c in v.interiors)
    result.extend((('npc',k),d['name'],'NPC' if d.get('clone') else 'Original actor (not copyable)') for k,d in state(w)['npcs'].items())
    from asset_variants import items as variants
    from world_records import decode
    from core import string
    result.extend((("variant",int(k)),string(decode(k,d)[2]["EDID"]),"Custom model / material") for k,d in variants(w).items())
    from ftt.records.record_usage import labels
    result.extend((("record",k[1]),name,typ+" record") for k,name,typ,_ in labels(w.record_registry) if k[0]=="project")
    for table,kind,label in [("quests","quest","Quest / gameplay"),("factions","faction","Faction"),("quest_items","quest_item","Quest item")]:
        result.extend(((kind,k),d["name"],label) for k,d in state(w).get(table,{}).items())
    return result



CATEGORIES={'location':'Locations','npc':'Characters','quest':'Quests & gameplay','variant':'Models & materials','record':'Custom records','faction':'Factions','quest_item':'Quest items'}


def transfer_scope(source,selection,connected=False,residents=False):
    """Expand optional location assemblies before the existing dependency resolver.

    Follow project door links only, not original-game entrances. Iterate to a
    fixed point because a resident's quest may require another location.
    """
    from ftt.projects.transfer_dependencies import plan
    available={k for k,_,_ in items(source)}
    chosen=dict.fromkeys(tuple(k) for k in selection)
    if not chosen or not set(chosen)<=available:
        raise ValueError('Choose existing source content to copy.')
    if not (connected or residents):return list(chosen),{}
    links=[]
    for slot,v in worlds(source).items():
        links.extend((('location',slot,l['a'][0]),('location',slot,l['b'][0])) for l in v.door_links)
    links.extend((('location',*l['a'][:2]),('location',*l['b'][:2])) for l in source.cross_links)
    actors=[]
    for k,d in state(source)['npcs'].items():
        p=d.get('placement')
        if d.get('clone') and p and p['world']>=0:
            actors.append((('location',p['world'],p['cell']),('npc',k)))
    reasons={}
    while True:
        resolved=set(plan(source,list(chosen))[0]); additions={}
        if connected:
            for a,b in links:
                if a in resolved and b not in resolved and b in available:additions[b]='Connected location'
                if b in resolved and a not in resolved and a in available:additions[a]='Connected location'
        if residents:
            for a,b in actors:
                if a in resolved and b not in resolved:additions.setdefault(b,'Resident NPC')
        if not additions:break
        chosen.update(dict.fromkeys(additions));reasons.update(additions)
    return list(chosen),reasons


def transfer_review(source,dest,selection,master,connected=False,residents=False):
    """Build the exact detached candidate once, and summarize actual additions."""
    from collections import Counter
    requested=list(dict.fromkeys(tuple(k) for k in selection))
    scope,reasons=transfer_scope(source,requested,connected,residents)
    candidate,notes=copy_items(source,dest,scope,master)
    before={k for k,_,_ in items(dest)}
    added=[(k,name,kind) for k,name,kind in items(candidate) if k not in before]
    counts=Counter(CATEGORIES[k[0]] for k,_,_ in added)
    names={k:name for k,name,_ in items(source)}
    text=['Selected content:']+[f'  • {names[k]}' for k in requested]
    if reasons:text+=['','Included by location options:']+[f'  • {names[k]} — {reason}' for k,reason in reasons.items()]
    text+=['','Actual additions to destination: '+', '.join(f'{v} {k.lower()}' for k,v in counts.items())]
    text += [f'  • {name} ({kind})' for _,name,kind in added]
    if notes:text+=['','Dependencies and follow-up work:',*dict.fromkeys(notes)]
    return candidate,'\n'.join(text)

def copy_items(source,dest,selection,master=None):
    """Copy authored content and its supported dependencies into a detached project."""
    from location_environment import game_id
    from ftt.actors.npc_inventory import is_project
    from world_records import is_custom
    from ftt.actors.actor_placement import is_actor_id
    from ftt.projects.project_npc_characters import key as appearance_key
    keys=list(dict.fromkeys(tuple(k) for k in selection))
    if not keys:raise ValueError('Choose at least one item to copy.')
    if not set(keys)<={k for k,_,_ in items(source)}:raise ValueError('A selected item no longer exists in the source project.')
    if master is None:raise ValueError('Load the game Data folder before copying project content.')
    master=getattr(master,'_project_base',master)
    from ftt.projects.transfer_dependencies import plan,copy_records,appearance,copy_variants
    from ftt.actors.npc_inventory import PROJECT_BASE
    requested=set(keys);keys,visits,needed,origins=plan(source,keys)
    result,recordmap,recordnames,basemap=copy_records(source,deepcopy(dest),needed,origins,master)
    basemap.update(copy_variants(source,result,{k[1] for k in keys if k[0]=='variant'},master))
    src=worlds(source);active=result.world_slot;locmap={};npcmap={};notes=[];refmap={}
    extra=len(set(keys)-requested)+len(set(recordmap)-needed)
    if extra:
        labels={k:name for k,name,_ in items(source)}
        automatic=[labels.get(k,str(k)) for k in keys if k not in requested]+[labels.get(('record',n),str(n)) for n in sorted(set(recordmap)-needed)]
        notes.append('Also copying required content: '+', '.join(automatic)+'.')
    def form(n):return PROJECT_BASE+recordmap[n-PROJECT_BASE] if is_project(n) else n
    def official(n,what,table=None):
        if not n:return
        if is_custom(n) or is_actor_id(n) or is_project(n) or n>>24 not in NAMES:
            raise ValueError(what+' uses a project-created record. Copying its custom dependencies is not supported yet.')
        if n not in (master.entries if table is None else table):raise ValueError(f'{what}: required game asset {n:08X} is unavailable. Load the matching game/DLC.')
    def environment(data,name):
        for value in data.get('environment',{}).values():
            n=game_id(value)
            if n is not None:official(n,name)
        for k,v in data.get('environment',{}).items():
            if type(v)==int:data['environment'][k]=recordmap[v]
    def objects(data,name):
        for o in data['objects']:
            n=o['base']
            if n in basemap:o['base']=basemap[n]
            elif is_project(n) and n-PROJECT_BASE in recordmap:o['base']=form(n)
            else:official(n,name)
            if o.pop('link',None) or o.pop('original_home_link',None):notes.append(name+': reconnect the copied entrance.')
            # Object events live in the source narrative; never reuse their stable identity.
            if o.get('script_uid'):
                old=o['script_uid'];o['script_uid']='FTT_Ref_'+uuid4().hex;refmap[old]=o['script_uid']
    def name_for(name,existing):
        value=name;i=2
        while value.casefold() in existing:
            value=name[:230]+f' (copy {i})';i+=1
        existing.add(value.casefold());return value
    existing={n.casefold() for k,n,t in items(result) if k[0]=='location'}
    # Create outdoor destinations first so selected interiors can follow their parent.
    for _,slot,cell in (k for k in keys if k[0]=='location' and k[2]==-1):
        v=src[slot];name=name_for(v.name,existing);data=deepcopy(local_data(v))
        environment(data,name);objects(data,name);official(v.texture,name)
        from landscape import paint_ids
        for n in paint_ids(v):official(n,name)
        for row in v.water.values():official(row['type'],name)
        for road in v.roads:
            for f in ('texture','base'):official(road[f],name)
            for _,before,after in road['paint_patch']:
                for tex in set(before)|set(after):official(int(tex),name)
        result=add(result,name,'FTT_Copy_'+uuid4().hex[:20],v.size,v.seed,v.relief,v.texture,**({'size_y':v.size_y} if v.size_y is not None else {}));newslot=result.world_slot
        # Keep destination namespace and shared definitions, never source globals.
        for field in ('heights','objects','paint','roads','water','arrival','environment'):
            setattr(result,field,data[field])
        result.navigation={};result.route=None;result.extra_gates=[];result.door_links=[]
        locmap[(slot,-1)]=(newslot,-1)
        from ftt.travel.map_markers import rows as marker_rows,put as put_marker
        for d in marker_rows(source).values():
            if d['world']==slot and d['cell'] is None:
                put_marker(result,newslot,None,d['name'],d,d['icon'],d['flags'])
        notes.append(name+': terrain and objects copied; regenerate navigation and reconnect entrances.')
    result=switch(result,active)
    for _,slot,cell in (k for k in keys if k[0]=='location' and k[2]!=-1):
        v=src[slot];c=deepcopy(next(c for c in v.interiors if c['slot']==cell));name=name_for(c['name'],existing)
        environment(c,name);objects(c,name)
        targetslot=locmap.get((slot,-1),(active,-1))[0];result=switch(result,targetslot)
        fresh=new_cell(result,name);c.update(slot=fresh['slot'],name=name,edid='FTT_Copy_'+uuid4().hex[:20]);c.pop('navigation',None);c.pop('navigation_export',None);c.pop('navigation_door_links',None)
        result.interiors.append(c);locmap[(slot,cell)]=(targetslot,c['slot'])
        notes.append(name+': room copied; regenerate navigation and connect an entrance if needed.')
    result=switch(result,active)
    # Recreate only connections whose two endpoints are included in this copy.
    def copy_link(l,a,b):
        if tuple(a[:2]) not in locmap or tuple(b[:2]) not in locmap:
            if tuple(a[:2]) in locmap or tuple(b[:2]) in locmap:notes.append('A linked destination was not copied; reconnect its door or include connected locations.')
            return
        aa=(*locmap[tuple(a[:2])],a[2]);bb=(*locmap[tuple(b[:2])],b[2]);link=deepcopy(l)
        if aa[0]==bb[0]:
            v=worlds(result)[aa[0]];link.update(a=list(aa[1:]),b=list(bb[1:]));v.door_links.append(link)
        else:link.update(a=list(aa),b=list(bb));result.cross_links.append(link)
    for slot,v in src.items():
        for l in v.door_links:copy_link(l,(slot,*l['a']),(slot,*l['b']))
    for l in source.cross_links:copy_link(l,l['a'],l['b'])
    s=deepcopy(state(result));result.narrative=s
    ss=state(source)
    # Allocate all narrative identities before relocating references, including cycles.
    idmap={k[1]:allocate(s) for k in keys if k[0] in ('npc','quest','faction','quest_item')}
    npcmap={k[1]:idmap[k[1]] for k in keys if k[0]=='npc'}
    for k,new in npcmap.items():refmap['FTT_Npc_%06x'%int(k)]='FTT_Npc_%06x'%int(new)
    for old in visits:
        v=deepcopy(ss['visit_cells'][old]);t=v['target']
        if t[0]=='interior':
            a,b=locmap[tuple(t[1:])];v['target']=['interior',a,b];v['edid']=next(c['edid'] for c in worlds(result)[a].interiors if c['slot']==b)
        new='cell:'+':'.join(map(str,v['target']));refmap[old]=new;s.setdefault('visit_cells',{})[new]=v
    def ref(n):
        if is_project(n):
            new=form(n)
            if str(n) in ss.get('script_items',{}):s.setdefault('script_items',{})[str(new)]=ss['script_items'][str(n)].split(':',1)[0]+':'+recordnames[n-PROJECT_BASE]
            return new
        if isinstance(n,str):return idmap.get(n,refmap.get(n,n))
        if type(n)==int and str(n) in ss.get('script_items',{}):
            label=ss['script_items'][str(n)];table=s.setdefault('script_items',{})
            if str(n) in table and table[str(n)]!=label:raise ValueError('Conflicting official script item names.')
            table[str(n)]=label
        return n
    def item_name(n):
        mapped=ref(n)
        if isinstance(n,str):return s['quest_items'][mapped]['edid']
        if is_project(n):return recordnames[n-PROJECT_BASE]
        from ftt.gameplay.script_inventory import label
        return label(s,mapped)
    def expr(n):
        if not isinstance(n,list) or not n:return n
        n=deepcopy(n);kind=n[0]
        if kind in ('variable','in_cell','item_count','equipped'):n[1]=ref(n[1])
        elif kind in ('query','project_record_query'):n[2]=ref(n[2])
        elif kind=='binary':n[2]=expr(n[2]);n[3]=expr(n[3])
        elif kind=='neg':n[1]=expr(n[1])
        elif kind=='reference_query':
            n[1]=ref(n[1])
            if n[2]=='GetItemCount':
                from ftt.gameplay.script_inventory import resolve,label
                # Name lookup after all items have been registered in the destination.
                n[3][0]=item_name(resolve(ss,n[3][0]))
        return n
    def rewrite(d):
        for group in d.get('conditions',[]):
            for r in group:r['ref']=ref(r['ref'])
        for row in d.get('actions',[]):
            for field in ('quest','item','record','subject'):
                if field in row:row[field]=ref(row[field])
            if 'expr' in row:row['expr']=expr(row['expr'])
            if row['kind']=='Set variable':row['target']=expr(row['target'])
            if row['kind']=='Reference action':
                from reference_script import ACTIONS
                kind=ACTIONS[row['command']][1]
                if kind=='destination':row['args'][0]=ref(row['args'][0])
                elif kind=='item':
                    from ftt.gameplay.script_inventory import resolve
                    row['args'][0]=item_name(resolve(ss,row['args'][0]))
            from ftt.gameplay.native_gameplay_calls import KIND,CALLS
            if row['kind']==KIND:
                if CALLS[row['command']][0]=='item':row['args'][0]=ref(row['args'][0])
        d.pop('compiled_actions',None)
    for kind,table in [('faction','factions'),('quest_item','quest_items')]:
        for _,old in (k for k in keys if k[0]==kind):
            d=deepcopy(ss[table][old]);d['edid']='FTT_Copy_'+uuid4().hex[:20]
            for row in d.get('relations',[]):row['faction']=ref(row['faction'])
            s.setdefault(table,{})[idmap[old]]=d
    for _,key in (k for k in keys if k[0]=='npc'):
        d=deepcopy(ss['npcs'][key]);name=d['name']
        if not d['clone']:raise ValueError(name+': only independently created NPCs can be copied.')
        if d.get('record_links'):
            from ftt.actors.npc_record_links import SCALARS,COLLECTIONS
            a=d['record_links']
            for f in SCALARS:
                if f in a:a[f]=recordmap[a[f]]
            for f in COLLECTIONS:
                if f=='factions':
                    for r in a.get(f,[]):r['id']=recordmap[r['id']]
                elif f in a:a[f]=[recordmap[n] for n in a[f]]
        rewrite(d.get('companion') or {})
        for rows in d.get('events',{}).values():rewrite({'actions':rows})
        official(d['base'],name,getattr(master,'npc_records',{}))
        for n in d.get('outfit') or []:official(n,name,getattr(master,'npc_armor',{}))
        for r in (d.get('inventory') or [])+(d.get('merchant') or {}).get('stock',[]):
            if is_project(r['item']):r['item']=ref(r['item'])
            else:official(r['item'],name,getattr(master,'npc_items',{}))
        for r in d.get('factions',[]):
            if isinstance(r['faction'],str):r['faction']=ref(r['faction'])
            else:official(r['faction'],name,getattr(master,'npc_factions',{}))
        newkey=idmap[key];d['edid']='FTT_Copy_'+newkey+'_'+uuid4().hex[:8]
        p=d.get('placement')
        if p and p['world']>=0:
            loc=locmap.get((p['world'],p['cell']))
            if loc:p.update(world=loc[0],cell=loc[1])
            else:d['placement']=None;notes.append(name+': choose a new starting location.')
        elif p:
            from original_locations import validate_position
            validate_position(master,p['cell'],*(p[k] for k in ('x','y','z','angle')))
            notes.append(name+': retains its original-game starting location; avoid overlapping actors if both mods are installed.')
        for row in d.get('schedule',[]):
            if row['quest'] is not None:row['quest']=ref(row['quest'])
            row['id']=allocate(s);t=row['target']
            if t[0] in ('interior','exterior'):
                loc=locmap.get((t[1],t[2] if t[0]=='interior' else -1))
                if not loc:raise ValueError(name+': select the location used by its daily routine as well.')
                row['target']=['interior',*loc] if t[0]=='interior' else ['exterior',loc[0],*t[2:]]
            elif t[0]=='original':official(t[1],name)
        if 'event_script_id' in d:d['event_script_id']=allocate(s)
        for row in d.get('inherited_voice',{}).values():row['id']=allocate(s)
        if d.get('private_voice'):
            import uuid
            d['private_voice']['id']=allocate(s);d['private_voice']['token']=uuid.uuid4().hex
        if d.get('merchant'):
            for field in ('container','quest','topic'):d['merchant'][field]=allocate(s)
        if d.get('companion'):
            from ftt.actors.npc_companion import IDS
            for field in IDS:d['companion'][field]=allocate(s)
        if d.get('services'):
            d['services']['quest']=allocate(s)
            for row in d['services']['entries'].values():row['topic']=allocate(s)
        s['npcs'][newkey]=d
        appearance(source,result,key,newkey,d)
        if appearance_key(key) in source.project_characters:notes.append(name+': copied appearance retains its private resource filenames; regenerate in Character Studio before distributing divergent versions together.')
    for _,old in (k for k in keys if k[0]=='quest'):
        q=deepcopy(ss['quests'][old]);
        if __import__('narrative').is_background_script(q):q['background_script']=True
        qid=idmap[old];olded=q['edid'];q['edid']='FTT_Copy_Quest_'+qid+'_'+uuid4().hex[:8];ts=q['topics'];q['topics']={};mapping={t:allocate(s) for t in ts}
        for t,d in ts.items():
            d['edid']=q['edid']+d['edid'][len(olded):] if d['edid'].startswith(olded+'_') and len(q['edid']+d['edid'][len(olded):])<=64 else 'FTT_Copy_Topic_'+mapping[t]+'_'+uuid4().hex[:8]
            old_speaker=d['speaker'];d['speaker']=npcmap[old_speaker]
            if 'choices' in d:d['choices']=[mapping[x] for x in d['choices']]
            if 'voice_audio' in d:
                # Preserve stale-recording warnings when the original speaker changed.
                recorded=d['voice_audio']['speaker']
                d['voice_audio']['speaker']=d['speaker'] if recorded==old_speaker else npcmap.get(recorded,'unmapped:'+recorded)
            rewrite(d);q['topics'][mapping[t]]=d
        for row in q['stages']:rewrite(row)
        for row in q['objectives']:
            if 'targets' in row:row['targets']=[ref(n) for n in row['targets']]
        if 'script' in q:rewrite(q['script'])
        s['quests'][qid]=q
    for old,new in basemap.items():
        if str(old) in ss.get('object_events',{}):
            d=deepcopy(ss['object_events'][str(old)]);d['id']=allocate(s)
            for rows in d['events'].values():rewrite({'actions':rows})
            s.setdefault('object_events',{})[str(new)]=d
    from ftt.narrative.quest_actions import compile_topic
    from ftt.gameplay.gameplay_graph import source_digest
    for old,new in idmap.items():
        q=s['quests'].get(new)
        if q and 'script' in q and 'graph_layout' in q:q['graph_layout']['source']=source_digest(compile_topic(q['script'],s,scope=new)[0])
    if source.global_textures or source.shared_bodies or any('/ftt_variants/' not in p for p in source.pbr_materials):notes.append('Project-wide texture, material and body overrides are not transferred.')
    result.validate()
    from ftt.gameplay.script_references import validate_interactions,validate_original
    validate_interactions(result,s,master);validate_original(result,master)
    from ftt.gameplay.script_inventory import used,check
    for n in sorted(used(s)):check(s,n,master)
    return result,notes
