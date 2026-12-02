"""Private race resource variants. Preserve source FormID slots; refuse incompatible layouts.
Reference: https://tes5edit.github.io/fopdoc/FalloutNV/Records/RACE.html
Changing RNAM is not behavior-neutral (race-based conditions, FaceGen).
"""
import struct
from core import fields, z, P, record, COMP


def race_slots(data, female):
    """Yield (field index, section, part, tag, data) for selected sex only."""
    section=''; sex=None; part=-1
    for i,(tag,b) in enumerate(data):
        if tag in ('NAM0','NAM1'):section='head' if tag=='NAM0' else 'body';sex=None;part=-1
        elif tag in ('MNAM','FNAM'):sex=tag=='FNAM';part=-1
        elif tag=='INDX':part=struct.unpack('<I',b)[0] if len(b)==4 else -1
        elif tag in ('HNAM','ENAM','FGGS','FGGA','FGTS'):section=''
        elif section and sex==female and 0<=part<(8 if section=='head' else 4) and tag in ('MODL','ICON','MICO'):
            yield i,section,part,tag,b


def private_allowed(character,r):
    return (r in character.resources and r.row==character.race and r.kind=='texture'
            and r.slot is not None and not character.templated and r.tag=='ICON')


def copy_companions(library,old,rel,assets):
    for suffix in ('_n','_s','_g','_sk'):
        try:assets['textures/'+rel[:-4]+suffix+'.dds']=library.read_asset(old[:-4]+suffix+'.dds')
        except (OSError,ValueError):pass


def build_race(character,context,form,assets,refs):
    from ftt.characters.character_workshop import path_for
    race=character.race;idx=character.index
    if not race or idx.winners.get(race.identity)!=race:raise ValueError('Race winner changed')
    source_ctx=idx.sources[race.source].context
    if tuple(context[:len(source_ctx)])!=tuple(source_ctx):raise ValueError('Private race export requires matching source master slots; this race cannot be cloned safely')
    rec=idx.read(race);parts=list(fields(rec.data()));slots={i:(tag,b) for i,section,part,tag,b in race_slots(parts,character.female)}
    if sum(k=='EDID' for k,b in parts)!=1:raise ValueError('Invalid race Editor ID')
    # Explicit whitelist: unknown fields might carry FormIDs or unsupported behavior.
    allowed={'EDID','FULL','DESC','XNAM','DATA','ONAM','YNAM','NAM2','VTCK','DNAM','CNAM','PNAM','UNAM','ATTR','NAM0','NAM1','MNAM','FNAM','INDX','MODL','MODB','MODT','MODS','MODD','ICON','MICO','HNAM','ENAM','FGGS','FGGA','FGTS','SNAM'}
    unknown=sorted({f'{k} ({len(b)} bytes)' for k,b in parts if k not in allowed})
    if unknown:raise ValueError(f'Unsupported race fields in {race.edid or race.identity}: '+', '.join(unknown)+'; private race export blocked')
    # Model data fields documented by the FNV schema. Master slots are
    # unchanged (verified above), so valid alternate texture references can
    # be copied intact without relocation.
    for k,b in parts:
        if k=='MODD' and len(b)!=1:raise ValueError(f'Invalid race MODD ({len(b)} bytes)')
        if k=='MODS':
            if len(b)<4:raise ValueError('Invalid race MODS header')
            count=struct.unpack_from('<I',b)[0];off=4
            if count>(len(b)-4)//12:raise ValueError('Invalid race MODS count')
            for _ in range(count):
                if off+4>len(b):raise ValueError('Truncated race MODS name length')
                size=struct.unpack_from('<I',b,off)[0];off+=4+size
                if off+8>len(b):raise ValueError('Truncated race MODS entry')
                ref=struct.unpack_from('<I',b,off)[0]
                if ref and ref>>24>=len(source_ctx):raise ValueError('Invalid race MODS texture FormID')
                off+=8
            if off!=len(b):raise ValueError('Unexpected trailing race MODS data')
    for r,raw in character.private_replacements.items():
        if not private_allowed(character,r) or r.slot not in slots or slots[r.slot][0]!=r.tag or path_for(slots[r.slot][1],r.kind)!=r.path:raise ValueError('Race texture slot changed')
        rel=f'characters/nvfmt_variants/{character.token}/skin_{r.slot}.dds'
        assets['textures/'+rel]=raw;copy_companions(character.library,r.path,rel,assets)
        parts[r.slot]=(r.tag,z(rel.replace('/','\\')))
    meshes=dict(character.private_meshes)
    texture_only=getattr(character,'texture_only',False)
    if texture_only:
        head=next((r for r in character.original_resources if r.kind=='model' and r.label.startswith('Head mesh') and body_mesh_allowed(character,r)),None)
        if not head:raise ValueError('Custom texture mode requires a resolved race head mesh')
        if head not in meshes:meshes[head]=(character.library.read_asset(head.path),None)
    for r,(raw,mesh) in meshes.items():
        if not body_mesh_allowed(character,r) or r.slot not in slots or slots[r.slot][0]!='MODL' or path_for(slots[r.slot][1],'model')!=r.path:raise ValueError('Race mesh slot changed')
        rel=f'characters/nvfmt_variants/{character.token}/body_{r.slot}.nif';assets['meshes/'+rel]=raw;parts[r.slot]=('MODL',z(rel.replace('/','\\')))
        # Existing morph sidecars may be looked up by model basename. Preserve
        # them when present; no FaceGen coefficient or topology conversion.
        for suffix in ('.tri','.egm','.egt'):
            try:sidecar=character.library.read_asset(r.path[:-4]+suffix)
            except (OSError,ValueError) as exc:
                if texture_only and r==head and suffix=='.egt' and not str(exc).startswith('Asset not found:'):raise
                continue
            if texture_only and r==head and suffix=='.egt':
                from ftt.characters.facegen_color import neutral_egt
                sidecar=neutral_egt(sidecar)
            assets['meshes/'+rel[:-4]+suffix]=sidecar
    if texture_only:
        # Race texture statistics also contribute to native coloration. Only
        # the selected sex in the private clone is affected.
        sex=None
        for i,(tag,b) in enumerate(parts):
            if tag in ('MNAM','FNAM'):sex=tag=='FNAM'
            elif tag=='FGTS' and sex==character.female:
                if len(b)!=200:raise ValueError('Unsupported race FaceGen texture coefficients')
                parts[i]=(tag,bytes(200))
    for i,(tag,b) in enumerate(parts):
        if tag=='EDID':parts[i]=(tag,z('NVFMT_'+character.token+'_Race'))
        # Keep the variant out of the character creator, preserve every other flag.
        elif tag=='DATA':
            if len(b)!=36:raise ValueError('Unsupported race DATA size')
            parts[i]=(tag,b[:32]+P('<I',struct.unpack_from('<I',b,32)[0]&~1))
        elif tag in ('HNAM','ENAM') and tag in refs:
            if len(b)%4:raise ValueError('Invalid race hair/eye list')
            if P('<I',refs[tag]) not in [b[j:j+4] for j in range(0,len(b),4)]:parts[i]=(tag,b+P('<I',refs[tag]))
    return record('RACE',form,parts,rec.flags&~COMP,rec.version)


