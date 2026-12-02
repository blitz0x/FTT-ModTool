"""Screen-space brush projected through the actual head UVs. No mesh edits."""
from collections import OrderedDict
import numpy as np
from PIL import Image

TILE=128
HISTORY_BYTES=64*1024*1024


def bary(t,x,y):
    a,b,c=t;u=b-a;v=c-a;d=u[0]*v[1]-u[1]*v[0]
    if abs(d)<1e-10:return None
    s=((x-a[0])*v[1]-(y-a[1])*v[0])/d
    q=(u[0]*(y-a[1])-u[1]*(x-a[0]))/d
    return 1-s-q,s,q


def inside(b):return (b[0]>=-1e-6)&(b[1]>=-1e-6)&(b[2]>=-1e-6)


class Projection:
    """Cache the frontmost surface at screen pixel centers, including eye occluders."""
    def __init__(self,mesh,camera,face_ids):
        self.w,self.h=camera.width,camera.height
        self.xyz=np.array([camera.project(*p) for p in mesh.vertices],dtype=float)
        self.faces=np.asarray(mesh.faces,dtype=int);self.uv=np.asarray(mesh.uvs,dtype=float)
        self.paint_ids=np.asarray(list(face_ids),dtype=int);self.wrap=bool(getattr(mesh,"paint_repeat_uv",False))
        self.tris=self.xyz[self.faces];self.lo=self.tris[:,:,:2].min(axis=1);self.hi=self.tris[:,:,:2].max(axis=1)
        self.depth=np.full((self.h,self.w),np.inf,dtype=np.float32)
        self.owner=np.full((self.h,self.w),-1,dtype=np.int32)
        for i,t in enumerate(self.tris):
            x0,y0=np.maximum(0,np.floor(self.lo[i]).astype(int));x1,y1=np.minimum((self.w,self.h),np.ceil(self.hi[i]).astype(int))
            if x1<=x0 or y1<=y0:continue
            y,x=np.ogrid[y0:y1,x0:x1];b=bary(t[:,:2],x+.5,y+.5)
            if b is None:continue
            z=sum(b[j]*t[j,2] for j in range(3));sub=self.depth[y0:y1,x0:x1];take=inside(b)&(z<sub)
            sub[take]=z[take];self.owner[y0:y1,x0:x1][take]=i
        self.paintable=set(self.paint_ids.tolist());self.paintable_pixels=np.isin(self.owner,self.paint_ids)
        self._cache=OrderedDict();self._cache_bytes=0;self.cache_limit=48*1024*1024
        self.candidates=self.paint_ids

    def worker_copy(self):
        # Screen ownership and vertex arrays are immutable. Each thread has its own cache.
        from copy import copy
        p=copy(self);p._cache=OrderedDict();p._cache_bytes=0;return p

    def hit_uv(self,x,y):
        ix,iy=int(x),int(y)
        if not (0<=ix<self.w and 0<=iy<self.h):return None
        i=int(self.owner[iy,ix])
        if i not in self.paintable:return None
        b=bary(self.tris[i,:,:2],ix+.5,iy+.5)
        if b is None:return None
        uv=sum(b[j]*self.uv[self.faces[i,j]] for j in range(3))
        return tuple(uv%1 if self.wrap else uv)

    def _samples(self,i,size,tx,ty,ox=0,oy=0):
        """Cache visible UV texels and their projected screen positions by tile."""
        key=(size,int(i),tx,ty,ox,oy)
        if key in self._cache:
            self._cache.move_to_end(key);return self._cache[key]
        w,h=size;t=self.tris[i];uv=(self.uv[self.faces[i]]-np.array([ox,oy]))*np.array([w,h]);result=None
        if np.isfinite(uv).all():
            x0,y0=np.maximum((tx*TILE,ty*TILE),np.floor(uv.min(axis=0)).astype(int));x1,y1=np.minimum((min(w,(tx+1)*TILE),min(h,(ty+1)*TILE)),np.ceil(uv.max(axis=0)).astype(int))
            if x1>x0 and y1>y0:
                yy,xx=np.ogrid[y0:y1,x0:x1];bc=bary(uv,xx+.5,yy+.5)
                if bc is not None:
                    sx,sy,sz=(sum(bc[j]*t[j,k] for j in range(3)) for k in range(3))
                    ix=np.floor(sx).astype(int);iy=np.floor(sy).astype(int)
                    onscreen=(ix>=0)&(ix<self.w)&(iy>=0)&(iy<self.h);ix=np.clip(ix,0,self.w-1);iy=np.clip(iy,0,self.h-1)
                    owner=self.owner[iy,ix];depth=self.depth[iy,ix]
                    slope=bary(t[:,:2],np.array([0,1,0]),np.array([0,0,1]))
                    if slope is not None:
                        z0=sum(slope[j]*t[j,2] for j in range(3));tol=min(.25,.55*(abs(z0[1]-z0[0])+abs(z0[2]-z0[0]))+1e-4)
                        valid=inside(bc)&onscreen&((owner==i)|((owner>=0)&(np.abs(depth-sz)<=tol)&self.paintable_pixels[iy,ix]))
                        if valid.any():
                            ry,rx=np.nonzero(valid);width=min(TILE,w-tx*TILE)
                            result=((ry+y0-ty*TILE)*width+rx+x0-tx*TILE).astype(np.int32),sx[valid].astype(np.float32),sy[valid].astype(np.float32)
        cost=128+sum(a.nbytes for a in result) if result is not None else 128
        self._cache[key]=result;self._cache_bytes+=cost
        while self._cache_bytes>self.cache_limit and len(self._cache)>1:
            _,old=self._cache.popitem(last=False);self._cache_bytes-=128+sum(a.nbytes for a in old) if old is not None else 128
        return result

    def coverage(self,x,y,radius,hardness,size):
        return self.segment(x,y,x,y,radius,hardness,size)

    def segment(self,x,y,end_x,end_y,radius,hardness,size):
        """Continuous swept circular brush; no interpolated Python dabs or gaps."""
        w,h=size;r=max(1.,radius);tiles={};dx=end_x-x;dy=end_y-y;length=dx*dx+dy*dy
        left,right=min(x,end_x)-r,max(x,end_x)+r;top,bottom=min(y,end_y)-r,max(y,end_y)+r
        candidates=self.candidates
        ids=candidates[(self.lo[candidates,0]<right)&(self.hi[candidates,0]>left)&(self.lo[candidates,1]<bottom)&(self.hi[candidates,1]>top)]
        corners=np.array([[left,top],[right,top],[left,bottom],[right,bottom]])
        for i in ids:
            t=self.tris[i];uv=self.uv[self.faces[i]]*np.array([w,h]);b=bary(t[:,:2],corners[:,0],corners[:,1])
            if b is None or not np.isfinite(uv).all():continue
            p=sum(b[j][:,None]*uv[j] for j in range(3));lo=np.maximum(uv.min(axis=0),p.min(axis=0));hi=np.minimum(uv.max(axis=0),p.max(axis=0))
            if self.wrap:
                first=np.floor(lo/np.array([w,h])).astype(int);last=np.ceil(hi/np.array([w,h])).astype(int)
                offsets=((ox,oy) for oy in range(first[1],last[1]) for ox in range(first[0],last[0]))
            else:offsets=((0,0),)
            for ox,oy in offsets:
                offset=np.array([ox*w,oy*h])
                x0,y0=np.maximum(0,np.floor(lo-offset).astype(int));x1,y1=np.minimum((w,h),np.ceil(hi-offset).astype(int))
                if x1<=x0 or y1<=y0:continue
                for ty in range(y0//TILE,(y1-1)//TILE+1):
                    for tx in range(x0//TILE,(x1-1)//TILE+1):
                        samples=self._samples(i,size,tx,ty,ox,oy)
                        if samples is None:continue
                        index,sx,sy=samples;ax=sx-x;ay=sy-y
                        if length>1e-8:
                            fraction=np.clip((ax*dx+ay*dy)/length,0,1);ax=ax-fraction*dx;ay=ay-fraction*dy
                        d2=ax*ax+ay*ay;valid=d2<r*r
                        if not valid.any():continue
                        weight=np.clip((1-np.sqrt(d2[valid])/r)/max(.001,1-hardness),0,1)
                        key=(tx,ty);tile=tiles.get(key)
                        if tile is None:tile=tiles[key]=np.zeros((min(TILE,h-ty*TILE),min(TILE,w-tx*TILE)),dtype=np.float32)
                        flat=tile.ravel();idx=index[valid];flat[idx]=np.maximum(flat[idx],weight)
        return tiles


class UVProjection:
    """Paint in a displayed UV rectangle; resolution-independent replay."""
    def __init__(self,bounds):
        self.bounds=tuple(bounds)
    def worker_copy(self):return UVProjection(self.bounds)
    def hit_uv(self,x,y):
        l,t,r,b=self.bounds
        if not (l<=x<r and t<=y<b):return None
        return (x-l)/(r-l),(y-t)/(b-t)
    def segment(self,x,y,end_x,end_y,radius,hardness,size):
        l,t,r,b=self.bounds;w,h=size;sx=(r-l)/w;sy=(b-t)/h
        radius=max(1.,radius);dx=end_x-x;dy=end_y-y;length=dx*dx+dy*dy
        x0=max(0,int(np.floor((min(x,end_x)-radius-l)/sx)));x1=min(w,int(np.ceil((max(x,end_x)+radius-l)/sx)))
        y0=max(0,int(np.floor((min(y,end_y)-radius-t)/sy)));y1=min(h,int(np.ceil((max(y,end_y)+radius-t)/sy)))
        tiles={}
        if x1<=x0 or y1<=y0:return tiles
        for ty in range(y0//TILE,(y1-1)//TILE+1):
            for tx in range(x0//TILE,(x1-1)//TILE+1):
                a,c=tx*TILE,ty*TILE;tw,th=min(TILE,w-a),min(TILE,h-c)
                yy,xx=np.ogrid[c:c+th,a:a+tw];ax=(xx+.5)*sx+l-x;ay=(yy+.5)*sy+t-y
                if length>1e-8:
                    f=np.clip((ax*dx+ay*dy)/length,0,1);ax=ax-f*dx;ay=ay-f*dy
                mask=np.clip((1-np.sqrt(ax*ax+ay*ay)/radius)/max(.001,1-hardness),0,1).astype(np.float32)
                if mask.any():tiles[tx,ty]=mask
        return tiles


class MirrorProjection:
    """Mirror coverage around a configurable U axis, not the screen center.
    Merge overlap before blending so the centerline never doubles opacity.
    """
    def __init__(self,projection,axis=.5):self.projection=projection;self.axis=max(0.,min(1.,float(axis)))
    def worker_copy(self):return MirrorProjection(self.projection.worker_copy(),self.axis)
    def segment(self,*args):
        size=args[-1];w,h=size;source=self.projection.segment(*args);out={k:v.copy() for k,v in source.items()}
        # Pixel centers reflect about axis*w. Round to the nearest texel.
        pivot=round(2*self.axis*w)-1
        for (tx,ty),mask in source.items():
            lo=pivot-(tx*TILE+mask.shape[1]-1);hi=lo+mask.shape[1];start=max(0,lo);end=min(w,hi)
            if end<=start:continue
            flipped=mask[:,::-1]
            for dst in range(start//TILE,(end-1)//TILE+1):
                a=max(start,dst*TILE);b=min(end,(dst+1)*TILE);key=(dst,ty)
                tile=out.get(key)
                if tile is None:tile=out[key]=np.zeros((mask.shape[0],min(TILE,w-dst*TILE)),dtype=np.float32)
                region=tile[:,a-dst*TILE:b-dst*TILE];np.maximum(region,flipped[:,a-lo:b-lo],out=region)
        return out


class PaintDocument:
    """Full-resolution RGBA working image with bounded tile-based stroke history."""
    def __init__(self,image):
        self.image=image.convert('RGBA');self.undo_stack=[];self.redo_stack=[];self.pending={};self.weights={};self.dirty=set();self.active=False;self.revision=0;self.serial=0
    def take_dirty(self):
        if not self.dirty:return None
        boxes=[self.box(k) for k in self.dirty];self.dirty.clear()
        return min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)
    def box(self,key):
        x,y=(i*TILE for i in key);return x,y,min(x+TILE,self.image.width),min(y+TILE,self.image.height)
    def begin(self):self.finish();self.active=True;self.pending={};self.weights={}
    def dab(self,coverage,color,opacity):
        if not self.active:self.begin()
        changed=False
        for key,mask in coverage.items():
            box=self.box(key);before=self.pending.get(key)
            old_weight=self.weights.get(key);weight=np.asarray(mask,dtype=np.float32)*max(0,min(1,opacity))
            if old_weight is not None:
                weight=np.maximum(old_weight,weight)
                if np.array_equal(weight,old_weight):continue
            if before is None:before=self.image.crop(box)
            a=np.array(before);w=weight[...,None];rgb=np.rint(a[:,:,:3]*(1-w)+np.asarray(color,dtype=np.float32)*w).astype(np.uint8)
            if np.array_equal(rgb,a[:,:,:3]) and old_weight is None:continue
            self.pending[key]=before;self.weights[key]=weight
            a[:,:,:3]=rgb;self.image.paste(Image.fromarray(a),box);self.dirty.add(key);changed=True
        return changed
    def finish(self):
        if self.pending:
            self.serial+=1;after=self.serial
            record=(self.revision,after,[(k,v,self.image.crop(self.box(k))) for k,v in self.pending.items()]);self.undo_stack.append(record);self.redo_stack.clear();self.revision=after
            while len(self.undo_stack)>1 and sum(sum(a.width*a.height*8 for _,a,b in r[2]) for r in self.undo_stack)>HISTORY_BYTES:self.undo_stack.pop(0)
        self.pending={};self.weights={};self.active=False
    def undo(self):
        self.finish()
        if not self.undo_stack:return False
        r=self.undo_stack.pop()
        for k,a,b in r[2]:self.image.paste(a,self.box(k));self.dirty.add(k)
        self.revision=r[0];self.redo_stack.append(r);return True
    def redo(self):
        self.finish()
        if not self.redo_stack:return False
        r=self.redo_stack.pop()
        for k,a,b in r[2]:self.image.paste(b,self.box(k));self.dirty.add(k)
        self.revision=r[1];self.undo_stack.append(r);return True


def replay_stroke(doc,projection,points,settings,preview_size):
    """Worker-only full-resolution stroke. On failure, restore every touched tile."""
    radius,hardness,color,opacity=settings;doc.begin()
    try:
        last=points[0];combined={}
        for point in points:
            for key,mask in projection.segment(*last,*point,radius,hardness,doc.image.size).items():
                if key in combined:np.maximum(combined[key],mask,out=combined[key])
                else:combined[key]=mask
            last=point
        doc.dab(combined,color,opacity);doc.finish();doc.take_dirty()
    except Exception:
        if hasattr(doc,"abort"):doc.abort()
        else:
            for key,image in doc.pending.items():doc.image.paste(image,doc.box(key))
            doc.pending={};doc.weights={};doc.active=False
        doc.take_dirty();raise
    return doc.image.resize(preview_size,Image.Resampling.BOX) if preview_size is not None else None
