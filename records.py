"""Independent record index and conservative, non-destructive patch writer.
Documented references are relocated; opaque fields pin source-local master slots.
"""
from dataclasses import dataclass
from pathlib import Path
import hashlib, mmap, math, re, struct, tempfile, os, zipfile, uuid
from collections import defaultdict
from itertools import chain
from core import HEADER, COMP, Rec, fields, group, node_count, record, string, sub, z, P, U
from dlc import OFFICIAL
from ftt.records.record_schema import typed_properties, values as typed_values, validate_references, text_properties, is_model_property
from ftt.records.record_dependencies import plan, relocate, encode
import ftt.records.record_lists as lists

ORDER='GMST TXST MICN GLOB CLAS FACT HDPT HAIR EYES RACE SOUN ASPC MGEF SCPT LTEX ENCH SPEL ACTI TACT TERM ARMO BOOK CONT DOOR INGR LIGH MISC STAT SCOL MSTT PWAT GRAS TREE FURN WEAP AMMO NPC_ CREA LVLC LVLN KEYM ALCH IDLM NOTE COBJ PROJ LVLI WTHR CLMT REGN NAVI DIAL QUST IDLE PACK CSTY LSCR ANIO WATR EFSH EXPL DEBR IMGS IMAD FLST PERK BPTD ADDN AVIF RADS CAMS CPTH VTYP IPCT IPDS ARMA ECZN MESG RGDL DOBJ LGTM MUSC IMOD REPU RCPE RCCT CHIP CSNO LSCT MSET ALOC CHAL AMEF CCRD CMNY CDCK DEHY HUNG SLPD CELL WRLD'.split()
from ftt.records.record_types import EDITABLE,DUPLICABLE
NESTED={'CELL','WRLD','DIAL','INFO','NAVM','NAVI','LAND','REFR','ACHR','ACRE','ROAD'}

def valid_name(s):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}',s):raise ValueError('Use an Editor ID starting with a letter, up to 64 letters, digits or underscores.')
    return s

def textbytes(s):
    if not isinstance(s,str) or '\0' in s or len(s.encode('cp1252'))>512:raise ValueError('Text must be Windows-1252 and at most 512 bytes.')
    return s.encode('cp1252')+b'\0'

def is_text(b):return bool(b) and b[-1:]==b'\0' and b'\0' not in b[:-1]

def scan_nodes(mm,start,end,path=()):
    i=start
    while i<end:
        if end-i<24:raise ValueError('Truncated record header')
        tag,n=U('<4sI',mm,i)
        if tag==b'GRUP':
            if n<24 or i+n>end:raise ValueError('Invalid group size')
            label,kind=U('<4si',mm,i+8)
            yield from scan_nodes(mm,i+24,i+n,path+((kind,label),));i+=n
        else:
            if i+24+n>end:raise ValueError('Invalid record size')
            _,_,flags,form,_,ver,_=HEADER.unpack_from(mm,i)
            yield i,Rec(tag.decode('ascii'),form,flags,ver,bytes(mm[i+24:i+24+n]),path);i+=24+n

@dataclass(frozen=True)
class Source:
    path:Path; name:str; context:tuple; stamp:tuple; version:float

@dataclass(frozen=True)
class Row:
    source:str; offset:int; id:int; owner:str; object_id:int; typ:str; edid:str; name:str; model:str; flags:int; top:bool
    parent:tuple=()  # Stable owner/object identity of the DIAL group for INFO.
    @property
    def identity(self):return (self.owner,self.object_id)
    @property
    def key(self):return (self.source,self.id)

