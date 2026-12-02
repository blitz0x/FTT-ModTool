"""Data-only material packs. Never extract archive paths or execute contents."""
import base64, io, json, os, tempfile, uuid, zipfile, hashlib
from pathlib import Path
from ftt.materials.pbr_materials import validate_entry, stem, MAX_BYTES, SCALARS

MAX_PACK=256*1024*1024
MAX_ITEMS=32

def validate_material(name,entry):
    if not isinstance(name,str) or not name.strip() or len(name)>120 or any(ord(c)<32 for c in name):raise ValueError('Invalid material name.')
    validate_entry(stem(entry['diffuse']),entry)
    if not ({'orm','height'}&set(entry['maps'])):raise ValueError('Library materials require ORM or Height maps.')

def preview(entry):
    from ftt.materials.pbr_creator import prepare,render
    albedo=base64.b64decode(entry['albedo']) if 'albedo' in entry else None
    maps={k:base64.b64decode(v) for k,v in entry['maps'].items()}
    im=render(prepare(albedo,maps),entry['scalars'],size=384)
    out=io.BytesIO();im.save(out,'PNG');return out.getvalue()

def write_pack(path,items):
    # Stream entries instead of loading every selected library file into RAM.
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    entries=[];total=0;tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:tmp=Path(f.name)
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
            for i,(name,e) in enumerate(items):
                if i>=MAX_ITEMS:raise ValueError('Select 1–32 materials.')
                validate_material(name,e);prefix=f'materials/{i:03d}/';m={'name':name,'diffuse':e['diffuse'],'scalars':e['scalars'],'maps':{}}
                for k,v in {**e['maps'],**({'albedo':e['albedo']} if 'albedo' in e else {})}.items():
                    raw=base64.b64decode(v,validate=True);total+=len(raw)
                    if total>MAX_PACK:raise ValueError('Material pack exceeds 256 MiB uncompressed.')
                    filename=prefix+k+'.dds';z.writestr(filename,raw);m['maps'][k]=filename
                png=preview(e);m['preview']=prefix+'preview.png';z.writestr(m['preview'],png);entries.append(m)
            if not entries:raise ValueError('Select at least one material.')
            z.writestr('manifest.json',json.dumps({'format':'FTT-PBR-PACK','version':1,'materials':entries},indent=2))
        os.replace(tmp,path)
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)

def read_pack(path):
    from PIL import Image
    with zipfile.ZipFile(path) as z:
        infos=z.infolist();names=[i.filename for i in infos]
        if len(names)!=len(set(names)) or len(names)>MAX_ITEMS*5+1 or sum(i.file_size for i in infos)>MAX_PACK+32*1024*1024:raise ValueError('Oversized or duplicate archive entries.')
        if 'manifest.json' not in names or z.getinfo('manifest.json').file_size>256*1024:raise ValueError('Missing or oversized manifest.')
        data=json.loads(z.read('manifest.json'))
        if set(data)!={'format','version','materials'} or data['format']!='FTT-PBR-PACK' or data['version']!=1 or not isinstance(data['materials'],list) or not 1<=len(data['materials'])<=MAX_ITEMS:raise ValueError('Unsupported material pack.')
        expected={'manifest.json'};items=[];total=0
        for i,m in enumerate(data['materials']):
            if set(m)!={'name','diffuse','scalars','maps','preview'} or not isinstance(m['maps'],dict) or not set(m['maps'])<={'orm','normal','height','albedo'}:raise ValueError('Invalid material manifest.')
            prefix=f'materials/{i:03d}/';e={'diffuse':m['diffuse'],'scalars':m['scalars'],'maps':{}}
            for k,filename in m['maps'].items():
                if filename!=prefix+k+'.dds' or z.getinfo(filename).file_size>MAX_BYTES:raise ValueError('Invalid map member.')
                expected.add(filename);raw=z.read(filename);total+=len(raw)
                if total>MAX_PACK:raise ValueError('Pack exceeds 256 MiB.')
                v=base64.b64encode(raw).decode('ascii')
                if k=='albedo':e[k]=v
                else:e['maps'][k]=v
            p=prefix+'preview.png'
            if m['preview']!=p or z.getinfo(p).file_size>1024*1024:raise ValueError('Invalid preview member.')
            expected.add(p)
            with Image.open(io.BytesIO(z.read(p))) as im:
                if im.format!='PNG' or im.size!=(384,384) or getattr(im,'is_animated',False):raise ValueError('Invalid static preview image.')
                im.verify()
            validate_material(m['name'],e);items.append((m['name'],e))
        if set(names)!=expected:raise ValueError('Unexpected archive contents. Only material data and PNG previews are accepted.')
        return items

