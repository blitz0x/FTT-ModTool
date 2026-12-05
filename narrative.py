"""Project-wide NPC and quest authoring. FNV records: fopdoc QUST/DIAL/INFO/CTDA.
Structured dialogue actions compile natively at publish time.
"""
from interiors import location_extent
from world_capacity import terrain_cell_id
from copy import deepcopy
import math
from core import P,U,z,fid,record,fields,walk,group,node_count,string,COMP
from records import valid_name,textbytes,ORDER
from multiworld import worlds,STRIDE
from world_allocation import local_id

START=0xE00000
LIMIT=0xF00000

def state(w):return w.narrative or {'next':START,'npcs':{},'quests':{}}

def is_background_script(q):
    """Classify standalone scripts without changing their runtime quest identity.

    Older Gameplay Studio versions generated FTT_Gameplay_ IDs without a marker.
    Never infer standalone status for a quest with authored story content.
    """
    return ('script' in q and not any(q.get(k) for k in ('stages','objectives','topics','rewards'))
            and (q.get('background_script') is True or ('background_script' not in q and q.get('edid','').casefold().startswith('ftt_gameplay_'))))


def story_quests(s):
    return {k:q for k,q in s['quests'].items() if not is_background_script(q)}


def allocate(s):
    n=s['next']
    if n+2>=LIMIT:raise ValueError('Narrative ID range exhausted')
    s['next']=n+2;return str(n)

def require_empty_location(w,slot,cell=None):
    from ftt.gameplay.script_references import all_objects,require_not_targeted
    require_not_targeted(w,[o for a,b,_,o in all_objects(w) if a==slot and (cell is None or b==cell)])
    assigned=[d['name'] for d in state(w)['npcs'].values() if d.get('placement') and d['placement']['world']==slot and (cell is None or d['placement']['cell']==cell)]
    for d in state(w)['npcs'].values():
        if any(t[0] in ('interior','exterior') and t[1]==slot and (cell is None or (t[0]=='interior' and t[2]==cell)) for r in d.get('schedule',[]) if (t:=r['target'])):assigned.append(d['name']+' (schedule)')
    if assigned:raise ValueError('Move or unplace these NPCs before removing the location: '+', '.join(assigned))

def populated(w):return bool(w.narrative and (w.narrative['npcs'] or w.narrative['quests'] or w.narrative.get('factions') or w.narrative.get('quest_items') or w.narrative.get('resident_patrols') or w.narrative.get('object_events')))

