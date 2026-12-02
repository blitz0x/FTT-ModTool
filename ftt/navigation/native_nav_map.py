"""Ordinary FNV NAVI payload generation and read-only inspection.

Ordinary NVMI center and NVCI lists were derived from eight matched base-master
samples. Special NVMI tails, the second NVCI array, and NAVI ownership/merge
semantics are not established. Experimental integration is isolated in native_nav_publish.
"""
import math
import struct


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def center(vertices):
    if not vertices:
        raise ValueError('Empty navigation vertices')
    total = [0., 0., 0.]
    for v in vertices:
        if len(v) != 3 or not all(map(math.isfinite, v)):
            raise ValueError('Invalid navigation vertex')
        for i in range(3):
            total[i] = f32(total[i] + f32(v[i]))
    inv = f32(1 / len(vertices))
    result = tuple(f32(t * inv) for t in total)
    if not all(map(math.isfinite, result)):
        raise ValueError('Nonfinite navigation center')
    return result


def candidate(mesh, location, xy, vertices, external, doors):
    """Ordinary zero-prefix candidate. xy is logical (X,Y); disk order Y,X.

    external and doors are decoded NVEX and NVDP rows. Door order is preserved;
    neighboring mesh IDs are sorted. No opaque bytes are copied from masters.
    """
    if not mesh or not location:
        raise ValueError('Missing navigation identity')
    x, y = xy
    if not all(isinstance(n, int) and -32768 <= n <= 32767 for n in (x,y)):
        raise ValueError('Navigation cell coordinate out of range')
    neighbors = sorted({r[1] for r in external})
    door_ids = list(dict.fromkeys(r[0] for r in doors))
    if 0 in neighbors or 0 in door_ids:
        raise ValueError('Null navigation link')
    nvmi = struct.pack('<IIIhh3fI', 0,mesh,location,y,x,*center(vertices),0)
    nvci = struct.pack('<I',mesh)
    for a in (neighbors, [], door_ids):
        nvci += struct.pack('<I',len(a)) + b''.join(struct.pack('<I',n) for n in a)
    return nvmi,nvci


def from_sample(s):
    f={k:bytes.fromhex(v) for k,v in s['fields'].items()}
    v=list(struct.iter_unpack('<3f',f['NVVX']))
    owner=int(s['world'] or s['cell'],16)
    if s['kind']=='exterior':
        # The collected world examples have explicit world/cell ownership.
        # A generated cell's nondegenerate geometry lies inside its cell.
        xy=tuple(math.floor(min(p[i] for p in v)/4096) for i in (0,1))
    else:xy=(0,0)
    a,b=candidate(int(s['form'],16),owner,xy,v,list(struct.iter_unpack('<IIH',f.get('NVEX',b''))),list(struct.iter_unpack('<IHH',f.get('NVDP',b''))))
    maps=[];connections=[]
    for entry in s.get('map_entries',[]):
        raw=bytes.fromhex(entry['raw'])
        ordinary=len(raw)==32 and raw[:4]==b'\0'*4 and raw[28:]==b'\0'*4
        maps.append(dict(navi=entry['navi'],ordinary=ordinary,exact=ordinary and raw==a,center_exact=len(raw)>=28 and raw[16:28]==a[16:28],location_grid_exact=len(raw)>=16 and raw[4:16]==a[4:16]))
    for entry in s.get('connection_entries',[]):
        connections.append(dict(navi=entry['navi'],exact=bytes.fromhex(entry['raw'])==b))
    return dict(nvmi=a.hex(),nvci=b.hex(),grid_xy=list(xy),map_comparisons=maps,connection_comparisons=connections)


def inspect_plugin(path,cancel=lambda:False):
    """Read all locally owned NAVMs in an exported plugin, using CELL XCLC.

    Read-only report; no plugin record is written by inspection.
    """
    from pathlib import Path
    import mmap
    path=Path(path)
    with path.open('rb') as stream, mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as data:
        return inspect_blob(data,path.name,cancel)


def inspect_blob(data,source='plugin',cancel=lambda:False):
    from core import walk,fields
    head=next(walk(data))
    if head.typ!='TES4':raise ValueError('Not a game plugin')
    masters=[b.split(b'\0',1)[0].decode('cp1252',errors='replace') for k,b in fields(head.data()) if k=='MAST']
    own=len(masters);cells={};worlds=set();meshes=[];maps=[];existing=[];skipped=[];refs=set()
    for r in walk(data):
        if cancel():raise InterruptedError('Map inspection canceled')
        if r.flags&0x20:continue
        if r.typ=='CELL':
            f=r.fields(); x=f.get('XCLC',b'');cells[r.id]=struct.unpack_from('<ii',x) if len(x)>=8 else None
        elif r.typ=='WRLD':worlds.add(r.id)
        elif r.typ=='REFR':refs.add(r.id)
        elif r.typ=='NAVM' and r.id>>24==own:meshes.append(r)
        elif r.typ=='NAVI':existing.append(f'{r.id:08X}')
    ids={r.id for r in meshes}
    for r in meshes:
        if cancel():raise InterruptedError('Map inspection canceled')
        f=r.fields()
        try:
            cell,nv,nt,ne,nc,nd=struct.unpack('<6I',f['DATA'])
            owner=next((struct.unpack('<I',b)[0] for k,b in r.path if k==1),None)
            if cell not in cells:raise ValueError('Owning CELL absent')
            if r.path[-2:]!=((6,struct.pack('<I',cell)),(9,struct.pack('<I',cell))):raise ValueError('Incorrect CELL group')
            if owner is not None and (owner not in worlds or cells[cell] is None):raise ValueError('Missing WRLD or CELL coordinates')
            xy=cells[cell] if owner is not None else (0,0)
            v=list(struct.iter_unpack('<3f',f['NVVX']));e=list(struct.iter_unpack('<IIH',f.get('NVEX',b'')));d=list(struct.iter_unpack('<IHH',f.get('NVDP',b'')))
            if (len(v),len(e),len(d))!=(nv,ne,nd):raise ValueError('Navigation counts mismatch')
            if any(row[1] not in ids for row in e):raise ValueError('External mesh outside candidate set')
            if any(row[0] not in refs for row in d):raise ValueError('Door reference outside candidate plugin')
            if len(f.get('NVTR',b''))!=nt*16 or not nt:raise ValueError('Invalid triangle count')
            a,b=candidate(r.id,owner if owner is not None else cell,xy,v,e,d)
            maps.append(dict(mesh=f'{r.id:08X}',cell=f'{cell:08X}',location=f'{(owner if owner is not None else cell):08X}',grid_xy=list(xy),center=list(struct.unpack_from('<3f',a,16)),nvgd='NVGD' in f,nvmi=a.hex(),nvci=b.hex()))
        except (ValueError,KeyError,struct.error,OverflowError) as exc:skipped.append(dict(mesh=f'{r.id:08X}',reason=str(exc)))
    return dict(schema=1,source=source,masters=masters,existing_navi=existing,notes='Ordinary NVMI/NVCI candidates; special tails and runtime behavior unverified.',summary=dict(meshes=len(meshes),candidates=len(maps),skipped=len(skipped),with_grid=sum(m['nvgd'] for m in maps)),maps=maps,skipped=skipped)
