"""Base-game voice catalogue and opt-in, actor-scoped INFO replacements.
Only independent project NPCs and single-response ordinary INFOs are writable.
Never replace the original shared sound file or change an NPC's voice type.
"""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
import re, shutil, subprocess
from core import U,P,fields,fid,string,record,COMP
from records import textbytes
from ftt.narrative.dialogue_voice import voice_filename,raw_audio


def voice_type(npc,m):
    r=getattr(m,'npc_records',{}).get(npc['base'])
    if r is None:return None,''
    f=r.fields();v=U('<I',f.get('VTCK',bytes(4)))[0]
    if not v:
        race=getattr(m,'npc_races',{}).get(U('<I',f.get('RNAM',bytes(4)))[0]);vraw=race.fields().get('VTCK',b'') if race else b''
        if len(vraw)==8:v=U('<II',vraw)[int(bool(U('<I',f.get('ACBS',bytes(4)))[0]&1))]
    return v,getattr(m,'npc_voice_types',{}).get(v,'')


def responses(r):
    num=1; sound=0
    for tag,b in fields(r.data()):
        if tag=='TRDT':
            num=b[12] if len(b)>=13 else 1;sound=U('<I',b,16)[0] if len(b)>=20 else 0
        elif tag=='NAM1':yield num,string(b),sound


def topic_id(r):
    if r.path and r.path[-1][0]==7:return U('<I',r.path[-1][1])[0]
    f=r.fields();return U('<I',f['TPIC'])[0] if len(f.get('TPIC',b''))==4 else 0


def quest_id(r,m):
    from ftt.narrative.voice_eligibility import form
    t=getattr(m,'dialogue_topics',{}).get(topic_id(r))
    return form(r.fields(),'QSTI') or (form(t.fields(),'QSTI') if t else None)


def context(r,m):
    q=getattr(m,'dialogue_quests',{}).get(quest_id(r,m));t=getattr(m,'dialogue_topics',{}).get(topic_id(r))
    if not q or not t:return None
    return string(q.fields().get('EDID',b'')),string(t.fields().get('EDID',b''))


def path_for(r,m,vt,num,plugin='FalloutNV.esm',info=None):
    c=context(r,m)
    if not c or not re.fullmatch(r'[A-Za-z0-9_]+',vt):return ''
    name=voice_filename(*c,r.id if info is None else info,num)
    return f'sound/voice/{plugin}/{vt}/{name}'.lower()


