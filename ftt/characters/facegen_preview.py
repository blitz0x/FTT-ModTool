"""Experimental statistical head reconstruction; never modifies records or assets.
Formats: FaceGen SDK fileformats.html and xEdit wbFaceGen (FO3/FNV).
Race/gender record offsets may be included in the preview; runtime clamps,
texture synthesis and animation are not reproduced.
"""
import math
import struct
from collections import defaultdict
from itertools import product, permutations, combinations

COUNTS={'FGGS':50,'FGGA':30,'FGTS':50}
MAX_VERTICES=100000


def coefficients(parts):
    """Read the actual 32-bit record coefficients, rejecting ambiguous layouts."""
    result={}
    for tag,n in COUNTS.items():
        values=[raw for k,raw in parts if k==tag]
        if not values:continue
        if len(values)!=1 or len(values[0])!=4*n:raise ValueError(f'{tag}: expected {n} float32 values')
        v=struct.unpack('<'+str(n)+'f',values[0])
        if any(not math.isfinite(x) or abs(x)>100 for x in v):raise ValueError(f'{tag}: invalid coefficient')
        result[tag]=v
    if 'FGGS' not in result or 'FGGA' not in result:raise ValueError('Missing NPC symmetric or asymmetric geometry coefficients')
    return result


def race_geometry(parts,female):
    """Read the selected sex's geometry modes from the RACE FaceGen block.

    Earlier MNAM/FNAM markers select head/body resources, not FaceGen modes.
    Require a complete, unambiguous pair before using it.
    """
    selected=[];sex=None
    for tag,raw in parts:
        if tag in ('MNAM','FNAM'):sex=tag=='FNAM'
        elif tag in ('FGGS','FGGA') and sex==bool(female):selected.append((tag,raw))
    if not selected:return None
    return {k:v for k,v in coefficients(selected).items() if k in ('FGGS','FGGA')}


def preview_geometry_coefficients(character,npc):
    """Keep stored NPC values intact; combine race modes only for preview."""
    from core import fields
    race=getattr(character,'race',None)
    if race is None:return npc,'NPC only (no resolved race)',None
    try:
        modes=race_geometry(list(fields(character.index.read(race).data())),character.female)
        if modes is None:return npc,'NPC only (race modes unavailable)',None
        combined={**npc,**{k:tuple(a+b for a,b in zip(npc[k],v)) for k,v in modes.items()}}
        if any(abs(x)>200 or not math.isfinite(x) for k in modes for x in combined[k]):raise ValueError('Invalid combined race coefficients')
        return combined,('NPC + female race' if character.female else 'NPC + male race'),modes
    except (ValueError,struct.error,OSError,KeyError) as exc:
        return npc,'NPC only (race modes invalid: '+str(exc)+')',None


def tri_vertices(raw):
    if len(raw)<64 or raw[:8]!=b'FRTRI003':raise ValueError('Unsupported TRI header')
    n,t,q,lv,ls,uv,ext,md,ms,k=struct.unpack_from('<10I',raw,8)
    if not 0<n<=MAX_VERTICES or k>MAX_VERTICES-n:raise ValueError('Invalid TRI vertex count')
    if len(raw)<64+(n+k)*12+t*12+q*16:raise ValueError('Truncated TRI geometry')
    vertices=list(struct.iter_unpack('<3f',raw[64:64+12*n]))
    if any(not math.isfinite(x) or abs(x)>1e7 for p in vertices for x in p):raise ValueError('Invalid TRI vertex position')
    return vertices,n+k



