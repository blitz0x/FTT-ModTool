"""Read-only Fallout 3/NV BSA and NIF static geometry subset. No game files shipped.
Format references: niftools/nifxml, Bethesda archive v103/v104 documentation.
"""
from pathlib import Path, PurePosixPath
from dataclasses import dataclass, field
from functools import cached_property
import struct, math, zlib, re

MAX_BYTES=64*1024*1024
MAX_TEXTURE_BYTES=128*1024*1024
class Reader:
    def __init__(self,b):self.b=b;self.p=0
    def take(self,n):
        if n<0 or self.p+n>len(self.b):raise ValueError('Truncated binary data')
        b=self.b[self.p:self.p+n];self.p+=n;return b
    def get(self,fmt):
        a=struct.unpack('<'+fmt,self.take(struct.calcsize('<'+fmt)));return a[0] if len(a)==1 else a
    def skip(self,n):self.take(n)
    def count(self,limit=1000000):
        n=self.get('I')
        if n>limit:raise ValueError('Excessive binary count')
        return n
    def string(self):return self.take(self.count(MAX_BYTES))
    def refs(self):return [self.get('i') for _ in range(self.count())]

def normalize(path):
    s=str(path).replace('\\','/').lower().strip('/')
    p=PurePosixPath(s)
    if '..' in p.parts or ':' in s or not p.parts:raise ValueError('Invalid asset path')
    return str(p)

def model_path(path):
    p=normalize(path)
    return p if p.startswith('meshes/') else 'meshes/'+p

class BSA:
    def __init__(self,path,extensions=('.nif','.dds','.tri','.egm','.egt','.kf')):
        self.path=Path(path);self.entries={}
        with self.path.open('rb') as f:
            def read(n):
                if n<0 or n>MAX_BYTES:raise ValueError('Invalid archive table size')
                b=f.read(n)
                if len(b)!=n:raise ValueError('Truncated BSA')
                return b
            def unpack(fmt):return struct.unpack('<'+fmt,read(struct.calcsize('<'+fmt)))
            magic,ver,offset,flags,nfolders,nfiles,folderbytes,filebytes,_=unpack('4s8I')
            if magic!=b'BSA\0' or ver not in (103,104):raise ValueError('Unsupported BSA version')
            if flags&3!=3 or nfolders>200000 or nfiles>1000000:raise ValueError('Unsupported archive directory')
            self.flags=flags;self.ver=ver;f.seek(offset)
            folders=[unpack('QII') for _ in range(nfolders)]; records=[]
            if sum(x[1] for x in folders)!=nfiles:raise ValueError('Invalid BSA file count')
            for _,count,_ in folders:
                length=read(1)[0];folder=read(length).rstrip(b'\0').decode('cp1252').replace('\\','/')
                for _ in range(count):
                    _,size,pos=unpack('QII');records.append((folder,size,pos))
            names=read(filebytes).split(b'\0')
            if len(names)<nfiles+1:raise ValueError('Incomplete BSA filenames')
            for (folder,size,pos),name in zip(records,names):
                key=normalize(folder+'/'+name.decode('cp1252'))
                if key.endswith(extensions):self.entries[key]=(size,pos)
    def read(self,key):
        size,pos=self.entries[key]; compressed=bool(self.flags&4)^bool(size&0x40000000);size&=0x3fffffff
        limit=MAX_TEXTURE_BYTES if key.endswith('.dds') else MAX_BYTES
        if size>limit:raise ValueError('Mesh exceeds size limit')
        with self.path.open('rb') as f:f.seek(pos);data=f.read(size)
        if len(data)!=size:raise ValueError('Truncated archive entry')
        if self.ver==104 and self.flags&0x100:
            if not data:raise ValueError('Missing embedded filename')
            data=data[1+data[0]:]
        if compressed:
            r=Reader(data);n=r.count(limit);d=zlib.decompressobj();data=d.decompress(r.b[r.p:],n+1)
            if len(data)!=n or not d.eof:raise ValueError('Invalid compressed mesh size')
        return data