class VoiceLibrary:
    def __init__(self,root):
        from meshes import BSA
        self.root=Path(root);self.files={};self.errors=[];self._responses=None
        if not self.root.is_dir():return
        for archive in sorted(self.root.glob('*')):
            if archive.suffix.lower()!='.bsa' or not any(x in archive.name.lower() for x in ('voice','sound')):continue
            try:
                a=BSA(archive,extensions=('.ogg','.wav','.mp3','.lip'))
                for k in a.entries:
                    if k.startswith('sound/voice/falloutnv.esm/'):self.files.setdefault(k,a)
            except (OSError,ValueError,__import__('struct').error) as e:self.errors.append(str(e))
        sound=next((p for p in self.root.iterdir() if p.name.lower()=='sound' and p.is_dir()),None)
        if sound:
            voice=next((p for p in sound.iterdir() if p.name.lower()=='voice' and p.is_dir()),None)
            base=next((p for p in voice.iterdir() if p.name.lower()=='falloutnv.esm' and p.is_dir()),None) if voice else None
            if base:
                for p in base.rglob('*'):
                    if p.is_file() and p.suffix.lower() in ('.ogg','.wav','.mp3','.lip'):self.files[p.relative_to(self.root).as_posix().lower()]=p
    def find(self,stem):return next((stem+ext for ext in ('.wav','.ogg','.mp3') if stem+ext in self.files),'')
    def response_index(self):
        """Real archive filenames, indexed by voice type, INFO ID and response.

        The EDID prefix is not an identity: it can be truncated differently by
        different game tools. Prefer the exact archive stem for export.
        """
        if self._responses is None:
            index=defaultdict(list)
            for path in self.files:
                parts=path.split('/')
                if len(parts)!=5 or parts[:3]!=['sound','voice','falloutnv.esm']:continue
                match=re.search(r'(?:^|_)([0-9a-f]{8})_([0-9]+)\.(wav|ogg|mp3)$',parts[-1],re.I)
                if match:index[(parts[3].casefold(),int(match[1],16),int(match[2]))].append(path)
            self._responses=index
        return self._responses
    def response_path(self,voice,info,num,expected=''):
        exact=self.find(expected) if expected else ''
        if exact:return exact
        matches=self.response_index().get((voice.casefold(),info,num),())
        stems={p.rsplit('.',1)[0] for p in matches}
        # Never guess when multiple distinct archive stems share an identity.
        return self.find(next(iter(stems))) if len(stems)==1 else ''
    def voice_files(self,voice):
        prefix=f'sound/voice/falloutnv.esm/{voice.casefold()}/'
        return (p for p in self.files if p.startswith(prefix))
    def voice_count(self,voice):
        return sum(not p.endswith('.lip') for p in self.voice_files(voice))
    def read(self,key):
        source=self.files[key]
        if isinstance(source,Path):
            if source.stat().st_size>12*1024*1024:raise ValueError('Original voice exceeds preview size limit')
            return source.read_bytes()
        return source.read(key)
    def preview(self,key):
        data=self.read(key)
        if key.endswith('.wav'):
            if len(data)>12*1024*1024:raise ValueError('Original voice exceeds preview size limit')
            return data
        exe=shutil.which('ffmpeg')
        if not exe:raise ValueError('Install FFmpeg on PATH to preview compressed original voice recordings. WAV recording/import is available without it.')
        p=subprocess.run([exe,'-v','error','-i','pipe:0','-f','wav','-ac','1','-ar','44100','-acodec','pcm_s16le','pipe:1'],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
        if p.returncode:raise ValueError('Could not decode original voice.')
        # Pipe WAV length is unspecified; rewrite a standard header for winsound.
        import wave,io
        from ftt.narrative.voice_capture import pcm_wav
        with wave.open(io.BytesIO(p.stdout),'rb') as f:return pcm_wav(f.readframes(len(p.stdout)//2))


def library(m):
    base=getattr(m,'_project_base',m)
    if not hasattr(base,'_voice_library'):
        root=getattr(base,'data_dir',Path(getattr(base,'path','.')).parent)
        base._voice_library=VoiceLibrary(root)
        master_dir=Path(getattr(base,'path',root)).parent
        from preferences import read_settings,settings_path
        extra=read_settings(settings_path()).get('voice_archive_directory')
        roots=[master_dir]+([Path(extra)] if isinstance(extra,str) and extra else [])
        seen={Path(root).resolve()}
        for candidate in roots:
            resolved=candidate.resolve()
            if resolved in seen or not candidate.is_dir():continue
            seen.add(resolved);alternate=VoiceLibrary(candidate)
            base._voice_library.files={**alternate.files,**base._voice_library.files}
            base._voice_library.errors.extend(alternate.errors)
    return base._voice_library


def applicable(r,npc,m,v):
    """Conservative static ID/voice tests; other runtime conditions remain unknown."""
    speaker=U('<I',r.fields().get('ANAM',bytes(4)))[0]
    actor=0 if npc.get('clone') else npc['base']
    if speaker and speaker!=actor:return False,False
    explicit=bool(speaker);group=[]
    for tag,b in fields(r.data()):
        if tag!='CTDA':continue
        if len(b)!=28:return True,explicit
        flags,value,fn,param,_,run,_=U('<B3xfIIIII',b);result=None
        if run==0 and not flags&0x0e and fn in (72,427) and flags&0xe0 in (0,0x20):
            if fn==72:actual=int(actor==param)
            elif param in getattr(m,'npc_voice_types',{}):actual=int(v==param);explicit|=bool(actual and value==1 and not flags&0xe0)
            else:actual=None
            if actual is not None:result=(actual==value) if not flags&0xe0 else (actual!=value)
        group.append(result)
        if not flags&1:
            if all(x is False for x in group):return False,explicit
            group=[]
    return True,explicit


def writable(r,npc,m):
    f=r.fields();rows=list(responses(r));data=f.get('DATA',b'');conditions=[b for t,b in fields(r.data()) if t=='CTDA']
    # Do not split linked INFOs, scripted outcomes, radio or multi-response records.
    return bool(npc.get('clone') and len(rows)==1 and not rows[0][2] and len(data)==4 and data[0]!=7 and not (U('<H',data,2)[0]&0x01cc) and not any(t in f for t in ('TCFU','TCLT','TCLF','DNAM','KNAM')) and not U('<I',f.get('ANAM',bytes(4)))[0] and not any(t=='SCDA' and b for t,b in fields(r.data())) and all(len(b)==28 for t,b in fields(r.data()) if t=='CTDA') and not (conditions and conditions[-1][0]&1) and context(r,m) and voice_type(npc,m)[1])


def catalogue(npc,m,lib=None):
    if m is None or not getattr(m,'dialogue_infos',{}):return []
    v,vt=voice_type(npc,m)
    if not vt:return []
    from ftt.narrative.voice_eligibility import profile,eligibility
    lib=lib or library(m);out=[];p=profile(npc,m,v);saved=npc.get('inherited_voice',{});quest_cache={}
    for r in getattr(m,'dialogue_infos',{}).values():
        ok,explicit=eligibility(r,m,p,quest_cache)
        # Retain already-recorded takes even if membership changes, so the
        # user can inspect or remove them rather than silently lose audio.
        retained=saved.get(str(r.id))
        if not ok and retained is None:continue
        c=context(r,m)
        if not c:continue
        for num,text,_ in responses(r):
            path=lib.find(path_for(r,m,vt,num))
            if not path and not explicit and not (retained and retained['number']==num):continue
            if not text.strip() and not path and not retained:continue
            out.append((r,num,text,' / '.join(c)+(' · Saved take (outside current filter)' if not ok else ''),path,writable(r,npc,m)))
    return out


def validate(npc,identity):
    data=npc.get('inherited_voice',{})
    if not isinstance(data,dict) or (data and not npc.get('clone')):raise ValueError('Inherited voice replacements require a new independent NPC')
    for key,d in data.items():
        if not key.isdigit() or not 0<int(key)<0x1000000 or str(int(key))!=key or set(d)!={'id','source_text','response','voice_audio','number'}:raise ValueError('Invalid inherited voice replacement')
        identity(d['id']);textbytes(d['source_text']);textbytes(d['response']);raw_audio(d)
        if type(d['number'])!=int or not 0<d['number']<256:raise ValueError('Invalid inherited response number')


def set_take(s,npc_key,r,num,source,expected,edited):
    from narrative import allocate
    npc=s['npcs'][npc_key];key=str(r.id);target=npc.setdefault('inherited_voice',{});old=target.get(key)
    if old!=expected:raise ValueError('This recording changed; refresh Sound Studio.')
    if 'voice_audio' not in edited:
        target.pop(key,None)
        if not target:npc.pop('inherited_voice',None)
        return
    raw_audio(edited);textbytes(edited['response'])
    target[key]=dict(id=old['id'] if old else allocate(s),source_text=source,response=edited['response'],number=num,voice_audio=deepcopy(edited['voice_audio']))


def condition(actor,value):return ('CTDA',P('<B3xfIIIII',0,float(value),72,actor,0,0,0))


def insert_conditions(parts,extra):
    # Append an AND group after all existing OR groups, before script/choice fields.
    indices=[i for i,(t,b) in enumerate(parts) if t=='CTDA']
    if indices and parts[indices[-1]][1][0]&1:raise ValueError('Original INFO ends with an incomplete OR condition')
    pos=indices[-1]+1 if indices else next((i for i,(t,b) in enumerate(parts) if t in ('TCLT','TCLF','TCFU','SCHR','NEXT','SNDD','RNAM','ANAM','KNAM','DNAM')),len(parts))
    return parts[:pos]+extra+parts[pos:]


def emit(s,m,form,add,existing_ids):
    from multiworld_export import Group
    groups=defaultdict(list)
    for key,npc in s['npcs'].items():
        for id_,d in npc.get('inherited_voice',{}).items():groups[int(id_)].append((key,npc,d))
    for src,rows in groups.items():
        r=getattr(m,'dialogue_infos',{}).get(src)
        if r is None:raise ValueError(f'Original voice INFO {src:08X} no longer exists')
        parts=list(fields(r.data()));tid=topic_id(r);topic=m.dialogue_topics[tid]
        if src in existing_ids:raise ValueError('Conflicting original dialogue override')
        for key,npc,d in rows:
            if not writable(r,npc,m) or list(responses(r))[0][:2]!=(d['number'],d['source_text']) or not applicable(r,npc,m,voice_type(npc,m)[0])[0]:raise ValueError('Original voice line changed or is no longer safely editable: '+npc['name'])
        # Original continues to serve all other NPCs; each replacement has an exclusive GetIsID condition.
        original=insert_conditions(parts,[condition(form(key),0) for key,_,_ in rows]);prev=src;infos=[record('INFO',src,original,r.flags&~COMP,r.version)]
        for key,npc,d in rows:
            new=form(d['id']);copy=[(t,textbytes(d['response']) if t=='NAM1' else fid(prev) if t=='PNAM' else b) for t,b in parts if t!='ANAM']
            if not any(t=='PNAM' for t,b in copy):copy.insert(next((i for i,(t,b) in enumerate(copy) if t in ('NAME','TRDT','NAM1')),len(copy)),('PNAM',fid(prev)))
            copy=insert_conditions(copy,[condition(form(key),1)]);copy.append(('ANAM',fid(form(key))))
            infos.append(record('INFO',new,copy,0,r.version));prev=new
        # DIAL record may already have been emitted by companion generation. Merge identical base records only.
        add('DIAL',[record('DIAL',tid,topic.data(),topic.flags&~COMP,topic.version),Group(7,fid(tid),infos)])
        existing_ids.add(src)


def assets(w,m,plugin,by=None):
    from ftt.narrative.dialogue_voice import raw_lip
    from ftt.narrative.lip_sync import generate
    out={}
    for npc in w.narrative.get('npcs',{}).values():
        for source,d in npc.get('inherited_voice',{}).items():
            r=m.dialogue_infos[int(source)];_,vt=voice_type(npc,m);stem=path_for(r,m,vt,d['number'],plugin,int(d['id']))
            if not stem:raise ValueError('Cannot resolve inherited voice output path: '+npc['name'])
            if by is not None and not any(i.typ=='INFO' and i.id&0xffffff==int(d['id']) and i.id>>24 for i in by.values()):raise ValueError('Missing exported replacement INFO: '+npc['name'])
            raw=raw_audio(d);out[stem+'.wav']=raw;out[stem+'.lip']=raw_lip(d) if 'lip' in d['voice_audio'] else generate(raw,d['voice_audio'].get('response') or d['response'])
    return out