def validate(w):
    if not w.narrative:return
    s=w.narrative
    from ftt.actors.npc_inventory import validate_project
    # Row structure is checked by validate_design below; check cross-registry links after it.
    if type(s.get('next'))!=int or not START<=s['next']<=LIMIT or (s['next']-START)%2:raise ValueError('Invalid narrative ID allocator')
    used=set();names=set()
    def identity(k):
        n=int(k)
        if str(n)!=k or not START<=n<s['next'] or (n-START)%2 or n in used:raise ValueError('Invalid or duplicate narrative identity')
        used.add(n)
    def name(d):
        e=valid_name(d['edid']).casefold()
        if e in names:raise ValueError('Duplicate narrative Editor ID: '+d['edid'])
        names.add(e);textbytes(d['name'])
        if not d['name'].strip():raise ValueError('Enter a name')
    from ftt.narrative.custom_quest_items import validate as validate_item
    from ftt.narrative.quest_targets import validate_cell,validate_markers
    for k,d in s.get('quest_items',{}).items():identity(k);name(d);validate_item(d)
    from ftt.narrative.quest_targets import used_cells
    for k in used_cells(s):validate_cell(w,s['visit_cells'][k])
    from ftt.actors.npc_factions import validate_faction,validate_members
    for k,d in s.get('factions',{}).items():
        identity(k);name(d);validate_faction(k,d,s)
    from object_events import validate as validate_objects
    validate_objects(w,s,identity)
    from ftt.actors.patrol import checked
    for key,route in s.get('resident_patrols',{}).items():
        loc=route['location']
        if not key.startswith('resident:') or len(loc)!=2 or loc[0]!=-1:raise ValueError('Invalid placed actor patrol')
        checked(w,dict(clone=True,placement=dict(world=-1,cell=loc[1])),route,identity)
    overrides=set()
    for k,d in s['npcs'].items():
        from original_npcs import override
        if override(d):
            if d['base'] in overrides:raise ValueError('Duplicate original NPC override')
            overrides.add(d['base'])
        validate_members(d,s)
        identity(k);name(d)
        if type(d['base'])!=int or not 0<d['base']<0x1000000 or type(d['clone'])!=bool:raise ValueError('Invalid base NPC')
        from ftt.actors.npc_design import validate_design
        validate_design(d)
        from ftt.actors.npc_roles import validate as validate_merchant
        validate_merchant(d,identity)
        from ftt.actors.npc_companion import validate as validate_companion
        validate_companion(d,identity,s)
        from ftt.actors.npc_services import validate as validate_services
        validate_services(d,identity)
        from ftt.actors.npc_role_voice import validate as validate_role_voice
        validate_role_voice(d)
        from ftt.narrative.voice_clone import validate_assignment
        validate_assignment(d)
        from ftt.narrative.inherited_voice import validate as validate_inherited_voice
        validate_inherited_voice(d,identity)
        from ftt.narrative.private_voice import validate as validate_private_voice
        validate_private_voice(d,identity)
        from ftt.actors.npc_schedule import validate as validate_schedule
        validate_schedule(d,w,s,identity)
        if 'patrol' in d:
            from ftt.actors.patrol import checked
            checked(w,d,d['patrol'],identity)
        if 'events' in d or d.get('companion_slots'):
            if not d['clone']:raise ValueError('Companion script slots require an independent NPC')
            from ftt.actors.npc_events import compile_script
            if not isinstance(d.get('event_script_id'),str):raise ValueError('Missing NPC event script identity')
            identity(d['event_script_id']);compile_script(k,s)
        elif 'event_script_id' in d:identity(d['event_script_id'])
        p=d.get('placement')
        if p is not None:
            if not d['clone']:raise ValueError('Only new NPCs can be placed')
            if type(p['world'])!=int or p['world'] < -1 or type(p['cell'])!=int or p['cell'] < -1 or (p['world']==-1 and not 0<p['cell']<=0xffffffff):raise ValueError('Invalid NPC location')
            if 'grid' in p and (p['world']!=-1 or not isinstance(p['grid'],list) or len(p['grid'])!=2 or any(type(n)!=int for n in p['grid'])):raise ValueError('Invalid original exterior grid')
            if not all(type(p[t]) in (float,int) and math.isfinite(p[t]) for t in ('x','y','z','angle')):raise ValueError('Invalid NPC coordinates')
    for k,q in s['quests'].items():
        identity(k);name(q)
        if 'background_script' in q and (q['background_script'] is not True or not is_background_script(q)):raise ValueError('Background scripts cannot contain quest stages, objectives or dialogue')
        if 'graph_layout' in q:
            from ftt.gameplay.gameplay_graph import valid_layout
            if not valid_layout(q['graph_layout']):raise ValueError('Invalid gameplay graph layout')
        if 'script' in q:
            from ftt.narrative.persistent_quests import compile_script
            compile_script(k,s)
        if type(q['priority'])!=int or not 0<=q['priority']<=100 or type(q['start'])!=bool:raise ValueError('Invalid quest settings')
        for collection,limit in [('stages',32767),('objectives',2147483647)]:
            seen=set()
            for row in q[collection]:
                n=row['index']
                if type(n)!=int or not 0<=n<=limit or n in seen:raise ValueError('Invalid or duplicate '+collection+' index')
                seen.add(n);textbytes(row['text'])
                if collection=='objectives':validate_markers(row,s,w)
                if collection=='stages':
                    if row['flag'] not in (0,1,2):raise ValueError('Invalid quest stage flag')
                    from ftt.narrative.quest_actions import validate as validate_stage_actions
                    validate_stage_actions(row,s)
        from ftt.narrative.dialogue_graph import validate_topics
        validate_topics(q['topics'])
        for t,d in q['topics'].items():
            identity(t);name(d)
            from ftt.narrative.dialogue_conditions import validate as validate_conditions
            validate_conditions(d,s)
            from ftt.narrative.quest_actions import validate as validate_actions
            validate_actions(d,s)
            if 'voice_audio' in d:
                from ftt.narrative.dialogue_voice import raw_audio
                raw_audio(d)
            if d['speaker'] not in s['npcs']:raise ValueError('Dialogue speaker is missing')
            if not d['response'].strip():raise ValueError('Enter an NPC response')
            textbytes(d['response'])
            if d['stage'] is not None and d['stage'] not in {0,*[r['index'] for r in q['stages']]}:raise ValueError('Dialogue stage does not exist')
            if type(d['goodbye'])!=bool or type(d['once'])!=bool:raise ValueError('Invalid dialogue flags')

    from ftt.gameplay.script_references import validate as validate_references
    validate_references(w,s)
    validate_project(w)
    from ftt.gameplay.script_inventory import validate_project as validate_script_records
    validate_script_records(w)
    from ftt.actors.npc_record_links import validate as validate_links
    validate_links(w)

