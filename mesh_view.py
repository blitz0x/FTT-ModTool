"""Shaded mesh drawing and screen-space transform helpers."""
from hitch_monitor import timed
import math
from viewport import Camera
from ftt.construction.construction import rotate_vertex
from graphics import Presentation

def world_vertices(mesh,o,z):
    k=o['scale'];rx,ry,rz=o.get('angle_x',0),o.get('angle_y',0),o['angle']
    return [(o['x']+k*x,o['y']+k*y,z+k*h) for x,y,h in (rotate_vertex(v,rx,ry,rz) for v in mesh.vertices)]

def projected_faces(mesh,vertices,cam,limit=6000,selected=False,cut_z=None):
    # The painter renderer has a bounded per-frame polygon budget. Never present a
    # decimated shape as a complete one: callers use a labelled proxy above budget.
    if len(mesh.faces)>limit:return []
    if cut_z is not None:
        from vanilla_interior import clip_triangles
        from types import SimpleNamespace
        tris=clip_triangles(vertices,mesh.faces,cut_z)
        if len(tris)>limit:return []
        vertices=[v for tri in tris for v in tri]
        mesh=SimpleNamespace(faces=[(i,i+1,i+2) for i in range(0,len(vertices),3)])
    p=[cam.project(*v) for v in vertices];out=[]
    for a,b,c in mesh.faces:
        q=[p[a],p[b],p[c]]
        if max(t[0] for t in q)<0 or min(t[0] for t in q)>cam.width or max(t[1] for t in q)<0 or min(t[1] for t in q)>cam.height:continue
        u=[vertices[b][i]-vertices[a][i] for i in range(3)];v=[vertices[c][i]-vertices[a][i] for i in range(3)];n=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]);length=math.sqrt(sum(t*t for t in n))
        if length<1e-8:continue
        settings=getattr(cam,'preview_light',None)
        if settings is not None:
            from preview_lighting import lighting_shade
            light=lighting_shade(n,settings)
        else:light=.42+.55*abs((n[0]*.35-n[1]*.45+n[2]*.82)/length)
        rgb=(224,184,120) if selected else (177,185,190)
        colors=getattr(mesh,'colors',None)
        if colors and not selected:rgb=tuple(255*sum(colors[j][i] for j in (a,b,c))/3 for i in range(3))
        color='#%02x%02x%02x'%tuple(int(min(255,x*light)) for x in rgb)
        out.append((sum(t[2] for t in q)/3,q,color))
    return out

PREVIEW_BACKGROUNDS = {'Default': ('#10151b', '#a4b2c0', (.063,.082,.106,1.)),
                       'Black': ('#000000', '#dce4ed', (0.,0.,0.,1.)),
                       'White': ('#ffffff', '#35404b', (1.,1.,1.,1.))}

