"""Dependency-free orthographic 3D terrain viewport and terrain-ray picking.
Camera and geometry are in Fallout game units. Mesh proxies are not NIFs.
"""
import math, time
from landscape import vertex_color,preview_weights
from dataclasses import dataclass
from regional_view import RegionalView

@dataclass
class Camera:
    yaw: float = -35
    pitch: float = 38
    zoom: float = 1
    x: float = 0
    y: float = 0
    z: float = 0
    width: int = 1
    height: int = 1
    extent: float = 1
    exaggeration: float = 2
    free_pitch: bool = False

    def fit(self, world):
        self.extent = max(world.extent)
        self.x,self.y = (v/2 for v in world.extent)
        self.z = world.height(self.x,self.y)
        self.zoom = 1

    @property
    def scale(self): return max(1,min(self.width,self.height)-48)/self.extent/1.42*self.zoom
    def axes(self):
        a,p=math.radians(self.yaw),math.radians(self.pitch)
        return math.cos(a),math.sin(a),math.sin(p),math.cos(p)
    def project(self,x,y,z):
        c,s,sp,cp=self.axes(); dx=x-self.x;dy=y-self.y;dz=(z-self.z)*self.exaggeration
        r=dx*c+dy*s; f=-dx*s+dy*c; k=self.scale
        return self.width/2+r*k,self.height/2-(f*sp+dz*cp)*k,f*cp-dz*sp
    def ray(self,sx,sy):
        c,s,sp,cp=self.axes(); k=self.scale
        r=(sx-self.width/2)/k; u=(self.height/2-sy)/k
        f=u*sp; z=u*cp
        return (self.x+r*c-f*s,self.y+r*s+f*c,self.z+z/self.exaggeration),(-s*cp,c*cp,-sp/self.exaggeration)
    def pick(self,world,sx,sy,bounds):
        """First terrain crossing along view ray, with bilinear height sampling."""
        o,d=self.ray(sx,sy); lo=-math.inf; hi=math.inf; limit=world.size*4096
        for a,b,lower,upper in zip(o,d,(0,0,bounds[0]-1),(limit,world.extent[1],bounds[1]+1)):
            if abs(b)<1e-10:
                if not lower<=a<=upper:return None
                continue
            t1,t2=sorted(((lower-a)/b,(upper-a)/b));lo=max(lo,t1);hi=min(hi,t2)
        if hi<lo:return None
        def sample(t):
            x=o[0]+d[0]*t;y=o[1]+d[1]*t;z=o[2]+d[2]*t
            return z-world.height(x,y)
        # Negative ray parameter is nearest camera. Find the first crossing
        # from either side of the terrain when free orbit is enabled.
        sign=1 if d[2]<0 else -1
        t=lo; v=sign*sample(t)
        if v<0:return None
        step=48/max(.01,math.hypot(*d[:2]))
        while t<hi:
            nxt=min(t+step,hi);nv=sign*sample(nxt)
            if nv<=0:
                a,b=t,nxt
                for _ in range(16):
                    mid=(a+b)/2
                    if sign*sample(mid)>0:a=mid
                    else:b=mid
                t=(a+b)/2
                return min(limit-1e-5,max(0,o[0]+d[0]*t)),min(world.extent[1]-1e-5,max(0,o[1]+d[1]*t))
            t=nxt;v=nv
        return None
    def pan(self,dx,dy):
        c,s,sp,_=self.axes(); k=self.scale
        r=-dx/k; f=dy/k/math.copysign(max(.2,abs(sp)),sp)
        self.x+=r*c-f*s;self.y+=r*s+f*c
        self.x=max(-self.extent,min(2*self.extent,self.x));self.y=max(-self.extent,min(2*self.extent,self.y))
    def toggle_top(self):
        previous=getattr(self,"_before_top",None)
        if previous is not None:
            self.yaw,self.pitch=previous;self._before_top=None
        else:
            self._before_top=(self.yaw,self.pitch);self.yaw=0;self.pitch=90
        return self._before_top is not None
    def set_free_pitch(self,enabled):
        self.free_pitch=bool(enabled)
        if not self.free_pitch:
            self.pitch=max(15,min(90 if self._top_active() else 85,self.pitch))
            previous=getattr(self,'_before_top',None)
            if previous is not None:self._before_top=(previous[0],max(15,min(85,previous[1])))
    def _top_active(self):return getattr(self,'_before_top',None) is not None
    def orbit(self,dx,dy):
        if not dx and not dy:return
        self._before_top=None
        self.yaw=(self.yaw+dx*.45)%360
        pitch=max(-85 if self.free_pitch else 15,min(85,self.pitch+dy*.35))
        # Horizontal rays have no floor-plane intersection. Skip the exact
        # singular angle by a tiny amount so floor picking and grids stay valid.
        self.pitch=pitch if abs(pitch)>=.0001 else math.copysign(.0001,dy or self.pitch or 1)
    def magnify(self,factor): self.zoom=max(.45,min(32,self.zoom*factor))

