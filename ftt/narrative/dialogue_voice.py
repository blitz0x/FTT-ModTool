"""Project-contained recorded dialogue; native loose voice paths at final export."""
import base64,io,re,wave
from core import walk,fields,string,U

MAX_WAV=12*1024*1024
MAX_LIP=2*1024*1024

def wav_info(raw):
    if len(raw)>MAX_WAV:raise ValueError('Voice recording exceeds 12 MiB per line')
    try:
        with wave.open(io.BytesIO(raw),'rb') as f:
            n=f.getnframes();rate=f.getframerate()
            if (f.getnchannels(),f.getsampwidth(),rate,f.getcomptype())!=(1,2,44100,'NONE'):raise ValueError('Use mono 16-bit PCM WAV at 44100 Hz')
            if not n or len(f.readframes(n))!=n*2:raise ValueError('Empty or truncated recording')
            return n/rate
    except (wave.Error,EOFError) as e:raise ValueError('Invalid PCM WAV: '+str(e)) from None

def attach(topic,raw):
    wav_info(raw)
    topic['voice_audio']={'wav':base64.b64encode(raw).decode('ascii'),'response':topic['response'],'speaker':topic['speaker']}

def raw_audio(topic):
    a=topic['voice_audio']
    if not isinstance(a,dict) or not isinstance(a.get('response'),str) or not isinstance(a.get('speaker'),str) or not isinstance(a.get('wav'),str) or len(a['wav'])>MAX_WAV*4//3+4:raise ValueError('Invalid saved voice recording')
    try:raw=base64.b64decode(a['wav'],validate=True)
    except Exception as e:raise ValueError('Invalid saved voice data') from e
    wav_info(raw)
    if 'lip' in a:raw_lip(topic)
    return raw

def attach_lip(topic,raw):
    """Import an existing game-compatible LIP generated for this recording.
    Binary payload is preserved, not synthesized or interpreted.
    """
    if 'voice_audio' not in topic:raise ValueError('Record or import a WAV first')
    raw_audio(topic)
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_LIP:raise ValueError('LIP file must be non-empty and no larger than 2 MiB')
    topic['voice_audio']['lip']=base64.b64encode(raw).decode('ascii')

def raw_lip(topic):
    data=topic['voice_audio']['lip']
    if not isinstance(data,str) or len(data)>MAX_LIP*4//3+4:raise ValueError('Invalid saved lip data')
    try:raw=base64.b64decode(data,validate=True)
    except Exception:raise ValueError('Invalid saved lip data') from None
    if not 0<len(raw)<=MAX_LIP:raise ValueError('Invalid saved lip size')
    return raw

def stale(topic):
    a=topic.get('voice_audio',{});return a.get('response')!=topic['response'] or a.get('speaker')!=topic['speaker']

def has_audio(w):return any((d.get('role_voice') or d.get('inherited_voice') or d.get('private_voice')) for d in w.narrative.get('npcs',{}).values()) or any('voice_audio' in d for q in w.narrative.get('quests',{}).values() for d in q['topics'].values())

def voice_filename(quest,topic,info_id,response_number=1):
    # FNV xEdit dialogue exporter InfoFileName: combined EDIDs max 25 chars.
    if len(quest)+len(topic)>25:
        if len(quest)>10:quest,topic=quest[:10],topic[:15]
        else:topic=topic[:25-len(quest)]
    return f'{quest}_{topic}_{info_id&0xffffff:08X}_{response_number}'

def assets(w,m,blob,plugin_name):
    if not has_audio(w):return {},[]
    recs=list(walk(blob));head=recs[0];masters=[string(b) for t,b in fields(head.data()) if t=='MAST'];slot=len(masters)
    by={r.id:r for r in recs if r.id};voices=getattr(m,'npc_voice_types',{})
    out={};warnings=[]
    from ftt.actors.npc_role_voice import topics
    rows=[(tk,d,q['name']+' / '+d['name']) for q in w.narrative['quests'].values() for tk,d in q['topics'].items() if 'voice_audio' in d]
    rows.extend((tk,d,npc['name']+' / '+d['name']) for key,npc in w.narrative['npcs'].items() for tk,d in topics(npc,key))
    for tk,d,label in rows:
        # The attachment belongs to this line. Recorded text/speaker are historical
        # metadata, not a publishing gate. Only explicit removal/replacement changes it.
        info=by.get(slot<<24|(int(tk)+1))
        if info is None or info.typ!='INFO':raise ValueError('Missing voice INFO: '+label)
        tags=info.fields();speaker=U('<I',tags['ANAM'])[0];actor=by.get(speaker) or m.npc_records.get(speaker)
        if actor is None or actor.typ!='NPC_':warnings.append(label+': unresolved speaker; subtitles only');continue
        f=actor.fields();voice=U('<I',f.get('VTCK',b'\0'*4))[0]
        vt=voices.get(voice) if not voice>>24 else string(by[voice].fields().get('EDID',b'')) if voice in by and by[voice].typ=='VTYP' else None
        if not vt or not re.fullmatch(r'[A-Za-z0-9_]+',vt):warnings.append(label+': no supported explicit base-game voice type; subtitles only');continue
        qid=U('<I',tags['QSTI'])[0];tid=U('<I',tags['TPIC'])[0]
        quest=by.get(qid) or getattr(m,'dialogue_quests',{}).get(qid);topic=by.get(tid) or getattr(m,'dialogue_topics',{}).get(tid)
        if quest is None or topic is None:raise ValueError('Missing voice quest/topic: '+label)
        name=voice_filename(string(quest.fields()['EDID']),string(topic.fields()['EDID']),info.id)
        path=f'sound/voice/{plugin_name}/{vt}/{name}.wav'.lower()
        if path in out:raise ValueError('Voice asset path collision: '+path)
        out[path]=raw_audio(d)
        if 'lip' in d['voice_audio']:out[path[:-4]+'.lip']=raw_lip(d)
        else:
            from ftt.narrative.lip_sync import generate
            # Prefer the transcript captured with the recording; subtitle edits
            # must not invalidate or replace the take.
            out[path[:-4]+'.lip']=generate(out[path],d['voice_audio'].get('response') or d['response'])
    from ftt.narrative.inherited_voice import assets as inherited_assets
    for path,raw in inherited_assets(w,m,plugin_name,by).items():
        if path in out:raise ValueError('Voice asset path collision: '+path)
        out[path]=raw
    from ftt.narrative.private_voice import assets as private_assets
    private,notes=private_assets(w,m,by)
    for path,raw in private.items():
        if path in out:raise ValueError('Voice asset path collision: '+path)
        out[path]=raw
    warnings.extend(notes)
    return out,warnings
