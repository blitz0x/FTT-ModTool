"""Full actor voice packs: original INFO identities, actor-private VTYP, per-response audio.
No cloned INFOs, no rewritten dialogue text or result scripts. Base-master scope.
"""
from copy import deepcopy
from collections import defaultdict
import re,uuid,hashlib
from core import U,P,fields,fid,z,record,walk,string,COMP
from ftt.narrative.inherited_voice import voice_type,context,responses,path_for,library,topic_id
from ftt.narrative.voice_eligibility import profile,conditions,evaluate,form as field_form
from ftt.narrative.dialogue_voice import raw_audio,raw_lip


def name(pack):return 'FTTVoice_'+pack['token']
def key(info,num):return f'{info}:{num}'

def catalogue(npc,m):
    """Complete selected voice-type library, independent of runtime conditions.

    Actual recordings prove voice-type coverage, even when a new NPC does not
    yet belong to the faction/quest that uses them. Do not change conditions.
    Include positively scoped text and compatible generic pools if audio is
    absent, while never importing unrecorded dialogue for another named actor.
    """
    if m is None or not getattr(m,'dialogue_infos',{}):return []
    v,vt=voice_type(npc,m)
    if not vt:return []
    from ftt.narrative.inherited_voice import quest_id
    from ftt.narrative.voice_eligibility import GENERAL_POOLS,test_condition
    p=profile(npc,m,v);lib=library(m);out=[];quest_cache={};has_archives=bool(lib.voice_count(vt))
    pack=npc.get('private_voice',{});takes=pack.get('takes',{});legacy=npc.get('inherited_voice',{})
    for r in m.dialogue_infos.values():
        f=r.fields();speaker=field_form(f,'ANAM') or 0;qid=quest_id(r,m);q=m.dialogue_quests.get(qid)
        c=context(r,m)
        if qid not in quest_cache:
            qc=list(conditions(q,quest=True));quest_cache[qid]=(*evaluate(qc,p,m),any(test_condition(b,p,m)[2] for b in qc))
        qok,qs,qa,qvoice=quest_cache[qid];rc=list(conditions(r));ok,scope,audio=evaluate(rc,p,m)
        voice_scoped=qvoice or any(test_condition(b,p,m)[2] for b in rc)
        possible=bool(q and (not speaker or speaker==p['actor']) and qok and ok)
        explicit=bool(speaker or qs or scope or qa or audio)
        general=bool(q and string(q.fields().get('EDID',b'')).casefold() in GENERAL_POOLS)
        label=' / '.join(c) if c else f'Original INFO {r.id:08X}'
        for num,text,sound in responses(r):
            path=lib.response_path(vt,r.id,num,path_for(r,m,vt,num));saved=takes.get(key(r.id,num));old=legacy.get(str(r.id));old=old if old and old['number']==num else None
            # A recorded voice-type line is an asset, not an instruction to
            # enable dialogue. Never filter it out by actor/faction/quest.
            inferred=bool(c) and ((possible and (explicit or (general and not has_archives))) or (voice_scoped and (not speaker or speaker==p['actor'])))
            if not (path or saved or old or inferred):continue
            if not text.strip() and not path and not saved and not old:continue
            data=f.get('DATA',b'');radio=bool(data and data[0]==7)
            editable=bool((path or inferred) and text.strip() and not sound and not radio and 0<num<256)
            desc=label if path or not inferred else label+' · Text only'
            out.append((r,num,text,desc,path,editable,saved or old))
    return out


def validate(npc,identity):
    pack=npc.get('private_voice')
    if pack is None:return
    if not isinstance(pack,dict) or set(pack)!={'id','token','source_voice','takes'} or not isinstance(pack.get('token'),str) or not re.fullmatch(r'[0-9a-f]{32}',pack['token']) or npc.get('inherited_voice'):raise ValueError('Invalid or mixed full voice pack')
    identity(pack['id'])
    if type(pack['source_voice'])!=int or not 0<pack['source_voice']<0x1000000 or not isinstance(pack['takes'],dict) or not pack['takes']:raise ValueError('Invalid full voice pack')
    for k,d in pack['takes'].items():
        if not re.fullmatch(r'[1-9][0-9]*:[1-9][0-9]*',k) or not (0<int(k.split(':')[0])<0x1000000 and 0<int(k.split(':')[1])<256):raise ValueError('Invalid voice response identity')
        if set(d)!={'response','speaker','voice_audio'} or not isinstance(d['response'],str) or not d['response'].strip() or d['speaker']!='private:'+k:raise ValueError('Invalid private voice take')
        raw_audio(d)


def prepare(s,actor,rows):
    """Switch the entire character at once, not individual INFOs."""
    from narrative import allocate
    npc=s['npcs'][actor];old=npc.get('private_voice');v=rows[0].voice_id
    if not v or any(r.voice_id!=v for r in rows):raise ValueError('Cannot determine the original actor voice type')
    npc['private_voice']={'id':old['id'] if old else allocate(s),'token':old['token'] if old else uuid.uuid4().hex,'source_voice':v,'takes':deepcopy(old['takes']) if old and old['source_voice']==v else {}}
    npc.pop('inherited_voice',None)
    return npc['private_voice']['takes']


