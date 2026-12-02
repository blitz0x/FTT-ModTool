"""Finalization preflight for generated exterior and interior NAVM records.

FNV record references: https://tes5edit.github.io/fopdoc/FalloutNV/Records/NAVI.html
https://tes5edit.github.io/fopdoc/FalloutNV/Records/NAVM.html
Experimental conservative NVGD grids are audited; opt-in NAVI entries are checked.
"""
from collections import Counter, defaultdict
import math
import mmap
import struct


def _array(fmt, raw, label):
    if len(raw) % struct.calcsize(fmt):
        raise ValueError('Invalid '+label+' length')
    return list(struct.iter_unpack(fmt, raw))


def _fail(form, message):
    raise ValueError(f'Navigation {form:08X}: {message}')


def audit_records(records, cancel=lambda: False):
    """Check emitted, writer-owned NAVMs, including exact reciprocal edge geometry.

    Audit writer-owned spatial grid payloads when present.
    Works on canonical or master-remapped IDs. Does not mutate records.
    """
    from core import U, fid
    meshes = {}; owners={}; boundary=defaultdict(list)
    for r in records:
        if cancel(): raise InterruptedError('Navigation preflight canceled')
        if r.typ != 'NAVM': continue
        f = r.fields(); form = r.id
        if len(f.get('DATA', b'')) != 24: _fail(form, 'invalid DATA')
        cell, nv, nt, ne, nc, nd = U('<6I', f['DATA'])
        if r.path[-2:] != ((6, fid(cell)), (9, fid(cell))): _fail(form, 'incorrect cell group')
        vertices = _array('<3f', f.get('NVVX', b''), 'NVVX')
        triangles = _array('<6hI', f.get('NVTR', b''), 'NVTR')
        external = _array('<IIH', f.get('NVEX', b''), 'NVEX')
        cover = _array('<h', f.get('NVCA', b''), 'NVCA')
        doors = _array('<IHH', f.get('NVDP', b''), 'NVDP')
        if (nv, nt, ne, nc, nd) != tuple(map(len, (vertices, triangles, external, cover, doors))): _fail(form, 'record count mismatch')
        if not nv or not nt or any(not all(map(math.isfinite, v)) for v in vertices): _fail(form, 'empty or nonfinite geometry')
        if any(not 0 <= t < nt for t, in cover) or any(not 0 <= t < nt for _,t,_ in doors): _fail(form, 'invalid cover or door triangle')
        if form in meshes: _fail(form, 'duplicate mesh identity')
        if any(len(set(t[:3])) != 3 or any(not 0 <= i < nv for i in t[:3]) for t in triangles): _fail(form, 'invalid vertex index')
        if 'NVGD' in f:
            from ftt.navigation.native_nav_grid import audit_grid
            try:audit_grid(f['NVGD'],vertices,[t[:3] for t in triangles],cancel)
            except ValueError as exc:_fail(form,str(exc))
        owner=next((('world',label) for kind,label in r.path if kind==1),('interior',fid(cell)));owners[form]=owner
        mesh_edges = defaultdict(list)
        for ti,t in enumerate(triangles):
            a,b,c = (vertices[i] for i in t[:3])
            area = (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
            if area <= 0: _fail(form, 'collapsed or inverted triangle')
            for ei in range(3):
                mesh_edges[tuple(sorted((vertices[t[ei]],vertices[t[(ei+1)%3]])))].append((ti,ei))
        if any(len(es)>2 for es in mesh_edges.values()): _fail(form, 'non-manifold edge')
        for geometry,es in mesh_edges.items():
            if len(es)==1:
                ti,ei=es[0];boundary[owner,geometry].append((form,ti,ei))
            if len(es)==2:
                (a,e),(b,g)=es
                if triangles[a][3+e]!=b or triangles[b][3+g]!=a or triangles[a][6]&(1<<e) or triangles[b][6]&(1<<g): _fail(form,'missing shared internal edge')
        meshes[form] = (vertices, triangles, external, f)
    # Check even mutually missing links across generated neighboring cells.
    for es in boundary.values():
        if len(es)>2:_fail(es[0][0],'non-manifold world border')
        if len(es)==2:
            (a,at,ae),(b,bt,be)=es
            if a==b:continue
            for form,ti,ei,other,ot in ((a,at,ae,b,bt),(b,bt,be,a,at)):
                _,ts,ex,_=meshes[form];t=ts[ti];index=t[3+ei]
                if not t[6]&(1<<ei) or not 0<=index<len(ex) or ex[index][1:]!=(other,ot):_fail(form,'missing shared cell-border link')
    graph=defaultdict(set); external_edges=0; local_edges=0; used=defaultdict(Counter); pairs=set()
    def edge(v,t,i):return tuple(sorted((v[t[i]],v[t[(i+1)%3]])))
    for form,(v,ts,ex,f) in meshes.items():
        if cancel(): raise InterruptedError('Navigation preflight canceled')
        for ti,t in enumerate(ts):
            graph[form,ti]
            for ei,index in enumerate(t[3:6]):
                outside=bool(t[6]&(1<<ei))
                if index==-1 and not outside:continue
                if index<0: _fail(form,'negative linked edge index')
                if outside:
                    if index>=len(ex): _fail(form,'external edge index out of bounds')
                    _,other,ot=ex[index];used[form][index]+=1;external_edges+=1
                    if other==form: _fail(form,'external edge targets same mesh')
                    if other not in meshes: _fail(form,'external mesh missing')
                    if owners[form]!=owners[other]:_fail(form,'external edge crosses worldspaces')
                    pairs.add(tuple(sorted((form,other))))
                else:other,ot=form,index;local_edges+=1
                ov,ots,oe,_=meshes[other]
                if not 0<=ot<len(ots) or (form,ti)==(other,ot): _fail(form,'invalid linked triangle')
                target=ots[ot];matches=[]
                for j,idx in enumerate(target[3:6]):
                    if edge(v,t,ei)!=edge(ov,target,j):continue
                    if outside:
                        if target[6]&(1<<j) and 0<=idx<len(oe) and oe[idx][1:]==(form,ti):matches.append(j)
                    elif not target[6]&(1<<j) and idx==ti:matches.append(j)
                if len(matches)!=1: _fail(form,'linked edge has no exact reciprocal neighbor')
                graph[form,ti].add((other,ot))
        if used[form]!=Counter({i:1 for i in range(len(ex))}): _fail(form,'unused or multiply referenced external connection')
    unseen=set(graph);sizes=[]
    while unseen:
        if cancel():raise InterruptedError('Navigation preflight canceled')
        stack=[unseen.pop()];count=0
        while stack:
            n=stack.pop();count+=1
            for target in graph[n]:
                if target in unseen:unseen.remove(target);stack.append(target)
            if count%1024==0 and cancel():raise InterruptedError('Navigation preflight canceled')
        sizes.append(count)
    return dict(meshes=len(meshes),triangles=len(graph),internal_edges=local_edges//2,border_edges=external_edges//2,cell_pairs=len(pairs),regions=len(sizes),largest_region=max(sizes,default=0),nvgd=sum('NVGD' in f for _,_,_,f in meshes.values()),navi_written=False)


def audit_plugin(blob, cancel=lambda:False):
    from core import walk, fields
    it=iter(walk(blob));header=next(it)
    own=sum(k=='MAST' for k,_ in fields(header.data()))
    result=audit_records((r for r in it if r.typ=='NAVM' and r.id>>24==own),cancel)
    from ftt.navigation.native_nav_publish import verify
    result['navi_written']=verify(blob)
    return result


def audit_world(world,cancel=lambda:False):
    from core import Rec, fid, sub
    from ftt.navigation.navigation import build_meshes, parts, nav_id, cell_id
    meshes=build_meshes(world,cancel)
    return audit_records((Rec('NAVM',nav_id(x,y),0,15,b''.join(sub(k,b) for k,b in parts(world,x,y,m,cancel=cancel)),((1,fid(0x01000800)),(6,fid(cell_id(x,y))),(9,fid(cell_id(x,y))))) for (x,y),m in meshes.items()),cancel)


def master_evidence(path, cancel=lambda:False):
    """Read local finalized examples, preserving repeated NVMI/NVCI fields.

    Only structural observations, never copying opaque bytes into generated records.
    Bounded sample of 12 grids and 12 map entries; no game data is modified.
    """
    from core import walk, fields
    out={'source':str(path),'grids':[],'map_entries':[],'connection_lengths':[],'navi_versions':[]}
    with open(path,'rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
        for r in walk(data):
            if cancel():raise InterruptedError('Master inspection canceled')
            if r.flags&0x20:continue
            if r.typ=='NAVM' and len(out['grids'])<12:
                g=r.fields().get('NVGD',b'')
                if len(g)>=36:
                    divisor,*values=struct.unpack_from('<I8f',g)
                    out['grids'].append(dict(form=f'{r.id:08X}',bytes=len(g),divisor=divisor,header=values,tail_bytes=len(g)-36,tail_preview=g[36:164].hex(' ')))
            elif r.typ=='NAVI':
                for k,b in fields(r.data()):
                    if cancel():raise InterruptedError('Master inspection canceled')
                    if k=='NVER' and len(b)==4:out['navi_versions'].append(struct.unpack('<I',b)[0])
                    elif k=='NVMI' and len(b)>=16 and len(out['map_entries'])<12:
                        unknown,mesh,location,x,y=struct.unpack_from('<IIIhh',b)
                        out['map_entries'].append(dict(mesh=f'{mesh:08X}',location=f'{location:08X}',grid=[x,y],prefix=f'{unknown:08X}',tail_bytes=len(b)-16,tail_preview=b[16:144].hex(' ')))
                    elif k=='NVCI' and len(out['connection_lengths'])<12:out['connection_lengths'].append(len(b))
            if len(out['grids'])>=12 and len(out['map_entries'])>=12 and len(out['connection_lengths'])>=12:break
    return out


def format_preflight(report):
    return (f"{report['meshes']} meshes / {report['triangles']:,} triangles; "
            f"{report['border_edges']:,} reciprocal border edges across {report['cell_pairs']} cell pairs; "
            f"{report['regions']} connected regions (largest {report['largest_region']:,} triangles). "
            f"{report['nvgd']} experimental spatial grids checked. "+
            ('Experimental NAVI written and structurally checked. ' if report.get('navi_written') else 'NAVI not written. ')+ 'Runtime pathfinding remains unverified.')
