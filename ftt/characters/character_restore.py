"""Restore excluded original actors in an owned development build.

The ordinary export omits individual overrides. MO2 updates additionally retain
neutral compatibility forms at historical IDs and install a one-shot, per-save
inventory recovery quest for the original placed actors (never clones).
Native command table: https://mod.gib.me/fonv/functions.html (ResetInventory
4589 / 0x11ED; GetInSameCell 4128; GetDead 4142; GetDisabled 4131; EquipItem 4334).
Quest block/variable encoding follows persistent_quests.py and native_script.py.
Runtime behavior still requires NVForever verification.
"""
import hashlib, re
from pathlib import Path
from core import walk,fields,string,record,P,U,z,fid,node_count,COMP,HEADER,Rec
from ftt.projects.project_characters import dec
from export_selection import excluded
from ftt.characters.character_exclusion import direct_exclusions
from ftt.gameplay.native_script import ProgramCompiler
from multiworld_export import parse,merge,encode,Group
from records import ORDER,Index
from ftt.characters.outfit_fit import local_id_for


def context(blob):
    return tuple(string(b).lower() for k,b in fields(next(walk(blob)).data()) if k=='MAST')


def source_index(m,paths,plugin):
    candidates=paths if paths is not None else list(getattr(m,'sources',{0:m.path}).values())+[p for p,_ in getattr(m,'location_sources',[])]
    unique={}
    for p in candidates:
        p=Path(p)
        if p.name.casefold()!=plugin.casefold():unique[p.name.casefold()]=p
    return Index(unique.values())


def stable_variant(token,local):
    return 0xF00000+int.from_bytes(hashlib.sha256((token+':'+str(local)).encode()).digest()[:4],'little')%0xFFFFE


def quest_id(identity,ref,kind):
    # Independent deterministic namespace; reject collisions rather than renumber.
    return 0xE00000+int.from_bytes(hashlib.sha256(f'FTT restore:{identity}:{ref}:{kind}'.encode()).digest()[:4],'little')%0x100000


def ref_id(row,ctx):
    if row.owner not in ctx:raise ValueError('Restoration requires source master '+row.owner)
    return (ctx.index(row.owner)<<24)|row.object_id


def copy_alias(index,row,ctx,form,eid):
    if row.flags&0x20:raise ValueError('Restoration source is deleted: '+str(row.identity))
    rec=index.read(row);src=index.sources[row.source].context
    # Opaque references may only retain unchanged master slots (same rule as appearance export).
    if ctx[:len(src)]!=src:raise ValueError('Restore source master slots differ: '+row.source)
    return record(row.typ,form,[(k,z(eid) if k=='EDID' else b) for k,b in fields(rec.data())],rec.flags&~COMP,rec.version)


def recovery_script(ref,epoch,armor,edid):
    """A persistent variable gates each exclusion cycle; wait for the actor's cell.
    Do not reset dead actors, respawn anyone, or touch unrelated actors/quests.
    """
    # Use the native compiler's tested branch and expression encoding. The custom
    # local variable encoding is equivalent to persistent_quests.encode_variable.
    class Compiler(ProgramCompiler):
        def expression(self,node):
            if node[0]=='local':return b' s'+P('<H',1)
            if node[0]=='actor_query':
                args=node[2];body=P('<H',len(args))+b''.join(self.ref(x) for x in args)
                return b' '+self.ref(ref)+b'X'+P('<HH',node[1],len(body))+body
            return super().expression(node)
        def actor(self,opcode,args=()):
            i=self.emit(opcode,P('<H',len(args))+b''.join(self.ref(x) for x in args))
            self.prefixes[i]=P('<H',0x1c)+self.ref(ref)[1:]
    c=Compiler();num=lambda n:['number',str(n)]
    c.control('If',['binary','!=',['local'],num(epoch)])
    c.control('If',['binary','==',['actor_query',0x1020,[0x14]],num(1)])
    c.control('If',['binary','==',['actor_query',0x102e,[]],num(0)])
    c.control('If',['binary','==',['actor_query',0x1023,[]],num(0)])
    c.actor(4589)
    if armor is not None:c.actor(0x10ee,[armor])
    b=c.expression(num(epoch));c.emit(0x15,b's'+P('<HH',1,len(b))+b)
    for _ in range(4):c.control('EndIf')
    result=c.finish();body=result.code+P('<HH',0x11,0);code=P('<HH',0x1d,0)+P('<HHHI',0x10,6,0,len(body))+body
    # SCTX is diagnostic source; executable bytecode uses stable form references.
    src=f'scn {edid}\r\nlong Restored\r\nBegin GameMode\r\n if Restored != {epoch}\r\n  if {ref:08X}.GetInSameCell player == 1\r\n   if {ref:08X}.GetDead == 0\r\n    if {ref:08X}.GetDisabled == 0\r\n    {ref:08X}.ResetInventory\r\n'
    if armor is not None:src+=f'    {ref:08X}.EquipItem {armor:08X}\r\n'
    src+=f'    set Restored to {epoch}\r\n    endif\r\n   endif\r\n  endif\r\n endif\r\nEnd'
    return [('EDID',z(edid)),('SCHR',P('<4sIIIHH',b'\0'*4,len(result.refs),len(code),1,1,1)),('SCDA',code),('SCTX',src.encode('ascii')),('SLSD',P('<I12xB7x',1,1)),('SCVR',z('Restored'))]+[('SCRO',fid(x)) for x in result.refs]