@dataclass
class Mesh:
    vertices: list
    faces: list
    uvs: list = field(default_factory=list)
    parts: list = field(default_factory=list)  # (first face, count, diffuse path)
    textures: dict = field(default_factory=dict)
    texture_errors: list = field(default_factory=list)
    preview_notes: list = field(default_factory=list)
    # Per-face-range alpha policy for character previews; absent preserves legacy rendering.
    alpha_modes: dict = field(default_factory=dict)
    # Face ranges with NiAlphaProperty blending enabled; value records alpha-test presence.
    blend_ranges: dict = field(default_factory=dict)
    # Candidate skeleton-root bind coordinates, read-only and only used by head assembly.
    bind_vertices: list = field(default_factory=list)
    # Optional authored per-vertex opacity and Fallout shader flags.
    vertex_alpha: list = field(default_factory=list)
    shader_flags: dict = field(default_factory=dict)
    normal_paths: dict = field(default_factory=dict) # per-range authored normal/gloss slot
    normal_textures: dict = field(default_factory=dict)
    material_skin_ranges: set = field(default_factory=set) # preview-only identified skin material ranges
    skin_weights: list = field(default_factory=list) # preview-only named vertex influences
    skin_bindings: list = field(default_factory=list) # preview-only source skin bind records
    # Authored NIF normals in the same coordinate frame as vertices.
    source_normals: list = field(default_factory=list)
    source_tangents: list = field(default_factory=list)
    source_bitangents: list = field(default_factory=list)
    @cached_property
    def bounds(self):return tuple((min(v[i] for v in self.vertices),max(v[i] for v in self.vertices)) for i in range(3))

IDENTITY=(1.,0.,0.,0.,1.,0.,0.,0.,1.)
def transformed(v,t,m,s):return tuple(t[i]+s*sum(m[i+3*j]*v[j] for j in range(3)) for i in range(3))
def geom(blob,typ,with_alpha=False,frames=None):
    r=Reader(blob);r.skip(4);n=r.get('H');r.skip(2)
    if not r.get('B') or n==0:return ([],[],[],[]) if with_alpha else ([],[],[])
    v=[r.get('3f') for _ in range(n)];flags=r.get('H')
    if r.get('B'):
        if frames is None:r.skip(n*12*(3 if flags&4096 else 1))
        else:
            frames["normals"]=[r.get("3f") for _ in range(n)]
            if flags&4096:
                frames["tangents"]=[r.get("3f") for _ in range(n)]
                frames["bitangents"]=[r.get("3f") for _ in range(n)]
    r.skip(16)
    alpha=[]
    if r.get('B'):
        if with_alpha:
            for _ in range(n):
                _,_,_,a=r.get('4f');alpha.append(max(0.,min(1.,a)) if math.isfinite(a) else 1.)
        else:r.skip(n*16)
    uv=[r.get('2f') for _ in range(n)] if flags&1 else [];r.skip(6);nt=r.get('H');faces=[]
    if typ=='NiTriShapeData':
        points=r.get('I');has=r.get('B')
        if has:
            if points!=nt*3:raise ValueError('Invalid triangle index count')
            faces=[r.get('3H') for _ in range(nt)]
    else:
        lengths=[r.get('H') for _ in range(r.get('H'))]
        if r.get('B'):
            for length in lengths:
                strip=[r.get('H') for _ in range(length)]
                for i in range(length-2):
                    a,b,c=strip[i:i+3];faces.append((b,a,c) if i%2 else (a,b,c))
    if not all(math.isfinite(x) and abs(x)<1e8 for p in v for x in p):raise ValueError('Invalid mesh vertices')
    if any(max(f)>=n for f in faces):raise ValueError('Invalid mesh indices')
    result=(v,[f for f in faces if len(set(f))==3],uv if all(math.isfinite(x) for p in uv for x in p) else [])
    return (*result,alpha) if with_alpha else result