class Index:
    def __init__(self,paths):
        self.sources={};self.rows=[];self.by_key={};self.winners={};self.chains=defaultdict(list);self.warnings=[];self.quarantined=[]
        for path in paths:self.add(path)
    def add(self,path):
        path=Path(path).resolve();name=path.name.lower()
        if name in self.sources:raise ValueError('Duplicate plugin filename: '+name)
        if path.suffix.lower() not in ('.esm','.esp'):raise ValueError('Expected ESP or ESM: '+str(path))
        stat=path.stat();rows=[];seen=set();warnings=[];quarantined=[]
        with path.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
            it=scan_nodes(mm,0,len(mm));_,header=next(it)
            if header.typ!='TES4' or header.path or header.id:raise ValueError('Invalid TES4 header: '+name)
            parts=list(fields(header.data()));deps=tuple(string(b).lower() for k,b in parts if k=='MAST');context=deps+(name,)
            if len(set(context))!=len(context) or len(context)>254:raise ValueError('Invalid master table: '+name)
            if any(d not in self.sources for d in deps):raise ValueError('Load these masters before '+name+': '+', '.join(d for d in deps if d not in self.sources))
            for offset,r in it:
                if not r.id:continue
                slot=r.id>>24
                invalid=slot>=len(context)
                if invalid:
                    # xEdit-style clamp for inspection only. Never make an ambiguous
                    # raw ID a reference target or export template.
                    slot=len(context)-1
                    warnings.append(f'{name}: {r.id:08X} → {(slot<<24)|(r.id&0xffffff):08X} (HITME; inspection only)')
                if r.id in seen:
                    if invalid:continue
                    raise ValueError(f'{name}: duplicate FormID {r.id:08X}')
                seen.add(r.id);top=r.path==((0,r.typ.encode()),)
                # Avoid decoding the huge LAND/NAVM/placed-reference payloads during indexing.
                d={}
                if top or r.typ=='CELL':
                    d={k:b for k,b in fields(r.data()) if k in ('EDID','FULL','MODL')}
                vals=[string(d.get(k,b'')) if is_text(d.get(k,b'')) else '' for k in ('EDID','FULL','MODL')]
                parent=()
                if r.typ=='INFO' and len(r.path)==2 and r.path[0]==(0,b'DIAL') and r.path[1][0]==7:
                    parent_id=U('<I',r.path[1][1])[0];ps=parent_id>>24
                    if ps<len(context) and parent_id&0xffffff:
                        parent=(context[ps],parent_id&0xffffff)
                        first=next((b for k,b in fields(r.data()) if k=='NAM1' and is_text(b)),b'')
                        if first:vals[1]=string(first)[:160]
                row=Row(name,offset,r.id,context[slot],r.id&0xffffff,r.typ,*vals,r.flags,top,parent)
                if invalid:
                    quarantined.append(row);continue
                if row.identity in self.winners and self.winners[row.identity].typ!=row.typ:raise ValueError(f'{name}: record type changes for {row.identity}')
                rows.append(row)
            version=U('<f',dict(parts)['HEDR'])[0]
        if (stat.st_mtime_ns,stat.st_size)!=(path.stat().st_mtime_ns,path.stat().st_size):raise ValueError('Source changed during indexing: '+name)
        self.sources[name]=Source(path,path.name,context,(stat.st_mtime_ns,stat.st_size),version)
        self.warnings.extend(warnings);self.quarantined.extend(quarantined)
        if hasattr(self,'_creation_names'):del self._creation_names
        for r in rows:self.rows.append(r);self.by_key[r.key]=r;self.winners[r.identity]=r;self.chains[r.identity].append(r)
    def read(self,row):
        if row.offset<0:
            from ftt.records.record_defaults import read
            return read(row)
        s=self.sources[row.source];st=s.path.stat()
        if (st.st_mtime_ns,st.st_size)!=s.stamp:raise ValueError('Source changed; reload the index: '+s.name)
        with s.path.open('rb') as f:
            f.seek(row.offset);head=f.read(24);tag,n,flags,form,_,ver,_=HEADER.unpack(head);raw=f.read(n)
        if len(raw)!=n or form!=row.id or tag.decode()!=row.typ:raise ValueError('Source record changed; reload the index')
        return Rec(row.typ,form,flags,ver,raw,())
    def search(self,query='',typ='',source='',winning=True):
        words=query.casefold().split();rows=chain(self.winners.values() if winning else self.rows,self.quarantined)
        return [r for r in rows if (not typ or typ==r.typ) and (not source or source==r.source) and all(w in f'{r.edid} {r.name} {r.model} {r.id:08x} {r.owner} {r.source} {r.typ}'.casefold() for w in words)]
    def editable(self,row,duplicate=False):
        if row.offset<0:
            from ftt.records.record_defaults import is_default
            return duplicate and is_default(row) and "falloutnv.esm" in self.sources
        return row.key in self.by_key and (row.top or (not duplicate and row.typ=='INFO' and row.parent and self.winners.get(row.parent) and self.winners[row.parent].typ=='DIAL')) and not row.flags&0x20 and row.typ in (DUPLICABLE if duplicate else EDITABLE)
    def source_paths(self):return [s.path for s in self.sources.values()]

def game_paths(root):
    files={p.name.lower():p for p in Path(root).iterdir() if p.is_file() and p.suffix.lower() in ('.esm','.esp')}
    return [files[n.lower()] for n in OFFICIAL if n.lower() in files]

