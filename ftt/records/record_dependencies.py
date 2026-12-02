"""Schema-aware reference relocation. Unknown fields pin the original master prefix.
References in drafts are source-local hex (legacy) or owner.esm:object-id (new).
See https://tes5edit.github.io/fopdoc/FalloutNV/Records.html and Model subrecords.
"""
import re, struct
from ftt.records.record_schema import typed_properties, reference_identity, text_properties
from core import fields
import ftt.records.record_lists as lists

# Only explicitly understood fields can be moved into different master slots.
TEXT={'EDID','FULL','MODL','ICON','MICO'}
SIZES={'OBND':12,'MODD':1}
SAFE={
 'NOTE':{'DATA':1}, 'TERM':{'DNAM':4,'ANAM':1}, 'ACTI':{}, 'MESG':{'DNAM':4,'TNAM':4}, 'GMST':{}, 'PROJ':{'VNAM':4}, 'EXPL':{}, 'REPU':{'DATA':4},
 'FLST':{}, 'RCCT':{'DATA':1}, 'CONT':{'DATA':5}, 'LVLI':{'LVLD':1,'LVLF':1},
 'GLOB':{'FNAM':1,'FLTV':4},
 'PACK':{'PKDT':12,'PSDT':8,'IDLF':1,'IDLC':4,'IDLT':4,'PKPT':2,'PKE2':4,'PKFD':4},'CSTY':{'CSTD':92,'CSAD':84,'CSSD':64},
 'STAT':{'BRUS':1},
 'LGTM':{'DATA':40},'ECZN':{},'ASPC':{'WNAM':4,'ANAM':4,'INAM':4},'CLMT':{'TNAM':6},'WTHR':{'DATA':15,'NAM0':240,'PNAM':96,'FNAM':24,'ONAM':4},'WATR':{'ANAM':1,'FNAM':1,'DATA':2,'DNAM':196},'SOUN':{'RNAM':1,'SNDD':36,'SNDX':12,'ANAM':10,'GNAM':2,'HNAM':4},'MUSC':{'ANAM':4},'REGN':{'RCLR':4,'RDMD':4},
 'MISC':{'DATA':8},'KEYM':{'DATA':8},
 'WEAP':{'DATA':15},
 'ARMO':{'DATA':12,'BMDT':8,'DNAM':12},
 'AMMO':{'DATA':13},'AMEF':{'DATA':12},'IMOD':{'DATA':8},'ALCH':{'DATA':4,'EFIT':20},'SPEL':{'SPIT':16,'EFIT':20},'ENCH':{'ENIT':16,'EFIT':20},'PERK':{'PRKE':3,'PRKF':0},'MGEF':{},
 'NPC_':{'ACBS':24,'DATA':11,'NAM6':4,'NAM7':4,'DNAM':28,'AIDT':20},
 'CREA':{'ACBS':24,'DATA':17,'AIDT':20,'RNAM':1,'TNAM':4,'BNAM':4,'WNAM':4},
 'FACT':{'DATA':4,'CNAM':4,'RNAM':4},'CLAS':{'DATA':28,'ATTR':7},'RACE':{'DATA':36,'CNAM':2,'PNAM':4,'UNAM':4},'LVLN':{'LVLD':1,'LVLF':1},'LVLC':{'LVLD':1,'LVLF':1},
}
EXTRA_REFS={t:{'RNAM':('SOUN',)} for t in ('STAT','MISC','KEYM')}
EXTRA_REFS['KEYM'].update({'YNAM':('SOUN',),'ZNAM':('SOUN',)})

def offsets(rec,tag,b):
    """Return known reference offsets/types, or None when the field is opaque."""
    narrative_refs={
        'QUST':{'SCRI':('SCPT',),'NAM0':('QUST',)},
        'DIAL':{'QSTI':('QUST',),'QSTR':('QUST',)},
        'INFO':{'QSTI':('QUST',),'TPIC':('DIAL',),'PNAM':('INFO',),'NAME':('DIAL',),'TCLT':('DIAL',),'TCLF':('DIAL',),'TCFU':('INFO',),'ANAM':('NPC_','CREA'),'KNAM':('AVIF','PERK')},
    }
    if tag in narrative_refs.get(rec.typ,{}) and len(b)==4:return [(0,narrative_refs[rec.typ][tag])]
    from object_schema import reference_layout as object_layout
    obj=object_layout(rec,tag,b)
    if obj is not None:return obj
    if tag=='CTDA' and rec.typ in ('ALCH','RCPE','SPEL','ENCH','PERK','PACK','TERM','MESG','QUST','INFO'):
        from ftt.records.record_conditions import offsets as condition_offsets
        return condition_offsets(b)
    if rec.typ=='PACK' and tag in ('PLDT','PLD2','PTDT','PTD2'):
        from ftt.actors.behavior_schema import reference_layout
        return reference_layout(tag,b)
    from environment_schema import reference_layout as environment_layout
    env=environment_layout(rec.typ,tag,b)
    if env is not None:return env
    for spec in lists.all_specs(rec.typ):
        if spec.env_mode:continue
        if spec.condition:continue
        if tag==spec.tag and len(b)==spec.size:return [(spec.offset,spec.types)]
    if rec.typ=='MGEF' and tag=='ESCE' and len(b)==4:return [(0,('MGEF',))]
    if rec.typ=='MGEF' and tag=='DATA' and len(b)==72:
        return [(8,()),(24,('LIGH',)),(32,('EFSH',)),(36,('EFSH',))]+[(n,('SOUN',)) for n in (40,44,48,52)]
    compound={('RACE','VTCK',8):[(0,('VTYP',)),(4,('VTYP',))],('RACE','DNAM',8):[(0,('HAIR',)),(4,('HAIR',))],('WEAP','DNAM',204):[(36,('PROJ',))],('WEAP','CRDT',16):[(12,('SPEL',))],('WEAP','VATS',20):[(0,('SPEL',))],('AMMO','DAT2',20):[(4,('PROJ',)),(12,('AMMO','MISC'))],('ALCH','ENIT',20):[(8,('SPEL',)),(16,('SOUN',))]}
    if (rec.typ,tag,len(b)) in compound:return compound[(rec.typ,tag,len(b))]
    if rec.typ=='RCPE':
        if tag=='RCQY' and len(b)==4:return []
        if tag=='DATA' and len(b)==16:return [(8,('RCCT',)),(12,('RCCT',))]
    if rec.typ not in SAFE:return None
    if (tag in TEXT or tag in text_properties(rec) or (rec.typ in ('TERM','MESG') and tag in ('ITXT','RNAM'))) and b.endswith(b'\0') and b'\0' not in b[:-1]:return []
    sizes={**SIZES,**SAFE[rec.typ]}
    if tag in sizes and len(b)==sizes[tag]:return []
    # Texture hashes are opaque; intentionally pin rather than assume no references.
    if tag=='MODS' and rec.typ in ('STAT','MISC','KEYM','WEAP','NPC_','CREA'):
        if len(b)<4:return None
        n=struct.unpack_from('<I',b)[0];i=4;out=[]
        for _ in range(n):
            if i+4>len(b):return None
            size=struct.unpack_from('<I',b,i)[0];i+=4+size
            if i+8>len(b):return None
            out.append((i,('TXST',)));i+=8
        return out if i==len(b) else None
    types=EXTRA_REFS.get(rec.typ,{}).get(tag)
    if types and len(b)==4:return [(0,types)]
    return None