def template_records(m):return getattr(m,'npc_records',{})

def clone_parts(r,d,m=None):
    parts=list(fields(r.data()));tags=dict(parts)
    if U('<I',tags.get('TPLT',b'\0'*4))[0]:raise ValueError('Choose a non-templated NPC for cloning')
    if 'EDID' not in tags or 'FULL' not in tags:raise ValueError('Choose a named NPC template')
    # Preserve face, race, inventory and basic AI data; do not clone quest scripts,
    # faction allegiance, actor-specific packages or death item lists.
    out=[]
    for tag,b in parts:
        if tag in ('SCRI','SNAM','PKID','INAM','TPLT'):continue
        if tag=='ACBS' and len(b)==24:
            # A named or generic seed must not retain actor-template selection bits.
            b=P('<I',U('<I',b)[0]&~(0x100|4))+b[4:22]+bytes(2)
        if tag=='EDID':b=textbytes(d['edid'])
        if tag=='FULL':b=textbytes(d['name'])
        out.append((tag,b))
    from ftt.actors.npc_design import apply_design
    return apply_design(out,d,m)

def empty_script():return [('SCHR',P('<4sIIIHH',b'\0'*4,0,0,0,0,0)),('SCDA',b''),('SCTX',b'')]

def condition(fn,param,value):return P('<B3xfIIIII',0,float(value),fn,param,0,0,0)

