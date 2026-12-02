"""Linked UV-space pan/zoom for texture comparison. No changes to source images."""
import math
from dataclasses import dataclass
from PIL import Image

MIN_ZOOM, MAX_ZOOM = 1., 32.

@dataclass
class TextureCamera:
    center: tuple = (.5,.5)
    zoom: float = 1.

    def extent(self, image_size, viewport):
        w,h=image_size;vw,vh=viewport
        fit=min(max(1,vw)/w,max(1,vh)/h)
        return w*fit*self.zoom,h*fit*self.zoom

    def clamp(self, image_size, viewport):
        extent=self.extent(image_size,viewport)
        half=[min(.5,v/(2*d)) for v,d in zip(viewport,extent)]
        self.center=tuple(max(a,min(1-a,c)) for a,c in zip(half,self.center))

    def pan(self,dx,dy,image_size,viewport):
        extent=self.extent(image_size,viewport)
        self.center=tuple(c-d/s for c,d,s in zip(self.center,(dx,dy),extent))
        self.clamp(image_size,viewport)

    def set_zoom(self,value,image_size,viewport,anchor=(0.,0.)):
        old=self.extent(image_size,viewport)
        self.zoom=max(MIN_ZOOM,min(MAX_ZOOM,float(value)))
        new=self.extent(image_size,viewport)
        # anchor is cursor displacement from viewport center; preserve its UV.
        self.center=tuple(c+a/o-a/n for c,a,o,n in zip(self.center,anchor,old,new))
        self.clamp(image_size,viewport)

    def fit(self):
        self.center=(.5,.5);self.zoom=1.

    def region(self,image_size,viewport):
        """Visible UV bounds and corresponding destination pixel rectangle."""
        w,h=self.extent(image_size,viewport);vw,vh=viewport
        x=vw/2-self.center[0]*w;y=vh/2-self.center[1]*h
        l=max(0,round(x));t=max(0,round(y));r=min(vw,round(x+w));b=min(vh,round(y+h))
        if r<=l or b<=t:return None
        uv=tuple(max(0.,min(1.,v)) for v in ((l-x)/w,(t-y)/h,(r-x)/w,(b-y)/h))
        return uv,(l,t,r,b)

class TextureDisplay:
    """One bounded overview per image; deep zoom samples the full source crop."""
    def __init__(self,image):
        self.image=image;self.overview=None

    def render(self,region):
        uv,rect=region;l,t,r,b=rect;size=(r-l,b-t)
        im=self.image
        if max(im.size)>2048:
            # Only build the overview when it is useful at this zoom level.
            factor=min(1.,2048/max(im.size));small=tuple(max(1,round(v*factor)) for v in im.size)
            if small[0]*(uv[2]-uv[0])>=size[0] and small[1]*(uv[3]-uv[1])>=size[1]:
                if self.overview is None:self.overview=im.resize(small,Image.Resampling.LANCZOS,reducing_gap=2.)
                im=self.overview
        box=tuple(v*s for v,s in zip(uv,(*im.size,*im.size)))
        # Crop before resampling: RGBA resampling otherwise may allocate an
        # entire premultiplied 8K image on each small pan/zoom.
        crop=(math.floor(box[0]),math.floor(box[1]),math.ceil(box[2]),math.ceil(box[3]))
        if crop!=(0,0,*im.size):im=im.crop(crop)
        box=tuple(v-c for v,c in zip(box,(crop[0],crop[1],crop[0],crop[1])))
        im=im.resize(size,Image.Resampling.BILINEAR,box=box)
        bg=Image.new('RGB',size,(50,54,60));bg.paste(im,mask=im.getchannel('A'));return bg