def layout(rec,parts):
    specs=list(p for p in typed_properties(rec).values() if p.types)
    result=[]
    perk_type=None
    for tag,b in parts:
        if rec.typ=='PERK' and tag=='PRKE':perk_type=b[0] if len(b)==3 else -1
        if rec.typ=='PERK' and tag=='DATA':
            result.append([] if perk_type is None and len(b)==5 else [(0,('SPEL',))] if perk_type==1 and len(b)==4 else [(0,('QUST',))] if perk_type==0 and len(b)==8 else None);continue
        known=offsets(rec,tag,b);props=[(p.offset,p.types) for p in specs if p.tag==tag and len(b)==p.size]
        # Explicit whole-subrecord scalar references or fully documented compound layouts.
        result.append(sorted(dict((known or [])+props).items()) if props and (known is not None or (len(b)==4 and props[0][0]==0)) else known)
    return result

def plan(index,resolved):
    locals=lists.local_targets(index,[e for e,*_ in resolved]);needed={'falloutnv.esm'};pinned=('falloutnv.esm',);details=[]
    for e,typ,parts,flags,ver,row in resolved:
        if row is None:details.append(None);continue
        rec=index.read(row);ctx=index.sources[row.source].context;needed.update(ctx)
        maps=layout(rec,parts);opaque=sorted({tag for (tag,b),m in zip(parts,maps) if m is None or (typ,tag) in {('WEAP','DNAM'),('ARMO','DNAM')}})
        if opaque:
            short,long=sorted((pinned,ctx),key=len)
            if long[:len(short)]!=short:
                raise ValueError('Incompatible master tables: '+(row.edid or row.typ)+' contains opaque fields ('+', '.join(opaque)+'). Export separately; these fields cannot safely be remapped.')
            pinned=long
        specs=typed_properties(rec);external={}
        for k,v in e['changes'].items():
            p=specs.get(k)
            if p and p.types:
                target=reference_identity(index,row.source,p,v,locals)
                if target and target[0]!='@project':needed.add(target[0])
                external.setdefault(p.tag,{})[p.offset]=target
        for collection in lists.targets(index,row,rec,e['changes'],locals):
            needed.update(i[0] for i in lists.collection_identities(collection) if i[0]!='@project')
        details.append((ctx,maps,external))
    # Include transitive masters; index order is already dependency-first.
    for n in reversed(index.sources):
        if n in needed:needed.update(index.sources[n].context)
    context=pinned+tuple(n for n in index.sources if n in needed and n not in pinned)
    if len(context)>253:raise ValueError('Too many masters (maximum 253).')
    for i,n in enumerate(context):
        if any(d not in context[:i] for d in index.sources[n].context[:-1]):raise ValueError('Inconsistent dependency order: '+n)
    return context,details

def encode(identity,slots):
    return 0 if identity is None else (slots[identity[0]]<<24)|identity[1]

def relocate(index,parts,detail,context):
    if detail is None:return parts
    old,maps,external=detail;slots={n:i for i,n in enumerate(context)};slots['@project']=len(context);out=[]
    for (tag,b),m in zip(parts,maps):
        changes=external.get(tag,{})
        if m is None:
            if changes:raise ValueError('Unsupported reference layout: '+tag)
            out.append((tag,b));continue
        buf=bytearray(b)
        for off,types in m:
            if off in changes:
                struct.pack_into('<I',buf,off,encode(changes[off],slots));continue
            n=struct.unpack_from('<I',b,off)[0]
            if not n:continue
            slot=n>>24
            if slot>=len(old):raise ValueError(f'Invalid original reference {tag}: {n:08X}')
            if context[:len(old)]==old:continue
            ident=(old[slot],n&0xffffff);r=index.winners.get(ident)
            if not r or (types and r.typ not in types):raise ValueError(f'Unresolved original reference {tag}: {n:08X}')
            struct.pack_into('<I',buf,off,encode(ident,slots))
        out.append((tag,bytes(buf)))
    return out