SHAPES={'NiTriShape','NiTriStrips','BSSegmentedTriShape','BSLODTriShape'}
NODES={'NiNode','BSFadeNode','BSLeafAnimNode','BSTreeNode','NiBillboardNode','NiLODNode','NiSwitchNode','BSMultiBoundNode','BSOrderedNode','NiSortAdjustNode','BSBlastNode','BSDamageStage','BSDebrisNode','BSValueNode'}
def character_gore_name(name):
    # Preview-only suppression of clearly non-intact body-part helpers.
    # Keep ordinary hair/head caps and regular skin meshes visible.
    name=re.sub(r'([a-z])([A-Z])',r'\1 \2',name)
    name=re.sub(r'[^a-z]+',' ',name.casefold())
    if 'hair cap' in name or 'head cap' in name and 'gore' not in name and 'blood' not in name:return False
    patterns=(
        r'\b(?:gore|blood|sever(?:ed)?|dismember(?:ment)?|decap(?:itation)?|amput(?:ation|ee)?|meatcap)\b',
        r'\b(?:neck|wrist|arm|leg|head|torso)\s+(?:cap|gore|stub|stump)\b',
        r'\b(?:gore|blood|dismember(?:ment)?|sever(?:ed)?|meat)\s+cap(?:s)?\b',
        r'\b(?:neck|wrist|arm|leg|head|torso)cap\b',
    )
    return any(re.search(p,name) for p in patterns)


def character_gore_texture(path):
    if not path:return False
    path=normalize(path)
    if any(part in ('gore','gorecaps','dismemberment') for part in path.split('/')[:-1]):return True
    name=re.sub(r'[^a-z]+',' ',path.rsplit('/',1)[-1].rsplit('.',1)[0].casefold())
    return bool(re.search(r'\b(?:gore|gorecap|meatcap|meatcapgore|blood|bloodcap|sever(?:ed)?|dismember(?:ment)?|decap(?:itation)?|amput(?:ation|ee)?|stub|stump)\b',name) and 'hair' not in name)


def intact_partition_faces(instance, partition, faces, vertex_count):
    """Read stream-34 BSDismemberSkinInstance and NiSkinPartition.

    Match partition-local triangles to the original shape indices. Never
    discard a triangle also assigned to a visible partition. Invalid metadata
    raises so the caller can retain the original geometry and report it.
    Reference: https://github.com/niftools/nifxml/blob/develop/nif.xml
    """
    q=Reader(instance);q.skip(12);q.skip(4*q.count(65536))
    count=q.count(65536);entries=[q.get('2H') for _ in range(count)]
    if q.p!=len(q.b):raise ValueError('Unexpected skin instance layout')
    # Cap IDs are Fallout 3/NV specific; torso SECTION IDs (1000+) are
    # ordinary body geometry. PF_EDITOR_VISIBLE is bit zero.
    hidden=[not flags&1 or 101<=part<=113 or 201<=part<=213 for flags,part in entries]
    if not any(hidden):return faces,0
    q=Reader(partition)
    if q.count(65536)!=count:raise ValueError('Skin partition count mismatch')
    visible=set();invisible=set();total=0
    for hide in hidden:
        nv,nt,nb,ns,nw=q.get('5H');q.skip(2*nb)
        if nw>32:raise ValueError('Unsupported partition weight count')
        mapping=[q.get('H') for _ in range(nv)] if q.get('B') else list(range(nv))
        if any(i>=vertex_count for i in mapping):raise ValueError('Invalid partition vertex map')
        if q.get('B'):q.skip(4*nv*nw)
        lengths=[q.get('H') for _ in range(ns)]
        has_faces=q.get('B');tris=[]
        if has_faces:
            if ns:
                for length in lengths:
                    strip=[q.get('H') for _ in range(length)]
                    tris.extend(tuple(strip[i:i+3]) for i in range(length-2))
            else:tris=[q.get('3H') for _ in range(nt)]
        if q.get('B'):q.skip(nv*nw)
        total+=len(tris)
        if total>2000000:raise ValueError('Partition triangle budget exceeded')
        if not has_faces and nt:raise ValueError('Missing partition triangles')
        if any(max(t)>=nv for t in tris):raise ValueError('Invalid partition face index')
        target=invisible if hide else visible
        target.update(tuple(sorted(mapping[i] for i in t)) for t in tris if len(set(t))==3)
    if q.p!=len(q.b):raise ValueError('Unexpected skin partition layout')
    # Do not remove unmatched triangles or overlapping visible assignments.
    keys={tuple(sorted(f)) for f in faces}
    if not invisible.issubset(keys) or not visible.issubset(keys):raise ValueError('Partition triangles do not match shape geometry')
    excluded=invisible-visible
    kept=[f for f in faces if tuple(sorted(f)) not in excluded]
    return kept,len(faces)-len(kept)