def merge_into(blob,w,m):
    from multiworld_export import parse,merge,encode,Group,find_group
    validate(w);s=state(w);head=next(walk(blob));ctx=[string(b).lower() for k,b in fields(head.data()) if k=='MAST'];slot=len(ctx)
    if not ctx or ctx[0]!='falloutnv.esm':raise ValueError('Narrative requires FalloutNV.esm in slot zero')
    from dlc import master_names
    lookup={s:ctx.index(n.lower()) for s,n in master_names(m).items() if n.lower() in ctx}
    form=lambda k:(slot<<24)|int(k)
    from ftt.gameplay.script_inventory import used,check,PLAYER
    for n in used(s):check(s,n,m)
    from ftt.gameplay.script_references import index as reference_index, used as used_references, ids as reference_ids, promote as promote_reference
    from ftt.gameplay.script_references import validate_interactions
    validate_interactions(w,s,m)
    from ftt.gameplay.script_references import NPC_PREFIX,ORIG_PREFIX,npc_index,promote_npc,validate_original
    ref_targets=used_references(s);ref_index=reference_index(w) if ref_targets else {};npc_targets=npc_index(w,s)
    validate_original(w,m)
    def script_form(k):
        if k in ref_targets:
            if k.startswith(NPC_PREFIX):return form(int(k[len(NPC_PREFIX):],16)+1)
            if k.startswith(ORIG_PREFIX):
                n=int(k[len(ORIG_PREFIX):],16)
                if n>>24 not in lookup:raise ValueError('Missing original script target master')
                return (lookup[n>>24]<<24)|(n&0xffffff)
            return reference_ids(ref_index[k],form,w)[0]
        if isinstance(k,str) and k.startswith('cell:'):
            from ftt.narrative.quest_targets import cell_form
            return cell_form(s,k,w,m,lookup,form)
        from ftt.actors.npc_inventory import is_project
        if is_project(k):return form(k&0xffffff)
        if type(k)!=int:return form(k)
        if k==PLAYER:return PLAYER
        if k>>24 not in lookup:raise ValueError('Missing script item master')
        return (lookup[k>>24]<<24)|(k&0xffffff)
    nodes=parse(blob);existing=list(walk(blob));ids={r.id for r in existing};edids={string(r.fields()['EDID']).casefold() for r in existing if r.typ not in ('LAND','NAVM','NAVI') and 'EDID' in r.fields()}
    templates=template_records(m);names=getattr(m,'narrative_edids',set());ws=worlds(w);actors={}
    def add_name(d):
        e=d['edid'].casefold()
        if e in edids or e in names:raise ValueError('Editor ID already exists: '+d['edid'])
        edids.add(e)
    def add(typ,raw):merge(nodes,[Group(0,typ.encode(),raw)])
    from ftt.actors.npc_factions import faction_parts,resolve,apply as apply_factions
    resolve_faction=lambda n:resolve(n,lookup,form,m)
    from ftt.narrative.custom_quest_items import parts as item_parts
    from object_events import emit as emit_objects
    emit_objects(nodes,s,form,script_form,add,add_name,getattr(m,'version',15))
    for k,d in s.get('quest_items',{}).items():
        add_name(d);add('MISC',[record('MISC',form(k),item_parts(d,m),0,getattr(m,'version',15))])
    for k,d in s.get('factions',{}).items():
        add_name(d);add('FACT',[record('FACT',form(k),faction_parts(d,resolve_faction),0,getattr(m,'version',15))])
    for k,d in s['npcs'].items():
        r=templates.get(d['base'])
        if r is None:raise ValueError('Base NPC missing: '+d['name'])
        actors[k]=form(k) if d['clone'] else r.id
        from original_npcs import override,parts as original_parts
        if not d['clone'] and not override(d):
            if d.get('private_voice'):
                from original_npcs import guard
                from ftt.narrative.private_voice import actor_parts
                guard(m,d['base'])
                if r.id in ids:raise ValueError('Conflicting original NPC voice override')
                ids.add(r.id);add('NPC_',[record('NPC_',r.id,actor_parts(list(fields(r.data())),d,m,form,add,add_name),r.flags&~COMP,r.version)])
            continue
        from ftt.actors.npc_inventory import translate
        from ftt.actors.npc_stats import translate as translate_stats
        from ftt.actors.npc_behavior import translate as translate_behavior
        from ftt.actors.npc_schedule import package_parts,replace_packages
        packages=[]
        for row in d.get('schedule',[]):
            pname='FTT_Package_'+format(int(row['id']),'06X');add_name({'edid':pname});add('PACK',[record('PACK',form(row['id']),package_parts(row,w,m,lookup,form),0,getattr(m,'version',15))]);packages.append(('PKID',fid(form(row['id']))))
        if 'patrol' in d:
            from ftt.actors.patrol import emit
            schedule=d.get('schedule',[])
            fallback=next((i for i,row in enumerate(schedule) if row['day']==-1 and row['hour']==-1 and row['quest'] is None),len(schedule))
            packages.insert(fallback,emit(nodes,d['patrol'],w,m,lookup,form,add,add_name))
        raw=original_parts(r,d,m) if override(d) else clone_parts(r,d,m)
        from ftt.actors.npc_roles import apply as apply_merchant
        raw=apply_merchant(raw,d)
        from ftt.actors.npc_services import apply as apply_services
        raw=apply_services(raw,d)
        parts=translate_behavior(translate_stats(translate(raw,lookup,project_slot=slot),lookup),lookup)
        if not override(d) or 'factions' in d:parts=apply_factions(parts,d,resolve_faction)
        from ftt.actors.npc_record_links import apply as apply_links, packages as linked_packages,check_race
        check_race(w,d,r)
        parts=apply_links(parts,d,slot)
        from ftt.narrative.private_voice import actor_parts
        parts=actor_parts(parts,d,m,form,add,add_name)
        packages+=linked_packages(d,slot)
        if override(d):
            if r.id in ids:raise ValueError('Conflicting original NPC override')
            ids.add(r.id);add('NPC_',[record('NPC_',r.id,parts,r.flags&~COMP,r.version)])
            continue
        if d.get('companion'):
            from ftt.actors.npc_companion import emit as emit_companion
            packages=emit_companion(d,k,form,m,add,add_name,s,lookup)+packages
        if d.get('events') or d.get('companion_slots'):
            from ftt.actors.npc_events import parts as event_parts,name as event_name
            sid=int(d['event_script_id']);add_name({'edid':event_name(k)})
            add('SCPT',[record('SCPT',form(sid),event_parts(k,s,script_form),0,r.version)])
            parts=[(t,b) for t,b in parts if t!='SCRI'];pos=next((i for i,(t,b) in enumerate(parts) if t in ('CNTO','COED','AIDT','PKID','CNAM','DATA','DNAM','PNAM','HNAM','LNAM','ENAM','HCLR','ZNAM','NAM4','FGGS','FGGA','FGTS','NAM5','NAM6','NAM7')),len(parts));parts.insert(pos,('SCRI',fid(form(sid))))
        add_name(d);add('NPC_',[record('NPC_',form(k),replace_packages(parts,packages),0,r.version)])
        if d.get('services'):
            from ftt.actors.npc_services import emit as emit_services
            emit_services(d,k,form,m,add,add_name)
        p=d.get('placement')
        if d.get('merchant') and (p is None or (p['world']!=-1 and p['cell']==-1) or (p['world']==-1 and p['cell'] not in getattr(m,'interiors',{}))):raise ValueError('Place merchant '+d['name']+' in a supported interior before publishing.')
        if p is None:continue
        v=ws.get(p['world']);c=p['cell'];x,y,zz,angle=(p[t] for t in ('x','y','z','angle'))
        if p['world']==-1:
            from original_locations import ensure_cell
            target=ensure_cell(nodes,m,c,x,y,zz,angle,lookup);cid=U('<I',target.label)[0]
        elif v is None:raise ValueError('NPC location removed: '+d['name'])
        elif c==-1:
            if not 0<=x<v.size*4096 or not 0<=y<v.height_cells*4096:raise ValueError('NPC outside exterior: '+d['name'])
            local=terrain_cell_id(int(x//4096),int(y//4096))&0xffffff;zz+=v.height(x,y)
        else:
            if not any(cell['slot']==c for cell in v.interiors) or not 0<=x<location_extent(v,c) or not 0<=y<location_extent(v,c):raise ValueError('NPC interior placement invalid: '+d['name'])
            local=0x4000+c
        if p['world']!=-1:cid=form(local_id(w,p['world'],local));target=find_group(nodes,6,cid)
        if target is None:raise ValueError('NPC target cell group missing')
        temporary=next((g for g in target.children if isinstance(g,Group) and g.kind==9),None)
        if temporary is None:temporary=Group(9,fid(cid));target.children.append(temporary)
        refname=d['edid']+'_REF'
        if refname.casefold() in edids or refname.casefold() in names:raise ValueError('NPC reference Editor ID already exists: '+refname)
        edids.add(refname.casefold())
        merchant=[]
        if d.get('merchant'):
            from ftt.actors.npc_roles import emit
            ref=emit(d['merchant'],d,form(k),form,m,lookup,add,add_name,target,cid,x,y,zz)
            merchant=[('XMRC',fid(ref))]
        temporary.children.append(record('ACHR',form(int(k)+1),[('EDID',z(d['edid']+'_REF')),('NAME',fid(form(k))),*merchant,('DATA',P('<6f',x,y,zz,0,0,math.radians(angle)))],0,r.version))
    from ftt.narrative.quest_targets import promote,marker_ids
    targets=list(dict.fromkeys(t for q in s['quests'].values() for row in q['objectives'] for t in row.get('targets',[])))
    targets.extend(k for k,d in s['npcs'].items() if d.get('companion') and k not in targets)
    targets.extend(k for k,d in s['npcs'].items() if 'repair' in d.get('services',{}).get('entries',{}) and k not in targets)
    for target in targets:promote(nodes,s,target,form,lookup,m,w)
    for k,q in s['quests'].items():
        add_name(q);qid=form(k);ver=getattr(m,'version',15)
        parts=[('EDID',textbytes(q['edid'])),('FULL',textbytes(q['name'])),('DATA',P('<BB2xf',1 if q['start'] else 0,q['priority'],0.))]
        if 'script' in q:
            from ftt.narrative.persistent_quests import parts as script_record,script_name
            add_name({'edid':script_name(k)});sid=form(int(k)+1)
            add('SCPT',[record('SCPT',sid,script_record(k,s,script_form),0,ver)]);parts.insert(1,('SCRI',fid(sid)))
        from ftt.narrative.quest_rewards import plan
        from ftt.narrative.quest_actions import script_parts
        stage_rewards,topic_overrides=plan(q,k,s)
        for row in sorted(q['stages'],key=lambda x:x['index']):parts.extend([('INDX',P('<h',row['index'])),('QSDT',bytes([row['flag']])),('CNAM',textbytes(row['text'])),*script_parts(row if row.get('actions') else stage_rewards.get(row['index'],{}),s,script_form)])
        for row in sorted(q['objectives'],key=lambda x:x['index']):
            parts.extend([('QOBJ',P('<i',row['index'])),('NNAM',textbytes(row['text']))])
            parts.extend(('QSTA',P('<IB3x',marker_ids(s,t,form,lookup,w)[0],0)) for t in row.get('targets',[]))
        add('QUST',[record('QUST',qid,parts,0,ver)])
        from ftt.narrative.dialogue_graph import entry,links
        for t,d in q['topics'].items():
            add_name(d);tid=form(t);iid=form(int(t)+1);speaker=actors[d['speaker']]
            dial=record('DIAL',tid,[('EDID',textbytes(d['edid'])),('QSTI',fid(qid)),('FULL',textbytes(d['name'])),('PNAM',P('<f',float(q['priority']))),('DATA',bytes((0,2 if entry(d) else 0)))],0,ver)
            info=[('DATA',P('<BBH',0,0,int(d['goodbye'])|4*int(d['once']))),('QSTI',fid(qid)),('TPIC',fid(tid)),('PNAM',fid(0)),('TRDT',P('<Ii4xB3xIB3x',0,0,1,0,0)),('NAM1',textbytes(d['response'])),('NAM2',b'\0'),('CTDA',condition(72,speaker,1))]
            if d['stage'] is not None:info.append(('CTDA',condition(58,qid,d['stage'])))
            from ftt.narrative.dialogue_conditions import parts as condition_parts
            info.extend(condition_parts(d,s,m,lookup,form))
            info.extend(('TCLT',fid(form(target))) for target in links(d))
            from ftt.narrative.quest_actions import script_parts
            info.extend([*empty_script(),('NEXT',b''),*script_parts(topic_overrides.get(t,d),s,script_form),('ANAM',fid(speaker))]);add('DIAL',[dial,Group(7,fid(tid),[record('INFO',iid,info,0,ver)])])
    for key in sorted(ref_targets):
        if key.startswith(ORIG_PREFIX):continue
        if key.startswith(NPC_PREFIX):promote_npc(nodes,key,npc_targets[key],form,w);continue
        add_name({'edid':key});promote_reference(nodes,key,ref_index[key],form,w)
    # Shared wheel topics can have INFOs from multiple independent quests.
    # Preserve original quest associations and shared INFO metadata, adding
    # each generated quest once before the removed-quest / display fields.
    from ftt.actors.npc_companion import link_wheel_quests
    from ftt.narrative.inherited_voice import emit as emit_inherited_voice
    if any(d.get('inherited_voice') for d in s['npcs'].values()):emit_inherited_voice(s,m,form,add,{r.id for r in walk(b''.join(encode(n) for n in nodes))})
    if s.get('resident_patrols'):
        from ftt.actors.placed_population import publish
        publish(nodes,w,m,lookup,form,add,add_name,s['resident_patrols'])
    link_wheel_quests(nodes)
    from ftt.narrative.private_voice import remap_conditions
    nextid=remap_conditions(nodes,s,m,form,add,add_name)
    body=b''.join(encode(n) for n in sorted(nodes[1:],key=lambda n:ORDER.index(n.label.decode()) if isinstance(n,Group) and n.kind==0 and n.label.decode() in ORDER else len(ORDER)))
    h=[(k,P('<fII',U('<f',b)[0],node_count(body),max(U('<I',b,8)[0],nextid)) if k=='HEDR' else b) for k,b in fields(head.data())]
    final=record('TES4',0,h,head.flags&~1,head.version)+body
    result=[r.id for r in walk(final) if r.id]
    if len(result)!=len(set(result)):raise ValueError('Narrative FormID collision')
    return final