def fingerprint(name,entry):
    """Ignore regenerated thumbnails and scalar spelling; keep named variants and target paths."""
    h=hashlib.sha256()
    identity=[name.strip().casefold(),entry['diffuse'].strip().replace('\\','/').lower(),
              {k:float(entry['scalars'].get(k,default)) for k,(_,_,default) in SCALARS.items()}]
    h.update(json.dumps(identity,sort_keys=True,separators=(',',':')).encode())
    for k,v in sorted({**entry['maps'],**({'albedo':entry['albedo']} if 'albedo' in entry else {})}.items()):
        h.update(k.encode()+b'\0'+hashlib.sha256(base64.b64decode(v,validate=True)).digest())
    return h.hexdigest()

class ImportResult(list):
    def __init__(self):super().__init__();self.skipped=0;self.errors=[]

class Library:
    def __init__(self,root):self.root=Path(root)
    def list(self):
        result={};errors=[]
        for p in sorted(self.root.glob('*.fttmat')):
            try:
                # List only names; load and validate full payload on selection.
                with zipfile.ZipFile(p) as z:
                    if z.getinfo('manifest.json').file_size>256*1024:raise ValueError('Oversized manifest.')
                    m=json.loads(z.read('manifest.json'))
                    if m['format']!='FTT-PBR-PACK' or len(m['materials'])!=1:raise ValueError('Invalid library file.')
                    result[p.stem]=m['materials'][0]['name']
            except Exception as e:errors.append(f'{p.name}: {e}')
        return result,errors
    def path(self,key):
        if uuid.UUID(hex=key).hex!=key:raise ValueError('Invalid library ID.')
        return self.root/(key+'.fttmat')
    def get(self,key):return read_pack(self.path(key))[0]
    def thumbnail(self,key):
        from PIL import Image
        with zipfile.ZipFile(self.path(key)) as z:
            info=z.getinfo('materials/000/preview.png')
            if info.file_size>1024*1024:raise ValueError('Oversized preview.')
            with Image.open(io.BytesIO(z.read(info))) as im:
                if im.format!='PNG' or im.size!=(384,384) or getattr(im,'is_animated',False):raise ValueError('Invalid preview.')
                im=im.convert('RGB');im.thumbnail((44,44),Image.Resampling.LANCZOS);return im

    def _index(self):
        found={};duplicates=[];items,errors=self.list()
        # Keep the oldest file, with a stable ID tie-breaker. Never discard corrupt files.
        def order(key):
            try:return (self.path(key).stat().st_mtime_ns,key)
            except Exception:return (0,key)
        for key in sorted(items,key=order):
            try:
                name,e=self.get(key);sig=fingerprint(name,e)
                if sig in found:duplicates.append((key,found[sig]))
                else:found[sig]=key
            except Exception as exc:errors.append(f'{key}: {exc}')
        return found,duplicates,errors
    def save(self,name,entry,key=None):
        validate_material(name,entry)
        if key is None:
            existing=self._index()[0].get(fingerprint(name,entry))
            if existing:return existing
        key=key or uuid.uuid4().hex;write_pack(self.path(key),[(name,entry)]);return key
    def remove(self,key):self.path(key).unlink()
    def import_pack(self,path):
        items=read_pack(path);created=ImportResult();known,_,created.errors=self._index()
        try:
            for name,e in items:
                sig=fingerprint(name,e)
                if sig in known:created.skipped+=1;continue
                key=uuid.uuid4().hex;write_pack(self.path(key),[(name,e)]);created.append(key);known[sig]=key
        except Exception:
            for key in created:self.path(key).unlink(missing_ok=True)
            raise
        return created
    def consolidate(self):
        """Move exact duplicates outside the active library; preserve a recoverable backup."""
        _,duplicates,errors=self._index()
        if not duplicates:return 0,None,errors
        backup=self.root/'DuplicateBackups'/uuid.uuid4().hex;backup.mkdir(parents=True)
        moved=[]
        try:
            for key,keeper in duplicates:
                src=self.path(key);dst=backup/src.name;os.replace(src,dst);moved.append((src,dst))
        except Exception:
            for src,dst in reversed(moved):os.replace(dst,src)
            raise
        return len(moved),backup,errors

def project_copy(entry,target,include_albedo=False):
    import copy
    e=copy.deepcopy(entry);e['diffuse']=target;e.pop('asset_source',None);e.pop('paint_layers',None)
    if not include_albedo:e.pop('albedo',None)
    validate_entry(stem(target),e);return e
