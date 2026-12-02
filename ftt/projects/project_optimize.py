"""Explicit, portable texture maintenance. No game files or plugin records touched.
Reuse existing compressed mip levels instead of decoding/recompressing textures.
"""
import base64
import hashlib
import struct
from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class TextureInfo:
    width: int
    height: int
    format: str
    sizes: tuple


def header_info(header):
    if len(header)<128 or header[:4]!=b'DDS ' or struct.unpack_from('<I',header,4)[0]!=124 or struct.unpack_from('<I',header,76)[0]!=32:
        raise ValueError('Invalid DDS header')
    h,w=struct.unpack_from('<II',header,12)
    n=struct.unpack_from('<I',header,28)[0] or 1
    four=header[84:88]
    if not 0<w<=8192 or not 0<h<=8192 or n>max(w,h).bit_length():raise ValueError('Unsupported DDS dimensions or mip count')
    if not struct.unpack_from('<I',header,80)[0]&4 or four not in (b'DXT1',b'DXT3',b'DXT5') or struct.unpack_from('<I',header,112)[0] or struct.unpack_from('<I',header,24)[0]>1:
        raise ValueError('Only legacy 2D DXT1/3/5 textures are optimized')
    block=8 if four==b'DXT1' else 16
    sizes=tuple(((max(1,w>>i)+3)//4)*((max(1,h>>i)+3)//4)*block for i in range(n))
    return TextureInfo(w,h,four.decode('ascii'),sizes)


def trim_mips(raw,limit):
    info=header_info(raw[:128]);w,h=info.width,info.height
    if len(raw)!=128+sum(info.sizes):raise ValueError('DDS payload length does not match its mip chain')
    if max(w,h)<=limit:return raw
    level=0
    while max(w,h)>limit:
        w=max(1,w//2);h=max(1,h//2);level+=1
    if len(info.sizes)!=max(info.width,info.height).bit_length() or level>=len(info.sizes):raise ValueError('Missing full mip chain; left unchanged')
    header=bytearray(raw[:128]);struct.pack_into('<II',header,12,h,w)
    struct.pack_into('<I',header,20,info.sizes[level]);struct.pack_into('<I',header,28,len(info.sizes)-level)
    return bytes(header)+raw[128+sum(info.sizes[:level]):]


def references(data):
    """Yield writable locations only in schema-defined DDS resource fields."""
    for key,entry in data.get('project_characters',{}).items():
        owner=entry.get('name',key)
        for path,value in entry.get('assets',{}).items():
            if path.lower().endswith('.dds') and isinstance(value,str):yield entry['assets'],path,value,owner,path,entry
        for row in entry.get('rows',[]):
            if len(row)!=3 or not isinstance(row[2],str):continue
            sig=row[1];path=sig[1] if isinstance(sig,list) and len(sig)>1 else sig
            if isinstance(path,str) and path.lower().endswith('.dds'):
                label=sig[0] if isinstance(sig,list) else path
                yield row,2,row[2],owner,str(label)+' | '+path,entry


def global_mesh_inventory(data):
    groups=defaultdict(list)
    for sex,entry in data.get('shared_bodies',{}).items():
        for field in ('assets','outfit_assets'):
            for path,value in entry.get(field,{}).items():
                if isinstance(value,str) and path.lower().endswith('.nif'):
                    groups[value].append(f'{sex} / {field} / {path}')
    rows=[]
    for value,paths in groups.items():
        size=len(value)*3//4-(2 if value.endswith('==') else 1 if value.endswith('=') else 0)
        rows.append({'paths':sorted(paths),'bytes':size,'references':len(paths)})
    return {'unique_meshes':len(rows),'uncompressed_bytes':sum(r['bytes'] for r in rows),'meshes':sorted(rows,key=lambda r:r['bytes'],reverse=True)}


def analyze(data,control=None,apply=False,limit=2048,eye_limit=1024):
    """Detached snapshot only. Report unique payloads and replace all aliases together.
    Editable layer archives are tied to full-size DDS hashes/dimensions; protect
    any texture used by those archives rather than silently destroying layers.
    """
    if limit not in (2048,4096) or eye_limit not in (512,1024,2048):raise ValueError('Unsupported optimization profile')
    groups=defaultdict(list)
    for ref in references(data):groups[ref[2]].append(ref)
    protected={(e.get("face_paint_layers") or {}).get("dds_sha256") for e in data.get("project_characters",{}).values()}
    report=[];saved=0;count=0
    for i,(encoded,refs) in enumerate(groups.items(),1):
        if control:control.stage(f'Inspecting texture {i} of {len(groups)}…')
        names=sorted({f'{r[3]}: {r[4]}' for r in refs})
        row={'resources':names,'references':len(refs),'status':'unchanged','before_bytes':0,'after_bytes':0}
        try:
            header=base64.b64decode(encoded[:172],validate=True)
            # Include unsupported DDS in the inspection report, but never modify.
            if header[:4]==b'DDS ' and len(header)>=128:
                h,w=struct.unpack_from('<II',header,12);row['width']=w;row['height']=h
            n=len(encoded)*3//4-(2 if encoded.endswith('==') else 1 if encoded.endswith('=') else 0)
            row['before_bytes']=row['after_bytes']=n
            info=header_info(header);row['format']=info.format
            target=eye_limit if any('eye' in r[4].lower() and 'eyebrow' not in r[4].lower() for r in refs) else limit
            # Only 4K/8K-class textures; no unexpected reduction of 1K/2K assets.
            if max(info.width,info.height)<4096:report.append(row);continue
            if max(info.width,info.height)<=target:report.append(row);continue
            # A layer archive can refer to a private asset under a generated path.
            # Protect the whole linked DDS payload even if another character uses it.
            raw=base64.b64decode(encoded,validate=True)
            digest=hashlib.sha256(raw).hexdigest()
            if digest in protected:
                raise ValueError('Editable painting layers depend on this texture; preserve until layer-aware resizing is supported')
            new=trim_mips(raw,target)
            newinfo=header_info(new[:128]);row.update(status='optimized' if apply else 'eligible',after_bytes=len(new),target_width=newinfo.width,target_height=newinfo.height)
            saved+=len(raw)-len(new);count+=1
            if apply:
                replacement=base64.b64encode(new).decode('ascii')
                for container,key,*_ in refs:container[key]=replacement
        except (ValueError,TypeError,struct.error) as exc:
            row.update(status='skipped',reason=str(exc))
        report.append(row)
    return {'global_meshes':global_mesh_inventory(data),'textures':report,'eligible':count,'estimated_binary_savings':saved,'profile':{'texture_limit':limit,'eye_limit':eye_limit},'note':'Unique source payload savings before database page overhead. Only project-owned DDS textures; meshes, layered paint archives and game files remain unchanged.'}
