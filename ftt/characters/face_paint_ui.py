"""Modeless head texture painting studio; only Apply creates an NPC texture draft."""
import io
from threading import Event
from queue import SimpleQueue, Empty
from concurrent.futures import CancelledError, Future
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from dataclasses import replace
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog
from dark_dialogs import colorchooser, messagebox, simpledialog
from PIL import Image
from window_policy import EditorWindow
from processing import processing, track_future
from ftt.characters.face_paint import Projection, UVProjection, MirrorProjection, replay_stroke
from ftt.materials.paint_layers import LayerDocument, TransferBrush
from native_gl import LiveTexture
from ftt.materials.texture_import import encode_dds
from ftt.characters.character_workshop_ui import CharacterModelView, pan_character_camera


def preview_dds(image):
    # Live display is intentionally smaller than the full-resolution working image.
    w,h=image.size;k=min(1,1024/max(w,h))
    im=image.resize((max(1,round(w*k)),max(1,round(h*k))),Image.Resampling.BOX) if k<1 else image
    b=io.BytesIO();im.save(b,format='DDS');return b.getvalue(),im


class PaintModelView(CharacterModelView):
    native_compatible=False
    presentation_label="Face painting"
    def _draw_now(self):
        super()._draw_now()
        if self.canvas.winfo_exists() and self.canvas.winfo_ismapped():self.restore_cursor()

