"""Conservative exterior terrain navigation against transformed visible NIF triangles.
The output remains terrain-only; not a Havok or multi-level navigation solver.
"""
import math
from collections import defaultdict
from ftt.construction.interior_floor import clip_plane
from mesh_view import world_vertices
from preview_physics import HEIGHT, SKIN
from ftt.navigation.navigation import STEP, N, key, generate_cell

class CollisionTiles:
    def __init__(self,world,objects,load,clearance=22,targets=None,ignore=lambda obj:False,cancel=lambda:False):
        self.world=world;self.clearance=clearance;self.tiles=defaultdict(set);self.missing=set();self.loaded=0;self.models={}
        targets=set(targets) if targets is not None else None
        limit=world.size*N; heights={}
        def indices(a,b,limit=limit):return range(max(0,math.floor((a-clearance)/STEP)),min(limit-1,math.floor((b+clearance)/STEP))+1)
        def allowed(i,j):return targets is None or (i//N,j//N) in targets
        def mark(i,j):self.tiles[i//N,j//N].add((j%N)*N+i%N)
        for o in objects:
            if cancel():raise InterruptedError("Generation canceled")
            if o.get('arrival_marker') or ignore(o):continue
            base=o['base']
            if base not in self.models:
                try:self.models[base]=load(base)
                except (ValueError,OSError,KeyError):self.models[base]=None
            mesh=self.models[base]
            if not mesh or not mesh.faces:
                self.missing.add(base);r=max(128,clearance)*max(1,o.get('scale',1));x,y=o['x'],o['y']
                for i in indices(x-r,x+r):
                    for j in indices(y-r,y+r,world.height_cells*N):
                        if allowed(i,j) and math.hypot(max(i*STEP-x,0,x-(i+1)*STEP),max(j*STEP-y,0,y-(j+1)*STEP))<=r:mark(i,j)
                continue
            self.loaded+=1
            z=world.height(o['x'],o['y'])+o.get('offset',0);verts=world_vertices(mesh,o,z)
            for index,face in enumerate(mesh.faces):
                if index%1024==0 and cancel():raise InterruptedError("Generation canceled")
                p=tuple(verts[k] for k in face);(x0,x1),(y0,y1),(z0,z1)=tuple((min(a),max(a)) for a in zip(*p))
                for i in indices(x0,x1):
                    for j in indices(y0,y1,world.height_cells*N):
                        if not allowed(i,j) or (j%N)*N+i%N in self.tiles.get((i//N,j//N),()):continue
                        x,y=i*STEP,j*STEP
                        # 3x3 height sampling matches the existing terrain grid.
                        if (i,j) not in heights:
                            h=[world.height(x+a*128,y+b*128) for a in range(3) for b in range(3)]
                            heights[i,j]=(min(h)+SKIN,max(h)+HEIGHT)
                        lo,hi=heights[i,j]
                        if z1<=lo or z0>=hi:continue
                        poly=p
                        for axis,bound,sign in ((0,x-clearance,1),(0,x+STEP+clearance,-1),(1,y-clearance,1),(1,y+STEP+clearance,-1),(2,lo,1),(2,hi,-1)):
                            poly=clip_plane(poly,axis,bound,sign)
                            if not poly:break
                        if poly:mark(i,j)
    def generate(self,cx,cy,slope=35,avoid_water=True):
        tiles=generate_cell(self.world,cx,cy,slope,0,avoid_water)
        for i in self.tiles.get((cx,cy),()):tiles[i]=0
        return tiles
