"""Selection and UV brush-pattern coverage shared by preview and worker replay.
Selection/stencil settings are transient; only their resulting material masks persist.
"""
from collections import defaultdict
from dataclasses import dataclass
from math import cos, sin, radians, isfinite
import numpy as np
from PIL import Image, ImageFilter
from ftt.characters.face_paint import TILE, bary, inside


def hit_face(projection, x, y):
    x,y=int(x),int(y)
    if 0<=x<projection.w and 0<=y<projection.h:
        i=int(projection.owner[y,x])
        if i in projection.paintable:return i
    return None


class FaceGroups:
    """Edge-connected faces of the chosen texture slot, not other materials."""
    def __init__(self,mesh,ids):
        self.ids=frozenset(ids);self.faces=np.asarray(mesh.faces,dtype=int)
        self.uv=np.asarray(mesh.uvs,dtype=float);self.wrap=bool(getattr(mesh,'paint_repeat_uv',False))
        edges=defaultdict(list);parent={i:i for i in self.ids}
        def root(i):
            while parent[i]!=i:
                parent[i]=parent[parent[i]];i=parent[i]
            return i
        for i in self.ids:
            a,b,c=self.faces[i]
            for x,y in ((a,b),(b,c),(c,a)):
                key=(min(x,y),max(x,y));owners=edges[key]
                if owners:parent[root(i)]=root(owners[0])
                else:owners.append(i)
        groups=defaultdict(set)
        for i in self.ids:groups[root(i)].add(i)
        self.groups={}
        for g in groups.values():
            frozen=frozenset(g)
            for i in g:self.groups[i]=frozen
    def island(self,i):return self.groups.get(i,frozenset())
    def selection(self,ids):
        ids=tuple(sorted(self.ids.intersection(ids)))
        return Selection(self.uv[self.faces[list(ids)]],self.wrap)


class Selection:
    def __init__(self,triangles,wrap=False):
        self.triangles=np.asarray(triangles,dtype=float).copy();self.wrap=wrap;self._size=None;self._mask=None
    def copy(self):return Selection(self.triangles,self.wrap)
    def mask(self,size):
        size=tuple(size)
        if self._size==size:return self._mask
        w,h=size;out=np.zeros((h,w),dtype=np.uint8)
        for t in self.triangles:
            if not np.isfinite(t).all():continue
            lo=t.min(axis=0);hi=t.max(axis=0)
            if self.wrap:
                first=np.floor(lo);last=np.ceil(hi)
                if np.prod(last-first)>4096 or np.abs(t).max()>1000000:raise ValueError('Selected UV repeats exceed the safe rasterization limit.')
                offsets=((x,y) for y in range(int(first[1]),int(last[1])) for x in range(int(first[0]),int(last[0])))
            else:offsets=((0,0),)
            for ox,oy in offsets:
                uv=(t-(ox,oy))*(w,h)
                # Clip before converting to integers; untrusted UVs may be huge.
                a,b=np.floor(np.clip(uv.min(axis=0),0,(w,h))).astype(int)
                c,d=np.ceil(np.clip(uv.max(axis=0),0,(w,h))).astype(int)
                # Work in strips to bound temporary arrays at 8K.
                for y in range(b,d,TILE):
                    end=min(d,y+TILE)
                    yy,xx=np.ogrid[y:end,a:c];bc=bary(uv,xx+.5,yy+.5)
                    if bc is not None:out[y:end,a:c][inside(bc)]=255
        self._mask=Image.fromarray(out,'L');self._size=size;return self._mask
    def tile(self,size,key,shape):
        x,y=(k*TILE for k in key);h,w=shape
        return np.asarray(self.mask(size).crop((x,y,x+w,y+h)),dtype=np.float32)/255