class FacePaintStudio(EditorWindow):
    def __init__(self,owner,mesh,resource,raw,face_ids,texture_key,apply,executor,layer_archive=None,project_apply=None,asset_mode=False,material_preview=None,material_mode=False):
        with Image.open(io.BytesIO(raw)) as im:doc=LayerDocument.load(io.BytesIO(layer_archive),im.size) if layer_archive is not None else LayerDocument(im)
        super().__init__(owner);self.owner=owner;self.resource=resource;self.apply_result=apply;self.executor=executor;self.project_apply=project_apply;self.asset_mode=asset_mode;self.material_mode=material_mode;self.material_preview=material_preview;self.close_after_apply=False;self.doc=doc
        self.paint_title='Material Texture Paint' if material_mode else 'Texture Paint Studio' if asset_mode else 'Face Texture Painting Studio';self.title(self.paint_title);self.geometry(f'{min(1200,max(800,self.winfo_screenwidth()-32))}x{min(800,max(580,self.winfo_screenheight()-80))}' if material_mode else '1200x800');self.minsize(800,580)
        w,h=self.doc.image.size;k=min(1,1024/max(w,h));self.preview_size=(max(1,round(w*k)),max(1,round(h*k)))
        self.high_res=self.preview_size!=self.doc.image.size
        self.live_doc=self.doc.proxy(self.preview_size) if self.high_res else self.doc
        self.live_texture=LiveTexture(self.live_doc.image);self.paint_executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='face-paint') if self.high_res else None
        self.paint_jobs=deque();self.paint_poll=None;self.warm_job=None;self.projection_poll=None;self.projection_future=None;self.uv_job=None;self.stroke_points=[];self.stroke_settings=None;self.stroke_projection=None;self.cursor_position=None;self.paint_error=None;self.last_proxy=None;self.structure_busy=False;self.layer_file_revision=0
        self.mesh=mesh;self.face_ids=tuple(face_ids);self.original_texture_key=texture_key;self.pending_surface=None;self.pending_surface_hit=None;self.texture_key='face_paint/'+str(id(self))
        # Do not change other materials even if their original bytes were identical.
        paint_set=set(self.face_ids);mesh.parts=[(a,n,self.texture_key if k==texture_key and a in paint_set else k) for a,n,k in mesh.parts];mesh.textures[self.texture_key]=mesh.textures[texture_key];mesh.live_textures={self.texture_key:self.live_texture}
        if material_preview is not None:material_preview.bind(self.texture_key,self.live_texture,True)
        self.job=None;self.poll=None;self.redraw=None;self.projection=None;self.projection_key=None;self.drag=None;self.painting=False;self.last=None;self.changed=False;self.saved_revision=self.doc.revision;self.color='#573341';self.uv_photo=None;self.uv_bounds=None;self.uv_zoom=1.;self.uv_pan=(0.,0.);self.uv_drag=None;self.uv_cursor_position=None;self.stroke_surface=None;self.clone_source=None;self.source_armed=False;self.stamp_spec=None;self.preset_window=None;self.ai_window=None;self.ai_settings=None;self.ai_cancel=None;self.ai_messages=SimpleQueue()
        self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Destroy>',self.destroyed,add='+')
        f=ttk.Frame(self,padding=10);f.pack(fill='both',expand=True)
        ttk.Label(f,text=self.paint_title,style='Section.TLabel').pack(anchor='w')
        ttk.Label(f,text=f'{resource.path}  •  {self.doc.image.width:,} × {self.doc.image.height:,}  •  {"Asset texture" if asset_mode else "NPC only"}',style='Hint.TLabel').pack(anchor='w',pady=(0,7))
        self.build_surface_picker(f)
        tools=ttk.Frame(f);tools.pack(fill='x',pady=(0,4));self.tool=tk.StringVar(self,value='Paint')
        tool_select=ttk.Combobox(tools,textvariable=self.tool,values=('Paint','Erase','Select Face','Select Island','Polygon','Sample material','Clone','Gradient','Orbit') if material_mode else ('Paint','Clone','Heal','Stamp','Orbit','Pick color'),state='readonly',width=12);tool_select.pack(side='left',padx=(0,7));tool_select.bind('<<ComboboxSelected>>',lambda e:self.change_tool());
        for seq in ('<MouseWheel>','<Button-4>','<Button-5>'):tool_select.bind(seq,lambda e:'break')
        self.swatch=tk.Canvas(tools,width=34,height=23,bg=self.color,highlightthickness=1,highlightbackground='#77828e',cursor='hand2');self.swatch.pack(side='left',padx=4);self.swatch.bind('<Button-1>',self.choose_color)
        color_button=ttk.Button(tools,text='Color…',command=self.choose_color);color_button.pack(side='left')
        self.color_text=tk.StringVar(self,value=self.color);color_label=ttk.Label(tools,textvariable=self.color_text,width=9);color_label.pack(side='left',padx=4)
        if material_mode:
            self.swatch.pack_forget();color_button.pack_forget();color_label.pack_forget()
        elif asset_mode and hasattr(owner,'open_material_brush'):
            ttk.Button(tools,text='Material Brush…',command=lambda:owner.open_material_brush(self)).pack(side='left',padx=4)
        self.undo_btn=ttk.Button(tools,text='Undo',command=self.undo);self.undo_btn.pack(side='left',padx=3)
        self.redo_btn=ttk.Button(tools,text='Redo',command=self.redo);self.redo_btn.pack(side='left',padx=3)
        ttk.Button(tools,text='Frame All' if asset_mode else 'Fit / front',command=self.fit).pack(side='right')
        if asset_mode:
            self.gif_btn=ttk.Button(tools,text='Spin preview / GIF…',command=self.export_spin);self.gif_btn.pack(side='right',padx=5)
        if material_preview is not None:
            self.shading=tk.StringVar(self,value='Material Preview');shading=ttk.Combobox(tools,textvariable=self.shading,values=('Material Preview','Paint Channel'),state='readonly',width=17);self.shading_box=shading;shading.pack(side='right',padx=5);shading.bind('<<ComboboxSelected>>',lambda e:self.change_shading())
            if material_preview.role!='Base Color':self.set_color('#808080')
        if material_mode:
            ttk.Button(tools,text='Fullscreen (F11)',command=self.toggle_paint_fullscreen).pack(side='right',padx=4)
            ttk.Button(tools,text='Tools (F10)',command=self.toggle_paint_tools).pack(side='right',padx=4)
        views=ttk.Frame(f);views.pack(fill='x',pady=(0,4));ttk.Label(views,text='View').pack(side='left',padx=(0,6));self.view_buttons={}
        for name in ('Front','Back','Left','Right','Top','Bottom','Perspective'):
            button=ttk.Button(views,text=name,command=lambda n=name:self.set_view(n));button.pack(side='left',padx=2);self.view_buttons[name]=button
        if material_mode:
            # Footer is allocated before the expandable workspace: never clipped by controls.
            footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=(5,0))
            workspace=ttk.Frame(f);workspace.pack(fill='both',expand=True)
            self.paint_sidebar=ttk.Frame(workspace,width=355);self.paint_sidebar.pack(side='right',fill='y',padx=(6,0));self.paint_sidebar.pack_propagate(False)
            self.sidebar_split=ttk.Panedwindow(self.paint_sidebar,orient='vertical');self.sidebar_split.pack(fill='both',expand=True)
            self.paint_properties=ttk.Frame(self.sidebar_split);self.paint_tabs=ttk.Notebook(self.paint_properties);self.paint_tabs.pack(fill='both',expand=True)
            self.sidebar_split.add(self.paint_properties,weight=3)
            brush_parent=self.paint_tool_page(self.paint_tabs,'Brush')
            self.paint_workspace=workspace;self.paint_fullscreen=False
            self.bind('<F11>',self.toggle_paint_fullscreen,add='+');self.bind('<Escape>',self.exit_paint_fullscreen,add='+');self.bind('<F10>',self.toggle_paint_tools,add='+')
        else:brush_parent=f
        brush=ttk.Frame(brush_parent);brush.pack(fill='x',pady=4)
        self.radius=tk.DoubleVar(self,value=24);self.opacity=tk.DoubleVar(self,value=45);self.hardness=tk.DoubleVar(self,value=40)
        for title,var,a,b in [('Radius (px)',self.radius,2,100),('Opacity %',self.opacity,1,100),('Hardness %',self.hardness,0,100)]:
            cell=ttk.Frame(brush);cell.pack(side='top' if material_mode else 'left',fill='x',expand=not material_mode,padx=(0,4),pady=3);ttk.Label(cell,text=title).pack(side='left');val=tk.StringVar(self,value=str(round(var.get())))
            ttk.Scale(cell,from_=a,to=b,variable=var,command=lambda _,v=var,t=val:t.set(str(round(v.get())))).pack(side='left',fill='x',expand=True,padx=4);ttk.Label(cell,textvariable=val,width=3).pack(side='left')
        mirror=ttk.Frame(brush_parent);mirror.pack(fill='x',pady=(0,4));self.symmetry=tk.BooleanVar(self,value=False);self.mirror_axis=tk.StringVar(self,value='50.0')
        self.mirror_check=ttk.Checkbutton(mirror,text='Mirror paint (UV left/right)',variable=self.symmetry,command=self.change_tool);self.mirror_check.pack(side='top' if material_mode else 'left',anchor='w');ttk.Label(mirror,text='Mirror U %').pack(side='left',padx=(4,4));ttk.Entry(mirror,textvariable=self.mirror_axis,width=6).pack(side='left');
        if not material_mode:ttk.Label(mirror,text='Set mirror center for the UV layout.' if asset_mode else 'Center at 50% for standard faces; adjust for custom UVs.',style='Hint.TLabel').pack(side='left',padx=6)
        if material_preview is not None and material_preview.role!='Base Color':
            valuebar=ttk.Frame(f);valuebar.pack(fill='x',pady=(0,4));ttk.Label(valuebar,text=material_preview.role+' brush value').pack(side='left');self.brush_value=tk.DoubleVar(self,value=128/255);self.brush_value_text=tk.StringVar(self,value='0.502');ttk.Scale(valuebar,from_=0,to=1,variable=self.brush_value,command=self.set_brush_value).pack(side='left',fill='x',expand=True,padx=8);ttk.Label(valuebar,textvariable=self.brush_value_text,width=6).pack(side='left');ttk.Button(valuebar,text='0',width=4,command=lambda:self.set_brush_value(0)).pack(side='left',padx=2);ttk.Button(valuebar,text='1',width=4,command=lambda:self.set_brush_value(1)).pack(side='left',padx=2)
        sourcebar=ttk.Frame(f);sourcebar.pack(fill='x',pady=(0,4));self.source_btn=ttk.Button(sourcebar,text='Set clone / heal source…',command=self.arm_source);self.source_btn.pack(side='left');ttk.Button(sourcebar,text='Clear source',command=self.clear_source).pack(side='left',padx=4);self.source_label=tk.StringVar(self,value='No source selected');ttk.Label(sourcebar,textvariable=self.source_label,style='Hint.TLabel').pack(side='left',padx=4)
        ttk.Button(sourcebar,text='Presets / decals…',command=self.open_presets).pack(side='right')
        if material_mode:sourcebar.pack_forget()
        if not asset_mode:ttk.Button(sourcebar,text='Optional AI edit…',command=self.open_ai).pack(side='right',padx=4)
        self.build_layers(self.paint_tabs if material_mode else f)
        if not material_mode:ttk.Label(f,text='Left drag: paint  •  Right drag: orbit  •  Middle drag: pan  •  Wheel: zoom  •  Both views paint the same texture',style='Hint.TLabel').pack(anchor='w',pady=(0,5))
        panes=ttk.Panedwindow(workspace if material_mode else f,orient='horizontal');panes.pack(fill='both',expand=True);self.paint_panes=panes;a=ttk.Frame(panes);b=ttk.Frame(panes);panes.add(a,weight=3);panes.add(b,weight=2)
        meshbar=ttk.Frame(a);meshbar.pack(fill='x')
        ttk.Label(meshbar,text='Paint on mesh' if asset_mode else 'Paint on head',style='Section.TLabel').pack(side='left')
        if material_mode:
            self.active_tool_label=ttk.Label(meshbar,text='',foreground='#9edcf3',style='Section.TLabel');self.active_tool_label.pack(side='right',padx=(4,0))
        uvbar=ttk.Frame(b);uvbar.pack(fill='x');ttk.Label(uvbar,text='Material / Mask (UV)' if material_mode else 'Paint on UV texture',style='Section.TLabel').pack(side='left');ttk.Button(uvbar,text='Fit UV',command=self.fit_uv).pack(side='right')
        self.canvas=tk.Canvas(a,bg='#10151b',highlightthickness=0,width=600,height=500);self.canvas.pack(fill='both',expand=True)
        self.uv_canvas=tk.Canvas(b,bg='#10151b',highlightthickness=0,width=350,height=500);self.uv_canvas.pack(fill='both',expand=True);self.uv_canvas.bind('<Configure>',self.resize_uv);self.uv_canvas.bind('<Map>',lambda e:self.schedule_preview())
        self.view=PaintModelView(self.canvas,owner.models[1].renderer);self.view.restore_cursor=self.restore_cursor;self.view.draw_model_overlays=self.paint_overlays;self.view.set_lighting(owner.models[1].preview_light or ('Studio','100%','Front left'),False);self.view.set_materials(owner.models[1].preview_materials,False);self.view.set_background(owner.models[1].background_mode,False);self.view.set(mesh)
        for seq,fn in [('<Button-1>',self.press),('<B1-Motion>',self.move),('<ButtonRelease-1>',self.release),('<Button-3>',lambda e:self.start_nav(e,'orbit')),('<B3-Motion>',self.nav),('<ButtonRelease-3>',self.release_nav),('<Button-2>',lambda e:self.start_nav(e,'pan')),('<B2-Motion>',self.nav),('<ButtonRelease-2>',self.release_nav),('<Motion>',self.cursor),('<Leave>',self.leave_cursor)]:self.canvas.bind(seq,fn)
        for seq in ('<MouseWheel>','<Button-4>','<Button-5>'):self.canvas.bind(seq,self.zoom)
        for seq,fn in [('<Button-1>',self.uv_press),('<B1-Motion>',self.uv_move),('<ButtonRelease-1>',self.uv_release),('<Button-2>',self.uv_start_pan),('<B2-Motion>',self.uv_move_pan),('<ButtonRelease-2>',self.uv_end_pan),('<Button-3>',self.uv_start_pan),('<B3-Motion>',self.uv_move_pan),('<ButtonRelease-3>',self.uv_end_pan),('<Motion>',self.uv_cursor),('<Leave>',self.uv_leave)]:self.uv_canvas.bind(seq,fn)
        for seq in ('<MouseWheel>','<Button-4>','<Button-5>'):self.uv_canvas.bind(seq,self.zoom_uv)
        self.canvas.bind('<Configure>',self.resize_canvas,add='+')
        self.bind('<Control-z>',lambda e:self.undo());self.bind('<Control-y>',lambda e:self.redo())
        if not material_mode:
            footer=ttk.Frame(f);footer.pack(fill='x',pady=(8,0))
        self.status=tk.StringVar(self,value='Paint directly on the mesh. Only the selected texture is edited.' if asset_mode else 'Paint directly on the head. Only the selected diffuse texture is edited.');
        # Pack actions first so status text can never consume their space.
        status_label=ttk.Label(footer,textvariable=self.status,wraplength=460 if material_mode else 620)
        self.apply_btn=ttk.Button(footer,text='Apply texture' if asset_mode else 'Apply to character',style='Accent.TButton',command=self.apply);self.apply_btn.pack(side='right',padx=(5,0));ttk.Button(footer,text='Close',command=self.close).pack(side='right')
        status_label.pack(side='left',fill='x',expand=True)
        self.ai_cancel_btn=ttk.Button(footer,text='Cancel AI',command=self.cancel_ai)
        self.fit();self.refresh_layers();self.update_buttons();self.schedule_preview()
        if material_mode:
            for tab in self.paint_tabs.winfo_children():tab.bind_children()
            self.after_idle(self.maximize_paint_workspace)
    def maximize_paint_workspace(self):
        if not self.winfo_exists() or self.paint_fullscreen or getattr(self,'restored_paint_layout',False):return
        try:self.state('zoomed')
        except tk.TclError:
            try:self.attributes('-zoomed',True)
            except tk.TclError:pass
    def paint_tool_page(self,notebook,title):
        from design_ui import ScrollPanel
        page=ScrollPanel(notebook,padding=7,width=290);notebook.add(page,text=title);return page.content
    def toggle_paint_fullscreen(self,event=None):
        self.finish_stroke();self.paint_fullscreen=not self.paint_fullscreen
        self.attributes('-fullscreen',self.paint_fullscreen)
        return 'break'
    def exit_paint_fullscreen(self,event=None):
        if self.paint_fullscreen:self.toggle_paint_fullscreen();return 'break'
    def toggle_paint_tools(self,event=None):
        self.finish_stroke()
        if self.paint_sidebar.winfo_manager():self.paint_sidebar.pack_forget()
        else:self.paint_sidebar.pack(side='right',fill='y',padx=(6,0),before=self.paint_panes)
        return 'break'
    def build_surface_picker(self,parent):
        if not self.asset_mode or not hasattr(self.owner,'paint_targets') or self.owner.mode.get()!='Project textures':return
        from meshes import normalize
        self.surface_paths=list(self.owner.paint_targets());self.active_surface=normalize(self.original_texture_key)
        if self.active_surface not in self.surface_paths:return
        row=ttk.Frame(parent);row.pack(fill='x',pady=(0,5));ttk.Label(row,text='Paint surface').pack(side='left')
        self.surface_choice=ttk.Combobox(row,values=self.surface_paths,state='readonly',width=42);self.surface_choice.set(self.active_surface);self.surface_choice.pack(side='left',fill='x',expand=True,padx=5)
        self.surface_choice.bind('<<ComboboxSelected>>',lambda e:self.request_surface(self.surface_choice.get()))
        self.surface_auto=tk.BooleanVar(self,value=True);ttk.Checkbutton(row,text='Auto-apply on surface change',variable=self.surface_auto).pack(side='right')
        if not self.material_mode:ttk.Label(parent,text='Click another textured surface to switch and paint. Each continuous stroke targets one texture.',style='Hint.TLabel').pack(anchor='w')
    def surface_state(self):
        return dict(fullscreen=getattr(self,'paint_fullscreen',False),tools_hidden=self.material_mode and not self.paint_sidebar.winfo_manager(),tool_tab=self.paint_tabs.index('current') if self.material_mode else None,camera=replace(self.view.camera),geometry=self.geometry(),window_state=self.state(),radius=self.radius.get(),opacity=self.opacity.get(),hardness=self.hardness.get(),tool=self.tool.get(),color=self.color,auto=self.surface_auto.get(),symmetry=self.symmetry.get(),axis=self.mirror_axis.get())
    def restore_surface_state(self,state):
        self.geometry(state['geometry']);self.view.camera=state['camera']
        if self.material_mode:
            self.restored_paint_layout=True
            if state.get('fullscreen'):self.toggle_paint_fullscreen()
            if state.get('tools_hidden'):self.toggle_paint_tools()
            if state.get('tool_tab') is not None:self.paint_tabs.select(state['tool_tab'])
        if state['window_state']=='zoomed' and not getattr(self,'paint_fullscreen',False):
            try:self.state('zoomed')
            except tk.TclError:pass
        for name in ('radius','opacity','hardness','tool','symmetry'):getattr(self,name).set(state[name])
        self.mirror_axis.set(state['axis']);self.surface_auto.set(state['auto']);self.set_color(state['color']);self.change_tool();self.invalidate_projection();self.view.draw();self.status.set('Surface switched. Continue painting on the selected texture.')
    def request_surface(self,path,hit=None):
        if not hasattr(self,'surface_choice'):return False
        self.surface_choice.set(self.active_surface)
        if path==self.active_surface:return False
        self.finish_stroke()
        if self.job or self.paint_jobs:
            self.status.set('Wait for the current paint processing to finish, then select the surface again.');return True
        try:self.owner.validate_paint_surface(path)
        except Exception as exc:self.status.set('Cannot paint this surface: '+str(exc));return True
        if self.doc.revision!=self.saved_revision:
            if not self.surface_auto.get():
                answer=messagebox.askyesnocancel('Switch paint surface','Apply the current surface painting before switching? No discards unapplied changes.',parent=self)
                if answer is None:return True
                if not answer:self.owner.switch_paint_surface(self,path,hit);return True
            self.pending_surface=path;self.pending_surface_hit=hit;self.apply()
            if not self.job:self.pending_surface=None;self.pending_surface_hit=None;self.status.set('Current paint cannot be applied. Resolve it before switching surfaces.')
        else:self.owner.switch_paint_surface(self,path,hit)
        return True
    def route_surface_click(self,e):
        if not hasattr(self,'surface_choice') or self.tool.get()=='Orbit' or self.job or self.paint_jobs:return False
        p=self.project();x,y=int(e.x),int(e.y)
        if not (0<=x<p.w and 0<=y<p.h):return False
        i=int(p.owner[y,x])
        if i<0 or i in p.paintable:return False
        from meshes import normalize
        for start,count,key in self.mesh.parts:
            if start<=i<start+count:
                if key and normalize(key) in self.surface_paths:
                    from ftt.characters.face_paint import bary
                    b=bary(p.tris[i,:,:2],x+.5,y+.5);hit=None
                    if b is not None and self.tool.get() in ('Paint','Erase','Select Face','Select Island','Pick color'):
                        point=tuple(sum(float(b[j])*self.mesh.vertices[int(p.faces[i,j])][k] for j in range(3)) for k in range(3));hit=(point,getattr(e,'state',0))
                    return self.request_surface(normalize(key),hit)
                break
        self.status.set('This surface has no supported paintable diffuse texture / UVs.');return True
    def paint_surface_hit(self,hit):
        if not self.winfo_exists() or self.job or self.paint_jobs:return
        from types import SimpleNamespace
        point,state=hit;cam,_=self.projection_camera();x,y,_=cam.project(*point);p=self.project();x,y=int(x),int(y)
        if 0<=x<p.w and 0<=y<p.h and int(p.owner[y,x]) in p.paintable:
            event=SimpleNamespace(x=x,y=y,state=state);self.press(event);self.release(event)
        else:self.status.set('Surface switched. Click the new surface to paint.')
    def complete_surface_switch(self):
        target=self.pending_surface;hit=self.pending_surface_hit;self.pending_surface=None;self.pending_surface_hit=None
        if target:
            return self.owner.switch_paint_surface(self,target,hit)
        return False
    def change_shading(self):
        self.finish_stroke();self.material_preview.bind(self.texture_key,self.live_texture,self.shading.get()=='Material Preview');self.view.draw()
    def paint_overlays(self):
        if self.material_preview is None:return
        error=getattr(self.mesh,'asset_pbr_error',None)
        label='Paint Channel' if self.shading.get()=='Paint Channel' else 'Material Preview • live '+self.material_preview.role
        if not self.view.renderer:label='OpenGL unavailable • use UV texture view'
        elif error and self.shading.get()=='Material Preview':label='Material shader unavailable • switch to Paint Channel'
        self.canvas.create_text(8,30,anchor='nw',text=label,fill='#80c6df')
    def build_layers(self,parent):
        row=ttk.Frame(parent);row.pack(fill='x',pady=(1,3));self.layer_controls=[]
        ttk.Label(row,text='Layer').pack(side='left');self.layer_choice=tk.StringVar(self);self.layer_combo=ttk.Combobox(row,textvariable=self.layer_choice,state='readonly',width=24);self.layer_combo.pack(side='left',padx=4);self.layer_combo.bind('<<ComboboxSelected>>',self.select_layer);self.layer_controls.append(self.layer_combo);self.layer_combo.bind('<MouseWheel>',lambda e:'break');self.layer_combo.bind('<Button-4>',lambda e:'break');self.layer_combo.bind('<Button-5>',lambda e:'break')
        for label,action in [('+','add'),('Rename','rename'),('Delete','delete'),('↑','up'),('↓','down'),('Show / hide','visibility')]:
            w=ttk.Button(row,text=label,width=3 if label in ('+','↑','↓') else None,command=lambda a=action:self.layer_action(a));w.pack(side='left',padx=2);self.layer_controls.append(w)
        row2=ttk.Frame(parent);row2.pack(fill='x',pady=(0,4));ttk.Label(row2,text='Layer opacity %').pack(side='left');self.layer_opacity=tk.StringVar(self,value='100');entry=ttk.Entry(row2,textvariable=self.layer_opacity,width=5);entry.pack(side='left',padx=4);entry.bind('<Return>',lambda e:self.layer_action('opacity'));self.layer_controls.append(entry)
        w=ttk.Button(row2,text='Set',command=lambda:self.layer_action('opacity'));w.pack(side='left');self.layer_controls.append(w)
        ttk.Label(row2,text='Brush target').pack(side='left',padx=(12,4));self.layer_target=tk.StringVar(self,value='Paint');target=ttk.Combobox(row2,textvariable=self.layer_target,values=('Paint','Hide','Reveal'),state='readonly',width=9);target.pack(side='left');target.bind('<<ComboboxSelected>>',self.select_target);self.layer_controls.append(target);target.bind('<MouseWheel>',lambda e:'break');target.bind('<Button-4>',lambda e:'break');target.bind('<Button-5>',lambda e:'break')
        for label,cmd in [('Reset mask',lambda:self.layer_action('reset_mask')),('Export layers…',self.save_layers),('Import layers…',self.open_layers)]:
            w=ttk.Button(row2,text=label,command=cmd);w.pack(side='left',padx=3);self.layer_controls.append(w)
        ttk.Label(parent,text='Topmost layer first. Hide / Reveal paints the selected layer mask; brush opacity and mirror still apply.',style='Hint.TLabel').pack(anchor='w')
    def refresh_layers(self):
        d=self.live_doc;ordered=list(reversed(d.layers));self.layer_ids=[l.uid for l in ordered];self.layer_combo.configure(values=[f'{l.name}{" (mask only)" if l.selection else ""} [{"on" if l.visible else "off"}, {l.opacity}%]' for l in ordered]);self.layer_combo.current(self.layer_ids.index(d.selected));self.layer_opacity.set(str(d.layer().opacity));self.layer_target.set(d.target)
    def layer_ready(self):
        self.finish_stroke();return not self.job and not self.paint_jobs
    def select_layer(self,e=None):
        if not self.layer_ready():return
        i=self.layer_combo.current()
        if 0<=i<len(self.layer_ids):self.doc.selected=self.live_doc.selected=self.layer_ids[i];self.refresh_layers()
    def select_target(self,e=None):
        if not self.layer_ready():return
        self.doc.target=self.live_doc.target=self.layer_target.get()
        self.status.set({'Paint':'Painting color on the active layer.','Hide':'Painting the mask to hide parts of this layer.','Reveal':'Painting the mask to restore parts of this layer.'}[self.doc.target])
    def layer_action(self,action):
        if not self.layer_ready():return
        value=None
        if action in ('add','rename'):
            value=simpledialog.askstring('Paint layer','Layer name:',initialvalue=('Layer '+str(self.doc.next_uid) if action=='add' else self.doc.layer().name),parent=self)
            if not value:return
        if action=='delete' and not messagebox.askyesno('Delete layer','Delete the selected paint layer? This can be undone.',parent=self):return
        if action=='opacity':
            try:value=int(self.layer_opacity.get());assert 0<=value<=100
            except (ValueError,AssertionError):self.status.set('Enter a layer opacity from 0 to 100.');return
        if self.high_res:
            def work():
                try:self.doc.edit(action,value);self.doc.take_dirty();return self.doc.proxy(self.preview_size),None
                except Exception as exc:return self.doc.proxy(self.preview_size),str(exc)
            self.structure_busy=True;self.enqueue_paint(self.paint_executor.submit(work));self.update_buttons()
        else:
            try:self.doc.edit(action,value);self.refresh_layers();self.changed=True;self.schedule_preview();self.update_buttons()
            except ValueError as exc:self.status.set(str(exc))
    def save_layers(self):
        if not self.layer_ready():return
        path=filedialog.asksaveasfilename(parent=self,defaultextension='.nvpaint',filetypes=[('Layered face texture','*.nvpaint')])
        if path:self.file_job('save',path)
    def open_layers(self):
        if not self.layer_ready():return
        path=filedialog.askopenfilename(parent=self,filetypes=[('Layered face texture','*.nvpaint')])
        if not path:return
        if not messagebox.askyesno('Open layers','Replace the current working layer stack and base texture with this file? Apply will replace the current character texture.',parent=self):return
        self.file_job('open',path)
    def file_job(self,action,path):
        def work():
            if action=='save':self.doc.save(path);return None
            doc=LayerDocument.load(path,self.doc.image.size);return doc,doc.proxy(self.preview_size) if self.high_res else doc
        self.status.set('Saving layers…' if action=='save' else 'Opening layers…');self.job=track_future(self,'Layered face texture…',self.executor.submit(work));self.update_buttons();self.poll=self.after(80,lambda:self.finish_file_job(action))
    def finish_file_job(self,action):
        self.poll=None
        if not self.job:return
        if not self.job.done():self.poll=self.after(80,lambda:self.finish_file_job(action));return
        f=self.job;self.job=None
        try:
            result=f.result()
            if action=='open':
                self.doc,self.live_doc=result;self.clear_source();self.saved_revision=-1;self.layer_file_revision=self.doc.revision;self.live_texture.update(self.live_doc.image);self.changed=True;self.refresh_layers();self.schedule_preview()
            if action=='save':self.layer_file_revision=self.doc.revision
            self.status.set('Optional layer archive exported. Apply to character to retain your work in the project.' if action=='save' else 'Layer file opened. Apply to update the character.')
        except Exception as exc:self.status.set('Layer file error: '+str(exc));messagebox.showerror('Layered face texture',str(exc),parent=self)
        self.update_buttons()
    def open_ai(self):
        if not self.layer_ready():return
        if self.ai_window is not None and self.ai_window.winfo_exists():self.ai_window.lift();self.ai_window.refresh();return
        from ftt.materials.paint_ai_ui import AIEditWindow
        self.ai_window=AIEditWindow(self)
    def arm_ai_selection(self):
        if not self.layer_ready():self.status.set('Wait for painting to finish.');return False
        try:
            for d in (self.doc,self.live_doc) if self.high_res else (self.doc,):
                l=d.selection_layer()
                if l is None:d.edit('selection')
                else:
                    d.selected=l.uid
                    if not l.visible:d.edit('visibility')
                d.target='Paint'
            self.tool.set('Paint');self.clear_source();self.set_color('#21c5e8');self.opacity.set(100);self.hardness.set(75);self.refresh_layers();self.changed=True;self.schedule_preview();self.update_buttons();self.status.set('Paint the cyan AI mask. Hide / Reveal refines coverage. Reopen AI edit to generate; delete mask to discard.');return True
        except ValueError as exc:self.status.set(str(exc));return False
    def start_ai(self,settings):
        if not self.layer_ready():self.status.set('Wait for painting to finish.');return False
        from ftt.materials.paint_ai import selection_tiles,generate_layer
        try:selection_tiles(self.doc)
        except ValueError as exc:self.status.set(str(exc));return False
        self.ai_settings=settings;self.ai_cancel=Event();self.ai_messages=SimpleQueue();self.status.set('Preparing masked local AI generation…')
        self.job=track_future(self,'Localized AI face editing…',self.executor.submit(generate_layer,self.doc,settings,self.ai_cancel,self.ai_messages.put));self.ai_cancel_btn.pack(side='right',padx=4);self.update_buttons();self.poll=self.after(80,self.finish_ai);return True
    def cancel_ai(self):
        if self.ai_cancel is not None:self.ai_cancel.set();self.status.set('Canceling local generation…')
    def finish_ai(self):
        self.poll=None
        if self.ai_cancel is None or self.job is None:return
        while True:
            try:msg=self.ai_messages.get_nowait()
            except Empty:break
            if not self.ai_cancel.is_set():self.status.set(msg)
        if not self.job.done():self.poll=self.after(80,self.finish_ai);return
        job=self.job;cancel=self.ai_cancel;self.job=None;self.ai_cancel=None;self.ai_cancel_btn.pack_forget()
        try:
            if cancel.is_set():raise CancelledError()
            result=job.result();self.doc.accept_ai(result.uid,result.revision,result.paint,result.name)
            if self.high_res:self.live_doc=self.doc.proxy(self.preview_size);self.live_texture.update(self.live_doc.image)
            self.changed=True;self.refresh_layers();self.schedule_preview();self.status.set('Generated AI layer. Adjust opacity/mask or undo to restore the selection. Apply to character when satisfied.')
        except CancelledError:self.status.set('AI generation canceled. Selection and layers unchanged.')
        except Exception as exc:self.status.set('AI generation failed: '+str(exc));messagebox.showerror('Localized AI editing',str(exc),parent=self)
        self.update_buttons()
    def resize_canvas(self,event=None):
        if self.painting:self.finish_stroke()
        self.invalidate_projection()
    def invalidate_projection(self):
        self.projection=None;self.projection_key=None
        if self.projection_future is not None:self.projection_future[1].cancel();self.projection_future=None
        if self.projection_poll is not None:self.after_cancel(self.projection_poll);self.projection_poll=None
        if self.warm_job is not None:self.after_cancel(self.warm_job)
        self.warm_job=self.after(120,self.warm_projection)
    def projection_camera(self):
        cam=self.view.camera;cam.width=max(1,self.canvas.winfo_width());cam.height=max(1,self.canvas.winfo_height())
        return cam,(cam.width,cam.height,cam.yaw,cam.pitch,cam.zoom,cam.x,cam.y,cam.z,cam.extent)
    def warm_projection(self):
        self.warm_job=None
        if not self.painting and self.canvas.winfo_ismapped():
            cam,key=self.projection_camera()
            if key!=self.projection_key and self.projection_future is None:
                self.projection_future=(key,self.executor.submit(Projection,self.mesh,replace(cam),self.face_ids))
                self.projection_poll=self.after(20,self.finish_warm_projection)
    def finish_warm_projection(self):
        self.projection_poll=None
        if self.projection_future is None:return
        key,future=self.projection_future
        if not future.done():
            self.projection_poll=self.after(20,self.finish_warm_projection);return
        self.projection_future=None
        if key!=self.projection_camera()[1] or future.cancelled():return
        try:projection=future.result()
        except Exception:return # A later explicit paint hit can retry projection.
        self.projection=projection;self.projection_key=key
        self.projection_ready()
    def projection_ready(self):
        # Subclasses can present camera-dependent overlays as soon as the
        # background ownership buffer is ready, without a new pointer hit.
        pass
    def set_view(self,name):
        from ftt.materials.paint_turntable import view_angles
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        cam=self.view.camera;front=0. if self.asset_mode else self.owner.front_angle(self.mesh)
        cam.yaw,cam.pitch=view_angles(name,front)
        cam.x,cam.y,cam.z=((a+b)/2 for a,b in self.mesh.bounds)
        self.invalidate_projection();self.view.draw()
        self.status.set(name+' view • '+('model axes' if self.asset_mode else 'character orientation'))
    def fit(self):
        self.finish_stroke();cam=self.view.camera;bounds=self.mesh.bounds;cam.x,cam.y,cam.z=((a+b)/2 for a,b in bounds);cam.extent=max(1,*(b-a for a,b in bounds));cam.zoom=1.35;cam.pitch=self.owner.preview.camera.pitch if self.asset_mode else 0;cam.yaw=self.owner.preview.camera.yaw if self.asset_mode else self.owner.front_angle(self.mesh);self.invalidate_projection();self.view.draw()
    def project(self):
        cam,key=self.projection_camera()
        if self.projection_key!=key:
            p=None
            if self.projection_future is not None:
                k,f=self.projection_future;self.projection_future=None
                if k==key and f.done() and not f.cancelled():
                    try:p=f.result()
                    except Exception:pass
                else:f.cancel()
            self.projection=p if p is not None else Projection(self.mesh,cam,self.face_ids);self.projection_key=key
        return self.projection
    def transfer_mode(self):return self.tool.get() in ('Clone','Heal')
    def change_tool(self):
        self.finish_stroke();self.source_armed=False;self.source_btn.configure(text='Set clone / heal source…');self.mirror_check.state(['disabled'] if self.transfer_mode() else ['!disabled']);self.restore_cursor();self.restore_uv_cursor()
        self.canvas.configure(cursor='crosshair' if self.tool.get()=='Stamp' else '');self.uv_canvas.configure(cursor='crosshair' if self.tool.get()=='Stamp' else '')
        if self.tool.get()=='Stamp':self.status.set(('Click either view to place '+self.stamp_spec.name+'. Each placement creates one layer.') if self.stamp_spec else 'Choose a preset using Presets / decals…')
        if self.transfer_mode():self.status.set('Set source in either view, then paint. Source resets to the selected point for each stroke; mirror is disabled for transfer brushes.')
    def open_presets(self):
        self.finish_stroke()
        if self.preset_window is not None and self.preset_window.winfo_exists():self.preset_window.lift();self.preset_window.focus_set();return
        from ftt.materials.paint_preset_ui import PresetWindow
        self.preset_window=PresetWindow(self)
    def place_stamp(self,uv):
        if self.job or self.paint_jobs or self.structure_busy:self.status.set('Finish pending texture processing before placing a preset.');return 'break'
        if self.stamp_spec is None:self.open_presets();return 'break'
        if uv is None:self.status.set('Click a visible painted surface or a point inside the UV texture.');return 'break'
        from ftt.materials.paint_layers import MAX_LAYERS
        if len(self.doc.layers)>=MAX_LAYERS:self.status.set('Layer limit reached (24). Delete an existing layer first.');return 'break'
        axis=None
        if self.symmetry.get():
            try:axis=float(self.mirror_axis.get())/100
            except ValueError:axis=.5
            if not 0<=axis<=1:axis=.5
        spec=self.stamp_spec
        if self.high_res:
            def work():
                try:
                    changed=self.doc.stamp(spec,uv,axis);self.doc.take_dirty();return self.doc.proxy(self.preview_size),None if changed else 'No visible preset pixels at this location.'
                except Exception as exc:return self.doc.proxy(self.preview_size),str(exc)
            self.structure_busy=True;self.enqueue_paint(self.paint_executor.submit(work))
        else:
            try:
                if self.doc.stamp(spec,uv,axis):self.changed=True;self.schedule_preview();self.refresh_layers();self.status.set('Preset placed on its own layer. Undo to reposition, or change layer opacity and masks.')
                else:self.status.set('No visible preset pixels at this location.')
            except ValueError as exc:self.status.set(str(exc))
        self.update_buttons();return 'break'
    def arm_source(self):
        self.finish_stroke()
        if self.job:return
        if not self.transfer_mode():self.tool.set('Clone');self.change_tool()
        self.source_armed=True;self.source_btn.configure(text='Click source in either view');self.status.set('Click the source area on the mesh or UV texture.');self.restore_cursor();self.restore_uv_cursor()
    def clear_source(self):
        self.finish_stroke();self.clone_source=None;self.source_armed=False;self.source_label.set('No source selected');self.source_btn.configure(text='Set clone / heal source…');self.restore_uv_cursor()
    def pick_source(self,uv):
        if uv is None:return
        self.clone_source=tuple(uv);self.source_armed=False;self.source_btn.configure(text='Set clone / heal source…');self.source_label.set(f'Source U {uv[0]*100:.1f}%  V {uv[1]*100:.1f}%');self.status.set('Source selected. Drag over the destination on either view.');self.restore_uv_cursor()
    def transfer_settings(self,projection,e):
        if not self.transfer_mode():return self.rgb()
        if self.clone_source is None:self.status.set('Select a clone / heal source first.');return None
        if self.live_doc.target!='Paint':self.status.set('Select Paint as the brush target to use Clone or Heal.');return None
        uv=projection.hit_uv(e.x,e.y)
        if uv is None:return None
        return TransferBrush(self.tool.get(),self.clone_source[0]-uv[0],self.clone_source[1]-uv[1])
    def choose_color(self,event=None):
        rgb,h=colorchooser.askcolor(color=self.color,parent=self,title='Brush color' if self.asset_mode else 'Face paint color')
        if h:self.set_color(h)
    def set_brush_value(self,value):
        n=max(0,min(255,round(float(value)*255)));self.set_color('#%02x%02x%02x'%(n,n,n))
    def set_color(self,h):
        if self.material_preview is not None and self.material_preview.role!='Base Color':
            rgb=tuple(int(h[i:i+2],16) for i in (1,3,5));n=Image.new('RGB',(1,1),rgb).convert('L').getpixel((0,0));h='#%02x%02x%02x'%(n,n,n)
            if hasattr(self,'brush_value'):self.brush_value.set(n/255);self.brush_value_text.set(f'{n/255:.3f}')
        self.color=h;self.color_text.set(h);self.swatch.configure(bg=h)
    def rgb(self):return tuple(int(self.color[i:i+2],16) for i in (1,3,5))
    def cursor(self,e):
        self.cursor_position=(e.x,e.y);self.restore_cursor()
    def leave_cursor(self,e=None):
        self.cursor_position=None;self.canvas.delete('brush_cursor')
    def restore_cursor(self):
        if self.cursor_position is None or self.tool.get() not in ('Paint','Erase','Clone','Heal') or self.job or self.source_armed:
            self.canvas.delete('brush_cursor');return
        x,y=self.cursor_position;r=self.radius.get();coords=(x-r,y-r,x+r,y+r)
        if self.canvas.find_withtag('brush_cursor'):self.canvas.coords('brush_cursor',*coords);self.canvas.tag_raise('brush_cursor')
        else:self.canvas.create_oval(*coords,outline='#ffffff',width=1,tags='brush_cursor')
    def press(self,e):
        if self.job:return 'break'
        self.canvas.focus_set();self.finish_stroke()
        if self.route_surface_click(e):return 'break'
        if self.source_armed:self.pick_source(self.project().hit_uv(e.x,e.y));return 'break'
        if self.tool.get()=='Stamp':return self.place_stamp(self.project().hit_uv(e.x,e.y))
        if self.tool.get()=='Orbit':return self.start_nav(e,'orbit')
        if self.tool.get()=='Pick color':
            uv=self.project().hit_uv(e.x,e.y)
            if uv:
                image=self.live_doc.image if self.paint_jobs else self.doc.image;w,h=image.size;x,y=max(0,min(w-1,int(uv[0]*w))),max(0,min(h-1,int(uv[1]*h)));self.set_color('#%02x%02x%02x'%image.getpixel((x,y))[:3]);self.tool.set('Paint')
            return 'break'
        if self.structure_busy:self.status.set('Finishing layer change or undo.');return 'break'
        if len(self.paint_jobs)>=8:
            self.status.set('Full-resolution strokes are catching up; wait for the pending count to decrease.');return 'break'
        if not self.begin_paint(e,self.project(),'head'):return 'break'
        self.dab(e.x,e.y);self.cursor(e);self.update_buttons();return 'break'
    def begin_paint(self,e,projection,surface):
        if self.live_doc.selection_layer() is not None and self.transfer_mode():self.status.set('Generate or delete the AI selection before using Clone / Heal.');return False
        color=(33,197,232) if self.live_doc.layer().selection else self.transfer_settings(projection,e)
        if color is None:return False
        if self.symmetry.get() and not self.transfer_mode():
            try:axis=float(self.mirror_axis.get())/100
            except ValueError:axis=.5;self.mirror_axis.set('50.0')
            if not 0<=axis<=1:axis=.5;self.mirror_axis.set('50.0')
            projection=MirrorProjection(projection,axis)
        projection=self.filter_projection(projection)
        self.painting=True;self.stroke_surface=surface;self.live_doc.begin();self.last=(e.x,e.y);self.stroke_points=[self.last];self.stroke_settings=(self.radius.get(),self.hardness.get()/100,color,self.opacity.get()/100);self.stroke_projection=projection;return True
    def filter_projection(self,projection):return projection
    def move(self,e):
        if self.drag:return self.nav(e)
        if self.painting and self.stroke_surface=='head' and not self.job:
            point=(e.x,e.y)
            if point!=self.last:
                self.dab(*point);self.stroke_points.append(point);self.last=point
            self.cursor(e)
        return 'break'
    def dab(self,x,y):
        radius,hardness,color,opacity=self.stroke_settings
        if self.live_doc.dab(self.stroke_projection.segment(*self.last,x,y,radius,hardness,self.live_doc.image.size),color,opacity):self.changed=True;self.schedule_preview()
    def release(self,e=None):
        if self.painting and self.stroke_surface=='head' and e is not None and (e.x,e.y)!=self.last:self.move(e)
        self.release_nav();self.finish_stroke();return 'break'
    def finish_stroke(self):
        was_painting=self.painting;self.painting=False;self.last=None;self.live_doc.finish()
        if was_painting and self.high_res and self.stroke_points:
            p=self.stroke_projection
            if not hasattr(p,'full_projection'):p.full_projection=p.worker_copy()
            self.enqueue_paint(self.paint_executor.submit(self.replay_full,p.full_projection,tuple(self.stroke_points),self.stroke_settings))
        self.stroke_points=[];self.stroke_projection=None;self.stroke_settings=None;self.stroke_surface=None
        if hasattr(self,'apply_btn'):self.update_buttons()
    def replay_full(self,projection,points,settings):
        try:
            replay_stroke(self.doc,projection,points,settings,None);return self.doc.proxy(self.preview_size),None
        except Exception as exc:return self.doc.proxy(self.preview_size),str(exc)
    def enqueue_paint(self,future):
        self.paint_jobs.append(future);self.status.set(f'Processing full-resolution paint: {len(self.paint_jobs)} pending. You can keep painting.')
        if self.paint_poll is None:self.paint_poll=self.after(40,self.finish_paint_jobs)
    def finish_paint_jobs(self):
        self.paint_poll=None
        while self.paint_jobs and self.paint_jobs[0].done():
            f=self.paint_jobs.popleft()
            try:
                self.last_proxy,error=f.result()
                if error:self.paint_error=error
            except Exception as exc:self.paint_error=str(exc)
        if self.paint_jobs:
            self.status.set(f'Processing full-resolution paint: {len(self.paint_jobs)} pending. You can keep painting.')
        elif not self.painting:
            self.structure_busy=False
            if self.last_proxy is not None:
                self.live_doc=self.last_proxy;self.last_proxy=None;self.update_live_preview(self.live_doc.image);self.changed=True;self.schedule_preview();self.refresh_layers()
            self.status.set('Full-resolution painting ready.' if not self.paint_error else 'A full-resolution stroke failed: '+self.paint_error)
            self.paint_error=None
        if self.paint_jobs or self.painting:self.paint_poll=self.after(40,self.finish_paint_jobs)
        self.update_buttons()
    def start_nav(self,e,mode):self.finish_stroke();self.drag=(mode,e.x,e.y);return 'break'
    def nav(self,e):
        if self.drag:
            mode,x,y=self.drag;dx,dy=e.x-x,e.y-y;self.drag=(mode,e.x,e.y);cam=self.view.camera
            if mode=='pan':pan_character_camera(cam,dx,dy)
            else:cam.yaw=(cam.yaw+dx*.45)%360;cam.pitch=max(-85,min(85,cam.pitch+dy*.35))
            self.invalidate_projection();self.view.draw()
        return 'break'
    def release_nav(self,e=None):
        self.drag=None
        if self.projection_key is None and self.projection_future is None and self.warm_job is None:self.warm_job=self.after_idle(self.warm_projection)
        return 'break'
    def zoom(self,e):self.finish_stroke();self.invalidate_projection();return self.view.zoom(e)
    def schedule_preview(self):
        if self.redraw is None and self.winfo_exists():self.redraw=self.after(16,self.draw_preview)
    def update_live_preview(self,image,box=None):self.live_texture.update(image,box)
    def draw_preview(self):
        self.redraw=None
        if not self.winfo_exists():return
        if self.changed:
            box=self.live_doc.take_dirty()
            if box is not None:self.update_live_preview(self.live_doc.image,box)
            self.changed=False
            # A busy mouse event queue can starve idle-only renders. Present on
            # the frame timer, retaining one pending render at most.
            if self.view._redraw_job is not None:
                self.canvas.after_cancel(self.view._redraw_job);self.view._redraw_job=None
            self.view._draw_now()
        if self.uv_job is None:self.uv_job=self.after(33 if self.stroke_surface=='uv' else 100,self.draw_uv)
    def uv_rectangle(self):
        c=self.uv_canvas;w,h=max(1,c.winfo_width()),max(1,c.winfo_height());iw,ih=self.live_doc.image.size
        k=min(max(1,w-12)/iw,max(1,h-12)/ih)*self.uv_zoom;sw,sh=iw*k,ih*k;px,py=self.uv_pan
        l=(w-sw)/2+px;t=(h-sh)/2+py;return l,t,l+sw,t+sh
    def resize_uv(self,e=None):
        if self.stroke_surface=='uv':self.finish_stroke()
        self.schedule_preview()
    def fit_uv(self):
        self.finish_stroke();self.uv_zoom=1.;self.uv_pan=(0.,0.);self.draw_uv_now()
    def draw_uv_now(self):
        if self.uv_job is not None:self.after_cancel(self.uv_job);self.uv_job=None
        self.draw_uv()
    def zoom_uv(self,e):
        self.finish_stroke();l,t,r,b=self.uv_rectangle();u=(e.x-l)/(r-l);v=(e.y-t)/(b-t)
        direction=1 if getattr(e,'num',None)==4 or getattr(e,'delta',0)>0 else -1
        self.uv_zoom=max(1.,min(16.,self.uv_zoom*(1.2**direction)))
        l,t,r,b=self.uv_rectangle();px,py=self.uv_pan;self.uv_pan=(px+e.x-(l+u*(r-l)),py+e.y-(t+v*(b-t)))
        self.draw_uv_now();return 'break'
    def uv_start_pan(self,e):self.finish_stroke();self.uv_drag=(e.x,e.y);return 'break'
    def uv_move_pan(self,e):
        if self.uv_drag is not None:
            x,y=self.uv_drag;px,py=self.uv_pan;self.uv_pan=(px+e.x-x,py+e.y-y);self.uv_drag=(e.x,e.y);self.draw_uv_now()
        return 'break'
    def uv_end_pan(self,e=None):self.uv_drag=None;return 'break'
    def uv_press(self,e):
        if self.job:return 'break'
        self.uv_canvas.focus_set();self.finish_stroke()
        if self.tool.get()=='Orbit':return self.uv_start_pan(e)
        if self.uv_bounds!=self.uv_rectangle():self.draw_uv_now()
        p=UVProjection(self.uv_rectangle());uv=p.hit_uv(e.x,e.y)
        if uv is None:return 'break'
        if self.source_armed:self.pick_source(uv);return 'break'
        if self.tool.get()=='Stamp':return self.place_stamp(uv)
        if self.tool.get()=='Pick color':
            im=self.live_doc.image if self.paint_jobs else self.doc.image;w,h=im.size;self.set_color('#%02x%02x%02x'%im.getpixel((min(w-1,int(uv[0]*w)),min(h-1,int(uv[1]*h))))[:3]);self.tool.set('Paint');return 'break'
        if self.structure_busy:self.status.set('Finishing layer change or undo.');return 'break'
        if len(self.paint_jobs)>=8:self.status.set('Full-resolution strokes are catching up; wait for the pending count to decrease.');return 'break'
        if not self.begin_paint(e,p,'uv'):return 'break'
        self.dab(e.x,e.y);self.uv_cursor(e);self.update_buttons();return 'break'
    def uv_move(self,e):
        if self.uv_drag is not None:return self.uv_move_pan(e)
        if self.painting and self.stroke_surface=='uv' and not self.job:
            point=(e.x,e.y)
            if point!=self.last:self.dab(*point);self.stroke_points.append(point);self.last=point
            self.uv_cursor(e)
        return 'break'
    def uv_release(self,e=None):
        if self.stroke_surface=='uv' and e is not None and (e.x,e.y)!=self.last:self.uv_move(e)
        self.uv_end_pan();self.finish_stroke();return 'break'
    def uv_cursor(self,e):self.uv_cursor_position=(e.x,e.y);self.restore_uv_cursor()
    def uv_leave(self,e=None):self.uv_cursor_position=None;self.restore_uv_cursor()
    def restore_uv_cursor(self):
        c=self.uv_canvas;c.delete('brush_cursor')
        if self.clone_source is not None and self.transfer_mode():
            l,t,r,b=self.uv_rectangle();x=l+self.clone_source[0]*(r-l);y=t+self.clone_source[1]*(b-t);c.create_line(x-7,y,x+7,y,fill='#86c5e9',width=2,tags='brush_cursor');c.create_line(x,y-7,x,y+7,fill='#86c5e9',width=2,tags='brush_cursor')
        if self.uv_cursor_position is None or self.tool.get() not in ('Paint','Erase','Clone','Heal') or self.job or self.source_armed:return
        x,y=self.uv_cursor_position;r=self.radius.get();c.create_oval(x-r,y-r,x+r,y+r,outline='#ffffff',tags='brush_cursor')
        if self.symmetry.get() and not self.transfer_mode():
            try:axis=float(self.mirror_axis.get())/100
            except ValueError:axis=.5
            if not 0<=axis<=1:axis=.5
            l,t,right,b=self.uv_rectangle();mx=2*(l+axis*(right-l))-x;c.create_oval(mx-r,y-r,mx+r,y+r,outline='#86c5e9',dash=(3,2),tags='brush_cursor')
    def uv_display_image(self):return self.live_doc.image
    def draw_uv(self):
        self.uv_job=None
        if not self.winfo_exists() or not self.uv_canvas.winfo_ismapped():return
        c=self.uv_canvas;w,h=max(1,c.winfo_width()),max(1,c.winfo_height());l,t,r,b=self.uv_rectangle();self.uv_bounds=(l,t,r,b)
        im=self.uv_display_image(); iw,ih=im.size;sx=iw/(r-l);sy=ih/(b-t)
        # Render only the visible canvas, even at 16x zoom.
        shown=im.convert('RGB').transform((w,h),Image.Transform.AFFINE,(sx,0,-l*sx,0,sy,-t*sy),resample=Image.Resampling.BILINEAR,fillcolor='#10151b')
        buf=io.BytesIO();shown.save(buf,format='PPM');self.uv_photo=tk.PhotoImage(master=c,data=buf.getvalue(),format='PPM')
        # Texture refresh is not a selection reset. Keep the UV annotations
        # and cursor on independent canvas layers, including during navigation.
        if c.find_withtag('uv_background'):c.itemconfigure('uv_background',image=self.uv_photo)
        else:c.create_image(0,0,anchor='nw',image=self.uv_photo,tags='uv_background')
        c.tag_lower('uv_background');self.restore_uv_cursor()
    def update_buttons(self):
        ready=not self.job and not self.paint_jobs and not self.painting
        self.undo_btn.state(['!disabled'] if ready and self.doc.undo_stack else ['disabled']);self.redo_btn.state(['!disabled'] if ready and self.doc.redo_stack else ['disabled']);self.apply_btn.state(['!disabled'] if ready and self.doc.selection_layer() is None and self.doc.revision!=self.saved_revision else ['disabled'])
        if hasattr(self,'surface_choice'):self.surface_choice.state(['!disabled'] if ready else ['disabled'])
        if hasattr(self,'gif_btn'):self.gif_btn.state(['!disabled'] if ready else ['disabled'])
        for w in getattr(self,'view_buttons',{}).values():w.state(['!disabled'] if ready else ['disabled'])
        if hasattr(self,'shading_box'):self.shading_box.state(['!disabled'] if ready else ['disabled'])
        if hasattr(self,'layer_controls'):
            for w in self.layer_controls:w.state(['!disabled'] if ready else ['disabled'])
    def history_action(self,action):
        self.finish_stroke()
        if self.job or self.paint_jobs:return 'break'
        if self.high_res:
            def work():
                getattr(self.doc,action)();self.doc.take_dirty();return self.doc.proxy(self.preview_size),None
            self.structure_busy=True;self.enqueue_paint(self.paint_executor.submit(work))
        elif getattr(self.doc,action)():self.changed=True;self.schedule_preview();self.refresh_layers()
        self.update_buttons();return 'break'
    def undo(self):return self.history_action('undo')
    def redo(self):return self.history_action('redo')
    def apply(self):
        self.finish_stroke()
        if self.job or self.paint_jobs or self.doc.revision==self.saved_revision:return
        if self.doc.selection_layer() is not None:self.status.set('Generate or delete the AI selection before applying.');return
        self.status.set('Encoding full-resolution DDS and mipmaps…');self.job=track_future(self,'Encoding painted asset texture…' if self.asset_mode else 'Encoding painted face texture…',self.executor.submit(self.encode_project_paint));self.update_buttons();self.poll=self.after(80,self.finish_apply)
    def export_spin(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        if not self.view.renderer:
            messagebox.showerror('Export spin GIF','Enable OpenGL in Graphics settings to export a textured turntable.',parent=self);return
        from ftt.materials.paint_turntable_ui import SpinPreview
        SpinPreview(self)
    def prepare_spin(self):
        # Flush delayed brush uploads, then display the material, not its mask.
        self.update_live_preview(self.live_doc.image)
        self.spin_restore=None
        if self.material_mode and self.mask_view.get():
            self.spin_restore=lambda:self.binding.configure(self.texture_key,self.live_texture,True)
            self.binding.configure(self.texture_key,self.live_texture,False)
        elif self.material_preview is not None and self.shading.get()!='Material Preview':
            self.spin_restore=lambda:self.material_preview.bind(self.texture_key,self.live_texture,False)
            self.material_preview.bind(self.texture_key,self.live_texture,True)
    def restore_spin(self):
        restore=getattr(self,'spin_restore',None);self.spin_restore=None
        if restore:restore()
        self.view.draw()
    def start_spin(self,path,side=512,count=48,axis='Z',reverse=False,duration=80):
        from ftt.materials.paint_turntable import Turntable
        self.finish_stroke()
        if self.job or self.paint_jobs:return False
        try:
            self.prepare_spin();self.spin=Turntable(self.view,side,count,axis,reverse);self.spin_duration=duration;self.spin_frames=[];self.job=Future();self.update_buttons()
            self.poll=self.after(1,lambda:self.spin_frame(path));return True
        except Exception as exc:
            self.finish_spin_error(exc);return False
    def spin_frame(self,path):
        self.poll=None
        if not self.job:return
        try:
            i=len(self.spin_frames);self.status.set(f'Rendering turntable frame {i+1}/{self.spin.count}…')
            self.spin_frames.append(self.spin.frame(i))
            if len(self.spin_frames)<self.spin.count:
                self.poll=self.after(1,lambda:self.spin_frame(path));return
            self.restore_spin()
            from ftt.materials.paint_turntable import save_gif
            self.job.set_result(None);frames=self.spin_frames;self.spin_frames=[];self.spin=None
            self.status.set('Encoding animated GIF…');self.job=track_future(self,'Encoding asset turntable GIF…',self.executor.submit(save_gif,path,frames,self.spin_duration));self.poll=self.after(40,lambda:self.finish_spin(path))
        except Exception as exc:self.finish_spin_error(exc)
    def finish_spin(self,path):
        self.poll=None
        if not self.job:return
        if not self.job.done():self.poll=self.after(40,lambda:self.finish_spin(path));return
        try:self.job.result()
        except Exception as exc:self.finish_spin_error(exc);return
        self.job=None;self.status.set('Turntable GIF saved: '+str(path));self.update_buttons()
    def finish_spin_error(self,exc):
        self.restore_spin()
        self.spin_frames=[];self.spin=None;self.job=None;self.update_buttons();self.status.set('GIF export failed: '+str(exc));messagebox.showerror('Export spin GIF',str(exc),parent=self)
    def encode_project_paint(self):
        result=encode_dds(self.doc.image)
        if self.project_apply is None:return result
        from ftt.projects.project_characters import paint_entry
        return result,paint_entry(self.resource,result,self.doc.archive_bytes())
    def finish_apply(self):
        # A synchronous completion (including diagnostic calls) can arrive
        # before the scheduled poll. Retire that callback before losing its ID.
        if self.poll is not None:
            try:self.after_cancel(self.poll)
            except tk.TclError:pass
            self.poll=None
        if not self.job:return
        if not self.job.done():self.poll=self.after(80,self.finish_apply);return
        job=self.job;self.job=None
        try:
            result=job.result()
            if self.project_apply is None:self.apply_result(result)
            else:self.project_apply(*result)
            self.saved_revision=self.doc.revision;self.status.set('Applied asset texture.' if self.asset_mode else 'Applied texture and editable layers to character. Save to project to retain both.')
            if self.close_after_apply:self.destroy();return
            if self.complete_surface_switch():return
        except Exception as exc:self.pending_surface=None;self.pending_surface_hit=None;self.status.set('Apply failed: '+str(exc));messagebox.showerror(self.paint_title,str(exc),parent=self)
        self.close_after_apply=False;self.update_buttons()
    def close(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:self.status.set('Full-resolution processing is still running. Close after processing finishes.');return False
        if self.doc.revision!=self.saved_revision:
            if self.project_apply is not None and self.doc.selection_layer() is None:
                answer=messagebox.askyesnocancel('Unapplied painting','Apply your painting and editable layers to the character before closing?',parent=self)
                if answer is None:return False
                if answer:self.close_after_apply=True;self.apply();return False
            elif not messagebox.askyesno('Discard unapplied paint?','Discard unapplied painting changes? Previously applied layers are retained.',parent=self):return False
        self.destroy();return True
    def destroyed(self,event):
        if event.widget is not self:return
        for job in (self.redraw,self.poll,self.paint_poll,self.uv_job,self.warm_job,self.projection_poll):
            if job is not None:
                try:self.after_cancel(job)
                except tk.TclError:pass
        if self.ai_cancel is not None:self.ai_cancel.set()
        if self.job:self.job.cancel()
        if self.projection_future:self.projection_future[1].cancel()
        if self.paint_executor:self.paint_executor.shutdown(wait=False,cancel_futures=True)
        renderer=self.view.renderer
        self.view.restore_cursor=lambda:None
        if renderer and hasattr(renderer,'forget_live_texture'):renderer.forget_live_texture(self.texture_key)
