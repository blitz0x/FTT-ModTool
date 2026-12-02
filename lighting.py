"""Read native Fallout light presets and prepare bounded GPU scene lighting."""
from dataclasses import dataclass
import math, struct

MAX_LIGHTS=12
@dataclass(frozen=True)
class Light:
    radius: int
    rgb: tuple
    flags: int=0
    fade: float=1.
    falloff: float=1.
    @property
    def active(self):return self.radius>0 and not self.flags & (2|4|32) and self.fade>0
    @property
    def color(self):return '#%02x%02x%02x'%self.rgb
    @property
    def description(self):
        kind='Spot (point approximation)' if self.flags&512 else 'Point light'
        if self.flags&2:kind='Carryable light (not previewed)'
        elif self.flags&4:kind='Negative light (not previewed)'
        elif self.flags&32:kind='Off by default'
        return f'{kind} · Radius {self.radius:,} · {self.color.upper()} · Fade {self.fade:g}'

def parse_light(fields):
    data=fields.get('DATA',b'')
    if len(data)<32:return None
    _,radius,r,g,b,_,flags,falloff,_,_,_=struct.unpack_from('<iI4BIffIf',data)
    fade=struct.unpack('<f',fields['FMAM'])[0] if len(fields.get('FMAM',b''))==4 else 1.
    if not math.isfinite(fade):fade=1.
    if not math.isfinite(falloff):falloff=1.
    return Light(radius,(r,g,b),flags,max(0.,fade),falloff)

def lookup(master,base):return getattr(master,'lights',{}).get(base)
def description(master,base):
    l=lookup(master,base);return l.description if l else ''

def sources(master,objects,z,ghost=None):
    """Returns (object, Light, world position); preview candidate is never persisted."""
    out=[]
    for o in list(objects)+([ghost] if ghost else []):
        light=lookup(master,o['base'])
        if light:out.append((o,light,(o['x'],o['y'],z(o))))
    return out

def ranked(sources,cam):
    active=[(o,l,p) for o,l,p in sources if l.active]
    # Prefer lights whose volume is closest to the camera, then stable object slot.
    active.sort(key=lambda s:(max(0,math.dist(s[2],(cam.x,cam.y,cam.z))-s[1].radius),math.dist(s[2],(cam.x,cam.y,cam.z))))
    return active[:MAX_LIGHTS],len(active)

def configure(renderer,cam,items,ambient=1.,enabled=True):
    if not enabled or not hasattr(renderer,'scene_lighting'):return ''
    active,total=ranked(items,cam)
    if not active and ambient>=1:return ''
    if not renderer.scene_lighting(cam,active,ambient):return 'Lighting preview unavailable'
    return f'Lighting {len(active)}/{total}'

def configure_exterior(renderer,cam,items,*,night=False,enabled=True,wire=False):
    if wire:return ''
    return configure(renderer,cam,items if enabled else [],ambient=.15 if night else 1.,enabled=enabled or night)


def preview_color(color,point,items,ambient=1.):
    """Approximate point lights in software/map previews; not native engine lighting."""
    factors=[ambient]*3
    for _,light,pos in items:
        a=max(0.,1.-math.dist(point,pos)/max(1,light.radius))
        if a:
            for i in range(3):factors[i]+=light.rgb[i]/255*min(3.,light.fade)*a*a*2.3
    return '#%02x%02x%02x'%tuple(min(255,max(0,round(int(color[1+2*i:3+2*i],16)*factors[i]))) for i in range(3))


def marker(canvas,cam,o,l,p,tag='',selected=False,ghost=False):
    x,y,d=cam.project(*p)
    if getattr(cam,'perspective',False) and d<=cam.near:return
    if not(-18<x<cam.width+18 and -18<y<cam.height+18):return
    color=l.color if max(l.rgb)>50 else '#9a9a9a'
    canvas.create_oval(x-5,y-5,x+5,y+5,fill=color,outline='#f8e4a3',width=2,tags=tag)
    for a in range(0,360,45):
        dx,dy=math.cos(math.radians(a)),math.sin(math.radians(a));canvas.create_line(x+dx*8,y+dy*8,x+dx*12,y+dy*12,fill=color,width=2,tags=tag)
    if selected or ghost:
        # Horizontal influence circle in world units, projected with current camera.
        pts=[cam.project(p[0]+l.radius*math.cos(a*math.tau/48),p[1]+l.radius*math.sin(a*math.tau/48),p[2]) for a in range(49)]
        for a,b in zip(pts,pts[1:]):
            if getattr(cam,'perspective',False) and min(a[2],b[2])<=cam.near:continue
            canvas.create_line(*a[:2],*b[:2],fill=color,dash=(4,3),tags=tag)
        canvas.create_text(x+15,y-15,text=f'Light · {l.radius} units',fill='#f8e4a3',anchor='w',tags=tag)

def draw_markers(canvas,cam,items,selected=(),ghost=None,tag_prefix='obj:'):
    for i,(o,l,p) in enumerate(items):
        marker(canvas,cam,o,l,p,tag=tag_prefix+str(o.get('slot',i)) if tag_prefix else 'guide',selected=o.get('slot') in selected,ghost=o is ghost)
