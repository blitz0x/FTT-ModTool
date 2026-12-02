"""Local NIF texture variants; never edit source files or invent NIF geometry.
Supports Bethesda stream 34 BSShaderTextureSet blocks only.
"""
import io, struct, uuid, zipfile, tempfile, os
from pathlib import Path
from meshes import Reader, MAX_BYTES, parse_nif, normalize, model_path
from records import Patch, valid_name
from core import fields

SUPPORTED={'STAT','MSTT','CONT','DOOR','FURN','ACTI','MISC','KEYM','BOOK','ALCH'}
P=lambda fmt,*v:struct.pack('<'+fmt,*v)

def paintable_record(index,row):
    # Texture replacement does not create or modify a plugin record. The
    # copy/export whitelist must not gate access to a readable model.
    return bool(row and row.typ!='NPC_' and row.key in index.by_key and row.top
                and not row.flags&0x20 and row.model.lower().endswith('.nif'))


class ModelCopy:
    def __init__(self,raw):
        if len(raw)>MAX_BYTES:raise ValueError('Model exceeds size limit')
        end=raw.find(b'\n',0,128)
        if end<0 or not raw.startswith(b'Gamebryo File Format'):raise ValueError('Not a supported NIF')
        r=Reader(raw);r.skip(end+1);version,endian,user,num,bs=r.get('IBIII')
        if (version,endian,user,bs)!=(0x14020007,1,11,34) or num>50000:raise ValueError('Only Fallout 3/New Vegas stream 34 NIFs are supported')
        for _ in range(3):r.skip(r.get('B'))
        types=[r.string().decode('ascii') for _ in range(r.get('H'))];ids=[r.get('H')&0x7fff for _ in range(num)]
        self.head=raw[:r.p];sizes=[r.get('I') for _ in range(num)];middle=r.p
        n=r.count();r.skip(4)
        for _ in range(n):r.string()
        r.skip(4*r.count());self.middle=raw[middle:r.p];self.blocks=[r.take(n) for n in sizes];self.tail=raw[r.p:];self.sets={}
        for i,idx in enumerate(ids):
            if types[idx]!='BSShaderTextureSet':continue
            b=Reader(self.blocks[i]);paths=[b.string() for _ in range(b.count(32))]
            if b.p!=len(b.b):raise ValueError('Unsupported shader texture set layout')
            self.sets[i]=paths
        if not self.sets:raise ValueError('This model has no supported shader texture sets')
        self.raw=raw;self.kinds=[types[i] for i in ids]
        parse_nif(raw)  # only supported visible static geometry
    def slots(self):
        for i,paths in self.sets.items():
            for j,p in enumerate(paths):yield (i,j),p.decode('cp1252').rstrip('\0')
    def build(self,replacements):
        blocks=list(self.blocks)
        for (i,j),path in replacements.items():
            if i not in self.sets or not 0<=j<len(self.sets[i]):raise ValueError('Unknown texture slot')
            path=normalize(path)
            if not path.startswith('textures/') or not path.endswith('.dds'):raise ValueError('Use a textures/ DDS path')
        for i,paths in self.sets.items():
            vals=[replacements[i,j].replace('/','\\').encode('ascii')+(b'\0' if p.endswith(b'\0') else b'') if (i,j) in replacements else p for j,p in enumerate(paths)]
            blocks[i]=P('I',len(vals))+b''.join(P('I',len(p))+p for p in vals)
        raw=self.head+b''.join(P('I',len(b)) for b in blocks)+self.middle+b''.join(blocks)+self.tail
        parse_nif(raw);return raw

def dds_bytes(path):
    from ftt.materials.texture_import import validate_dds,MAX_TEXTURE_BYTES
    p=Path(path)
    if p.stat().st_size>MAX_TEXTURE_BYTES:raise ValueError('DDS exceeds size limit')
    return validate_dds(p.read_bytes())

class Variant:
    def __init__(self,index,row,library,allow_shared=False):
        if not paintable_record(index,row):raise ValueError('Choose a valid model-backed record with a NIF model.')
        rec=index.read(row);parts=list(fields(rec.data()))
        alternate=any(k in ('MOD2','MOD3','MOD4','MOD5','MODS','MO2S','MO3S','MO4S') and b and b!=b'\0'*len(b) for k,b in parts)
        self.copy_allowed=row.typ in SUPPORTED and index.editable(row,True) and not alternate
        if not self.copy_allowed and not allow_shared:raise ValueError('Independent copies require a supported single-model object without alternate texture records.')
        self.index=index;self.row=row;self.library=library;self.model=ModelCopy(library.read_asset(model_path(row.model)));self.token=uuid.uuid4().hex[:16];self.replacements={}
    def require_copy(self):
        if not getattr(self,'copy_allowed',True):raise ValueError('This asset supports shared project texture edits only; independent record copies are not supported.')
    def replace(self,slot,raw):
        self.require_copy()
        if slot not in dict(self.model.slots()):raise ValueError('Unknown texture slot')
        if len(raw)>128*1024*1024 or sum(len(b) for k,b in self.replacements.items() if k!=slot)+len(raw)>128*1024*1024:raise ValueError('Replacement texture budget exceeded (128 MiB)')
        self.replacements[slot]=raw
    def path(self,slot,token=None):return f'textures/nvfmt_variants/{token or self.token}/{slot[0]}_{slot[1]}.dds'
    def files(self,token=None):
        paths={slot:self.path(slot,token) for slot in self.replacements}
        return self.model.build(paths),{paths[slot]:raw for slot,raw in self.replacements.items()}
    def texture(self,slot,original=False):
        if not original and slot in self.replacements:return self.replacements[slot]
        p=dict(self.model.slots())[slot]
        if not p:return None
        p=normalize(p);return self.library.read_asset(p if p.startswith('textures/') else 'textures/'+p)
    def preview(self):
        nif,assets=self.files();mesh=parse_nif(nif)
        for key in dict.fromkeys(p[2] for p in mesh.parts if p[2]):
            try:mesh.textures[key]=assets[key] if key in assets else self.library.read_asset(key)
            except (ValueError,OSError) as e:mesh.texture_errors.append(str(e))
        return mesh
    def export(self,edid,name,path):
        self.require_copy()
        valid_name(edid);valid_name(name);path=Path(path)
        if path.suffix.lower()!='.zip':raise ValueError('Choose a ZIP archive')
        patch=Patch();patch.data['name']=name
        token=uuid.uuid4().hex;rel=f'nvfmt_variants\\{token}\\model.nif'
        patch.stage(self.index,self.row,{'EDID':edid,'MODL':rel},True)
        plugin,blob,masters=patch.build(self.index);nif,assets=self.files(token);tmp=None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:tmp=Path(f.name)
            with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
                z.writestr(plugin,blob);z.writestr(model_path(rel),nif)
                for p,b in assets.items():z.writestr(p,b)
            os.replace(tmp,path)
        finally:
            if tmp:tmp.unlink(missing_ok=True)
        return plugin,masters
