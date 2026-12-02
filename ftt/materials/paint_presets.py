"""Original procedural decal masks, with resolution-independent UV placement."""
from dataclasses import dataclass
from functools import lru_cache
import math
from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageOps

# Color, default width as fraction of texture width, opacity.
PRESETS = {
    'Makeup / Soft eyeshadow': ('#40313f', .13, 65),
    'Makeup / Winged eyeliner': ('#171418', .12, 95),
    'Makeup / Blush': ('#b75b67', .17, 45),
    'Makeup / Lip tint': ('#963f52', .15, 75),
    'Makeup / Freckles': ('#835743', .22, 65),
    'Scar / Thin healed cut': ('#ba8580', .09, 80),
    'Scar / Jagged cut': ('#86524c', .13, 75),
    'Tattoo / Star': ('#27232c', .065, 90),
    'Tattoo / Crescent': ('#27232c', .065, 90),
    'Tattoo / Diamond': ('#27232c', .055, 90),
    'Tattoo / Three stripes': ('#27232c', .09, 90),
}

@dataclass(frozen=True)
class Stamp:
    name: str
    color: tuple
    scale: float
    angle: float = 0.
    opacity: int = 100
    def validate(self):
        if self.name not in PRESETS or not math.isfinite(self.scale) or not .005 <= self.scale <= .5 or not math.isfinite(self.angle) or not -180 <= self.angle <= 180 or not 1 <= self.opacity <= 100 or len(self.color)!=3 or any(not isinstance(x,int) or not 0<=x<=255 for x in self.color):
            raise ValueError('Invalid preset settings (width 0.5–50%, angle −180–180°, opacity 1–100%).')

@lru_cache(maxsize=16)
def mask_for(name):
    # 512px source masks, antialiased during resizing. Padding keeps soft edges.
    m=Image.new('L',(512,512));d=ImageDraw.Draw(m)
    if name.endswith('Soft eyeshadow'):
        d.polygon([(30,320),(85,215),(160,146),(255,120),(345,140),(470,248),(485,312),(350,254),(245,222),(150,248)],fill=225);m=m.filter(ImageFilter.GaussianBlur(25))
    elif name.endswith('Winged eyeliner'):
        d.polygon([(22,280),(87,247),(168,225),(247,224),(335,249),(420,270),(492,190),(451,300),(420,314),(337,271),(247,250),(165,251),(85,265)],fill=255);m=m.filter(ImageFilter.GaussianBlur(2))
    elif name.endswith('Blush'):
        d.ellipse((70,145,442,367),fill=210);m=m.filter(ImageFilter.GaussianBlur(48))
    elif name.endswith('Lip tint'):
        d.polygon([(35,254),(112,201),(192,170),(256,201),(320,170),(400,201),(477,254),(415,282),(343,321),(256,334),(169,321),(97,282)],fill=235);d.line([(45,254),(150,260),(256,270),(362,260),(467,254)],fill=135,width=9);m=m.filter(ImageFilter.GaussianBlur(12))
    elif name.endswith('Freckles'):
        import random
        rng=random.Random(661)
        for _ in range(66):
            x=rng.randrange(35,477);y=rng.randrange(115,397)
            if ((x-256)/225)**2+((y-256)/145)**2>1:continue
            r=rng.randrange(3,11);d.ellipse((x-r,y-r,x+r,y+r),fill=rng.randrange(85,225))
        m=m.filter(ImageFilter.GaussianBlur(1.6))
    elif name.endswith('Thin healed cut'):
        d.line([(45,270),(135,247),(237,256),(355,229),(467,237)],fill=155,width=18);m=m.filter(ImageFilter.GaussianBlur(5));d=ImageDraw.Draw(m);d.line([(48,269),(136,248),(237,255),(355,230),(463,237)],fill=225,width=5)
    elif name.endswith('Jagged cut'):
        d.line([(40,340),(115,280),(180,290),(235,210),(320,230),(390,160),(472,145)],fill=170,width=25,joint='curve');m=m.filter(ImageFilter.GaussianBlur(7));d=ImageDraw.Draw(m);d.line([(40,340),(115,280),(180,290),(235,210),(320,230),(390,160),(472,145)],fill=235,width=8,joint='curve')
    elif name.endswith('Star'):
        pts=[(256+math.cos(-math.pi/2+i*math.pi/5)*(222 if i%2==0 else 92),256+math.sin(-math.pi/2+i*math.pi/5)*(222 if i%2==0 else 92)) for i in range(10)];d.polygon(pts,fill=255)
    elif name.endswith('Crescent'):
        d.ellipse((45,35,465,477),fill=255);d.ellipse((164,3,498,410),fill=0)
    elif name.endswith('Diamond'):
        d.polygon([(256,20),(455,256),(256,492),(57,256)],fill=255);d.polygon([(256,112),(375,256),(256,400),(137,256)],fill=0)
    elif name.endswith('Three stripes'):
        for x in (75,205,335):d.polygon([(x,395),(x+68,395),(x+150,115),(x+82,115)],fill=255)
    else:raise ValueError('Unknown preset')
    bbox=m.getbbox();return m.crop(bbox)

def render_mask(spec, texture_width):
    spec.validate();m=mask_for(spec.name);w=max(1,round(texture_width*spec.scale));h=max(1,round(w*m.height/m.width))
    m=m.resize((w,h),Image.Resampling.LANCZOS)
    if spec.angle:m=m.rotate(spec.angle,resample=Image.Resampling.BICUBIC,expand=True)
    if spec.opacity!=100:m=m.point([round(x*spec.opacity/100) for x in range(256)])
    return m

def stamp_tiles(doc,spec,uv,mirror_axis=None):
    """Rasterize only touched tiles; reflected overlapping stamps use max alpha."""
    u,v=uv
    if not all(math.isfinite(x) and 0<=x<=1 for x in (u,v)):raise ValueError('Click a valid point on the texture.')
    if mirror_axis is not None and not (math.isfinite(mirror_axis) and 0<=mirror_axis<=1):raise ValueError('Mirror axis must be between 0 and 100%.')
    from ftt.characters.face_paint import TILE
    w,h=doc.image.size;m=render_mask(spec,w);placements=[(u,m)]
    if mirror_axis is not None:placements.append((2*mirror_axis-u,ImageOps.mirror(m)))
    alphas={}
    for center,mask in placements:
        x=round(center*w-mask.width/2);y=round(v*h-mask.height/2)
        l,t,r,b=max(0,x),max(0,y),min(w,x+mask.width),min(h,y+mask.height)
        if l>=r or t>=b:continue
        for ty in range(t//TILE,(b-1)//TILE+1):
            for tx in range(l//TILE,(r-1)//TILE+1):
                key=(tx,ty);a,c,e,f=doc.box(key);q=Image.new('L',(e-a,f-c));q.paste(mask,(x-a,y-c))
                if not q.getbbox():continue
                alphas[key]=ImageChops.lighter(alphas[key],q) if key in alphas else q
    out={}
    for key,a in alphas.items():
        p=Image.new('RGBA',a.size,tuple(spec.color)+(0,));p.putalpha(a);out[key]=p
    return out