def tri_surface(raw):
    """Read TRI facet topology and optional UV corner coordinates (SDK layout)."""
    verts,total=tri_vertices(raw)
    n,t,q,lv,ls,uv,ext,md,ms,k=struct.unpack_from('<10I',raw,8)
    if t+q>500000 or lv+ls>100000 or uv>500000:raise ValueError('TRI surface exceeds limit')
    pos=64+total*12
    polys=[]
    for count,width in ((t,3),(q,4)):
        for _ in range(count):
            f=struct.unpack_from('<'+str(width)+'I',raw,pos);pos+=width*4
            if max(f)>=n:raise ValueError('Invalid TRI facet')
            polys.append(f)
    corners=[]
    if ext&1:
        # Wide labels are not needed for the normal positional matcher.
        if ext&2 and ls: return polys,corners
        for count,skip in ((lv,4),(ls,16)):
            for _ in range(count):
                pos+=skip;length=struct.unpack_from('<I',raw,pos)[0];pos+=4+length
                if pos>len(raw):raise ValueError('Truncated TRI label')
        count=uv or n
        coords=[struct.unpack_from('<2f',raw,pos+i*8) for i in range(count)];pos+=count*8
        if any(not math.isfinite(x) for a in coords for x in a):raise ValueError('Invalid TRI UV')
        for f in polys:
            if uv:
                ids=struct.unpack_from('<'+str(len(f))+'I',raw,pos);pos+=len(f)*4
                if max(ids)>=count:raise ValueError('Invalid TRI UV index')
            else:ids=f
            corners.extend(zip(f,(coords[i] for i in ids)))
    return polys,corners


def topology_matches(mapping,faces,polys):
    if not faces or not polys:return False
    valid={tuple(sorted(t)) for p in polys for t in combinations(p,3)}
    return all(tuple(sorted(mapping[i] for i in f)) in valid for f in faces)


def bounds(v):
    return [(min(p[i] for p in v),max(p[i] for p in v)) for i in range(3)]


def uv_mapping(corners,uvs,flip):
    # Quantized UV lookup includes neighboring cells to handle rounding.
    bins=defaultdict(set);eps=0.0002
    def cell(uv):return tuple(math.floor(x/eps) for x in uv)
    for i,(u,v) in corners:
        uv=(u,1-v if flip else v);bins[cell(uv)].add((i,uv))
    result=[]
    for uv in uvs:
        c=cell(uv);matches={i for a,b in product((-1,0,1),repeat=2) for i,p in bins.get((c[0]+a,c[1]+b),()) if math.dist(p,uv)<=eps}
        if len(matches)!=1:return None
        result.append(next(iter(matches)))
    return result


def uv_topology_mapping(corners,uvs,faces,polys,flip,eps=.0002):
    """Resolve ambiguous UVs using incident triangles, not nearest guesses."""
    bins=defaultdict(list)
    def cell(uv):return tuple(math.floor(x/eps) for x in uv)
    for i,(u,v) in corners:
        uv=(u,1-v if flip else v);bins[cell(uv)].append((i,uv))
    options=[]
    for uv in uvs:
        a,b=cell(uv)
        hits={i for x,y in product((-1,0,1),repeat=2) for i,p in bins.get((a+x,b+y),()) if math.dist(p,uv)<=eps}
        if not hits or len(hits)>32:return None
        options.append(hits)
    triangles={tuple(sorted(f)) for p in polys for f in combinations(p,3)}
    incident=defaultdict(set)
    for f in triangles:
        for i in f:incident[i].add(f)
    for _ in range(8):
        changed=False
        for f in faces:
            a,b,c=f
            allowed=[set(),set(),set()]
            for i in options[a]:
                for tri in incident[i]:
                    for j,k in permutations(x for x in tri if x!=i):
                        if j in options[b] and k in options[c]:
                            allowed[0].add(i);allowed[1].add(j);allowed[2].add(k)
            for idx,hit in zip(f,allowed):
                if not hit:return None
                if hit!=options[idx]:options[idx]=hit;changed=True
        if not changed:break
    if any(len(h)!=1 for h in options):return None
    result=[next(iter(h)) for h in options]
    return result if topology_matches(result,faces,polys) else None


def indexed_topology_matches(n,faces,polys):
    """Only use authored order when the complete triangle surface agrees."""
    if not faces or not polys or any(len(p)!=3 for p in polys):return False
    if any(max(f)>=n for f in faces):return False
    return {tuple(sorted(f)) for f in faces}=={tuple(sorted(f)) for f in polys}