def actor_parts(parts,npc,m,form,add,add_name):
    pack=npc.get('private_voice')
    if not pack:return parts
    v,vt=voice_type(npc,m)
    if v!=pack['source_voice'] or not vt:raise ValueError('Actor voice source changed; restore or regenerate the entire voice pack.')
    vtname=name(pack);add_name({'edid':vtname})
    # Copy source VTYP flags (including gender) when available.
    source=getattr(m,'voice_type_records',{}).get(v);tags=source.fields() if source else {}
    data=tags.get('DNAM',bytes([int(bool(U('<I',m.npc_records[npc['base']].fields().get('ACBS',bytes(4)))[0]&1))]))
    add('VTYP',[record('VTYP',form(pack['id']),[('EDID',z(vtname)),('DNAM',data)],0,getattr(m,'version',15))])
    result=list(parts)
    for i,(t,b) in enumerate(result):
        if t=='VTCK':result[i]=(t,fid(form(pack['id'])));break
    else:
        pos=next((i for i,(t,b) in enumerate(result) if t in ('TPLT','RNAM','SPLO','SCRI','CNTO','AIDT','PKID','CNAM','DATA','DNAM','HNAM')),len(result));result.insert(pos,('VTCK',fid(form(pack['id']))))
    return result


def remap_conditions(nodes,s,m,form,add,add_name):
    """Keep GetIsVoiceType membership semantics for old AND/OR/negative conditions.
    Use a new FLST per original parameter; never change the original form lists.
    Apply to original dialogue and to already emitted overrides without altering scripts.
    """
    from multiworld_export import Group,encode,find_group
    mapping=defaultdict(list)
    for npc in s['npcs'].values():
        pack=npc.get('private_voice')
        if pack:mapping[pack['source_voice']].append(form(pack['id']))
    if not mapping:return s['next']
    namespace=hashlib.sha256(''.join(sorted(npc['private_voice']['token'] for npc in s['npcs'].values() if npc.get('private_voice'))).encode()).hexdigest()[:12]
    nextid=s['next'];aliases={}
    def replacement(param):
        nonlocal nextid
        if param in aliases:return aliases[param]
        originals=sorted(m.dialogue_form_lists.get(param,())) if param in m.dialogue_form_lists else [param]
        extra=[n for v in originals for n in mapping.get(v,())]
        if not extra:return param
        if nextid+2>=0xF00000:raise ValueError('Narrative ID range exhausted by voice compatibility lists')
        new=form(nextid);nextid+=2;alias='FTTVoiceCompat_'+namespace+'_'+format(param,'08X');add_name({'edid':alias})
        add('FLST',[record('FLST',new,[('EDID',z(alias)),*[('LNAM',fid(n)) for n in dict.fromkeys(originals+extra)]],0,getattr(m,'version',15))]);aliases[param]=new;return new
    def rewrite(r):
        changed=False;parts=[]
        for t,b in fields(r.data()):
            if t=='CTDA' and len(b)==28 and U('<I',b,8)[0]==427:
                param=U('<I',b,12)[0];new=replacement(param)
                if new!=param:b=b[:12]+fid(new)+b[16:];changed=True
            parts.append((t,b))
        return record(r.typ,r.id,parts,r.flags&~COMP,r.version) if changed else None
    seen=set()
    def update(group):
        for i,n in enumerate(list(group)):
            if isinstance(n,Group):update(n.children);continue
            r=next(walk(n))
            if r.typ in ('INFO','QUST','PACK','IDLE','PERK'):
                seen.add(r.id);raw=rewrite(r)
                if raw:group[i]=raw
    update(nodes)
    for r in m.dialogue_quests.values():
        if r.id not in seen:
            raw=rewrite(r)
            if raw:add('QUST',[raw])
    for r in m.dialogue_infos.values():
        if r.id in seen:continue
        raw=rewrite(r)
        if raw:
            tid=topic_id(r);topic=m.dialogue_topics.get(tid)
            if topic is None:raise ValueError('Missing topic for voice compatibility override')
            parent=find_group(nodes,7,tid)
            if parent is not None:parent.children.append(raw)
            else:add('DIAL',[record('DIAL',tid,topic.data(),topic.flags&~COMP,topic.version),Group(7,fid(tid),[raw])])
    return nextid


def assets(w,m,by):
    from ftt.narrative.lip_sync import generate
    out={};warnings=[]
    for actor,npc in w.narrative.get('npcs',{}).items():
        pack=npc.get('private_voice')
        if not pack:continue
        vt=name(pack);n=0
        _,source_vt=voice_type(npc,m);lib=library(m)
        prefix=f'sound/voice/falloutnv.esm/{source_vt.casefold()}/'
        dest=f'sound/voice/falloutnv.esm/{vt.casefold()}/'
        for k,d in pack['takes'].items():
            info,num=map(int,k.split(':'));r=m.dialogue_infos.get(info)
            if r is None or not any(i==num and text==d['response'] and not sound for i,text,sound in responses(r)):raise ValueError('Original dialogue changed; regenerate voice for '+npc['name'])
            original=lib.response_path(source_vt,info,num,path_for(r,m,source_vt,num))
            stem=dest+original[len(prefix):].rsplit('.',1)[0] if original else path_for(r,m,vt,num)
            if not stem:raise ValueError('Cannot resolve private actor voice path')
            raw=raw_audio(d);out[stem+'.wav']=raw;out[stem+'.lip']=raw_lip(d) if 'lip' in d['voice_audio'] else generate(raw,d['response']);n+=1
        warnings.append(f"{npc['name']}: {n} cloned base-game responses. Uncloned non-verbal, unmatched and DLC/other-plugin audio may be silent with the private voice type.")
    return out,warnings
