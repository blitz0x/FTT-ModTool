"""Deterministic, bounded terrain scatter brush; ordinary plugin references only."""
from world_capacity import MAX_EXTERIOR_OBJECTS
import math
import random
from dataclasses import dataclass

SCATTER_TYPES = {'STAT', 'SCOL', 'TREE'}

@dataclass(frozen=True)
class ScatterSettings:
    spacing: float = 256
    min_scale: float = .8
    max_scale: float = 1.2
    slope: float = 35
    seed: int = 42
    random_yaw: bool = True
    protect_arrival: bool = True

    def validate(self):
        if not all(math.isfinite(v) for v in (self.spacing,self.min_scale,self.max_scale,self.slope)) or not (16<=self.spacing<=8192 and .01<=self.min_scale<=self.max_scale<=10 and 0<=self.slope<=90):
            raise ValueError('Spacing 16–8192; scale 0.01–10 (min ≤ max); slope 0–90 degrees.')
        if type(self.seed) is not int:raise ValueError('Seed must be an integer.')


def slope_at(world,x,y):
    lim=world.size*4096; x0=max(0,x-64);x1=min(lim,x+64);y0=max(0,y-64);y1=min(world.extent[1],y+64)
    dx=(world.height(x1,y)-world.height(x0,y))/(x1-x0)
    dy=(world.height(x,y1)-world.height(x,y0))/(y1-y0)
    return math.degrees(math.atan(math.hypot(dx,dy)))

class ScatterStroke:
    def __init__(self,world,bases,settings):
        settings.validate(); self.world=world;self.settings=settings;self.bases=tuple(dict.fromkeys(bases))
        if not self.bases:raise ValueError('Add at least one static asset to the scatter palette.')
        self.rng=random.Random(settings.seed + len(world.objects)*1000003); self.grid={}; self.last=None
        used={o['slot'] for o in world.objects}; self.slots=iter(i for i in range(MAX_EXTERIOR_OBJECTS) if i not in used);self.remaining=MAX_EXTERIOR_OBJECTS-len(used)
        for o in world.objects:self.insert(o['x'],o['y'])

    def key(self,x,y):return math.floor(x/self.settings.spacing),math.floor(y/self.settings.spacing)
    def insert(self,x,y):self.grid.setdefault(self.key(x,y),[]).append((x,y))
    def clear(self,x,y):
        i,j=self.key(x,y);d2=self.settings.spacing**2
        return all((x-a)**2+(y-b)**2>=d2 for u in range(i-1,i+2) for v in range(j-1,j+2) for a,b in self.grid.get((u,v),()))

    def dab(self,point,radius,power):
        result=[];s=self.settings;lim=self.world.size*4096
        target=min(self.remaining,max(1,min(20,int(power)))); radius=max(128,min(8192,float(radius)))
        for _ in range(target*12):
            if len(result)>=target:break
            angle=self.rng.random()*math.tau;d=math.sqrt(self.rng.random())*radius
            x=point[0]+d*math.cos(angle);y=point[1]+d*math.sin(angle)
            if not (0<=x<lim and 0<=y<self.world.extent[1]):continue
            if s.protect_arrival:
                from ftt.travel.arrival import anchor,landing
                ax,ay,*_=anchor(self.world);lx,ly,*_=landing(self.world)
                if min(math.hypot(x-ax,y-ay),math.hypot(x-lx,y-ly))<512:continue
            if not self.clear(x,y) or slope_at(self.world,x,y)>s.slope:continue
            result.append(dict(slot=next(self.slots),base=self.rng.choice(self.bases),x=x,y=y,offset=0,angle=self.rng.uniform(0,360) if s.random_yaw else 0,scale=self.rng.uniform(s.min_scale,s.max_scale)))
            self.insert(x,y);self.remaining-=1
        return result

    def paint(self,point,radius,power):
        if self.last is None:self.last=point;return self.dab(point,radius,power)
        dx=point[0]-self.last[0];dy=point[1]-self.last[1];dist=math.hypot(dx,dy);step=max(64,radius*.5)
        count=min(32,int(dist/step));result=[]
        if count:
            start=self.last; travel=min(dist,count*step) if count<32 else dist
            for i in range(1,count+1):
                t=travel*i/count/dist;pos=(start[0]+dx*t,start[1]+dy*t);result.extend(self.dab(pos,radius,power));self.last=pos
                if not self.remaining:break
        return result