@dataclass(frozen=True)
class Pattern:
    pixels: object
    scale: float=1.
    rotation: float=0.
    repeat: bool=True
    center: tuple=(.5,.5)
    def __post_init__(self):
        if not isfinite(self.scale) or not .25<=self.scale<=64 or not isfinite(self.rotation) or not -180<=self.rotation<=180 or len(self.center)!=2 or any(not isfinite(c) or not 0<=c<=1 for c in self.center):raise ValueError('Pattern scale: 0.25–64; rotation: −180–180; center: 0–1.')
        a=np.array(self.pixels,dtype=np.float32,copy=True)
        if a.ndim!=2 or not a.size or not np.isfinite(a).all():raise ValueError('Invalid grayscale pattern.')
        a=np.clip(a,0,1);a.setflags(write=False);object.__setattr__(self,'pixels',a)
    def tile(self,size,key,shape):
        w,h=size;th,tw=shape;x,y=(i*TILE for i in key);p=self.pixels;ph,pw=p.shape
        u=(np.arange(x,x+tw,dtype=np.float32)+.5)/w-self.center[0];v=(np.arange(y,y+th,dtype=np.float32)+.5)/h-self.center[1];r=radians(self.rotation);c,s=cos(r),sin(r)
        uu=(u[None,:]*c+v[:,None]*s)*self.scale+.5;vv=(-u[None,:]*s+v[:,None]*c)*self.scale+.5
        xx=uu*pw-.5;yy=vv*ph-.5;ix=np.floor(xx).astype(int);iy=np.floor(yy).astype(int);fx=xx-ix;fy=yy-iy
        def idx(a,n):return a%n if self.repeat else np.clip(a,0,n-1)
        x0,x1=idx(ix,pw),idx(ix+1,pw);y0,y1=idx(iy,ph),idx(iy+1,ph)
        out=(p[y0,x0]*(1-fx)+p[y0,x1]*fx)*(1-fy)+(p[y1,x0]*(1-fx)+p[y1,x1]*fx)*fy
        if not self.repeat:out*=((uu>=0)&(uu<1)&(vv>=0)&(vv<1))
        return out.astype(np.float32)


def builtin(name):
    rng=np.random.default_rng(1748)
    if name=='Speckle':
        a=(rng.random((128,128))>.65).astype(np.uint8)*255
        return Image.fromarray(a).filter(ImageFilter.GaussianBlur(.65))
    if name=='Grain':
        a=rng.integers(0,256,(32,128),dtype=np.uint8)
        return Image.fromarray(a).resize((128,128),Image.Resampling.BILINEAR)
    raise ValueError('Unknown brush pattern.')


def read_pattern(path):
    with Image.open(path) as im:
        if max(im.size)>4096:raise ValueError('Brush pattern images must be at most 4096 × 4096.')
        rgba=im.convert('RGBA');alpha=rgba.getchannel('A')
        return alpha if alpha.getextrema()!=(255,255) else rgba.convert('L')


def filtered(coverage,size,selection=None,pattern=None):
    out={}
    for key,mask in coverage.items():
        a=mask.copy()
        if selection is not None:a*=selection.tile(size,key,a.shape)
        if pattern is not None:a*=pattern.tile(size,key,a.shape)
        if a.any():out[key]=a
    return out


class MaskedProjection:
    """Filter coverage after mirror, independently at each texture resolution."""
    def __init__(self,projection,selection=None,pattern=None):
        self.projection=projection;self.selection=selection;self.pattern=pattern
    def worker_copy(self):return MaskedProjection(self.projection.worker_copy(),self.selection.copy() if self.selection is not None else None,self.pattern)
    def segment(self,*args):return filtered(self.projection.segment(*args),args[-1],self.selection,self.pattern)


def fill(doc,selection,pattern,color,opacity):
    """One undoable mask operation, tiled to bound float coverage memory."""
    mask=selection.mask(doc.image.size);box=mask.getbbox()
    if not box:return False
    doc.begin();changed=False
    try:
        for y in range(box[1]//TILE,(box[3]-1)//TILE+1):
            for x in range(box[0]//TILE,(box[2]-1)//TILE+1):
                key=(x,y);a=np.asarray(mask.crop(doc.box(key)),dtype=np.float32)/255
                if pattern is not None:a*=pattern.tile(doc.image.size,key,a.shape)
                if a.any():changed=doc.dab({key:a},color,opacity) or changed
        doc.finish()
    except Exception:
        doc.abort();raise
    return changed
