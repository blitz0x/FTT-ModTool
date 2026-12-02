"""NPC-local fitted copies of directly carried body outfits.
Only the selected sex's equipped model path and Editor ID are changed. Keep the
original armor source's master indices intact; never override the shared ARMO.
"""
import struct, hashlib
from core import fields, P, z, record, COMP
from ftt.characters.character_workshop import resolve


def inventory_body_rows(character):
    rows={}
    for tag,b in character.parts:
        if tag!='CNTO':continue
        if len(b)!=8:raise ValueError('Unsupported NPC inventory entry size; outfit fitting blocked')
        if struct.unpack_from('<i',b,4)[0]<=0:continue
        row=resolve(character.index,character.row,b[:4],'ARMO')
        if row is None:continue
        data=character.index.read(row).fields();flags=data.get('BMDT',b'')
        if len(flags)<4:raise ValueError('Invalid armor slots: '+(row.name or row.edid))
        if struct.unpack_from('<I',flags)[0]&4:rows[row.identity]=row
    return list(rows.values())


def body_edited(character):
    from ftt.characters.body_studio import SLIDERS
    from sculpt import active
    return any(character.shape_values.get(k,0) for k in SLIDERS) or active(character,'Body')


def isolated(character):
    return bool(getattr(character,'individual_body',False) or body_edited(character))


def bake_outfits(character):
    from ftt.characters.character_preview import outfit_for,load_pieces,resolved_pieces
    from ftt.characters.body_studio import shape_frames,shape_settings,SLIDERS
    from shape_nif import rewrite
    from ftt.characters.outfit_correction import corrections,validated,field_for,deform,carried_paths
    edits=validated(corrections(character));unknown=set(edits)-carried_paths(character)
    if unknown:raise ValueError('Corrected outfit no longer carried or resolved: '+', '.join(sorted(unknown)))
    result=[]
    private=isolated(character)
    if private and getattr(character,'unfitted_dlc_body_items',[]):
        raise ValueError('Individual body fitting cannot yet clone these DLC outfits: '+', '.join(character.unfitted_dlc_body_items)+'. Choose compatible base-game body armor in NPC Design > Inventory, or remove individual body edits.')
    values={k:character.shape_values.get(k,0) for k in SLIDERS}
    for row in inventory_body_rows(character):
        outfit=outfit_for(character,row)
        if not outfit:raise ValueError('Missing compatible equipped mesh for '+(row.name or row.edid))
        if not (private or outfit.path in edits):continue
        pieces,_=load_pieces(character,outfit,facegen=False,library=character.library,load_textures=False,labels={"Head"});pieces=resolved_pieces(character,pieces,True)
        if not any(p.label.startswith('Inventory outfit:') for p in pieces):raise ValueError('Unable to load fitted outfit: '+outfit.label)
        frame=shape_frames(pieces,*shape_settings(character),character.sculpt_strokes)[0]
        if frame is None:raise ValueError('No fitting frame for '+outfit.label)
        raw=character.library.read_asset(outfit.path)
        piece=next(p for p in pieces if p.label.startswith('Inventory outfit:'))
        field=field_for(character,outfit.path,sum(piece.mesh.bounds[0])/2)
        data,n=rewrite(raw,lambda v:deform(field,v,frame.deform(v,values))) if body_edited(character) or outfit.path in edits else (raw,0)
        if outfit.path in edits and not n:raise ValueError('Outfit correction did not match any vertices: '+outfit.label)
        # Even rigid/masked outfits and neutral slider settings need a private
        # copy: otherwise a project-wide fitted mesh at the original path wins.
        if n or private:result.append((row,outfit.path,data if n else raw))
    return result


def local_id(row):
    # Stable across slider, skin, or eye edits (unlike sequential allocation).
    return local_id_for(row.owner,row.object_id)

def local_id_for(owner,object_id):
    digest=hashlib.sha256(f'{owner}:{object_id:06X}'.encode()).digest()
    return 0x1000+int.from_bytes(digest[:4],'little')%0xE00000


def build_armor(character,row,path,raw,context,form,assets):
    index=character.index;old=index.sources[row.source].context
    if tuple(context[:len(old)])!=tuple(old):raise ValueError('Incompatible armor master slots: '+(row.name or row.edid))
    if index.winners.get(row.identity)!=row:raise ValueError('Armor winner changed')
    rec=index.read(row);parts=list(fields(rec.data()));tag='MOD3' if character.female else 'MODL'
    if sum(k=='EDID' for k,b in parts)!=1 or sum(k==tag for k,b in parts)!=1:raise ValueError('Ambiguous armor model fields')
    rel=f'characters/nvfmt_variants/{character.token}/outfit_{form&0xffffff:06x}.nif'
    assets['meshes/'+rel]=raw
    for suffix in ('.tri','.egm','.egt'):
        try:assets['meshes/'+rel[:-4]+suffix]=character.library.read_asset(path[:-4]+suffix)
        except (OSError,ValueError):pass
    # Preserve all opaque fields and references with source slots pinned.
    parts=[(k,z(f'NVFMT_{character.token}_Outfit_{form&0xffffff:06X}') if k=='EDID' else z(rel.replace('/','\\')) if k==tag else b) for k,b in parts]
    return record('ARMO',form,parts,rec.flags&~COMP,rec.version)
