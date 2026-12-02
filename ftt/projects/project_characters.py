"""Persistent project-wide character drafts and conservative combined ESP export."""
import base64, math, re, struct, hashlib
from copy import copy
from hitch_monitor import timed
from core import walk, fields, record, node_count, P, string
from meshes import normalize
from sculpt import active,validate as validate_sculpt
from ftt.characters.outfit_correction import validated as validate_outfits,corrections


def key(c):return getattr(c,'project_identity',None) or f'{c.row.owner}:{c.row.object_id:06X}'
def enc(b):return base64.b64encode(b).decode('ascii')
def dec(s):return base64.b64decode(s,validate=True)
def signature(r):return [r.label,r.path,r.row.source,r.row.id,r.slot,r.tag]

# Editor-only layer archive, tied to the exact DDS and resolved head resource.
# No NumPy dependency when loading or validating an ordinary project.
MAX_PAINT_ARCHIVE=768*1024*1024

def paint_entry(resource,dds,archive):
    if not archive or len(archive)>MAX_PAINT_ARCHIVE:raise ValueError('Editable paint archive exceeds project storage limit.')
    return {'resource':signature(resource),'dds_sha256':hashlib.sha256(dds).hexdigest(),'archive':enc(archive)}

def validate_paint(entry):
    if entry is None:return
    if not isinstance(entry,dict) or set(entry)!={'resource','dds_sha256','archive'}:raise ValueError('Invalid face painting draft')
    sig=entry['resource'];digest=entry['dds_sha256'];data=entry['archive']
    if not isinstance(sig,list) or len(sig)!=6 or not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest) or not isinstance(data,str) or not 0<len(data)<=4*((MAX_PAINT_ARCHIVE+2)//3):raise ValueError('Invalid face painting draft')

def paint_archive(c,resource,dds):
    entry=getattr(c,'face_paint_layers',None)
    if entry is None:return None
    validate_paint(entry)
    if entry['resource']!=signature(resource) or entry['dds_sha256']!=hashlib.sha256(dds).hexdigest():raise ValueError('Saved painting layers belong to an earlier head texture. They cannot be applied to this changed texture automatically.')
    return dec(entry['archive'])

def draft(c):
    rows=[]
    for kind,items in [('individual',c.replacements),('private',c.private_replacements),('private_mesh',c.private_meshes),('shared_mesh',c.shared_meshes)]:
        for r,b in items.items():rows.append([kind,signature(r),enc(b[0] if kind.endswith('_mesh') else b)])
    for path,b in c.shared_replacements.items():rows.append(['shared',path,enc(b)])
    from ftt.characters.body_studio import preset,shape_settings
    shape=preset(c.shape_values,*shape_settings(c))
    from ftt.characters.hair_studio import saved as saved_hair
    return {'individual_body':getattr(c,'individual_body',False),'remove_eyebrows':getattr(c,'remove_eyebrows',False),'texture_only':getattr(c,'texture_only',False),'face_paint_layers':getattr(c,'face_paint_layers',None),'outfit_corrections':validate_outfits(corrections(c)),'native_facegen':getattr(c,'native_facegen',None),'hair':saved_hair(c),'sculpt':validate_sculpt(getattr(c,'sculpt_strokes',[])),'regions':shape['regions'],'masks':shape['masks'],'name':getattr(c,'project_name',None) or c.row.name or c.row.edid,'source':c.row.source,'token':c.token,'rows':rows,'sliders':{k:float(v) for k,v in c.shape_values.items() if v}}

def retired_model(d):
    """Recognize legacy experimental entries without loading their geometry."""
    return isinstance(d,dict) and 'full_body' in d


def active_drafts(world):
    return {k:d for k,d in world.project_characters.items() if not retired_model(d)}


def restore(c,d):
    # Old experimental drafts are inert. Keep their bytes in the saved project
    # until the user explicitly replaces or removes that appearance.
    if retired_model(d):return
    from ftt.characters.body_studio import SLIDERS,FACE_SLIDERS,SHAPE_LIMIT
    if getattr(c,'project_identity',None) and d.get('project_design')!=c.project_design:raise ValueError('Saved project NPC appearance does not match its current starting appearance or clothing.')
    if d['source']!=c.row.source:raise ValueError('NPC source changed; reload the original source before editing saved character')
    from ftt.characters.hair_studio import restore as restore_hair
    restore_hair(c,d.get('hair'))
    from ftt.characters.native_facegen import restore as restore_native
    restore_native(c,d.get('native_facegen'))
    c.remove_eyebrows=d.get('remove_eyebrows',False)
    if type(c.remove_eyebrows) is not bool:raise ValueError('Invalid eyebrow removal setting')
    c.texture_only=d.get('texture_only',False)
    if type(c.texture_only) is not bool:raise ValueError('Invalid custom texture mode')
    c.token=d['token'];lookup={tuple(signature(r)):r for r in c.resources}
    for kind,sig,data in d['rows']:
        raw=dec(data)
        if kind=='shared':
            r=next((r for r in c.resources if r.path==sig and c.shared_allowed(r)),None)
            if r is None:raise ValueError('Saved shared texture is no longer resolved')
            c.replace_shared(r,raw);continue
        r=lookup.get(tuple(sig))
        if r is None:raise ValueError('Saved character resource changed: '+str(sig))
        if kind=='individual':c.replace(r,raw)
        elif kind=='private':c.replace_private(r,raw)
        elif kind in ('private_mesh','shared_mesh'):c.replace_mesh(r,raw,kind=='shared_mesh')
        else:raise ValueError('Unknown character resource type')
    validate_paint(d.get('face_paint_layers'));c.face_paint_layers=d.get('face_paint_layers')
    for k,v in d['sliders'].items():
        if k not in SLIDERS|FACE_SLIDERS or not isinstance(v,(float,int)) or not math.isfinite(v) or abs(v)>SHAPE_LIMIT:raise ValueError('Invalid saved slider')
    from ftt.characters.body_studio import validated_regions,validated_masks
    c.individual_body=d.get('individual_body',any(d['sliders'].get(k,0) for k in SLIDERS) or any(s[0]=='Body' and s[1] not in ('Mask','Unmask') for s in d.get('sculpt',[])))
    if type(c.individual_body) is not bool:raise ValueError('Invalid individual body setting')
    c.shape_regions=validated_regions(d.get('regions',{}));c.shape_masks=validated_masks(d.get('masks',[]))
    c.outfit_corrections=validate_outfits(d.get('outfit_corrections',{}));c.shape_values=dict(d['sliders']);c.sculpt_strokes=validate_sculpt(d.get('sculpt',[]))

@timed("Character asset bake and encoding")
def capture(c):
    from ftt.characters.outfit_fit import isolated
    c.individual_body=isolated(c)
    d=draft(c);
    if getattr(c,'project_identity',None):d['project_design']=c.project_design
    d['bundle']=None;d['error']='';assets={}
    if getattr(c,'project_identity',None):d['clone_bundle_version']=2
    from ftt.characters.hair_studio import changed
    try:
        from ftt.characters.native_facegen import changed as native_changed
        if c.individual_body or changed(c) or native_changed(c) or c.texture_only or c.remove_eyebrows or c.replacements or c.private_replacements or c.private_meshes or any(c.shape_values.values()) or active(c) or corrections(c):
            _,blob,assets=c.build('NVFMT_Character_'+c.token);d['bundle']=enc(blob);d['sources']={n:list(c.index.sources[n].stamp) for k,b in fields(next(walk(blob)).data()) if k=='MAST' for n in [string(b).lower()]}
        for path,raw in list(c.shared_replacements.items())+[(r.path,b) for r,(b,_) in c.shared_meshes.items()]:
            if path in assets and assets[path]!=raw:raise ValueError('Conflicting shared resource: '+path)
            assets[path]=raw
    except Exception as exc:d['error']=str(exc);d['bundle']=None;assets={}
    d['assets']={p:enc(b) for p,b in assets.items()};return d

def validate(w):
    entries=w.project_characters
    if not isinstance(entries,dict) or len(entries)>128:raise ValueError('Invalid project character collection (maximum 128)')
    from ftt.projects.project_npc_characters import is_project,verify
    from original_npcs import override,source_key
    from narrative import state
    for nkey,n in state(w)['npcs'].items():
        if override(n) and source_key(n) in entries:raise ValueError('Original NPC appearance must be saved through its roster entry; duplicate direct draft found.')
    for k,d in entries.items():
        if not isinstance(k,str) or not (is_project(k) or re.fullmatch(r'[^:/\\]+\.[eE][sS][mpMP]:[0-9A-F]{6}',k)) or not isinstance(d,dict) or not re.fullmatch(r'[a-f0-9]{12}',d.get('token','')):raise ValueError('Invalid project character identity')
        if is_project(k):verify(w,k,d)
        if not isinstance(d.get('rows'),list) or not isinstance(d.get('sliders'),dict) or not isinstance(d.get('assets'),dict):raise ValueError('Invalid character draft')
        from ftt.characters.body_studio import preset
        preset(d['sliders'],d.get('regions',{}),d.get('masks',[]));validate_sculpt(d.get('sculpt',[]));validate_outfits(d.get('outfit_corrections',{}))
        from ftt.characters.native_facegen import validate_draft
        if type(d.get('individual_body',False)) is not bool:raise ValueError('Invalid individual body setting')
        if type(d.get('remove_eyebrows',False)) is not bool:raise ValueError('Invalid eyebrow removal setting')
        if type(d.get('texture_only',False)) is not bool:raise ValueError('Invalid custom texture mode')
        validate_draft(d.get('native_facegen'));validate_paint(d.get('face_paint_layers'))
        hair=d.get('hair')
        if hair is not None:
            if not isinstance(hair,dict) or set(hair)!={'style','color'}:raise ValueError('Invalid hair draft')
            style=hair['style'];color=hair['color']
            if style is not None and (not isinstance(style,list) or len(style)!=2 or not isinstance(style[0],str) or type(style[1])!=int or not 0<style[1]<=0xffffff):raise ValueError('Invalid hairstyle identity')
            if color is not None and (not isinstance(color,list) or len(color)!=3 or any(type(v)!=int or not 0<=v<=255 for v in color)):raise ValueError('Invalid hair color')
        for path,data in d['assets'].items():
            if normalize(path)!=path or not path.startswith(('textures/','meshes/')) or not path.endswith(('.dds','.nif','.tri','.egm','.egt')) or not isinstance(data,str):raise ValueError('Invalid character asset path')

def overlay_clone_appearance(original,appearance,armor_map):
    """Keep the independent NPC as authority; transfer only appearance fields.

    Armor replacements are keyed by original FormID, not inventory position.
    This also preserves current DLC inventory, quantities and ownership data.
    """
    order=('RNAM','SPLO','EITM','EAMT','SCRI','CNTO','COED','AIDT','PKID','CNAM','DATA','DNAM','PNAM','HNAM','LNAM','ENAM','HCLR','ZNAM','NAM4','FGGS','FGGA','FGTS','NAM5','NAM6','NAM7')
    visual=('RNAM','PNAM','HNAM','LNAM','ENAM','HCLR','FGGS','FGGA','FGTS')
    parts=list(original)
    for tag in visual:
        values=[(k,b) for k,b in appearance if k==tag]
        indices=[i for i,(k,b) in enumerate(parts) if k==tag]
        if indices:pos=indices[0]
        else:
            successors=set(order[order.index(tag)+1:])
            pos=next((i for i,(k,b) in enumerate(parts) if k in successors),len(parts))
        parts=[(k,b) for k,b in parts if k!=tag];parts[pos:pos]=values
    used=set();out=[]
    for k,b in parts:
        if k=='CNTO' and len(b)==8:
            n=struct.unpack_from('<I',b)[0]
            if n in armor_map:
                used.add(n);b=P('<I',armor_map[n])+b[4:]
        out.append((k,b))
    if used!=set(armor_map):raise ValueError('Fitted armor no longer matches current NPC inventory; reopen Character Workshop and save again.')
    return out


def clone_armor_map(original,armors,context,remap,token):
    from ftt.characters.outfit_fit import local_id_for
    expected={r.id&0xffffff:r for r in armors}
    result={}
    for tag,b in original:
        if tag!='CNTO' or len(b)!=8:continue
        n=struct.unpack_from('<I',b)[0];slot=n>>24
        if slot>=len(context):continue
        local=local_id_for(context[slot],n&0xffffff)
        r=expected.get(local)
        if r is None:continue
        if string(r.fields().get('EDID',b''))!=f'NVFMT_{token}_Outfit_{local:06X}':raise ValueError('Invalid fitted armor identity')
        if remap[r.id] in result.values() and n not in result:raise ValueError('Ambiguous fitted armor source')
        result[n]=remap[r.id]
    if set(result.values())!={remap[r.id] for r in armors}:raise ValueError('Fitted outfit source is absent from current NPC inventory; re-save its appearance.')
    return result

def merge_into(blob,w,m=None):
    """Opaque master references must retain their source indices. Relocate only new
    HAIR/EYES/RACE/ARMO IDs and their known appearance references into free project IDs."""
    from multiworld_export import parse,merge,encode,Group,take_record
    from ftt.projects.project_npc_characters import is_project,verify
    from records import ORDER
    validate(w);nodes=parse(blob);head=next(walk(blob));ctx=tuple(string(b).lower() for k,b in fields(head.data()) if k=='MAST');slot=len(ctx);used={r.id for r in walk(blob)};assets={};nextid=0xF00000
    for identity,d in sorted(active_drafts(w).items()):
        if d.get('error'):raise ValueError(f"{d['name']}: saved draft is not exportable: {d['error']}")
        for path,data in d['assets'].items():
            raw=dec(data)
            if path in assets and assets[path]!=raw:raise ValueError('Conflicting shared character resource: '+path)
            assets[path]=raw
        if not d.get('bundle'):continue
        if m is not None:
            from pathlib import Path
            paths={Path(p).name.casefold():Path(p) for p in list(getattr(m,'sources',{0:m.path}).values())+[p for p,_ in getattr(m,'location_sources',[])]}
            for n,stamp in d.get('sources',{}).items():
                p=paths.get(n)
                if not p or not p.is_file() or [p.stat().st_mtime_ns,p.stat().st_size]!=stamp:raise ValueError(f"{d['name']}: source {n} changed or is missing. Reload Game Assets and re-save the character.")
        src=dec(d['bundle']);recs=list(walk(src))
        if not recs or recs[0].typ!='TES4':raise ValueError('Invalid character bundle')
        context=tuple(string(b).lower() for k,b in fields(recs[0].data()) if k=='MAST')
        if ctx[:len(context)]!=context:raise ValueError(f"{d['name']}: character master table does not match project master table. Export separately or align project dependencies.")
        npcs=[r for r in recs[1:] if r.typ=='NPC_'];project=is_project(identity)
        if project:
            current=verify(w,identity,d);owner='falloutnv.esm';localid=f"{current['base']:06X}"
            from original_npcs import override
            target=current['base'] if override(current) else (slot<<24)|int(identity.split(':',1)[1]);existing=take_record(nodes,target)
            if existing is None:raise ValueError('Project NPC appearance requires a full project export.')
            original=next(walk(existing))
            if original.typ!='NPC_':raise ValueError('Project NPC record missing')
        else:owner,localid=identity.rsplit(':',1)
        if owner not in context:raise ValueError('Saved NPC master missing')
        expected=(context.index(owner)<<24)|int(localid,16)
        if project and d.get('clone_bundle_version')==2:expected=(len(context)<<24)|int(identity.split(':',1)[1])
        if len(npcs)!=1 or npcs[0].id!=expected:raise ValueError('Saved NPC identity mismatch')
        remap={}
        for r in recs[1:]:
            if r.typ not in ('HAIR','EYES','RACE','ARMO','NPC_'):raise ValueError('Unexpected character record')
            if r.typ!='NPC_' and r.id>>24!=len(context):raise ValueError('Unexpected original appearance override')
            if r.id>>24==len(context) and not (project and r.typ=='NPC_'):
                local=0xF00000+(int.from_bytes(hashlib.sha256((d['token']+':'+str(r.id&0xffffff)).encode()).digest()[:4],'little')%0xFFFFE)
                new=(slot<<24)|local
                if new in used:raise ValueError('Character FormID collision; re-create one variant with a new token')
                remap[r.id]=new;used.add(new);nextid=max(nextid,local+1)
        for r in recs[1:]:
            new=target if project and r.typ=='NPC_' else remap.get(r.id,r.id)
            if not (project and r.typ=='NPC_') and r.id not in remap and new in used:raise ValueError(f'Conflicting NPC override: {new:08X}')
            used.add(new);parts=[]
            for tag,b in fields(r.data()):
                if (r.typ=='NPC_' and tag in ('HNAM','ENAM','RNAM')) or (r.typ=='RACE' and tag in ('HNAM','ENAM')):
                    if len(b)%4:raise ValueError('Invalid appearance reference')
                    b=b''.join(P('<I',remap.get(n,n)) for (n,) in struct.iter_unpack('<I',b))
                if r.typ=='NPC_' and tag=='CNTO':
                    if len(b)!=8:raise ValueError('Invalid NPC inventory entry')
                    n=struct.unpack_from('<I',b)[0];b=P('<I',remap.get(n,n))+b[4:]
                parts.append((tag,b))
            if project and r.typ=='NPC_':
                original_parts=list(fields(original.data()))
                if current.get('record_links',{}).get('race') is not None:
                    # Preserve the registry race when the saved appearance still uses
                    # the source race. A Workshop-generated race variant is a conflict.
                    from ftt.actors.npc_record_links import matching_race
                    rnam=dict(parts).get('RNAM',b'')
                    if len(rnam)!=4 or not matching_race(w,current['record_links']['race'],struct.unpack_from('<I',rnam)[0]):raise ValueError(f"{current['name']}: saved appearance has its own race override. Remove the project race assignment or reset the appearance race variant.")
                    parts=[(k,dict(original_parts)['RNAM'] if k=='RNAM' else b) for k,b in parts]
                armor_map=clone_armor_map(original_parts,[a for a in recs if a.typ=='ARMO'],ctx,remap,d['token'])
                parts=overlay_clone_appearance(original_parts,parts,armor_map)
            merge(nodes,[Group(0,r.typ.encode(),[record(r.typ,new,parts,(original.flags if project and r.typ=='NPC_' else r.flags)&~0x40000,r.version)])])
    # TES4 remains first; order top-level record groups as GECK expects.
    body=b''.join(encode(n) for n in sorted(nodes[1:],key=lambda n:ORDER.index(n.label.decode()) if isinstance(n,Group) and n.kind==0 and n.label.decode() in ORDER else len(ORDER)))
    h=[]
    for k,b in fields(head.data()):
        if k=='HEDR':b=P('<fII',struct.unpack_from('<f',b)[0],node_count(body),max(struct.unpack_from('<I',b,8)[0],nextid if nextid>0xF00000 else 0))
        h.append((k,b))
    final=record('TES4',0,h,head.flags&~1,head.version)+body
    ids=[r.id for r in walk(final) if r.id]
    if len(ids)!=len(set(ids)):raise ValueError('Duplicate FormID in combined project')
    return final,assets