def actor_refs(idx,wanted):
    # Read placed actor payloads once, with one file handle per plugin, rather
    # than opening tens of thousands of files for each excluded character.
    from collections import defaultdict
    by_source=defaultdict(list);out=defaultdict(list)
    for row in idx.winners.values():
        if row.typ=='ACHR' and not row.flags&0x20:by_source[row.source].append(row)
    for name,rows in by_source.items():
        src=idx.sources[name]
        with src.path.open('rb') as f:
            for row in sorted(rows,key=lambda r:r.offset):
                f.seek(row.offset);tag,size,flags,form,_,ver,_=HEADER.unpack(f.read(24));raw=f.read(size)
                if tag!=b'ACHR' or form!=row.id or len(raw)!=size:raise ValueError('Actor references changed during restoration indexing')
                n=Rec('ACHR',form,flags,ver,raw,()).fields().get('NAME',b'')
                if len(n)!=4:continue
                n=U('<I',n)[0]
                if n>>24>=len(src.context):continue
                key=(src.context[n>>24],n&0xffffff)
                if key in wanted:out[key].append(row)
        st=src.path.stat()
        if (st.st_mtime_ns,st.st_size)!=src.stamp:raise ValueError('Source changed during restoration indexing: '+name)
    return out


def ensure_global_outfits(w,m,idx,sex,items,assets):
    """Rebake missing default equipped paths with the saved global sliders.
    Do not overwrite a successfully baked outfit or a private clone path.
    A failed/ambiguous bake is explicitly reported; the source mesh still exists.
    """
    from ftt.characters.character_workshop import Character,path_for
    from ftt.characters.shared_bodies import reference,restore,fit_outfits
    from meshes import MeshLibrary
    preset=w.shared_bodies.get(sex,{}) if not excluded(w,'shared:'+sex) else {}
    if not preset.get('sliders'):return [],[]
    wanted=set()
    for item in items:
        d=idx.read(item).fields();flags=d.get('BMDT',b'')
        if len(flags)<4 or not U('<I',flags)[0]&4:continue
        p=path_for(d.get('MOD3' if sex=='female' else 'MODL',b''),'model')
        if not p and sex=='female':p=path_for(d.get('MODL',b''),'model')
        if p and p not in assets:wanted.add(p)
    if not wanted:return [],[]
    root=m.path.parent;ref=reference(idx,root,sex,preset);c=Character(idx,ref,MeshLibrary(root));restore(c,preset)
    fitted=fit_outfits(c,preset,only_paths=wanted)
    done=[];warnings=[]
    for p,b in fitted['outfit_assets'].items():
        raw=dec(b)
        if p in assets and assets[p]!=raw:raise ValueError('Conflicting restored global outfit: '+p)
        assets[p]=raw;done.append(p)
    for p,reason in fitted['outfit_report']['skipped'].items():warnings.append(p+': '+reason)
    for p in sorted(wanted-set(done)-set(fitted['outfit_report']['skipped'])):
        warnings.append(p+': no fitted replacement produced; source mesh retained.')
    return done,warnings


