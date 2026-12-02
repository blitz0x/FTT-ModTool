"""NPC-native geometry and texture coefficient edits. Preserve opaque record fields."""
import hashlib, math, struct
from ftt.characters.facegen_preview import coefficients, morph_for

TAGS={'FGGS':50,'FGGA':30}
ALL_TAGS={**TAGS,'FGTS':50}

def baseline(parts):
    data=coefficients(parts)
    return {k:data[k] for k in TAGS}

def color_baseline(parts):
    rows=[b for k,b in parts if k=='FGTS']
    if len(rows)!=1 or len(rows[0])!=200:raise ValueError('NPC has no supported FGTS texture coefficients')
    values=struct.unpack('<50f',rows[0])
    if any(not math.isfinite(x) or abs(x)>100 for x in values):raise ValueError('FGTS: invalid coefficient')
    return {'FGTS':values}

def fingerprint(parts,modes=None):
    # Preserve the fingerprint format used by existing geometry-only projects.
    tags=set(TAGS)
    if modes and 'FGTS' in modes:
        color_baseline(parts)
        tags.add('FGTS')
    baseline(parts)
    return hashlib.sha256(b''.join(k.encode()+b for k,b in parts if k in tags)).hexdigest()

def validate_draft(d):
    if d is None:return
    if not isinstance(d,dict) or set(d)!={'base','modes'} or not isinstance(d['base'],str) or len(d['base'])!=64 or any(x not in '0123456789abcdef' for x in d['base']):raise ValueError('Invalid FaceGen source fingerprint')
    modes=d['modes']
    if not isinstance(modes,dict) or not modes or not set(modes)<=set(ALL_TAGS):raise ValueError('Invalid native FaceGen draft')
    for tag,values in modes.items():
        if not isinstance(values,list) or len(values)!=ALL_TAGS[tag] or any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>100 for v in values):raise ValueError('Invalid FaceGen mode values')

def changed(c):return bool(getattr(c,'native_facegen',None))
def geometry_changed(c):return bool(changed(c) and set(c.native_facegen['modes'])&set(TAGS))

def set_values(c,values):
    if c.templated:raise ValueError('Inherited NPC appearance is not editable')
    if set(values) not in (set(TAGS),{'FGTS'},set(ALL_TAGS)):raise ValueError('Missing native geometry or texture modes')
    original=baseline(c.parts)
    if 'FGTS' in values:original.update(color_baseline(c.parts))
    result={}
    if changed(c):
        old=c.native_facegen;validate_draft(old)
        if old['base']!=fingerprint(c.parts,old['modes']):raise ValueError('Native FaceGen source changed')
        result={k:list(v) for k,v in old['modes'].items() if k not in values}
    for tag,seq in values.items():
        n=ALL_TAGS[tag];v=list(seq);validate_draft({'base':'0'*64,'modes':{tag:v}})
        v=list(struct.unpack('<'+str(n)+'f',struct.pack('<'+str(n)+'f',*v)))
        if tuple(v)!=original[tag]:result[tag]=v
    c.native_facegen={'base':fingerprint(c.parts,result),'modes':result} if result else None

def restore(c,d):
    validate_draft(d)
    if d is None:c.native_facegen=None;return
    if c.templated or d['base']!=fingerprint(c.parts,d['modes']):raise ValueError('Native FaceGen source changed; saved modes cannot safely be restored')
    vals={**baseline(c.parts),**d['modes']}
    c.native_facegen=None
    set_values(c,vals)

def effective(c,working=True):
    coeff=coefficients(c.parts)
    if working and changed(c):
        d=c.native_facegen;validate_draft(d)
        if d['base']!=fingerprint(c.parts,d['modes']):raise ValueError('Native FaceGen source changed')
        coeff.update({k:tuple(v) for k,v in d['modes'].items()})
    return coeff

def verify_geometry(c):
    """Only geometry changes require a matched head and morph basis."""
    from meshes import parse_nif
    from ftt.characters.body_studio import FACE_SLIDERS
    from sculpt import active
    if any(c.shape_values.get(k,0) for k in FACE_SLIDERS) or active(c,'Face') or any(r.label.split(' mesh')[0] in ('Head','Ears','Mouth','Lower teeth','Upper teeth','Tongue','Left eye','Right eye') for r in list(c.private_meshes)+list(c.shared_meshes)):
        raise ValueError('Native FaceGen and custom face mesh/sculpt changes cannot be exported together yet. Reset face mesh edits or native modes; body edits are supported.')
    head=next((r for r in c.original_resources if r.kind=='model' and r.label.startswith('Head mesh')),None)
    if not head:raise ValueError('No resolved race head for native FaceGen')
    morph=morph_for(c.library,head.path,effective(c))
    parse_nif(c.library.read_asset(head.path),character_preview=True,bind_candidates=False,vertex_morph=morph)
    if not morph.mapped:raise ValueError('No compatible head vertices')
    return morph.mapped

def apply_fields(c,npc):
    if not changed(c):return
    d=c.native_facegen;validate_draft(d)
    if c.templated or fingerprint(npc,d['modes'])!=d['base']:raise ValueError('Native FaceGen source changed; reload NPC before export')
    if geometry_changed(c):verify_geometry(c)
    for i,(tag,raw) in enumerate(npc):
        if tag not in d['modes']:continue
        data=bytearray(raw)
        for j,(a,b) in enumerate(zip(struct.unpack('<'+str(ALL_TAGS[tag])+'f',raw),d['modes'][tag])):
            if a!=b:struct.pack_into('<f',data,j*4,b)
        npc[i]=(tag,bytes(data))