def bounded_reference_transform(source,target):
    """Fit axis alignment to verified pairs with modest base-shape variation.

    Use all pairs rather than an arbitrary three-vertex frame. Reject large
    residuals, ambiguous axes and nonuniform scales. Preserve the NIF base.
    """
    n=len(source)
    if n<4 or n!=len(target):raise ValueError('Insufficient reference pairs')
    sc=[sum(p[i] for p in source)/n for i in range(3)]
    dc=[sum(p[i] for p in target)/n for i in range(3)]
    a=[tuple(x-y for x,y in zip(p,sc)) for p in source]
    b=[tuple(x-y for x,y in zip(p,dc)) for p in target]
    norm=sum(sum(x*x for x in p) for p in a)
    span=max(hi-lo for lo,hi in bounds(target))
    if norm<1e-8 or span<1e-8:raise ValueError('Degenerate paired references')
    candidates=[]
    for axes in permutations(range(3)):
        for signs in product((-1,1),repeat=3):
            scale=sum(sum(signs[i]*p[axes[i]]*q[i] for i in range(3)) for p,q in zip(a,b))/norm
            if not .001<=scale<=1000:continue
            def vector(p,axes=axes,signs=signs,scale=scale):return tuple(scale*signs[i]*p[axes[i]] for i in range(3))
            errors=[math.dist(vector(p),q) for p,q in zip(a,b)]
            rms=math.sqrt(sum(e*e for e in errors)/n);worst=max(errors)
            candidates.append((rms,worst,vector,scale))
    candidates.sort(key=lambda c:c[0])
    if not candidates:raise ValueError('No plausible reference transform')
    rms,worst,vector,scale=candidates[0]
    if rms>span*.035 or worst>span*.10:raise ValueError(f'Reference shape residual too large (RMS {rms/span:.2%}, max {worst/span:.2%})')
    if len(candidates)>1 and candidates[1][0]-rms<span*.003:raise ValueError('Ambiguous reference axes')
    return vector,scale,rms,worst


def paired_transform(source,target):
    """Fit a similarity transform using a stable triangle; verify every pair."""
    def sub(a,b):return tuple(x-y for x,y in zip(a,b))
    def dot(a,b):return sum(x*y for x,y in zip(a,b))
    def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
    def unit(a):
        n=math.sqrt(dot(a,a))
        if n<1e-8:raise ValueError('Degenerate alignment anchors')
        return tuple(x/n for x in a)
    a=0;b=max(range(len(source)),key=lambda i:math.dist(source[a],source[i]));ab=sub(source[b],source[a]);c=max(range(len(source)),key=lambda i:dot(cross(ab,sub(source[i],source[a])),cross(ab,sub(source[i],source[a]))))
    def frame(v):
        x=unit(sub(v[b],v[a]));z=unit(cross(x,sub(v[c],v[a])));return (x,cross(z,x),z)
    base=frame(source);dest=frame(target);scale=math.dist(target[a],target[b])/math.dist(source[a],source[b]);span=max(hi-lo for lo,hi in bounds(target))
    if not .001<=scale<=1000 or span<=1e-8:raise ValueError('Invalid alignment scale')
    for sign in (1,-1):
        def vector(p):return tuple(scale*sum(dot(p,base[j])*dest[j][i]*(sign if j==2 else 1) for j in range(3)) for i in range(3))
        err=max(math.dist(sub(q,target[a]),vector(sub(p,source[a]))) for p,q in zip(source,target))
        if err<=span*.003:return vector,scale,err
    raise ValueError('UV matches but TRI/NIF reference shapes differ')