def terrain_sample_step(cam,world,span,budget,state=None):
    """Do not change sampling solely because edited elevations change bounds.
    Camera movement/zoom or world dimensions can choose a new sampling step.
    """
    key=(cam.x,cam.y,cam.z,cam.yaw,cam.pitch,cam.zoom,cam.width,cam.height,cam.extent,cam.exaggeration,world.n,world.ny,budget)
    if state is not None and state.get('key')==key:return state['step']
    step=1
    while span/step>budget:step*=2
    if state is not None:state.update(key=key,step=step)
    return step

class TerrainView:
    def __init__(self): self.camera=Camera();self.bounds=(0,0);self.objects=[];self.world_token=None;self.mesh_for=lambda base:None;self.canvas=None;self.handles={};self.tool="Select";self.renderer=None;self.gpu_scene=None;self.gpu_error="";self.terrain_cache={};self.terrain_weights_cache={};self.terrain_layout_cache={};self.terrain_sampling={};self.software_sampling={};self.bounds_dirty=False;self.sculpting=False;self.sculpt_ms=0.;self.sculpt_pick_ms=0.;self.sculpt_vertices=0;self.height_source=None;self.gpu_stats=None;self.active_backend="Not rendered";self.frame_ms=0;self.direct=None;self.direct_error="";self.present_ms=0;self.overlay_hook=lambda:None;self.selection=set();self.region=RegionalView();self.frame_rows=[]
    def invalidate_terrain(self):
        self.terrain_cache.clear();self.terrain_weights_cache.clear();self.terrain_layout_cache.clear();self.height_source=None;self.bounds_dirty=False;self.sculpting=False
    def invalidate_paint(self):
        self.terrain_cache.clear();self.terrain_weights_cache.clear();self.terrain_layout_cache.clear()  # elevations are unchanged
    def sculpt_changed(self,world,changed_bounds,area=None):
        # During the stroke retain conservative bounds for ray picking. Exact
        # bounds are restored once the gesture ends. Sampling stays stable.
        self.elevation_bounds(world)
        self.bounds=(min(self.bounds[0],changed_bounds[0]*8),max(self.bounds[1],changed_bounds[1]*8))
        self.sculpting=True;self.terrain_cache.clear()
        for layout in self.terrain_layout_cache.values():
            # Each cached camera region retains its last immutable sampled
            # vertices. Invalidate only the brush footprint, including regions
            # not currently displayed. None means unknown/full invalidation.
            if area is None:layout.pop('vertices',None);layout.pop('dirty',None)
            elif 'vertices' in layout:
                old=layout.get('dirty')
                layout['dirty']=area if old is None else (min(old[0],area[0]),min(old[1],area[1]),max(old[2],area[2]),max(old[3],area[3]))
    def end_sculpt(self):
        if not self.sculpting:return False
        self.sculpting=False;self.bounds_dirty=True;return True
    def elevation_bounds(self,world):
        if self.height_source is not world.heights:
            self.terrain_cache.clear();self.terrain_weights_cache.clear();self.terrain_layout_cache.clear();self.height_source=world.heights;self.bounds_dirty=True
        if self.bounds_dirty:
            exact=tuple(v*8 for v in __import__('paged_terrain').elevation_bounds(world.heights))
            if exact!=self.bounds:self.terrain_cache.clear()
            self.bounds=exact;self.bounds_dirty=False
        return self.bounds
    def reset(self,world): self.region.active(world);self.camera.fit(world);self.world_token=id(world);self.terrain_sampling.clear();self.software_sampling.clear();self.invalidate_terrain()
    def pick(self,world,x,y): return self.camera.pick(world,x,y,self.bounds)
    def object_at(self,x,y):
        if self.canvas is not None:
            for item in reversed(self.canvas.find_overlapping(x-2,y-2,x+2,y+2)):
                tags=self.canvas.gettags(item)
                for tag in tags:
                    if tag.startswith('obj:'):return int(tag[4:])
                if 'terrain' in tags:return None
        if self.gpu_scene is not None and self.renderer:
            from gpu_view import pick
            try:return pick(self,x,y)
            except Exception as e:self.gpu_error=str(e)
        for i,sx,sy,r in reversed(self.objects):
            if math.hypot(x-sx,y-sy)<=r:return i
        return None
    def draw(self,canvas,world,selected,color,fg,acc,wire=False):
        from mesh_view import projected_faces, world_vertices, axis_handles
        cam=self.camera;self.canvas=canvas;self.handles={};budget=12000
        self.active_selection=self.selection|({selected} if selected is not None else set())
        self.frame_rows=self.region.rows(world,self.active_selection)
        if self.world_token!=id(world):self.reset(world)
        cam.width=max(1,canvas.winfo_width());cam.height=max(1,canvas.winfo_height())
        self.elevation_bounds(world)
        self.gpu_scene=None;self.gpu_stats=None;self.present_ms=0;started=time.perf_counter()
        if self.renderer:
            try:
                from gpu_view import draw_world
                from diagnostics import log, sample
                if sample("exterior-render"):
                    log.info("Exterior render: %sx%s | objects=%s | native=%s",cam.width,cam.height,len(world.objects),bool(self.direct))
                # Native presentation failures fall back to the proven readback path.
                for attempt in range(2):
                    draw_world(self,canvas,world,selected,color,wire)
                    self.gpu_error='';self.active_backend=self.renderer.backend+(' / native' if self.direct else ' / readback')
                    if not self.direct or not self.frame_ms:self.frame_ms=(time.perf_counter()-started)*1000
                    self.overlays(canvas,world,selected,fg,acc,self.active_backend+' • '+('textures' if self.renderer.textured else 'shaded'))
                    self.overlay_hook()
                    if self.direct:
                        try:
                            t=time.perf_counter();self.direct.present(cam.width,cam.height);self.present_ms=(time.perf_counter()-t)*1000
                        except Exception as e:
                            from diagnostics import log
                            log.exception('Native presentation failed; returning to readback')
                            self.direct_error=str(e);self.direct.close();self.direct=None;canvas.delete('all');continue
                    self.frame_ms=(time.perf_counter()-started)*1000;return
            except Exception as e:
                from diagnostics import log, sample
                if sample(('exterior-render-error',str(e))):log.exception('Exterior OpenGL rendering failed; using software')
                if self.direct:self.direct.hide()
                self.gpu_error=str(e);self.gpu_scene=None;canvas.delete('all')
        from lighting import sources,ranked,preview_color
        ambient=getattr(self,'light_ambient',1.) if not wire else 1.
        items=sources(getattr(self,'light_master',None),[o for _,o in self.frame_rows],lambda o:world.height(o['x'],o['y'])+o['offset'],getattr(self,'ghost',None)) if getattr(self,'light_enabled',False) and not wire else []
        lights,total=ranked(items,cam)
        self.light_status=f'Software lighting (approximate): {len(lights)}/{total}' if lights or ambient<1 else ''
        def lit(col,p):return preview_color(col,p,lights,ambient) if lights or ambient<1 else col
        # Restrict mesh to visible region at high zoom; maintain shared grid alignment.
        corners=[]
        for sx,sy in ((0,0),(cam.width,0),(0,cam.height),(cam.width,cam.height)):
            o,d=cam.ray(sx,sy)
            for z in self.bounds:
                t=(z-o[2])/d[2];corners.append((o[0]+t*d[0],o[1]+t*d[1]))
        limit=world.n-1
        x0=max(0,math.floor(min(p[0] for p in corners)/128)-2);x1=min(limit,math.ceil(max(p[0] for p in corners)/128)+2)
        y0=max(0,math.floor(min(p[1] for p in corners)/128)-2);y1=min(world.ny-1,math.ceil(max(p[1] for p in corners)/128)+2)
        step=terrain_sample_step(cam,world,max(x1-x0,y1-y0),48,self.software_sampling)
        def samples(a,b,limit=limit):
            if b<a:return []
            a=max(0,(a//step)*step);b=min(limit,((b+step-1)//step)*step)
            return sorted(set(range(a,b+1,step))|{b})
        xs,ys=samples(x0,x1),samples(y0,y1,world.ny-1);h=world.heights
        pts={(i,j):cam.project(i*128,j*128,h[j][i]*8) for j in ys for i in xs}
        faces=[]
        for j,j2 in zip(ys,ys[1:]):
            for i,i2 in zip(xs,xs[1:]):
                q=[pts[i,j],pts[i2,j],pts[i2,j2],pts[i,j2]]
                if max(p[0] for p in q)<0 or min(p[0] for p in q)>cam.width or max(p[1] for p in q)<0 or min(p[1] for p in q)>cam.height:continue
                hs=[h[j][i],h[j][i2],h[j2][i2],h[j2][i]]
                shade=max(.55,min(1.28,1+(hs[0]-hs[2])*8/max(128,(i2-i)*128)*.9))
                col=vertex_color(world,i,j,color(sum(hs)/4,shade),getattr(self,'paint_colors',{}),shade,weights=preview_weights(world,i,j,step))
                col=lit(col,((i+i2)*64,(j+j2)*64,sum(hs)*2))
                faces.append((sum(p[2] for p in q)/4,'terrain',q,col))
        if world.water and getattr(self,'show_water',True) and not wire:
            from water import wet_polygons
            for poly in wet_polygons(world,step=8):
                q=[cam.project(*p) for p in poly];faces.append((sum(p[2] for p in q)/len(q),'water',q,'#397d9d'))
        # Selected object gets first claim on the render budget.
        order=sorted(self.frame_rows,key=lambda row:row[0] not in self.active_selection)
        for i,o in order:
            z=world.height(o['x'],o['y'])+o['offset'];p=cam.project(o['x'],o['y'],z)
            if not (-100<=p[0]<=cam.width+100 and -100<=p[1]<=cam.height+100):continue
            mesh=self.mesh_for(o['base']);drawn=False
            if mesh and len(mesh.faces)<=min(12000,budget):
                v=world_vertices(mesh,o,z);q=projected_faces(mesh,v,cam,budget,i in self.active_selection)
                projected=[cam.project(*vv) for vv in v]
                if projected and max(max(t[0] for t in projected)-min(t[0] for t in projected),max(t[1] for t in projected)-min(t[1] for t in projected))>=5 and q:
                    faces.extend((depth,'mesh',(i,tri),col) for depth,tri,col in q);budget-=len(q);drawn=True
            if not drawn:faces.append((p[2],'object',i,p))
        from world_gates import generated_exterior_objects
        for o in generated_exterior_objects(world):
            z=world.height(o['x'],o['y'])+o['offset'];p=cam.project(o['x'],o['y'],z)
            if not (-100<=p[0]<=cam.width+100 and -100<=p[1]<=cam.height+100):continue
            mesh=self.mesh_for(o['base'])
            if mesh and len(mesh.faces)<=min(12000,budget):
                q=projected_faces(mesh,world_vertices(mesh,o,z),cam,budget,o['slot']==getattr(self,'generated_selection',None))
                faces.extend((depth,'generated_mesh',(o['slot'],tri),col) for depth,tri,col in q);budget-=len(q)
        self.objects=[]
        for _,kind,a,b in sorted(faces,key=lambda t:t[0],reverse=True):
            if kind in ('terrain','water'):canvas.create_polygon(*[v for p in a for v in p[:2]],fill=b,outline='#41484a' if wire else '',tags='terrain')
            elif kind=='generated_mesh':
                i,q=a;canvas.create_polygon(*[v for p in q for v in p[:2]],fill=b,outline='#464e56' if wire else '',tags=('generated-door',f'obj:{i}'))
            elif kind=='mesh':
                i,q=a;canvas.create_polygon(*[v for p in q for v in p[:2]],fill=b,outline='#464e56' if wire else '',tags=f'obj:{i}')
            else:
                i=a;sx,sy,_=b;o=world.objects[i];r=max(5,min(15,cam.scale*120*o['scale']));col='#ffd78b' if i in self.active_selection else '#c3cbd4'
                canvas.create_polygon(sx,sy-r*2,sx+r,sy-r,sx,sy,sx-r,sy-r,fill=col,outline='#202831',tags=f'obj:{i}')
                self.objects.append((i,sx,sy-r,r*1.5))
        self.active_backend="CPU / Tk software";self.frame_ms=(time.perf_counter()-started)*1000;self.overlays(canvas,world,selected,fg,acc,self.active_backend);self.overlay_hook()
    def overlays(self,canvas,world,selected,fg,acc,backend):
        from mesh_view import axis_handles,draw_selection_bounds,draw_move_handle
        cam=self.camera
        if selected is not None and 0<=selected<len(world.objects):
            from ftt.construction.construction import pivot
            ids=sorted(i for i in self.active_selection if 0<=i<len(world.objects));items=[world.objects[i] for i in ids]
            # Bounds are drawn around each selected mesh, including rotated/scaled models.
            for item in items[:128]:
                mesh=self.mesh_for(item['base'])
                if mesh and mesh.vertices:draw_selection_bounds(canvas,cam,mesh.bounds,item,world.height(item['x'],item['y'])+item['offset'])
            if len(items)>1:
                for i,item in zip(ids,items):
                    px,py,_=cam.project(item['x'],item['y'],world.height(item['x'],item['y'])+item['offset'])
                    if -20<px<cam.width+20 and -20<py<cam.height+20:canvas.create_oval(px-5,py-5,px+5,py+5,outline='#ffd78b',width=2,tags=f'obj:{i}')
            cx,cy,z=pivot(world,items);o={'x':cx,'y':cy};p=cam.project(cx,cy,z);x,y=p[:2]
            if -30<x<cam.width+30 and -30<y<cam.height+30:
                canvas.create_oval(x-4,y-4,x+4,y+4,outline='#ffd78b',width=2,tags=f'obj:{selected}' if len(items)==1 else 'group_pivot')
                if len(items)>1:canvas.create_text(x+10,y+14,text=f'{len(items)} selected',fill='#ffd78b',anchor='nw')
                if self.tool=='Move':
                    self.handles=axis_handles(cam,o,z)
                    for name,(a,b,v,col) in self.handles.items():
                        draw_move_handle(canvas,name,a,b,col)
                elif self.tool in ('Rotate','Scale'):
                    canvas.create_oval(x-30,y-30,x+30,y+30,outline='#ffd78b',width=2);canvas.create_text(x,y-40,text='Rotate '+getattr(self,'rotate_axis','Z')+' • drag' if self.tool=='Rotate' else 'Drag to scale',fill='#ffd78b')
        from ftt.travel.generated_door_edit import object_for
        slot=getattr(self,'generated_selection',None)
        if slot is not None and (o:=object_for(world,slot)):
            z=world.height(o['x'],o['y'])+o['offset'];x,y,_=cam.project(o['x'],o['y'],z)
            mesh=self.mesh_for(o['base'])
            if mesh and mesh.vertices:draw_selection_bounds(canvas,cam,mesh.bounds,o,z)
            canvas.create_oval(x-5,y-5,x+5,y+5,outline='#ffd78b',width=2,tags=f'obj:{slot}')
            if self.tool=='Move':
                self.handles=axis_handles(cam,o,z)
                for name,(a,b,v,col) in self.handles.items():
                    draw_move_handle(canvas,name,a,b,col)
            elif self.tool=='Rotate':
                canvas.create_oval(x-30,y-30,x+30,y+30,outline='#ffd78b',width=2);canvas.create_text(x,y-40,text='Rotate Z • drag',fill='#ffd78b')
        from lighting import sources,marker,lookup
        ghost=getattr(self,'ghost',None)
        master=getattr(self,'light_master',None)
        for i,o in self.frame_rows:
            light=lookup(master,o['base'])
            if light:marker(canvas,cam,o,light,(o['x'],o['y'],world.height(o['x'],o['y'])+o['offset']),tag=f'obj:{i}',selected=i in self.active_selection)
        if ghost and lookup(master,ghost['base']):
            marker(canvas,cam,ghost,lookup(master,ghost['base']),(ghost['x'],ghost['y'],world.height(ghost['x'],ghost['y'])+ghost['offset']),tag='placement_ghost',ghost=True)
        elif ghost:
            from placement import ghost_overlay
            o=self.ghost;ghost_overlay(canvas,cam,self.mesh_for(o['base']),o,world.height(o['x'],o['y'])+o['offset'],software=self.gpu_scene is None)
        from ftt.actors.actor_placement import marker as actor_marker,is_actor_id
        entries=getattr(master,"entries",{})
        for i,o in self.frame_rows:
            if is_actor_id(o["base"]):actor_marker(canvas,cam,entries.get(o["base"]),(o["x"],o["y"],world.height(o["x"],o["y"])+o["offset"]),f"obj:{i}",i in self.active_selection)
        if ghost and is_actor_id(ghost["base"]):actor_marker(canvas,cam,entries.get(ghost["base"]),(ghost["x"],ghost["y"],world.height(ghost["x"],ghost["y"])+ghost["offset"]),"placement_ghost",ghost=True)
        # Keep the arrival marker visible as a navigational overlay.
        from ftt.travel.arrival import landing
        p=cam.project(*landing(world)[:3])
        if 0<p[0]<cam.width and 0<p[1]<cam.height:
            x,y=p[:2];canvas.create_oval(x-5,y-5,x+5,y+5,fill=acc,outline='white');canvas.create_text(x+9,y-8,anchor='sw',text='Arrival',fill=fg)
        canvas.create_text(12,12,anchor='nw',text=f'{cam.zoom:.1f}× zoom  |  {backend}  |  {self.frame_ms:.1f} ms/last frame (~{1000/max(.1,self.frame_ms):.0f} FPS capacity)',fill=fg)
        from terrain_sculpt import SCULPT_TOOLS
        if self.tool in SCULPT_TOOLS:
            # The displayed times are wall-clock stage measurements, not GPU utilization.
            stage=f'Brush {self.sculpt_ms:.1f} ms ({self.sculpt_vertices:,} vertices)  |  Pick {self.sculpt_pick_ms:.1f} ms'
            if self.gpu_stats:
                a,b,c,d,_=self.gpu_stats
                stage+=f'\nCPU prep {a:.1f} ms  |  GL submit {b:.1f} ms  |  Readback/Tk {c+d:.1f} ms'
                if self.direct:stage+=f'  |  Last present {self.present_ms:.1f} ms'
            if self.sculpting:stage+='\nSculpting • stable terrain detail'
            # Native Windows overlays use a single-line bitmap font. Give each
            # line its own canvas item so both presentation paths agree.
            lines=stage.splitlines();labels=[canvas.create_text(12,cam.height-12-(len(lines)-1-i)*18,anchor='sw',text=line,fill='#e6edf4',tags='sculpt-timing') for i,line in enumerate(lines)]
            bounds=canvas.bbox('sculpt-timing')
            if bounds:
                bg=canvas.create_rectangle(bounds[0]-5,bounds[1]-4,bounds[2]+5,bounds[3]+4,fill='#18222d',outline='',tags='sculpt-timing');canvas.tag_lower(bg,labels[0])
        if self.region.active(world):
            x0,y0,x1,y1=self.region.area
            canvas.create_text(12,92,anchor='nw',text=f'Region ({x0},{y0})–({x1},{y1}) • {len(self.frame_rows):,}/{len(world.objects):,} references visible to renderer',fill='#ffd78b')
        if getattr(self,'light_status',''):canvas.create_text(12,72,anchor='nw',text=self.light_status,fill='#f8e4a3')
        if self.direct_error:canvas.create_text(12,52,anchor='nw',text='Native fallback: '+self.direct_error[:110],fill='#f1bb83')
        if self.gpu_error:canvas.create_text(12,32,anchor='nw',text='OpenGL fallback: '+self.gpu_error[:110],fill='#f1bb83')
        # North direction on screen, independent of camera yaw.
        p=cam.project(cam.x,cam.y,cam.z);q=cam.project(cam.x,cam.y+1000,cam.z);dx=q[0]-p[0];dy=q[1]-p[1];l=max(.001,math.hypot(dx,dy));x=cam.width-38;y=40
        canvas.create_line(x,y,x+dx/l*22,y+dy/l*22,fill=acc,width=2,arrow='last');canvas.create_text(x+dx/l*29,y+dy/l*29,text='N',fill=fg)