def parse_nif(data,character_preview=False,bind_candidates=True,vertex_morph=None):
    end=data.find(b'\n',0,128)
    if end<0 or not data.startswith(b'Gamebryo File Format'):raise ValueError('Not a supported Gamebryo NIF')
    r=Reader(data);r.skip(end+1)
    version,endian,user,num,bs=r.get('IBIII')
    if (version,endian,user,bs)!=(0x14020007,1,11,34) or num>50000:raise ValueError(f'Unsupported NIF version {version:08X}/{user}/{bs}')
    for _ in range(3):r.skip(r.get('B'))
    types=[r.string().decode('ascii') for _ in range(r.get('H'))];ids=[r.get('H')&0x7fff for _ in range(num)];sizes=[r.get('I') for _ in range(num)]
    strings=r.count();r.skip(4)
    names=[r.string().decode('cp1252',errors='replace') for _ in range(strings)]
    r.skip(4*r.count());blocks=[r.take(n) for n in sizes];kinds=[types[i] for i in ids]
    roots=r.refs(); vertices=[];source_normals=[];source_tangents=[];source_bitangents=[];faces=[];uvs=[];parts=[];notes=[];alpha_modes={};blend_ranges={};bind_vertices=[];has_bind=False;vertex_alpha=[];shader_flags={};normal_paths={};weights=[];skin_bindings=[]
    def diffuse(props,slot=0):
        for idx in props:
            if not 0<=idx<num or kinds[idx] not in ('BSShaderPPLightingProperty','Lighting30ShaderProperty','BSShaderNoLightingProperty'):continue
            try:
                q=Reader(blocks[idx]);q.skip(4);q.refs();q.skip(4);q.skip(2+16+4)
                if kinds[idx]=='BSShaderNoLightingProperty':
                    if slot:continue
                    path=q.string()
                else:
                    ref=q.get('i')
                    if not 0<=ref<num or kinds[ref]!='BSShaderTextureSet':continue
                    q=Reader(blocks[ref]);n=q.count(32)
                    if n<=slot:continue
                    for _ in range(slot):q.string()
                    path=q.string()
                path=normalize(path.decode('cp1252').rstrip('\0'))
                if path.endswith('.dds'):return path if path.startswith('textures/') else 'textures/'+path
            except (ValueError,struct.error,UnicodeError):continue
        return None
    def flags_for(props):
        for idx in props:
            if not 0<=idx<num or kinds[idx] not in ('BSShaderPPLightingProperty','Lighting30ShaderProperty','BSShaderNoLightingProperty'):continue
            try:
                q=Reader(blocks[idx]);q.skip(4);q.refs();q.skip(4+2+4);return q.get('I')
            except (ValueError,struct.error):continue
        return 0
    def alpha_mode(props):
        # NiAlphaProperty inherits NiObjectNET (name, extra data, controller).
        # Default is opaque. Approximate blend-only shapes with a low cutout
        # threshold until sorted transparent rendering is available.
        for idx in props:
            if not 0<=idx<num or kinds[idx]!='NiAlphaProperty':continue
            try:
                q=Reader(blocks[idx]);q.skip(4);q.refs();q.skip(4)
                flags=q.get('H');threshold=q.get('B')
                if flags&1:blend_ranges[len(faces)]=bool(flags&0x200)
                if flags&0x200:
                    return ((0x0207,0x0201,0x0202,0x0203,0x0204,0x0205,0x0206,0x0200)[(flags>>10)&7],threshold/255.)
                if flags&1:return (0x0204,.1)
                return None
            except (ValueError,struct.error):
                notes.append('Invalid NiAlphaProperty; using opaque preview');return None
        return None
    def inverse_skin(skin_ref):
        # Stream 34 NiSkinInstance / BSDismemberSkinInstance -> NiSkinData.
        # The global skin transform maps skeleton-root coordinates to skin space.
        if not 0<=skin_ref<num or kinds[skin_ref] not in ('NiSkinInstance','BSDismemberSkinInstance'):return None
        try:
            ref=Reader(blocks[skin_ref]).get('i')
            if not 0<=ref<num or kinds[ref]!='NiSkinData':return None
            q=Reader(blocks[ref]);m=q.get('9f');t=q.get('3f');scale=q.get('f')
            if not all(math.isfinite(x) for x in (*m,*t,scale)) or not .001<=scale<=100:return None
            # Only invert a plausible orthonormal rotation; reject malformed transforms.
            if any(abs(sum(m[i+3*k]*m[j+3*k] for k in range(3))-(i==j))>.015 for i in range(3) for j in range(3)):return None
            inv=tuple(m[j+3*i] for j in range(3) for i in range(3));sc=1/scale
            shift=transformed(tuple(-x for x in t),(0,0,0),inv,sc)
            return shift,inv,sc
        except (ValueError,struct.error):return None
    def walk(idx,chain,seen,inherited=()):
        nonlocal has_bind
        if idx<0 or idx>=num or idx in seen or len(chain)>100:return
        typ=kinds[idx]
        if typ not in NODES|SHAPES:return
        b=Reader(blocks[idx]);nameidx=b.get('i');name=names[nameidx] if 0<=nameidx<len(names) else '';b.refs();b.skip(4);flags=b.get('I');t=b.get('3f');m=b.get('9f');s=b.get('f');props=b.refs();b.skip(4)
        if not all(math.isfinite(x) for x in (*t,*m,s)):raise ValueError('Invalid NIF node transform')
        if flags&1:return # hidden AV object
        chain=[(t,m,s)]+chain
        if character_preview:
            # NiAVObject properties can be inherited from a parent node. A
            # local property of the same type wins over the parent setting.
            local={kinds[i] for i in props if 0<=i<num}
            props=props+[i for i in inherited if 0<=i<num and kinds[i] not in local]
        if typ in SHAPES:
            ref=b.get('i')
            if not 0<=ref<num or kinds[ref] not in ('NiTriShapeData','NiTriStripsData'):return
            skin_ref=b.get('i') if character_preview and b.p+4<=len(b.b) else -1
            bind=inverse_skin(skin_ref) if character_preview and bind_candidates else None
            tex=diffuse(props)
            if character_preview and (character_gore_name(name) or character_gore_texture(tex)):
                reason=' / '.join(x for x in (name,tex) if x)
                notes.append(f'Hidden gore/dismemberment preview shape: {reason}');return
            frames={};v,f,uv,va=geom(blocks[ref],kinds[ref],True,frames);start=len(vertices)
            # Keep original normals for static PBR preview. Missing or invalid rows use
            # computed smooth normals in the renderer; do not change NIF bytes.
            if not character_preview:
                for field,dest in (("normals",source_normals),("tangents",source_tangents),("bitangents",source_bitangents)):
                    for direction in frames.get(field,[(0.,0.,0.)]*len(v)):
                        for _,mat,sc in chain:direction=transformed(direction,(0.,0.,0.),mat,1. if sc>=0 else -1.)
                        dest.append(direction if all(math.isfinite(x) for x in direction) else (0.,0.,0.))
            if character_preview and 0<=skin_ref<num and kinds[skin_ref]=='BSDismemberSkinInstance':
                try:
                    q=Reader(blocks[skin_ref]);q.skip(4);partition_ref=q.get('i')
                    if not 0<=partition_ref<num or kinds[partition_ref]!='NiSkinPartition':raise ValueError('Missing NiSkinPartition')
                    f,removed=intact_partition_faces(blocks[skin_ref],blocks[partition_ref],f,len(v))
                    if removed:notes.append(f'Hidden {removed} dismemberment partition triangles: {name or tex or typ}')
                    if not f:return
                except (ValueError,struct.error) as e:notes.append(f'Dismemberment visibility unavailable: {name or tex or typ}: {e}')
            if character_preview:
                from native_animation import skin_weights,compose,REST,valid
                info={}
                try:rows=skin_weights(kinds,blocks,names,skin_ref,len(v),info)
                except (ValueError,struct.error) as e:
                    notes.append(f'Animation weights unavailable: {name or typ}: {e}');rows=None
                weights.extend(rows if rows is not None else [()]*len(v))
                if info and rows is not None:
                    frame=REST
                    for tr in chain:frame=compose(tr,frame)
                    if valid(frame):skin_bindings.append((frame,info))
            if vertex_morph is not None and v and f:
                try:v=vertex_morph.map_geometry(v,f,uv) if hasattr(vertex_morph,'map_geometry') else vertex_morph(v)
                except ValueError as exc:raise ValueError(f'{name or typ} (shape block {idx}, data block {ref}, {len(v)} vertices, {len(f)} triangles): {exc}') from exc
            if start+len(v)>500000 or len(faces)+len(f)>1000000:raise ValueError('Mesh exceeds preview limit')
            for p in v:
                local=p
                for tr,mat,sc in chain:p=transformed(p,tr,mat,sc)
                if not all(math.isfinite(x) and abs(x)<1e9 for x in p):raise ValueError('Invalid transformed vertex')
                vertices.append(p)
                if character_preview and bind_candidates:
                    candidate=transformed(local,*bind) if bind else p
                    if not all(math.isfinite(x) and abs(x)<1e9 for x in candidate):candidate=p
                    bind_vertices.append(candidate)
                    if bind and candidate!=p:has_bind=True
            if character_preview:
                alpha_modes[len(faces)]=alpha_mode(props);shader_flags[len(faces)]=flags_for(props)
                vertex_alpha.extend(va or [1.]*len(v))
                normal=diffuse(props,1)
                if normal and uv:normal_paths[len(faces)]=normal
            parts.append((len(faces),len(f),tex if uv else None));uvs.extend(uv or [(0.,0.)]*len(v))
            faces.extend(tuple(start+j for j in face) for face in f)
        else:
            children=b.refs()
            if typ in ('NiLODNode','NiSwitchNode'):children=children[:1]
            for child in children:walk(child,chain,seen|{idx},props if character_preview else ())
    for root in roots:walk(root,[],set())
    if not faces:raise ValueError('No supported visible static triangles in NIF')
    return Mesh(vertices,faces,uvs,parts,preview_notes=notes,alpha_modes=alpha_modes,blend_ranges=blend_ranges,bind_vertices=bind_vertices if has_bind else [],vertex_alpha=vertex_alpha,shader_flags=shader_flags,normal_paths=normal_paths,skin_weights=weights,skin_bindings=skin_bindings,source_normals=source_normals,source_tangents=source_tangents,source_bitangents=source_bitangents)