def egm_deltas(raw,coeff,total):
    if len(raw)<64 or raw[:8]!=b'FREGM002':raise ValueError('Unsupported EGM header')
    n,s,a,basis=struct.unpack_from('<4I',raw,8)
    if n!=total or not 0<n<=MAX_VERTICES or (s,a)!=(50,30):raise ValueError('EGM/TRI vertex or morph count mismatch')
    stride=4+6*n
    if len(raw)!=64+stride*(s+a):raise ValueError('Invalid EGM size')
    out=[[0.,0.,0.] for _ in range(n)]
    for i,weight in enumerate(coeff['FGGS']+coeff['FGGA']):
        off=64+i*stride;scale=struct.unpack_from('<f',raw,off)[0]
        if not math.isfinite(scale) or abs(scale)>100:raise ValueError('Invalid EGM morph scale')
        if not weight or not scale:continue
        factor=scale*weight
        for j,(x,y,z) in enumerate(struct.iter_unpack('<3h',memoryview(raw)[off+4:off+stride])):
            p=out[j];p[0]+=factor*x;p[1]+=factor*y;p[2]+=factor*z
    return out,basis


class Morph:
    def __init__(self,tri,egm,coeff,tri_base=False):
        self.vertices,total=tri_vertices(tri);self.deltas,self.basis=egm_deltas(egm,coeff,total);self.tri_base=tri_base
        self.methods=set();self.surface_error=None
        try:self.polys,self.corners=tri_surface(tri)
        except (ValueError,struct.error) as e:
            self.polys,self.corners=[],[];self.surface_error=str(e)
        span=max(max(p[i] for p in self.vertices)-min(p[i] for p in self.vertices) for i in range(3))
        if span<1e-6:raise ValueError('Degenerate TRI reference')
        self.tolerance=max(1e-5,span*1e-4);self.max_delta=span*.45
        self.bins=defaultdict(list);self.mapped=0
        for i,p in enumerate(self.vertices):self.bins[self.cell(p)].append(i)
    def cell(self,p):return tuple(math.floor(v/self.tolerance) for v in p)
    def __call__(self,verts):
        result=[]
        for p in verts:
            cell=self.cell(p);matches=[]
            for offset in product((-1,0,1),repeat=3):
                matches.extend(i for i in self.bins.get(tuple(a+b for a,b in zip(cell,offset)),()) if math.dist(p,self.vertices[i])<=self.tolerance)
            if not matches:raise ValueError('NIF/TRI reference positions do not match')
            i=min(matches,key=lambda i:math.dist(p,self.vertices[i]));delta=self.deltas[i]
            if any(math.dist(delta,self.deltas[j])>self.tolerance for j in matches):raise ValueError('Ambiguous TRI correspondence')
            if math.sqrt(sum(x*x for x in delta))>self.max_delta:raise ValueError('EGM displacement exceeds preview safety bound')
            result.append(tuple(x+y for x,y in zip(self.vertices[i] if getattr(self,'tri_base',False) else p,delta)))
        self.mapped+=len(verts);self.methods.add('direct positions')
        if getattr(self,'tri_base',False):self.methods.add('TRI statistical base')
        return result

    def map_geometry(self,verts,faces,uvs):
        try:return self(verts)
        except ValueError as original:
            if 'reference positions do not match' not in str(original):raise
        if not self.polys:raise ValueError(f'NIF/TRI reference positions do not match (NIF {len(verts)} vertices, TRI {len(self.vertices)}; '+(self.surface_error or 'TRI has no topology for alignment')+')')
        attempts=[]
        # A UV match supplies correspondences even when reference axes differ.
        if self.corners and len(uvs)==len(verts):
            for flip in (False,True):
                mapping=uv_mapping(self.corners,uvs,flip)
                if mapping is None or not topology_matches(mapping,faces,self.polys):
                    mapping=uv_topology_mapping(self.corners,uvs,faces,self.polys,flip)
                if mapping is None:
                    attempts.append(f'UV correspondence (flip={flip}) failed');continue
                pairs=[self.vertices[i] for i in mapping]
                try:vector,scale,error=paired_transform(pairs,verts)
                except ValueError:
                    try:vector,scale,rms,error=bounded_reference_transform(pairs,verts)
                    except ValueError as exc:attempts.append(f'UV verified but {exc}');continue
                return self.apply_mapping(verts,mapping,vector,scale,f'UV/topology alignment (scale {scale:.4g}, max residual {error:.4g})')
        else:attempts.append(f'UVs unavailable (TRI corners {len(self.corners)}, NIF UVs {len(uvs)})')
        # Some authored references use exactly the same indexed surface but
        # differ in the neutral face. Require complete topology agreement.
        if len(verts)==len(self.vertices) and indexed_topology_matches(len(verts),faces,self.polys):
            mapping=list(range(len(verts)))
            try:vector,scale,error=paired_transform(self.vertices,verts)
            except ValueError:
                try:vector,scale,rms,error=bounded_reference_transform(self.vertices,verts)
                except ValueError as exc:attempts.append(f'Indexed topology verified but {exc}');vector=None
            if vector is not None:return self.apply_mapping(verts,mapping,vector,scale,f'indexed topology alignment (scale {scale:.4g}, max residual {error:.4g})')
        else:attempts.append('complete indexed topology differs')
        # Handle translated/scaled/axis-permuted reference coordinates, with
        # duplicate NIF seam vertices matched to a single TRI position.
        # Full topology validation prevents matching an unrelated shape by size.
        src=bounds(self.vertices);dst=bounds(verts)
        sc=[(a+b)/2 for a,b in src];dc=[(a+b)/2 for a,b in dst]
        ss=max(b-a for a,b in src);ds=max(b-a for a,b in dst)
        if min(ss,ds)<1e-8:raise ValueError('Degenerate TRI/NIF alignment bounds')
        scale=ds/ss;tol=self.tolerance*4
        if not .001<=scale<=1000:raise ValueError('Invalid TRI/NIF alignment scale')
        candidates=[]
        def cell_for(p):return tuple(math.floor(x/tol) for x in p)
        bins=defaultdict(list)
        for i,p in enumerate(self.vertices):bins[cell_for(p)].append(i)
        def lookup(p):
            cell=cell_for(p);matches=[]
            for offset in product((-1,0,1),repeat=3):
                matches.extend(i for i in bins.get(tuple(a+b for a,b in zip(cell,offset)),()) if math.dist(p,self.vertices[i])<=tol)
            if not matches:return None
            i=min(matches,key=lambda j:math.dist(p,self.vertices[j]))
            if any(math.dist(self.deltas[i],self.deltas[j])>self.tolerance for j in matches):return None
            return i
        for axes in permutations(range(3)):
            if any(abs((src[axes[i]][1]-src[axes[i]][0])*scale-(dst[i][1]-dst[i][0]))>tol*scale*2 for i in range(3)):continue
            for signs in product((-1,1),repeat=3):
                def inverse(p):
                    out=list(sc)
                    for i,j in enumerate(axes):out[j]+=(p[i]-dc[i])*signs[i]/scale
                    return out
                sample=verts[::max(1,len(verts)//12)][:12]
                if any(lookup(inverse(p)) is None for p in sample):continue
                mapping=[lookup(inverse(p)) for p in verts]
                if None in mapping or not topology_matches(mapping,faces,self.polys):continue
                def vector(p):return tuple(scale*signs[i]*p[j] for i,j in enumerate(axes))
                # Capture transformed vectors now; loop variables change.
                deltas=[vector(self.deltas[i]) for i in mapping]
                candidates.append((mapping,deltas,axes,signs))
        if not candidates:raise ValueError(f'NIF/TRI reference positions do not match (NIF {len(verts)} vertices, TRI {len(self.vertices)}; no verified UV/topology or coordinate alignment; NIF faces {len(faces)}, TRI facets {len(self.polys)}; '+ '; '.join(attempts)+f'; NIF bounds {bounds(verts)}, TRI bounds {bounds(self.vertices)})')
        mapping,deltas,axes,signs=candidates[0]
        if any(any(math.dist(a,b)>tol*scale for a,b in zip(deltas,other)) for _,other,_,_ in candidates[1:]):raise ValueError('Ambiguous TRI/NIF coordinate alignment')
        if any(math.sqrt(sum(x*x for x in d))>self.max_delta*scale for d in deltas):raise ValueError('EGM displacement exceeds preview safety bound')
        return self.apply_mapping(verts,mapping,lambda p:tuple(scale*signs[i]*p[j] for i,j in enumerate(axes)),scale,f'coordinate/topology alignment (scale {scale:.4g})')

    def apply_mapping(self,verts,mapping,vector,scale,method):
        ds=[vector(self.deltas[i]) for i in mapping]
        if any(math.sqrt(sum(x*x for x in d))>self.max_delta*scale for d in ds):raise ValueError('EGM displacement exceeds preview safety bound')
        self.mapped+=len(verts);self.methods.add(method)
        if getattr(self,'tri_base',False):
            # TRI is the statistical mean. The verified similarity transform
            # transfers it into the NIF's local coordinate frame. Do not add
            # the displacement to a second, independently authored mean.
            base=[vector(self.vertices[i]) for i in mapping]
            n=len(verts);offset=tuple(sum(p[j]-q[j] for p,q in zip(verts,base))/n for j in range(3))
            result=[tuple(q[j]+offset[j]+d[j] for j in range(3)) for q,d in zip(base,ds)]
            if any(math.dist(p,q)>self.max_delta*scale for p,q in zip(verts,result)):raise ValueError('TRI base plus EGM displacement exceeds preview safety bound')
            self.methods.add('TRI statistical base')
            return result
        return [tuple(a+b for a,b in zip(p,d)) for p,d in zip(verts,ds)]


def morph_for(library,path,coeff,tri_base=False):
    stem=path[:-4]
    return Morph(library.read_asset(stem+'.tri'),library.read_asset(stem+'.egm'),coeff,tri_base=tri_base)


def diagnostic_data(character):
    """Export only the geometry correspondence inputs for reproducible debugging.

    No textures, complete game files, personal paths or project data are included.
    """
    import hashlib
    from meshes import MeshLibrary,parse_nif,model_path
    from ftt.characters.native_facegen import effective
    head=next((r for r in character.original_resources if r.kind=='model' and r.label.split(' mesh')[0]=='Head'),None)
    if not head:raise ValueError('No resolved race head')
    library=MeshLibrary(character.library.root);path=model_path(head.path)
    result={'schema':1,'head':path,'shapes':[],'assets':{},'errors':[]}
    inputs={}
    for key,asset in (('nif',path),('tri',path[:-4]+'.tri'),('egm',path[:-4]+'.egm')):
        try:
            raw=library.read_asset(asset);inputs[key]=raw
            result['assets'][key]={'path':asset,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
        except (ValueError,OSError,struct.error) as exc:result['errors'].append(f'{key}: {exc}')
    class Probe:
        def map_geometry(self,verts,faces,uvs):
            result['shapes'].append({'vertices':verts,'faces':faces,'uvs':uvs})
            return verts
    if 'nif' in inputs:
        try:parse_nif(inputs['nif'],character_preview=True,bind_candidates=False,vertex_morph=Probe())
        except (ValueError,struct.error) as exc:result['errors'].append('NIF: '+str(exc))
    if 'tri' in inputs:
        try:
            verts,total=tri_vertices(inputs['tri']);result['tri']={'vertices':verts,'total':total}
            polys,corners=tri_surface(inputs['tri']);result['tri'].update(polys=polys,corners=corners)
        except (ValueError,struct.error) as exc:result['errors'].append('TRI: '+str(exc))
    if 'egm' in inputs and 'tri' in result:
        try:
            coeff=effective(character,False)
            delta,basis=egm_deltas(inputs['egm'],coeff,result['tri']['total'])
            result['egm']={'basis':basis,'combined_deltas':delta}
            combined,source,race=preview_geometry_coefficients(character,coeff)
            result['npc_geometry']={k:coeff[k] for k in ('FGGS','FGGA')}
            result['race_geometry']=race;result['geometry_source']=source
            result['egm']['race_inclusive_deltas']=egm_deltas(inputs['egm'],combined,result['tri']['total'])[0]
            result['preview_mode']=getattr(character,'facegen_basis_preview','Race + NIF')
        except (ValueError,struct.error) as exc:result['errors'].append('EGM: '+str(exc))
    return result
