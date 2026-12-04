"""Non-destructive sampled and aligned clone stamps, plus linear UV masks.
The captured source is a regular material stamp, so existing layer replay and
native DDS publishing work without any new project format.
"""
import math
import numpy as np
from PIL import Image, ImageChops
import asset_materials as am
from ftt.materials.material_brush import Brush
from ftt.materials.pbr_materials import encode
from ftt.materials.texture_import import encode_dds


def point(uv):
    if uv is None or len(uv)!=2 or any(not math.isfinite(v) or not 0<=v<=1 for v in uv):
        raise ValueError('Choose a point on the current texture.')
    return tuple(float(v) for v in uv)


def visible_brush(brush,mask,name):
    """Capture the complete visible stack, including uncommitted strokes."""
    if brush.edit_template is not None:
        return brush.finish_edit(mask,name)
    if mask.getbbox():
        return brush.next_pass(mask,brush.stamp_entry,name)
    return brush


def capture(brush,source,destination=None):
    """Sample a constant material, or freeze a UV-aligned clone source.

    Clone translation is calculated separately at each source map's resolution.
    Repeating UVs wrap consistently with the engine. Source files are untouched.
    """
    u,v=point(source)
    target=point(destination) if destination is not None else None
    entry={'diffuse':'textures/ftt_sampled_materials/'+('clone' if target else 'sample')+'.dds','maps':{},'scalars':{}}
    for role,im in brush.base.items():
        if role not in ('albedo','orm','normal','height'):continue
        if target is None:
            pixel=im.getpixel((min(im.width-1,int(u*im.width)),min(im.height-1,int(v*im.height))))
            image=Image.new('RGBA',(4,4),pixel)
        else:
            size=tuple(max(4,(n+3)//4*4) for n in im.size)
            image=im if size==im.size else im.resize(size,Image.Resampling.BILINEAR)
            dx=round((target[0]-u)*size[0]);dy=round((target[1]-v)*size[1])
            image=ImageChops.offset(image,dx,dy)
        if role=='albedo':entry['albedo']=am.encoded(encode_dds(image))
        else:entry['maps'][role]=am.encoded(encode(image,role))
    # A legacy normal is valid as a brush only alongside a neutral ORM.
    if 'normal' in entry['maps'] and not ({'orm','height'}&entry['maps'].keys()):
        from ftt.materials.material_brush import DEFAULT
        entry['maps']['orm']=am.encoded(encode(Image.new('RGBA',(4,4),DEFAULT['orm']),'orm'))
    return entry


class GradientSelection:
    """Linear coverage ramp, from 100% at start to 0% at end. Clip after ramp."""
    def __init__(self,start,end,selection=None,reference_size=None):
        self.start=point(start);self.end=point(end);self.selection=selection
        self.reference_size=reference_size
        if math.dist(self.start,self.end)<1e-6:raise ValueError('Choose two different gradient points.')
    def copy(self):return GradientSelection(self.start,self.end,self.selection.copy() if self.selection is not None else None,self.reference_size)
    def mask(self,size):
        w,h=size;rw,rh=self.reference_size or size
        ax,ay=self.start;bx,by=self.end;dx=(bx-ax)*rw;dy=(by-ay)*rh;length=dx*dx+dy*dy
        x=((np.arange(w,dtype=np.float32)+.5)/w-ax)*rw
        out=np.empty((h,w),dtype=np.uint8)
        for y in range(0,h,128):
            row=((np.arange(y,min(y+128,h),dtype=np.float32)+.5)/h-ay)*rh
            a=np.clip(1-(x[None,:]*dx+row[:,None]*dy)/length,0,1)
            out[y:y+len(row)]=np.rint(a*255).astype(np.uint8)
        mask=Image.fromarray(out,'L')
        return ImageChops.multiply(mask,self.selection.mask(size)) if self.selection is not None else mask