class Preview:
    def __init__(self,canvas,renderer=None):
        self.background_mode='Default';self.preview_light=None;self.preview_materials=None;self.canvas=canvas;self.mesh=None;self.message='Select an asset';self.camera=Camera(exaggeration=1);self.origin=None;self.renderer=renderer
        self.presentation=Presentation(canvas,self.draw,getattr(self,'presentation_label','Asset preview'),getattr(self,'native_compatible',True));canvas.bind('<Configure>',lambda e:self.draw());canvas.bind('<Button-1>',self.start);canvas.bind('<B1-Motion>',self.drag);canvas.bind('<ButtonRelease-1>',lambda e:setattr(self,'origin',None));canvas.bind('<MouseWheel>',self.zoom);canvas.bind('<Button-4>',self.zoom);canvas.bind('<Button-5>',self.zoom)
    def set_background(self, mode, redraw=True):
        self.background_mode = mode if isinstance(mode,str) and mode in PREVIEW_BACKGROUNDS else 'Default'
        if redraw: self.draw()
    def set_lighting(self,settings,redraw=True):
        from preview_lighting import validated
        self.preview_light=validated(settings) if settings is not None else None
        if redraw:self.draw()
    def set_materials(self,settings,redraw=True):
        from preview_materials import validated
        self.preview_materials=validated(settings)
        if redraw:self.draw()
    def set(self,mesh=None,message='Select an asset'):
        if self.mesh is not mesh:
            self.camera=Camera(exaggeration=1)
            if mesh:
                b=mesh.bounds;self.camera.x,self.camera.y,self.camera.z=((a+c)/2 for a,c in b);self.camera.extent=max(1,*(c-a for a,c in b));self.camera.zoom=1.4
        self.mesh=mesh;self.message=message;self.draw()
    def start(self,e):self.origin=(e.x,e.y)
    def drag(self,e):
        if self.origin:
            x,y=self.origin;self.origin=(e.x,e.y);self.camera.orbit(e.x-x,e.y-y);self.draw()
    def zoom(self,e):self.camera.magnify(1.2 if getattr(e,'num',0)==4 or getattr(e,'delta',0)>0 else 1/1.2);self.draw();return 'break'
    @timed("Asset / character mesh redraw")
    def draw(self):
        c=self.canvas;c.delete('all');cam=self.camera;self.render_details=''
        self.renderer=self.presentation.effective_renderer(self.renderer)
        native=self.presentation.start(self.renderer if self.mesh else None)
        bg,fg,rgba=PREVIEW_BACKGROUNDS[self.background_mode]
        if self.background_mode!='Default' or getattr(self,'_custom_background',False):
            if c.cget('bg')!=bg:c.configure(bg=bg)
        self._custom_background=self.background_mode!='Default'
        if getattr(self,'visible_only',False) and not c.winfo_ismapped():self.presentation.close();return
        cam.background=rgba;cam.preview_light=self.preview_light;cam.preview_materials=self.preview_materials
        cam.width=max(1,c.winfo_width());cam.height=max(1,c.winfo_height())
        if self.mesh and self.renderer:
            try:
                import tkinter as tk
                self.renderer.begin(cam);self.renderer.draw(self.mesh)
                def readback():
                    self.photo=tk.PhotoImage(master=c,data=self.renderer.image(cam.width,cam.height),format='PPM');item=c.create_image(0,0,anchor='nw',image=self.photo);c.tag_lower(item)
                if not native:readback()
                paths=set(p[2] for p in self.mesh.parts if p[2]);loaded=sum(self.renderer.last_draw_textures.get(p,False) for p in paths) if self.renderer.textured else 0
                status=f'OpenGL / {"native" if native else "readback"} • {loaded}/{len(paths)} diffuse maps'
                if self.preview_light and self.preview_light[0]=='Game':
                    status+=(' • Game material approximation' if not self.renderer.character_shader_error else ' • Game diffuse fallback')
                    if not self.renderer.character_shader_error:status+=f' • {len(self.mesh.normal_textures)} normal maps'
                self.render_details=f'{status} • {len(self.mesh.faces):,} triangles'
                if getattr(self,'show_render_details',True):
                    c.create_text(8,8,anchor='nw',text=status,fill=fg);c.create_text(8,cam.height-7,anchor='sw',text=f'{len(self.mesh.faces):,} tris • drag to orbit',fill=fg)
                elif loaded<len(paths) or 'fallback' in status:
                    c.create_text(8,8,anchor='nw',text='Some materials unavailable — see preview details',fill=fg,width=max(100,cam.width-16))
                self.draw_model_overlays();self.presentation.finish(cam.width,cam.height,readback);return
            except Exception as e:self.message='OpenGL fallback: '+str(e);c.delete('all')
        self.presentation.software()
        if self.mesh and len(self.mesh.faces)<=18000:
            for _,q,col in sorted(projected_faces(self.mesh,self.mesh.vertices,cam,18000),key=lambda x:x[0],reverse=True):c.create_polygon(*[v for p in q for v in p[:2]],fill=col,outline='')
            self.render_details=f'Software shaded geometry • {len(self.mesh.faces):,} triangles'
            if getattr(self,'show_render_details',True):
                c.create_text(8,8,anchor='nw',text='NIF • shaded geometry',fill=fg);c.create_text(8,cam.height-7,anchor='sw',text=f'{len(self.mesh.faces):,} tris • drag to orbit',fill=fg)
            else:c.create_text(8,8,anchor='nw',text='Shape preview — textures unavailable',fill=fg)
        else:
            msg='Model exceeds preview budget' if self.mesh else self.message;c.create_text(cam.width/2,cam.height/2,text=msg,fill=fg,width=max(100,cam.width-18),justify='center')
        self.draw_model_overlays()
    def draw_model_overlays(self):pass

MOVE_HANDLE_LENGTH=68
MOVE_HANDLE_HIT=12

def selection_bounds_points(bounds,o,z):
    """Eight oriented local-bounds corners transformed exactly like the mesh."""
    from itertools import product
    if bounds is None:return []
    k=o['scale'];angles=(o.get('angle_x',0),o.get('angle_y',0),o.get('angle',0))
    return [(o['x']+k*x,o['y']+k*y,z+k*h) for x,y,h in (rotate_vertex(v,*angles) for v in product(*bounds))]

def draw_selection_bounds(canvas,cam,bounds,o,z):
    points=selection_bounds_points(bounds,o,z)
    if not points:return
    p=[cam.project(*v)[:2] for v in points]
    if max(x for x,y in p)<0 or min(x for x,y in p)>cam.width or max(y for x,y in p)<0 or min(y for x,y in p)>cam.height:return
    for i,a in enumerate(p):
        for bit in (1,2,4):
            j=i^bit
            if j>i and math.dist(a,p[j])>.5:
                canvas.create_line(*a,*p[j],fill='#a5bdc9',width=1,dash=(4,4),tags='selection_bounds')

def draw_move_handle(canvas,name,a,b,col,tags=()):
    canvas.create_line(*a,*b,fill=col,width=4,arrow='last',arrowshape=(12,15,5),tags=tags)
    canvas.create_text(b[0],b[1]-11,text=name,fill=col,tags=tags)

def axis_handles(cam,o,z):
    origin=cam.project(o['x'],o['y'],z)[:2];axes={}
    for key,unit,col in [('X',(1,0,0),'#f17676'),('Y',(0,1,0),'#79d09c'),('Z',(0,0,1),'#79b7f2')]:
        p=cam.project(o['x']+unit[0],o['y']+unit[1],z+unit[2]);dx,dy=p[0]-origin[0],p[1]-origin[1];length=math.hypot(dx,dy)
        if length>1e-8:axes[key]=(origin,(origin[0]+dx/length*MOVE_HANDLE_LENGTH,origin[1]+dy/length*MOVE_HANDLE_LENGTH),(dx,dy),col)
    return axes

def axis_delta(vector,dx,dy):
    x,y=vector;return (x*dx+y*dy)/(x*x+y*y)

def segment_distance(x,y,a,b):
    dx=b[0]-a[0];dy=b[1]-a[1];t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy)));return math.hypot(x-a[0]-t*dx,y-a[1]-t*dy)
