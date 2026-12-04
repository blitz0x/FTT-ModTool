"""Pixel-centred UV work areas for material coverage."""
from math import isfinite
import numpy as np
from PIL import Image, ImageChops
from ftt.characters.face_paint import TILE

class PolygonSelection:
    def __init__(self, points, inverted=False):
        self.points=tuple(tuple(map(float,p)) for p in points)
        if len(self.points)<3 or any(len(p)!=2 or any(not isfinite(x) or not 0<=x<=1 for x in p) for p in self.points):
            raise ValueError('A polygon needs at least three points within the texture.')
        self.inverted=bool(inverted);self._size=None;self._mask=None
    def copy(self):return PolygonSelection(self.points,self.inverted)
    def tile(self,size,key,shape):
        w,h=size;th,tw=shape;x,y=(i*TILE for i in key)
        if self._size==tuple(size):return np.asarray(self._mask.crop((x,y,x+tw,y+th)),dtype=np.float32)/255
        xx=(np.arange(x,x+tw,dtype=np.float64)+.5)/w
        yy=(np.arange(y,y+th,dtype=np.float64)+.5)/h
        inside=np.zeros((th,tw),dtype=bool)
        for (ax,ay),(bx,by) in zip(self.points,self.points[1:]+self.points[:1]):
            if ay==by:continue
            rows=(yy>=min(ay,by))&(yy<max(ay,by))
            if not rows.any():continue
            crossing=ax+(yy[rows]-ay)*(bx-ax)/(by-ay)
            inside[rows]^=xx[None,:]<crossing[:,None]
        if self.inverted:inside=~inside
        return inside.astype(np.float32)
    def mask(self,size):
        size=tuple(size)
        if self._size==size:return self._mask
        w,h=size;out=Image.new('L',size)
        for y in range(0,h,TILE):
            for x in range(0,w,TILE):
                shape=(min(TILE,h-y),min(TILE,w-x));a=self.tile(size,(x//TILE,y//TILE),shape)
                out.paste(Image.fromarray((a*255).astype(np.uint8)),(x,y))
        self._size=size;self._mask=out;return out

class CombinedSelection:
    def __init__(self,*parts):self.parts=parts
    def copy(self):return CombinedSelection(*(p.copy() for p in self.parts))
    def tile(self,size,key,shape):
        a=self.parts[0].tile(size,key,shape)
        for p in self.parts[1:]:a*=p.tile(size,key,shape)
        return a
    def mask(self,size):
        a=self.parts[0].mask(size)
        for p in self.parts[1:]:a=ImageChops.multiply(a,p.mask(size))
        return a

def combine(*parts):
    parts=tuple(p for p in parts if p is not None)
    return CombinedSelection(*parts) if len(parts)>1 else parts[0] if parts else None

def nearest_handle(points,x,y,radius=9):
    distances=[(px-x)**2+(py-y)**2 for px,py in points]
    i=min(range(len(distances)),key=distances.__getitem__) if distances else None
    return i if i is not None and distances[i]<=radius**2 else None

def nearest_edge(points,x,y,radius=10):
    best=radius**2;index=None
    for i,((ax,ay),(bx,by)) in enumerate(zip(points,points[1:]+points[:1])):
        dx,dy=bx-ax,by-ay;length=dx*dx+dy*dy
        if not length:continue
        t=max(0,min(1,((x-ax)*dx+(y-ay)*dy)/length));d=(x-ax-t*dx)**2+(y-ay-t*dy)**2
        if d<=best:best=d;index=i+1
    return index


def projected_protection(projection, selection):
    """RGBA overlay for protected visible texels; uses the same UV convention as paint.

    Work in small screen-row batches. No screen-space selection is stored,
    and hidden faces or faces belonging to another texture are never tinted.
    """
    p=projection;rgba=np.zeros((p.h,p.w,4),dtype=np.uint8)
    raster=None
    if isinstance(selection,WorkAreaSelection):
        w,h=selection.reference_size;scale=min(1,1024/max(w,h));raster=np.asarray(selection.mask((max(1,round(w*scale)),max(1,round(h*scale)))))
    for start in range(0,p.h,64):
        yy,x=np.nonzero(p.paintable_pixels[start:start+64]);y=yy+start
        if not len(x):continue
        ids=p.owner[y,x];tri=p.tris[ids,:,:2];a=tri[:,0];u=tri[:,1]-a;v=tri[:,2]-a
        d=u[:,0]*v[:,1]-u[:,1]*v[:,0];safe=np.abs(d)>1e-10
        x=x[safe];y=y[safe];ids=ids[safe];a=a[safe];u=u[safe];v=v[safe];d=d[safe]
        dx=x+.5-a[:,0];dy=y+.5-a[:,1]
        b=(dx*v[:,1]-dy*v[:,0])/d;c=(u[:,0]*dy-u[:,1]*dx)/d
        uv=p.uv[p.faces[ids]];uv=uv[:,0]*(1-b-c)[:,None]+uv[:,1]*b[:,None]+uv[:,2]*c[:,None]
        if p.wrap:uv%=1
        xx,yy=uv.T;valid=np.isfinite(uv).all(axis=1)&(xx>=0)&(xx<=1)&(yy>=0)&(yy<=1)
        if raster is not None:
            rh,rw=raster.shape;ids=np.flatnonzero(valid);coverage=np.zeros(len(x),dtype=np.float32)
            coverage[ids]=raster[np.minimum(rh-1,(yy[ids]*rh).astype(int)),np.minimum(rw-1,(xx[ids]*rw).astype(int))]/255
            rgba[y,x,:3]=(14,20,30);rgba[y,x,3]=np.rint(120*(1-coverage)).astype(np.uint8);continue
        inside=np.zeros(len(x),dtype=bool)
        for (ax,ay),(bx,by) in zip(selection.points,selection.points[1:]+selection.points[:1]):
            if ay==by:continue
            inside^=(yy>=min(ay,by))&(yy<max(ay,by))&(xx<ax+(yy-ay)*(bx-ax)/(by-ay))
        allowed=valid&(~inside if selection.inverted else inside)
        rgba[y[~allowed],x[~allowed]]=(14,20,30,120)
    return Image.fromarray(rgba)

# Work-area recipes store geometry, not a resolution-specific bitmap. The
# distances are expressed in pixels of the original authored texture.
from copy import deepcopy
from PIL import ImageFilter

OPERATIONS=('Add','Subtract','Intersect')
MAX_EDGE=64

def validate_recipe(area,depth=0,budget=None):
    if budget is None:budget=[64]
    budget[0]-=1
    if depth>8 or budget[0]<0 or not isinstance(area,dict) or not {'points','mode'}<=set(area) or set(area)-{'points','mode','operations','grow','feather'}:
        raise ValueError('Invalid or overly complex work area.')
    if area['mode'] not in ('Paint inside','Protect inside') or not isinstance(area['points'],list) or len(area['points'])>512:
        raise ValueError('Invalid work area boundary.')
    PolygonSelection(area['points'])
    for key,lo in [('grow',-MAX_EDGE),('feather',0)]:
        v=area.get(key,0)
        if type(v) is not int or not lo<=v<=MAX_EDGE:raise ValueError('Invalid work area edge adjustment.')
    ops=area.get('operations',[])
    if not isinstance(ops,list) or len(ops)>16:raise ValueError('Too many combined work areas.')
    for item in ops:
        if not isinstance(item,dict) or set(item)!={'operation','area'} or item['operation'] not in OPERATIONS:raise ValueError('Invalid work area operation.')
        validate_recipe(item['area'],depth+1,budget)


def _max_axis(a,r,outside):
    # Separable square morphology with a linear-time prefix/suffix max filter.
    # Process strips so even 8K masks do not allocate huge intermediate arrays.
    if not r:return a
    width=a.shape[1];k=2*r+1;out=np.empty_like(a)
    for y in range(0,len(a),128):
        rows=a[y:y+128];n=width+2*r;extra=(-n)%k
        padded=np.pad(rows,((0,0),(r,r+extra)),constant_values=outside)
        blocks=padded.reshape(len(rows),-1,k)
        pre=np.maximum.accumulate(blocks,axis=2).reshape(len(rows),-1)
        post=np.maximum.accumulate(blocks[:,:,::-1],axis=2)[:,:,::-1].reshape(len(rows),-1)
        out[y:y+len(rows)]=np.maximum(post[:,:width],pre[:,k-1:k-1+width])
    return out


def adjust_mask(mask,grow,feather):
    if grow:
        a=np.asarray(mask);erosion=grow<0;r=abs(grow)
        if erosion:a=255-a
        a=_max_axis(_max_axis(a,r,255 if erosion else 0).T,r,255 if erosion else 0).T
        mask=Image.fromarray(255-a if erosion else a)
    if feather:
        # Inward-only feather: outside pixels stay exactly zero. Erode first
        # to make the transition span the requested distance inside the edge.
        r=max(1,round(feather/2));a=255-np.asarray(mask)
        inner=Image.fromarray(255-_max_axis(_max_axis(a,r,255).T,r,255).T)
        mask=ImageChops.darker(mask,inner.filter(ImageFilter.GaussianBlur(max(.5,feather/2))))
    return mask


class WorkAreaSelection:
    def __init__(self,recipe,reference_size):
        validate_recipe(recipe);self.recipe=deepcopy(recipe);self.reference_size=tuple(reference_size)
        self.points=tuple(tuple(p) for p in recipe['points']);self.inverted=recipe['mode']=='Protect inside';self._cache={}
    def copy(self):
        clone=WorkAreaSelection(self.recipe,self.reference_size);clone._cache=self._cache;return clone
    def _evaluate(self,recipe,size):
        mask=PolygonSelection(recipe['points'],recipe['mode']=='Protect inside').mask(size)
        for op in recipe.get('operations',[]):
            other=self._evaluate(op['area'],size)
            action=op['operation']
            if action=='Add':mask=ImageChops.lighter(mask,other)
            elif action=='Subtract':mask=ImageChops.subtract(mask,other)
            else:mask=ImageChops.darker(mask,other)
        scale=max(size)/max(self.reference_size)
        grow=round(recipe.get('grow',0)*scale);feather=recipe.get('feather',0)*scale
        return adjust_mask(mask,grow,feather)
    def mask(self,size):
        size=tuple(size)
        if size not in self._cache:self._cache[size]=self._evaluate(self.recipe,size)
        return self._cache[size]
    def tile(self,size,key,shape):
        th,tw=shape;x,y=(i*TILE for i in key)
        return np.asarray(self.mask(size).crop((x,y,x+tw,y+th)),dtype=np.float32)/255


def work_area_selection(recipe,reference_size):
    if not any(recipe.get(k) for k in ('operations','grow','feather')):
        return PolygonSelection(recipe['points'],recipe['mode']=='Protect inside')
    return WorkAreaSelection(recipe,reference_size)