def profile_paths(root,c):
    """Read saved MO2 lists only. Highest priority enabled mod wins file conflicts."""
    from mo2 import read_lines
    profile=Path(c.profile);mods=Path(c.mods);root=Path(root)
    files={p.name.lower():p for p in root.iterdir() if p.is_file() and p.suffix.lower() in ('.esm','.esp')}
    # MO2 modlist.txt is stored highest priority first.
    for line in reversed(read_lines(profile/'modlist.txt')):
        if not line.startswith('+'):continue
        name=line[1:];folder=mods/name
        if folder.resolve().parent!=mods.resolve():raise ValueError('Invalid MO2 mod folder: '+name)
        if folder.is_dir():files.update({p.name.lower():p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in ('.esm','.esp')})
    plugin_lines=[s.strip() for s in read_lines(profile/'plugins.txt') if s.strip() and not s.lstrip().startswith('#')]
    starred=any(s.startswith('*') for s in plugin_lines)
    enabled={s.lstrip('*').lower() for s in plugin_lines if not starred or s.startswith('*')};enabled.add('falloutnv.esm')
    orderfile=profile/'loadorder.txt';order=read_lines(orderfile) if orderfile.exists() else plugin_lines
    order=[s.strip().lstrip('*').lower() for s in order if s.strip() and not s.lstrip().startswith('#')]
    order=list(dict.fromkeys(['falloutnv.esm']+[n for n in order if n in enabled]+[s.lstrip('*').lower() for s in plugin_lines if s.lstrip('*').lower() in enabled]))
    if any(n not in files for n in order):raise ValueError('Missing enabled plugin files: '+', '.join(n for n in order if n not in files))
    return [files[n] for n in order]

def digest(r):return hashlib.sha256(P('<IIH',r.id,r.flags,r.version)+r.data()).hexdigest()

def editable_fields(r):
    from ftt.records.record_schema import property_parts
    parts=property_parts(r);out={}
    for k in text_properties(r):
        vals=[b for t,b in parts if t==k]
        if len(vals)==1 and is_text(vals[0]):out[k]=string(vals[0])
    if r.typ=='GLOB' and len([1 for k,b in parts if k=='FLTV'])==1 and dict(parts).get('FNAM')==b'f' and len(dict(parts)['FLTV'])==4:out['FLTV']=str(U('<f',dict(parts)['FLTV'])[0])
    from object_schema import text_slots
    out.update({k:v for k,(_,v,_) in text_slots(r).items()})
    out.update(typed_values(r))
    for spec in lists.specs_for(r):out[spec.key]=lists.read(r,spec)
    return out

def modified(r,changes,duplicate=False):
    allowed=editable_fields(r)
    if not duplicate:allowed.pop('EDID',None)
    if set(changes)-set(allowed):raise ValueError('Unsupported or absent property')
    out={};schemas=typed_properties(r);from ftt.records.record_schema import property_parts
    original=dict(property_parts(r))
    specs={s.key:s for s in lists.specs_for(r)}
    for k,v in changes.items():
        if k.startswith('menu.'):continue
        if k in specs:lists.parse(specs[k],v);continue
        if k in schemas:
            p=schemas[k];out[p.tag]=p.write(out.get(p.tag,original[p.tag]),v)
        elif k=='FLTV':
            n=float(v)
            if not math.isfinite(n) or abs(n)>3.4028234e38:raise ValueError('Global value must be a finite float32')
            out[k]=P('<f',n)
        else:
            if k=='EDID':valid_name(v)
            if is_model_property(r.typ,k) and (not v.lower().endswith('.nif') or v.startswith(('/', '\\')) or ':' in v or '..' in v.replace('\\','/').split('/')):raise ValueError('Use a relative NIF model path.')
            from object_schema import multiline,encode_text
            out[k]=encode_text(v) if multiline(r.typ,k) else textbytes(v)
    parts=list(fields(r.data()))
    from ftt.records.record_defaults import with_optional
    parts=with_optional(r.typ,parts,set(out))
    if r.typ=='PERK':
        end=next((i for i,(k,b) in enumerate(parts) if k=='PRKE'),len(parts))
        parts=[(k,out.get(k,b)) for k,b in parts[:end]]+parts[end:]
        from ftt.records.record_perks import validate_ranks
        validate_ranks(parts,changes)
        return parts
    parts=[(k,out.get(k,b)) for k,b in parts]
    from object_schema import apply_slots
    parts=apply_slots(r,parts,changes)
    if r.typ=='CSTY':
        from ftt.actors.behavior_schema import validate_combat
        validate_combat(parts,changes)
    from environment_schema import validate_environment
    validate_environment(r.typ,parts,changes)
    return parts