def body_mesh_allowed(character,r):
    return (r in character.resources and r.row==character.race and r.kind=='model'
            and r.slot is not None and r.tag=='MODL' and not character.templated
            and r.label.split(' mesh')[0] in ('Upper body','Left hand','Right hand','Head','Ears','Mouth','Lower teeth','Upper teeth','Tongue','Left eye','Right eye'))


def nif_block_types(raw):
    from meshes import Reader
    end=raw.find(b'\n',0,128)
    if end<0 or not raw.startswith(b'Gamebryo File Format'):raise ValueError('Expected a New Vegas NIF')
    r=Reader(raw);r.skip(end+1);version,endian,user,num,bs=r.get('IBIII')
    if (version,endian,user,bs)!=(0x14020007,1,11,34) or num>50000:raise ValueError('Only Fallout 3/New Vegas stream 34 NIFs are supported')
    for _ in range(3):r.skip(r.get('B'))
    types=[r.string().decode('ascii') for _ in range(r.get('H'))]
    return [types[r.get('H')&0x7fff] for _ in range(num)]


def load_edited_body(character,r,raw):
    from meshes import MAX_BYTES,parse_nif
    from collections import Counter
    if not body_mesh_allowed(character,r) or len(raw)>MAX_BYTES:raise ValueError('Choose a supported race head or body mesh')
    original=character.library.read_asset(r.path)
    old=Counter(t for t in nif_block_types(original) if 'Skin' in t);new=Counter(t for t in nif_block_types(raw) if 'Skin' in t)
    if old and old!=new:raise ValueError('Skin block counts changed; use a compatible skinned NIF with the original skin structure')
    mesh=parse_nif(raw)
    # Only existing dependencies are supported. No silent packaging of missing textures.
    from asset_workshop import ModelCopy
    from meshes import normalize
    try:slots=list(ModelCopy(raw).slots())
    except ValueError as e:
        if 'no supported shader texture sets' not in str(e):raise
        slots=[]
    paths={p for _,_,p in mesh.parts if p}
    for _,p in slots:
        if p.lower().endswith('.dds'):
            p=normalize(p);paths.add(p if p.startswith('textures/') else 'textures/'+p)
    for p in paths:
        b=character.library.read_asset(p)
        if p in {x[2] for x in mesh.parts}:mesh.textures[p]=b
    return mesh
