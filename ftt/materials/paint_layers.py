"""Sparse non-destructive diffuse layers. The base texture's alpha is never edited."""
from dataclasses import dataclass, field, replace
import io, json, zipfile, os, tempfile
import numpy as np
from PIL import Image, ImageFilter
from ftt.characters.face_paint import PaintDocument, TILE, HISTORY_BYTES

MAX_LAYERS=24

@dataclass(frozen=True)
class TransferBrush:
    """Fixed UV offset for a stroke, resolution-independent for worker replay."""
    mode:str
    du:float
    dv:float

@dataclass
class Layer:
    uid:int
    name:str
    visible:bool=True
    opacity:int=100
    paint:dict=field(default_factory=dict)
    mask:dict=field(default_factory=dict)
    selection:bool=False

class LayerDocument(PaintDocument):
    def __init__(self,image):
        super().__init__(image);self.base=self.image.copy();self.layers=[Layer(1,'Makeup')];self.selected=1;self.target='Paint';self.next_uid=2;self.snapshot=None;self._proxy_base=None;self._proxy_cache={};self._frozen={};self._transfer_cache={}
    def layer(self):return next(l for l in self.layers if l.uid==self.selected)
    def state(self):return [replace(l,paint=l.paint.copy(),mask=l.mask.copy()) for l in self.layers]
    def keys(self,layers=None):return set().union(*(l.paint.keys() for l in (self.layers if layers is None else layers)))
    def tile(self,layer,key,target):
        data=layer.paint if target=='Paint' else layer.mask
        b=self.box(key);return data.get(key) or Image.new('RGBA' if target=='Paint' else 'L',(b[2]-b[0],b[3]-b[1]),0 if target=='Paint' else 255)
    def selection_layer(self):
        return next((l for l in self.layers if l.selection),None)
    def render_tile(self,key,exclude_selection=False):
        b=self.box(key);base=self.base.crop(b);out=base.copy();out.putalpha(255)
        for l in self.layers:
            if exclude_selection and l.selection:continue
            p=l.paint.get(key)
            if p is None or not l.visible or not l.opacity:continue
            p=p.copy();a=np.asarray(p.getchannel('A'),dtype=np.float32)*(l.opacity/100)
            if key in l.mask:a*=np.asarray(l.mask[key],dtype=np.float32)/255
            p.putalpha(Image.fromarray(np.rint(a).astype(np.uint8)));out=Image.alpha_composite(out,p)
        out.putalpha(base.getchannel('A'));return out
    def composite(self,keys):
        for key in keys:
            self.image.paste(self.render_tile(key),self.box(key));self.dirty.add(key)
    def accept_ai(self,uid,revision,paint,name):
        """Replace the temporary selection with an ordinary, undoable layer."""
        self.finish();l=self.selection_layer()
        if l is None or l.uid!=uid or self.revision!=revision:raise ValueError('AI selection changed; regenerate.')
        if not paint:raise ValueError('AI result is empty.')
        before=self.state();keys=set(l.paint)|set(paint)
        self.layers.remove(l);self.layers.append(Layer(self.next_uid,str(name)[:80],paint=paint));self.selected=self.next_uid;self.next_uid+=1;self.target='Paint'
        self.composite(keys);self.commit(before,keys,sum(p.width*p.height*4 for p in list(l.paint.values())+list(paint.values())));return True
    def begin(self):
        self.finish();self.active=True;self.snapshot=self.state();self.pending={};self.weights={};self._frozen={};self._transfer_cache={}
    def frozen_crop(self,box):
        """Read the composite as it was before this stroke, without copying the whole texture."""
        x,y,r,b=box;im=self.image.crop(box)
        for ty in range(y//TILE,(b-1)//TILE+1):
            for tx in range(x//TILE,(r-1)//TILE+1):
                old=self._frozen.get((tx,ty))
                if old is not None:im.paste(old,(tx*TILE-x,ty*TILE-y))
        return im
    def transfer_tile(self,key,brush):
        cached=self._transfer_cache.get(key)
        if cached is not None:return cached
        x,y,r,b=self.box(key);w,h=self.image.size;dx=round(brush.du*w);dy=round(brush.dv*h)
        yy,xx=np.ogrid[y:b,x:r];valid=(xx+dx>=0)&(xx+dx<w)&(yy+dy>=0)&(yy+dy<h)
        # Edge extension for the low-pass filter; source pixels outside the image are never painted.
        pad=max(2,round(max(w,h)*.012)) if brush.mode=='Heal' else 0
        def region(ox,oy):
            xs=np.clip(np.arange(x+ox-pad,r+ox+pad),0,w-1);ys=np.clip(np.arange(y+oy-pad,b+oy+pad),0,h-1)
            a=np.asarray(self.frozen_crop((int(xs[0]),int(ys[0]),int(xs[-1])+1,int(ys[-1])+1)).convert('RGB'))
            return a[(ys-ys[0])[:,None],(xs-xs[0])[None,:]]
        src=region(dx,dy)
        if pad:
            radius=pad/3;dst=region(0,0)
            low=lambda a:np.asarray(Image.fromarray(a).filter(ImageFilter.GaussianBlur(radius)),dtype=np.float32)
            src=np.clip(src.astype(np.float32)-low(src)+low(dst),0,255)[pad:-pad,pad:-pad]
        result=(src,valid);self._transfer_cache[key]=result
        if len(self._transfer_cache)>64:self._transfer_cache.pop(next(iter(self._transfer_cache)))
        return result
    def dab(self,coverage,color,opacity):
        if not self.active:self.begin()
        l=self.layer();data=l.paint if self.target=='Paint' else l.mask;changed=set();transfer=isinstance(color,TransferBrush)
        if transfer and self.target!='Paint':raise ValueError('Clone and Heal require a paint layer, not a mask.')
        for key,mask in coverage.items():
            weight=np.asarray(mask,dtype=np.float32)*max(0,min(1,opacity));old=self.weights.get(key)
            rgb_source=color
            if transfer:
                rgb_source,valid=self.transfer_tile(key,color);weight=weight*valid
                if not weight.any():continue
            if old is not None:
                weight=np.maximum(weight,old)
                if np.array_equal(weight,old):continue
            before=self.pending.get(key)
            if before is None:before=self.tile(l,key,self.target)
            a=np.array(before)
            if self.target=='Paint':
                # Straight-alpha source-over against the pre-stroke tile.
                old_a=a[:,:,3].astype(np.float32)/255;new_a=weight+old_a*(1-weight)
                numer=a[:,:,:3]*((1-weight)*old_a)[...,None]+np.asarray(rgb_source,dtype=np.float32)*weight[...,None]
                rgb=np.divide(numer,new_a[...,None],out=np.zeros_like(numer),where=new_a[...,None]>0)
                a[:,:,:3]=np.rint(rgb).clip(0,255).astype(np.uint8);a[:,:,3]=np.rint(new_a*255).astype(np.uint8)
            else:
                value=0 if self.target=='Hide' else 255
                a=np.rint(a*(1-weight)+value*weight).astype(np.uint8)
            if old is None and np.array_equal(a,np.asarray(before)):continue
            if transfer and key not in self._frozen:self._frozen[key]=self.image.crop(self.box(key))
            self.pending[key]=before;self.weights[key]=weight;data[key]=Image.fromarray(a);changed.add(key)
        self.composite(changed);return bool(changed)
    def commit(self,before,keys,cost=0):
        self.serial+=1;self.undo_stack.append((self.revision,self.serial,before,self.state(),set(keys),cost));self.revision=self.serial;self.redo_stack.clear()
        while len(self.undo_stack)>1 and (len(self.undo_stack)>100 or sum(r[5] for r in self.undo_stack)>HISTORY_BYTES):self.undo_stack.pop(0)
    def finish(self):
        if self.pending:self.commit(self.snapshot,self.pending,sum(p.width*p.height*8 for p in self.pending.values()))
        self.pending={};self.weights={};self.snapshot=None;self.active=False;self._frozen={};self._transfer_cache={}
    def abort(self):
        if self.snapshot is not None:
            keys=set(self.pending);self.layers=self.snapshot;self.composite(keys)
        self.pending={};self.weights={};self.snapshot=None;self.active=False;self._frozen={};self._transfer_cache={}
    def restore(self,state,keys):
        self.layers=[replace(l,paint=l.paint.copy(),mask=l.mask.copy()) for l in state]
        if self.selected not in [l.uid for l in self.layers]:self.selected=self.layers[-1].uid
        self.composite(keys)
    def undo(self):
        self.finish()
        if not self.undo_stack:return False
        r=self.undo_stack.pop();self.restore(r[2],r[4]);self.revision=r[0];self.redo_stack.append(r);return True
    def redo(self):
        self.finish()
        if not self.redo_stack:return False
        r=self.redo_stack.pop();self.restore(r[3],r[4]);self.revision=r[1];self.undo_stack.append(r);return True
    def stamp(self,spec,uv,mirror_axis=None):
        """One new editable layer and one history operation per placement."""
        from ftt.materials.paint_presets import stamp_tiles
        self.finish()
        if len(self.layers)>=MAX_LAYERS:raise ValueError('Layer limit reached (24). Delete an existing layer first.')
        paint=stamp_tiles(self,spec,uv,mirror_axis)
        if not paint:return False
        before=self.state();layer=Layer(self.next_uid,spec.name.split(' / ',1)[-1],paint=paint)
        self.layers.append(layer);self.selected=layer.uid;self.next_uid+=1;self.target='Paint'
        self.composite(paint);self.commit(before,paint,sum(p.width*p.height*4 for p in paint.values()));return True
    def edit(self,action,value=None):
        self.finish();before=self.state();l=self.layer();keys=set(l.paint);cost=0
        if action in ('add','selection'):
            if action=='selection' and self.selection_layer() is not None:raise ValueError('An AI selection already exists.')
            if len(self.layers)>=MAX_LAYERS:raise ValueError('Layer limit reached (24).')
            self.layers.append(Layer(self.next_uid,'AI selection' if action=='selection' else str(value or 'Layer '+str(self.next_uid))[:80],selection=action=='selection'));
            if action=='selection':self.target='Paint'
            self.selected=self.next_uid;self.next_uid+=1;keys=set()
        elif action=='delete':
            if len(self.layers)==1:raise ValueError('Keep at least one paint layer.')
            self.layers.remove(l);self.selected=self.layers[-1].uid;cost=sum(p.width*p.height*4 for p in l.paint.values())+sum(p.width*p.height for p in l.mask.values())
        elif action=='rename':
            name=str(value).strip()[:80]
            if not name or l.name==name:return False
            l.name=name;keys=set()
        elif action=='visibility':l.visible=not l.visible
        elif action=='opacity':
            opacity=max(0,min(100,int(value)))
            if opacity==l.opacity:return False
            l.opacity=opacity
        elif action in ('up','down'):
            i=self.layers.index(l);j=i+(1 if action=='up' else -1)
            if not 0<=j<len(self.layers):return False
            self.layers[i],self.layers[j]=self.layers[j],self.layers[i]
        elif action=='reset_mask':
            if not l.mask:return False
            cost=sum(p.width*p.height for p in l.mask.values());l.mask={}
        else:raise ValueError('Unknown layer action')
        self.composite(keys);self.commit(before,keys,cost);return True
    def proxy(self,size):
        """Downsample sparse layer regions, not full-size blank layer canvases."""
        if self._proxy_base is None or self._proxy_base.size!=size:
            self._proxy_base=self.base.resize(size,Image.Resampling.BOX);self._proxy_cache={}
        out=LayerDocument(self._proxy_base);out.layers=[];sw,sh=self.base.size;dw,dh=size;new_cache={}
        for l in self.layers:
            q=replace(l,paint={},mask={});out.layers.append(q)
            for attr,mode,default in [('paint','RGBA',0),('mask','L',255)]:
                source=getattr(l,attr);dest=getattr(q,attr);needed=set()
                for key in source:
                    x,y,r,b=self.box(key);a=int(x*dw/sw);c=int(y*dh/sh);e=min(dw,int(np.ceil(r*dw/sw)));f=min(dh,int(np.ceil(b*dh/sh)))
                    for ty in range(c//TILE,(f-1)//TILE+1):
                        for tx in range(a//TILE,(e-1)//TILE+1):needed.add((tx,ty))
                for key in needed:
                    x,y,r,b=out.box(key);left,top=x*sw/dw,y*sh/dh;right,bottom=r*sw/dw,b*sh/dh;ix,iy=int(left),int(top);ir,ib=int(np.ceil(right)),int(np.ceil(bottom))
                    refs=tuple(((tx,ty),source[(tx,ty)]) for ty in range(iy//TILE,(ib-1)//TILE+1) for tx in range(ix//TILE,(ir-1)//TILE+1) if (tx,ty) in source);ck=(l.uid,attr,key);cached=self._proxy_cache.get(ck)
                    if cached is not None and len(refs)==len(cached[0]) and all(a==b and p is q for (a,p),(b,q) in zip(refs,cached[0])):dest[key]=cached[1]
                    else:
                        im=Image.new(mode,(ir-ix,ib-iy),default)
                        for (tx,ty),p in refs:im.paste(p,(tx*TILE-ix,ty*TILE-iy))
                        dest[key]=im.resize((r-x,b-y),Image.Resampling.BOX,box=(left-ix,top-iy,right-ix,bottom-iy))
                    new_cache[ck]=(refs,dest[key])
        self._proxy_cache=new_cache;out.selected=self.selected;out.next_uid=self.next_uid;out.target=self.target;out.image=self.image.resize(size,Image.Resampling.BOX);return out

    def write_archive(self,target):
        """Write the same lossless layer representation to a path or byte stream."""
        def png(z,name,image):
            b=io.BytesIO();image.save(b,'PNG');z.writestr(name,b.getvalue())
        if sum(p.width*p.height*channels for l in self.layers for data,channels in ((l.paint,4),(l.mask,1)) for p in data.values())>512*1024*1024:raise ValueError("Layer archive exceeds 512 MB of decoded paint and mask data.")
        with zipfile.ZipFile(target,'w',zipfile.ZIP_STORED) as z:
            png(z,'base.png',self.base);meta={'version':2 if self.selection_layer() else 1,'size':self.base.size,'selected':self.selected,'layers':[]}
            for l in self.layers:
                item={'uid':l.uid,'name':l.name,'visible':l.visible,'opacity':l.opacity,'paint':[],'mask':[],'selection':l.selection};meta['layers'].append(item)
                for attr in ('paint','mask'):
                    for key,im in getattr(l,attr).items():
                        item[attr].append(key);png(z,f'{l.uid}/{attr}/{key[0]}_{key[1]}.png',im)
            z.writestr('layers.json',json.dumps(meta))
    def archive_bytes(self):
        b=io.BytesIO();self.write_archive(b);return b.getvalue()
    def save(self,path):
        """Optional atomic standalone editable working file."""
        folder=os.path.dirname(os.path.abspath(path));fd,tmp=tempfile.mkstemp(dir=folder,suffix='.tmp');os.close(fd)
        try:
            self.write_archive(tmp);os.replace(tmp,path)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
    @classmethod
    def load(cls,path,expected_size):
        with zipfile.ZipFile(path) as z:
            def read(name,limit):
                if z.getinfo(name).file_size>limit:raise ValueError('Oversized layered texture entry.')
                return z.read(name)
            def png(name,size,mode):
                with Image.open(io.BytesIO(read(name,size[0]*size[1]*5+65536))) as im:
                    if im.size!=size or im.format!='PNG':raise ValueError('Invalid layer image size or format.')
                    return im.convert(mode)
            meta=json.loads(read('layers.json',2*1024*1024));size=tuple(meta['size']);items=meta['layers']
            if meta['version'] not in (1,2) or size!=tuple(expected_size) or not 1<=len(items)<=MAX_LAYERS:raise ValueError('Layer file must match the current texture dimensions and supported format.')
            d=cls(png('base.png',size,'RGBA'));d.layers=[];seen=set();total=0
            for item in items:
                uid=int(item['uid'])
                if uid<1 or uid in seen:raise ValueError('Invalid layer identifier.')
                seen.add(uid);l=Layer(uid,str(item['name'])[:80],bool(item['visible']),max(0,min(100,int(item['opacity']))));l.selection=meta['version']==2 and item.get('selection') is True
                if l.selection and any(x.selection for x in d.layers):raise ValueError('Multiple AI selection layers.')
                d.layers.append(l)
                for attr,mode in [('paint','RGBA'),('mask','L')]:
                    data=getattr(l,attr)
                    for key in item[attr]:
                        x,y=key
                        if type(x)!=int or type(y)!=int or x<0 or y<0 or x*TILE>=size[0] or y*TILE>=size[1] or (x,y) in data:raise ValueError('Invalid layer tile.')
                        a,b,r,t=d.box((x,y));total+=(r-a)*(t-b)*(4 if mode=='RGBA' else 1)
                        if total>512*1024*1024:raise ValueError('Layer file exceeds 512 MB of decoded paint and mask data.')
                        data[x,y]=png(f'{uid}/{attr}/{x}_{y}.png',(r-a,t-b),mode)
            d.next_uid=max(seen)+1;d.selected=meta['selected'] if meta['selected'] in seen else d.layers[-1].uid;d.composite(d.keys());d.revision=d.serial=1;return d