class MeshLibrary:
    def __init__(self,data_dir,variant_assets=None,project_materials=None,texture_sources=None,global_textures=None):self.root=Path(data_dir);self.archives=None;self.errors=[];self.variant_assets=variant_assets or {};self.project_materials=project_materials or {};self.texture_sources=texture_sources or {};self.global_textures=global_textures or {}
    @classmethod
    def for_project(cls,root,world):
        from texture_packs import catalog
        return cls(root,world.variant_assets,world.pbr_materials,catalog(world.texture_packs),world.global_textures)
    def index(self):
        self.archives=[]
        # Prioritize original mesh archives, but accept other archives containing NIFs.
        for path in sorted(self.root.glob('*'),key=lambda p:('meshes' not in p.name.lower(),p.name.lower())):
            if path.suffix.lower()!='.bsa':continue
            if 'sound' in path.name.lower() or 'voice' in path.name.lower():continue
            try:self.archives.append(BSA(path))
            except (OSError,ValueError,struct.error) as e:self.errors.append(f'{path.name}: {e}')
    def archived_texture(self,key):
        """Explicit archive-only lookup for remastering; never a loose override.
        Prefer the base game archive; otherwise report the actual archive name.
        Return (None, '') when no archived copy exists.
        """
        key=normalize(key)
        if not key.startswith('textures/') or not key.endswith('.dds'):return None,''
        if self.archives is None:self.index()
        ordered=sorted(self.archives,key=lambda a:(not a.path.name.lower().startswith('fallout - textures'), a.path.name.lower()))
        for archive in ordered:
            if key in archive.entries:return archive.read(key),archive.path.name
        return None,''

    def read_asset(self,key):
        key=normalize(key);p=self.root
        if key in self.variant_assets:
            from asset_materials import decoded
            return decoded(self.variant_assets[key])
        if key.startswith('textures/ftt_variants/'):
            from ftt.materials.pbr_materials import stem
            from asset_materials import decoded
            entry=self.project_materials.get(stem(key),{})
            if entry.get('diffuse')==key and 'albedo' in entry:return decoded(entry['albedo'])
            raise ValueError('Missing embedded variant texture: '+key)
        if key.startswith('meshes/ftt_variants/'):raise ValueError('Missing embedded variant model: '+key)
        if key in self.global_textures:
            from ftt.materials.global_textures import decode
            return decode(self.global_textures[key])
        if key in self.texture_sources:
            from mo2_resources import checked_path
            source=checked_path(self.texture_sources[key],key)
            if source.stat().st_size>MAX_TEXTURE_BYTES:raise ValueError('Loose texture too large')
            return source.read_bytes()
        for part in key.split('/') :
            candidate=p/part
            if not candidate.exists() and p.is_dir():candidate=next((x for x in p.iterdir() if x.name.lower()==part),candidate)
            p=candidate
        if p.is_file():
            if p.stat().st_size>(MAX_TEXTURE_BYTES if key.endswith('.dds') else MAX_BYTES):raise ValueError('Loose asset too large')
            return p.read_bytes()
        if self.archives is None:self.index()
        for a in self.archives:
            if key in a.entries:return a.read(key)
        msg=f'Asset not found: {key}'
        if self.errors:msg+='; '+self.errors[0]
        raise ValueError(msg)

    def load(self,path,character_preview=False,bind_candidates=True,vertex_morph=None,load_textures=True):
        mesh=parse_nif(self.read_asset(model_path(path)),character_preview=character_preview,bind_candidates=bind_candidates,vertex_morph=vertex_morph)
        if not load_textures:return mesh
        total=0
        for key in dict.fromkeys(p[2] for p in mesh.parts if p[2]):
            try:
                raw=self.read_asset(key)
                if total+len(raw)>128*1024*1024:raise ValueError('Texture memory limit per model')
                mesh.textures[key]=raw;total+=len(raw)
            except (ValueError,OSError,struct.error) as e:mesh.texture_errors.append(str(e))
        if character_preview:
            for key in dict.fromkeys(mesh.normal_paths.values()):
                try:
                    raw=self.read_asset(key)
                    if total+len(raw)>128*1024*1024:raise ValueError("Normal map memory limit per model")
                    mesh.normal_textures[key]=raw;total+=len(raw)
                except (ValueError,OSError,struct.error) as e:mesh.preview_notes.append("Normal map unavailable: "+str(e))
        if model_path(path).startswith('meshes/ftt_variants/'):
            from asset_materials import overlay
            overlay(mesh,self.project_materials)
        return mesh