class Patch:
    def __init__(self,data=None):
        self.data=data if data is not None else {'version':1,'name':'NVFMT_Records','next_id':0x800,'edits':[]}
        if self.data.get('version')!=1:raise ValueError('Unsupported record project')
        self.data.setdefault('identity',uuid.uuid4().hex)
    def stage(self,index,row,changes,duplicate=False,local=None):
        if row.offset<0:
            if not duplicate:raise ValueError("Creation defaults cannot be overridden.")
            return self.stage_new(index,row,changes,local)
        if not index.editable(row,duplicate):raise ValueError('This record is read-only in this version.')
        if not duplicate and index.winners[row.identity]!=row:raise ValueError('Select the winning record before overriding it.')
        r=index.read(row);modified(r,changes,duplicate);validate_references(index,row,r,changes,lists.local_targets(index,self.data['edits']));lists.targets(index,row,r,changes,lists.local_targets(index,self.data['edits']))
        if duplicate:
            valid_name(changes.get('EDID',''))
            if 'EDID' not in editable_fields(r):raise ValueError('Template has no editable Editor ID.')
            if local is not None:
                previous=next((a for a in self.data['edits'] if a.get('local')==local and a['kind']=='duplicate'),None)
                if not previous or previous['source']!=row.source or previous['id']!=row.id or previous['digest']!=digest(r) or previous['context']!=list(index.sources[row.source].context):raise ValueError('Staged template changed; recreate it from current sources.')
        elif local is not None:raise ValueError('Local ID is only valid for duplicate edits.')
        elif not changes:raise ValueError('No changes to stage.')
        e={'kind':'duplicate' if duplicate else 'override','source':row.source,'id':row.id,'context':list(index.sources[row.source].context),'digest':digest(r),'changes':dict(changes)}
        if duplicate:
            e['local']=self.allocate() if local is None else local
            if local is not None:self.data['edits']=[a for a in self.data['edits'] if a.get('local')!=local]
        else:self.data['edits']=[a for a in self.data['edits'] if not(a['kind']=='override' and a.get('identity')==list(row.identity))];e['identity']=list(row.identity)
        if row.typ=='INFO':e['parent']=list(row.parent)
        self.data['edits'].append(e);return e
    def stage_new(self,index,row,changes,local=None):
        from ftt.records.record_defaults import is_default
        from ftt.records.record_creation import check_id
        if not is_default(row) or not index.editable(row,True):raise ValueError('Unsupported creation preset or missing base game.')
        check_id(index,self,changes.get('EDID',''),local)
        r=index.read(row);modified(r,changes,True)
        targets=lists.local_targets(index,self.data['edits'])
        validate_references(index,row,r,changes,targets);lists.targets(index,row,r,changes,targets)
        if local is not None:
            previous=next((e for e in self.data['edits'] if e.get('local')==local),None)
            if not previous or previous['kind']!='new' or previous['type']!=row.typ or previous['preset_version']!=-row.offset:raise ValueError('Creation preset identity changed.')
        e={'kind':'new','type':row.typ,'preset_version':-row.offset,'local':self.allocate() if local is None else local,'changes':dict(changes)}
        if local is not None:self.data['edits']=[a for a in self.data['edits'] if a.get('local')!=local]
        self.data['edits'].append(e);return e

    def allocate(self):
        i=self.data['next_id']
        if not 0x800<=i<=0xffffff:raise ValueError('Local IDs exhausted')
        self.data['next_id']=i+1;return i
    def new_global(self,name,value):
        valid_name(name);v=float(value)
        if not math.isfinite(v) or abs(v)>3.4028234e38:raise ValueError('Invalid float global')
        self.data['edits'].append({'kind':'global','local':self.allocate(),'edid':name,'value':v})
    def build(self,index):
        name=valid_name(self.data['name'])+'.esp'
        if name.lower() in index.sources:raise ValueError('Patch filename conflicts with a loaded source. Choose a different name.')
        if 'falloutnv.esm' not in index.sources:raise ValueError('Load FalloutNV.esm first.')
        context=('falloutnv.esm',);resolved=[];seen_names={r.edid.casefold() for r in index.winners.values() if r.edid};ids=set()
        for e in self.data['edits']:
            kind=e['kind']
            if kind=='global':
                edid=valid_name(e['edid']);v=float(e['value']);parts=[('EDID',textbytes(edid)),('FNAM',b'f'),('FLTV',P('<f',v))]
                if not math.isfinite(v):raise ValueError('Invalid global value')
                resolved.append((e,'GLOB',parts,0,15,None))
            elif kind=='new':
                from ftt.records.record_defaults import edit_row
                row=edit_row(index,e);r=index.read(row);edid=valid_name(e['changes'].get('EDID',''))
                parts=modified(r,e['changes'],True);validate_references(index,row,r,e['changes'],lists.local_targets(index,self.data['edits']))
                resolved.append((e,r.typ,parts,r.flags,r.version,row))
            elif kind in ('override','duplicate'):
                row=index.by_key.get((e['source'],e['id']))
                if not row or not index.editable(row,kind=='duplicate'):raise ValueError('Missing or unsupported staged source: '+e['source'])
                if kind=='override' and index.winners[row.identity]!=row:raise ValueError('Winning override changed; restage '+row.edid)
                r=index.read(row);ctx=index.sources[row.source].context
                if row.typ=='INFO' and list(row.parent)!=e.get('parent'):raise ValueError('Dialogue parent changed; restage response.')
                if list(ctx)!=e['context'] or digest(r)!=e['digest']:raise ValueError('Source changed; restage '+row.edid)
                parts=modified(r,e['changes'],kind=='duplicate');validate_references(index,row,r,e['changes'],lists.local_targets(index,self.data['edits']));edid=e['changes'].get('EDID','')
                resolved.append((e,r.typ,parts,r.flags&~COMP,r.version,row))
            else:raise ValueError('Unknown edit kind')
            if kind!='override':
                valid_name(edid)
                if edid.casefold() in seen_names:raise ValueError('Duplicate Editor ID: '+edid)
                seen_names.add(edid.casefold())
                local=e['local']
                if type(local)!=int or not 0x800<=local<self.data['next_id'] or local in ids:raise ValueError('Invalid or duplicate local FormID')
                ids.add(local)
        if not resolved:raise ValueError('Stage at least one edit before exporting.')
        context,details=plan(index,resolved);slots={n:i for i,n in enumerate(context)}
        bytype=defaultdict(list);forms=set();loot=[];infos=defaultdict(list)
        for (e,typ,parts,flags,ver,row),detail in zip(resolved,details):
            form=encode(row.identity,slots) if e['kind']=='override' else (len(context)<<24)|e['local']
            parts=relocate(index,parts,detail,context)
            if row is not None:parts=lists.encode_entries(parts,lists.targets(index,row,index.read(row),e['changes'],lists.local_targets(index,self.data['edits'])),context)
            if typ in ('FACT','RACE') and 'relations' in e.get('changes',{}) and any(k=='XNAM' and len(b)==12 and U('<I',b)[0]==form for k,b in parts):raise ValueError('A faction or race cannot reference itself in edited relations.')
            if form in forms:raise ValueError('Duplicate output FormID')
            forms.add(form);raw=record(typ,form,parts,flags,ver)
            if typ=='INFO':infos[encode(row.parent,slots)].append(raw)
            else:bytype[typ].append(raw)
            if typ in ('LVLI','LVLN','LVLC'):loot.append((form,parts))
        lists.validate_loot_graph(index,loot,context)
        if infos:
            # Keep the type-7 group adjacent to a staged parent topic, if present.
            topics=[]
            for raw in bytype['DIAL']:
                topics.append(raw);pid=U('<I',raw,12)[0]
                if pid in infos:topics.append(group(7,P('<I',pid),*infos.pop(pid)))
            topics.extend(group(7,P('<I',pid),*rs) for pid,rs in infos.items())
            bytype['DIAL']=topics
        body=b''.join(group(0,t,*bytype[t]) for t in ORDER if t in bytype)
        head=[('HEDR',P('<fII',index.sources['falloutnv.esm'].version,node_count(body),self.data['next_id'])),('CNAM',z('FTT ModTool')),('SNAM',z('Record Studio patch'))]
        for n in context:head.extend([('MAST',z(index.sources[n].name)),('DATA',P('<Q',0))])
        return name,record('TES4',0,head)+body,context
    def export(self,index,path):
        name,blob,context=self.build(index);path=Path(path).resolve()
        if path in [s.path for s in index.sources.values()] or path.suffix.lower()!='.zip':raise ValueError('Choose a new ZIP archive, not a source plugin.')
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:temp=Path(f.name)
            with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as f:f.writestr(name,blob)
            os.replace(temp,path)
        finally:
            if temp:temp.unlink(missing_ok=True)
        return name,context