def restore_build(w,m,blob,assets,previous,owner,plugin,paths=None):
    drafts=direct_exclusions(w);history=dict(owner.get('restoration_epochs',{}));active=set(drafts)
    # Re-enabling an excluded NPC also has to reapply its fitted inventory in
    # saves that have already transitioned to default inventory.
    for identity in history:
        if identity not in drafts and identity in w.project_characters:drafts[identity]=w.project_characters[identity]
    if not drafts:return blob,history,[]
    idx=source_index(m,paths,plugin);ctx=context(blob);slot=len(ctx)
    # Character-only empty exports initially contain only FalloutNV.esm. Append
    # additional pinned source masters when no other generated records exist.
    head=next(walk(blob));nodes=parse(blob);used={r.id for r in walk(blob)}
    if len(used)==1:
        contexts=[idx.sources[r.source].context for r in idx.winners.values() if r.typ=='NPC_' and f'{r.owner}:{r.object_id:06X}' in drafts]
        longest=max(contexts+[ctx],key=len)
        if longest[:len(ctx)]!=ctx:raise ValueError('Incompatible restoration master table')
        ctx=longest;slot=len(ctx)
    oldctx=context(previous) if previous else ();oldrows=list(walk(previous)) if previous else []
    wanted={(k.rsplit(':',1)[0].casefold(),int(k.rsplit(':',1)[1],16)) for k in drafts}
    placed=actor_refs(idx,wanted)
    built={r.id:r for r in walk(blob)}
    report=[];new=[]
    def add(typ,form,parts=None,raw=None):
        if form in used:raise ValueError(f'Restoration FormID collision: {form:08X}')
        used.add(form);new.append((typ,raw if raw is not None else record(typ,form,parts,0,head.version)))
    for identity,d in drafts.items():
        owner_name,local=identity.rsplit(':',1);actor=idx.winners.get((owner_name.casefold(),int(local,16)))
        if not actor or actor.typ!='NPC_' or actor.flags&0x20:raise ValueError('Cannot resolve original actor for restoration: '+identity)
        source=idx.read(actor);source_fields=source.fields();srcctx=idx.sources[actor.source].context
        if ctx[:len(srcctx)]!=srcctx:raise ValueError('Restoration requires compatible source master slots: '+actor.source)
        # Original source NPC is authoritative; no individual override survives.
        # Recover aliases from the current draft AND the last installed plugin,
        # including previously neutralized records and 0.8.68-cleaned installs.
        is_off=identity in active
        token=d['token'];variants={};prefixes=(f'nvfmt_{token}_',f'ftt_restore_{token}_')
        if d.get('bundle'):
            for r in walk(dec(d['bundle'])):
                if r.typ in ('ARMO','RACE','HAIR','EYES'):
                    eid=string(r.fields().get('EDID',b'')).lower()
                    if eid.startswith(prefixes[0]):variants[stable_variant(token,r.id&0xffffff)]=(r.typ,eid[len(prefixes[0]):])
        for r in oldrows:
            if r.typ not in ('ARMO','RACE','HAIR','EYES') or r.id>>24!=len(oldctx):continue
            eid=string(r.fields().get('EDID',b'')).lower()
            for prefix in prefixes:
                if eid.startswith(prefix):variants[r.id&0xffffff]=(r.typ,eid[len(prefix):])
        items={};armor=[];female=bool(source_fields.get('ACBS',b'\0')[0]&1)
        for k,b in fields(source.data()):
            if k!='CNTO' or len(b)!=8 or U('<i',b,4)[0]<=0:continue
            n=U('<I',b)[0]
            if n>>24>=len(srcctx):continue
            item=idx.winners.get((srcctx[n>>24],n&0xffffff))
            if item and item.typ=='ARMO' and not item.flags&0x20:
                items[local_id_for(item.owner,item.object_id)]=item
                flags=idx.read(item).fields().get('BMDT',b'')
                if len(flags)>=4 and U('<I',flags)[0]&4:armor.append(ref_id(item,ctx))
        # Aliases restore source data, including source mesh paths. Shared fitted
        # resources already merged at those same paths take precedence naturally.
        alias_count=0
        for localid,(typ,suffix) in sorted(variants.items()):
            form=(slot<<24)|localid
            if not is_off and form in built:
                if built[form].typ!=typ:raise ValueError(f'{d["name"]}: historical appearance FormID reused for a different type')
                continue
            if typ=='ARMO':
                match=re.fullmatch(r'outfit_([0-9a-f]{6})',suffix);row=items.get(int(match[1],16)) if match else None
                if row is None:
                    # Historical armor may no longer be carried: resolve its stable source ID against the full index.
                    matches=[r for r in idx.winners.values() if r.typ=='ARMO' and local_id_for(r.owner,r.object_id)==int(match[1],16)] if match else []
                    row=matches[0] if len(matches)==1 else None
            else:
                tag={'RACE':'RNAM','HAIR':'HNAM','EYES':'ENAM'}[typ];raw=source_fields.get(tag,b'');n=U('<I',raw)[0] if len(raw)==4 else 0
                row=idx.winners.get((srcctx[n>>24],n&0xffffff)) if n and n>>24<len(srcctx) else None
            if not row or row.typ!=typ:raise ValueError(f'{d["name"]}: cannot safely restore historical {typ} {suffix}')
            form=(slot<<24)|localid;add(typ,form,raw=copy_alias(idx,row,ctx,form,f'FTT_Restore_{token}_{suffix}'));alias_count+=1
        old=owner.get('restoration_epochs',{}).get(identity,{})
        transition=not old or old.get('excluded')!=is_off
        epoch=int(old.get('epoch',0))+int(transition)
        if not 1<=epoch<=0x7fffffff:raise ValueError('Invalid restoration epoch')
        history[identity]={'epoch':epoch,'excluded':is_off}
        sex='female' if female else 'male';rebaked=[];warnings=[]
        if is_off:rebaked,warnings=ensure_global_outfits(w,m,idx,sex,items.values(),assets)
        else:
            # Equip the actual fitted body armor from the newly built actor record.
            edited=built.get(ref_id(actor,ctx));armor=[]
            if edited:
                for k,b in fields(edited.data()):
                    if k!='CNTO' or len(b)!=8 or U('<i',b,4)[0]<=0:continue
                    n=U('<I',b)[0];a=built.get(n)
                    if not a or a.typ!='ARMO':continue
                    flags=a.fields().get('BMDT',b'')
                    if len(flags)>=4 and U('<I',flags)[0]&4:armor.append(n)
        refs=[]
        for row in placed.get(actor.identity,[]):
            ref=ref_id(row,ctx);refs.append(ref)
            q=(slot<<24)|quest_id(identity,row.identity,'quest');sc=(slot<<24)|quest_id(identity,row.identity,'script')
            ed=f'FTT_Restore_{token}_{row.object_id:06X}'
            add('SCPT',sc,recovery_script(ref,epoch,armor[0] if len(set(armor))==1 else None,ed+'_Script'))
            add('QUST',q,[('EDID',z(ed)),('SCRI',fid(sc)),('FULL',z('FTT character restoration')),('DATA',P('<BB2xf',1,1,1.0))])
        report.append({'identity':identity,'transition':transition,'name':d['name'],'mode':'default' if is_off else 'customized','aliases':alias_count,'references':len(refs),'epoch':epoch,'global_body':sex,'rebaked_outfits':rebaked,'warnings':warnings+([] if refs else ['No placed source references resolved; automatic inventory recovery unavailable.'])})
    for typ,raw in new:merge(nodes,[Group(0,typ.encode(),[raw])])
    body=b''.join(encode(n) for n in sorted(nodes[1:],key=lambda n:ORDER.index(n.label.decode()) if isinstance(n,Group) and n.kind==0 and n.label.decode() in ORDER else len(ORDER)))
    h=[]
    for k,b in fields(head.data()):
        if k=='HEDR':b=P('<fII',U('<f',b)[0],node_count(body),max(U('<I',b,8)[0],max(((n&0xffffff)+1 for n in used if n>>24==slot),default=0x800)))
        h.append((k,b))
    for name in ctx[len(context(blob)):]:h.extend([('MAST',z(name)),('DATA',P('<Q',0))])
    return record('TES4',0,h,head.flags&~1,head.version)+body,history,report


def restoration_notices(report, owner):
    """Notify about new published transitions or new warnings, not retained quests.

    The installed manifest is not a game-save acknowledgement. Never use it to
    remove a recovery quest or advance its per-save counter on ordinary publishes.
    Older manifests lack identity; match only an unambiguous legacy report row.
    """
    previous=owner.get('character_restorations',[])
    notices=[]
    for item in report:
        matches=[r for r in previous if r.get('identity')==item['identity']]
        if not matches:
            matches=[r for r in previous if not r.get('identity') and r.get('name')==item['name'] and r.get('epoch')==item['epoch']]
        old=matches[0] if len(matches)==1 else {}
        warnings=[w for w in item['warnings'] if w not in old.get('warnings',[])]
        if item['transition'] or warnings:
            notices.append(dict(item,warnings=item['warnings'] if item['transition'] else warnings))
    return notices
