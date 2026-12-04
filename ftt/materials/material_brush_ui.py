"""Material brush mode using the existing 3D/UV projection painter."""
import io
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from PIL import Image, ImageTk
import numpy as np
from dark_dialogs import filedialog
from ftt.materials.material_paint_tools import FaceGroups, Pattern, MaskedProjection, hit_face, fill, builtin, read_pattern
from dark_dialogs import messagebox
from ftt.characters.face_paint_ui import FacePaintStudio
from ftt.materials.paint_layers import LayerDocument
from ftt.materials.polygon_selection import PolygonSelection, combine, nearest_handle, nearest_edge, projected_protection, work_area_selection, validate_recipe, OPERATIONS
from ftt.materials.material_brush import Brush, Preview, CHANNELS, ROLES, BLEND_MODES
from ftt.materials.material_layers import mask_image, doc_from_mask
from ftt.materials.material_transfer import GradientSelection, capture, visible_brush
from pbr_library import Library
from processing import track_future
from ftt.materials import reflection_tools as rt

class MaterialPaintStudio(FacePaintStudio):
    def __init__(self,owner,mesh,resource,face_ids,key,entry,source,legacy_normal,apply,executor,transferred=None):
        self.library=Library(Path(owner.studio.app.preferences_path).parent/'MaterialLibrary')
        items,errors=self.library.list();self.frozen={}
        history=entry.get('paint_layers')
        if history:
            for i,l in enumerate(history['layers']):
                k='saved:'+str(i);self.frozen[k]=l['stamp'];items[k]=l['name']+' (saved brush)'
        if not items and transferred:
            key_transfer='transfer:initial';self.frozen[key_transfer]=transferred['stamp'];items[key_transfer]=transferred['material_name']
        if not getattr(self,'reflection_compatibility',False):
            for name in rt.PRESETS:
                k='reflection:'+name;self.frozen[k]=rt.preset(name);items[k]='Reflection • '+name
        if not items:raise ValueError('No color materials in the library. Create or import a Base Color material first.')
        self.reflection_scalars=rt.scalar_values(entry);self.initial_reflection_scalars=dict(self.reflection_scalars)
        self.edge_repair_requested=False;self.apply_edge_radius=0;self.uv_overlap=None;self.reflection_fields={};self.reflection_scalar_labels={};self.reflection_update_job=None;self.saved_material_entry=entry
        self.items=sorted(items,key=lambda k:(k.startswith('saved:'),k.startswith('reflection:'),items[k].casefold(),k));self.names=[items[k] for k in self.items]
        if history and max(history['size'])>1024:
            from background_publish import run_job
            self.brush=run_job(owner,owner.studio.app,'Restoring material layers…',lambda control:Brush.restore(history))
        else:self.brush=Brush.restore(history) if history else Brush(entry,source,legacy_normal)
        self.brush.select(self.brush_entry(0));self.select_reflection_channels(self.brush,0);self.binding=Preview(mesh,key,self.brush);self.binding.scalar_override=self.reflection_scalars
        buf=io.BytesIO();Image.new('RGBA',self.brush.size,(0,0,0,255)).save(buf,'PNG')
        self.face_groups=FaceGroups(mesh,face_ids);self.selected_faces=set();self.selection=None;self.pattern=None;self.pattern_name="Solid";self.custom_pattern=None;self.selection_photo=None;self.selection_photo_key=None;self.pattern_window=None;
        self.polygon_overlay_job=None;self.polygon_overlay_future=None;self.polygon_overlay_key=None;self.polygon_photo=None;self.polygon_points=[];self.polygon_drag=None;self.polygon=None;self.polygon_closed=False;self.area_operations=[];self.area_grow=0;self.area_feather=0;self.material_index=0;self.previous_passes=[];self.thumb=None;self.controls=[];self.settings_job=None;self.layer_window=None;self.active_name=self.names[0]
        self.clone_aligned=False;self.clone_material_key=None;self.gradient_start=None;self.gradient_end=None
        super().__init__(owner,mesh,resource,buf.getvalue(),face_ids,key,apply,executor,asset_mode=True,material_mode=True)
        self.apply_btn.configure(text='Apply material paint');self.opacity.set(100)
        self.tool.trace_add('write',self.refresh_active_tool);self.refresh_active_tool()
        from ftt.materials.active_brush_overlay import ActiveBrushOverlay
        self.active_brush_overlay=ActiveBrushOverlay(self)
        for var in (self.radius,self.opacity,self.hardness,self.symmetry,self.mirror_axis):var.trace_add('write',self.refresh_brush_overlay)
        self.binding.configure(self.texture_key,self.live_texture)
        if not getattr(self,'reflection_compatibility',False):self.update_reflection_view()
        self.view.draw()
        self.status.set('Choose a material and paint. Apply saves editable layers; only baked target maps are published.')
    def surface_state(self):
        state=super().surface_state();state['brush_overlay_position']=self.active_brush_overlay.anchor_fraction;state['auto_edge_padding']=self.auto_edge_padding.get();state.update(stamp=self.brush.stamp_entry,material_key=self.items[self.material_index],material_name=self.active_name,channels=self.brush.channels,scale=self.brush.scale,rotation=self.brush.rotation,active_opacity=self.brush.active_opacity,blend_mode=self.brush.blend_mode,pattern=self.pattern,pattern_name=self.pattern_name,custom_pattern=self.custom_pattern,mask_view=self.mask_view.get(),clip=self.clip_selection.get());
        if hasattr(self,'point_enabled'):state.update(point_enabled=self.point_enabled.get(),point_fields={k:v.get() for k,v in self.point_fields.items()},environment=self.reflection_environment.get(),reflection_view=self.reflection_view.get())
        return state
    def restore_surface_state(self,state):
        super().restore_surface_state({**state,'tool':'Paint'} if state['tool'] in ('Polygon','Sample material','Clone','Gradient') else state);self.auto_edge_padding.set(state.get('auto_edge_padding',True));key=state['material_key']
        # A saved brush belongs to its original layer stack, not the same index on another surface.
        if key.startswith('saved:') or key not in self.items:
            key='transfer:'+str(len(self.items));self.frozen[key]=state['stamp'];self.items.append(key);self.names.append(state['material_name']);self.material_choice.configure(values=self.names)
        self.material_index=self.items.index(key);self.material_choice.current(self.material_index);self.active_name=state['material_name'];self.brush.select(state['stamp']);self.brush.settings(state['channels'],state['scale'],state['rotation']);self.brush.active_opacity=state['active_opacity'];self.brush.blend_mode=state.get('blend_mode','Normal');self.scale_var.set(str(state['scale']));self.rotation_var.set(str(state['rotation']));self.refresh_material_controls();self.pattern=state['pattern'];self.pattern_name=state['pattern_name'];self.custom_pattern=state['custom_pattern'];self.pattern_btn.configure(text='Brush pattern: '+self.pattern_name);self.mask_view.set(state['mask_view']);self.clip_selection.set(state['clip']);self.rebind();self.update_buttons()
        if hasattr(self,'point_enabled') and 'point_fields' in state:
            self.point_enabled.set(state['point_enabled']);self.reflection_environment.set(state['environment']);self.reflection_view.set(state['reflection_view'])
            for k,v in state['point_fields'].items():self.point_fields[k].set(v);self.point_labels[k].configure(text=f'{v:.2f}')
            self.update_reflection_view()
        self.active_brush_overlay.anchor_fraction=state.get('brush_overlay_position',(1.,0.));self.active_brush_overlay.reposition();self.refresh_brush_overlay()
    def brush_entry(self,i):
        k=self.items[i];return self.frozen[k] if k in self.frozen else self.library.get(k)[1]
    def build_layers(self,parent):
        # Notebook pages keep all controls in a bounded right-hand tool column.
        self.build_layer_dock()
        material=self.paint_tool_page(parent,'Material')
        ttk.Label(material,text='Material properties',style='Section.TLabel').pack(anchor='w',pady=(0,4))
        row=ttk.Frame(material);row.pack(fill='x',pady=3)
        self.thumb_label=ttk.Label(row);self.thumb_label.pack(side='left',padx=(0,5))
        self.material_choice=ttk.Combobox(row,values=self.names,state='readonly',width=18);self.material_choice.current(0);self.material_choice.pack(side='left',fill='x',expand=True);self.material_choice.bind('<<ComboboxSelected>>',self.choose_material);self.controls.append(self.material_choice)
        self.build_transfer_tools(material)
        self.scale_var=tk.StringVar(self,value='1.0');self.rotation_var=tk.StringVar(self,value='0');self.channel_vars={}
        for label,var in [('UV Scale',self.scale_var),('UV Rotation °',self.rotation_var)]:
            row=ttk.Frame(material);row.pack(fill='x',pady=2);ttk.Label(row,text=label).pack(side='left');w=ttk.Entry(row,textvariable=var,width=8);w.pack(side='right');w.bind('<Return>',lambda e:self.update_settings());self.controls.append(w)
        row=ttk.Frame(material);row.pack(fill='x',pady=3)
        for text,cmd in [('Update brush',self.update_settings),('Clear pass',self.clear_pass)]:
            w=ttk.Button(row,text=text,command=cmd);w.pack(side='left',fill='x',expand=True,padx=2);self.controls.append(w)
        w=ttk.Button(material,text='3D projected fill…',command=self.projected_fill);w.pack(fill='x',pady=3);self.controls.append(w)
        ttk.Label(material,text='Projects the chosen material across the model, then bakes it to game UVs. Uses Scale / Rotation above; preserves normal maps.',style='Hint.TLabel',wraplength=280).pack(anchor='w')
        self.layer_btn=ttk.Button(material,text='Focus layer stack',command=self.open_layers);self.layer_btn.pack(fill='x',pady=3);self.controls.append(self.layer_btn)
        self.mask_view=tk.BooleanVar(self,value=False);w=ttk.Checkbutton(material,text='Show Mask',variable=self.mask_view,command=self.rebind);w.pack(anchor='w');self.controls.append(w)
        ttk.Label(material,text='Paint channels',style='Section.TLabel').pack(anchor='w',pady=(6,2));channels=ttk.Frame(material);channels.pack(fill='x');self.channel_buttons={}
        for i,c in enumerate(CHANNELS):
            var=tk.BooleanVar(self,value=c in self.brush.channels);self.channel_vars[c]=var;w=ttk.Checkbutton(channels,text=c,variable=var,command=self.update_settings);w.grid(row=i//2,column=i%2,sticky='w',padx=3,pady=2);self.channel_buttons[c]=w
        ttk.Label(material,text='Base Color blend').pack(anchor='w',pady=(8,0));self.blend_var=tk.StringVar(self,value=self.brush.blend_mode)
        w=ttk.Combobox(material,textvariable=self.blend_var,values=BLEND_MODES,state='readonly');w.pack(fill='x',pady=3);w.bind('<<ComboboxSelected>>',self.change_blend);self.controls.append(w)
        w=ttk.Button(material,text='Weathering mask…',command=self.open_weathering);w.pack(fill='x',pady=4);self.controls.append(w)
        ttk.Separator(material).pack(fill='x',pady=5)
        self.auto_edge_padding=tk.BooleanVar(self,value=True)
        w=ttk.Checkbutton(material,text='Protect painted edges on Apply',variable=self.auto_edge_padding);w.pack(anchor='w');self.controls.append(w)
        w=ttk.Button(material,text='Repair saved painted edges & apply…',command=self.repair_saved_edges);w.pack(fill='x',pady=3);self.controls.append(w)
        ttk.Label(material,text='Pads unused UV space on this mesh. Turn off for intentionally shared texture gutters.',style='Hint.TLabel',wraplength=280).pack(anchor='w')
        if not getattr(self,'reflection_compatibility',False):
            reflection=self.paint_tool_page(parent,'Reflect');self.build_reflection_tools(reflection)
            diagnostics=self.paint_tool_page(parent,'Inspect');self.build_uv_diagnostics(diagnostics)
        selection=self.paint_tool_page(parent,'Mask');self.build_paint_tools(selection)
        parent.select(material.master.master);self.refresh_material_controls()
    def build_transfer_tools(self,parent):
        self.mode_buttons={}
        row=ttk.Frame(parent);row.pack(fill='x',pady=3)
        for label,mode in [('Eyedropper','Sample material'),('Clone','Clone'),('Gradient','Gradient')]:
            w=ttk.Button(row,text=label,command=lambda m=mode:self.start_material_tool(m));w.pack(side='left',fill='x',expand=True,padx=1);self.controls.append(w);self.mode_buttons[mode]=w
        self.transfer_hint=tk.StringVar(self,value='Sample, copy or blend existing materials.')
        ttk.Label(parent,textvariable=self.transfer_hint,style='Hint.TLabel',wraplength=290).pack(anchor='w',pady=(0,3))
        w=ttk.Button(parent,text='Set new clone source',command=lambda:self.start_material_tool('Clone'));w.pack(fill='x',pady=2);self.controls.append(w)
    def projected_fill(self):
        """Prepare detached data before altering the editor. Export uses ordinary DDS layers."""
        self.finish_stroke()
        if self.job or self.paint_jobs or self.painting or self.unfinished_polygon():return
        if not self.active_paint_ready():return
        try:
            from ftt.materials.triplanar import project,stamp_entry
            from ftt.materials.material_layers import MAX_LAYERS
            from background_publish import run_job,PublishCancelled
            old=self.brush;old_doc=self.doc;index=self.material_index;mask=old_doc.image.getchannel('R');name=self.active_name
            channels={c for c,v in self.channel_vars.items() if v.get() and c!='Normal'}
            scale=float(self.scale_var.get());rotation=float(self.rotation_var.get());opacity=old.active_opacity;blend=old.blend_mode
            selection=self.effective_selection(force_faces=True);selection=selection.copy() if selection is not None else None
            mesh=self.mesh;ids=tuple(self.face_groups.ids)
            if len(old.layers)+len(old.above)+int(bool(mask.getbbox()) or old.edit_template is not None)>=MAX_LAYERS:raise ValueError('Maximum 24 material layers. Remove a layer before projecting.')
            def prepare(control):
                images,coverage,stats=project(mesh,ids,old.stamp,channels,old.size,scale,rotation,selection,control.stage)
                control.stage('Encoding projected material maps…');entry=stamp_entry(images)
                control.stage('Preparing editable layer…');brush=visible_brush(old,mask,name)
                from copy import copy
                brush=copy(brush);brush.select(entry);brush.settings(channels,1.,0.);brush.active_opacity=opacity;brush.blend_mode=blend
                class Raster:
                    def mask(self,size):return coverage
                doc=LayerDocument(Image.new('RGBA',brush.size,(0,0,0,255)));fill(doc,Raster(),None,(255,255,255),1.)
                return brush,entry,doc,stats
            brush,entry,doc,stats=run_job(self,self.owner.studio.app,'Baking 3D material projection…',prepare)
            key='projection:'+str(len(self.items));self.frozen[key]=entry;self.items.append(key);self.names.append('3D projection • '+name[:90]);self.material_choice.configure(values=self.names);i=len(self.items)-1;self.material_choice.current(i)
            self.install_pass(brush,i,(old,old_doc,index));self.doc=doc;self.live_doc=doc.proxy(self.preview_size) if self.high_res else doc
            self.tool.set('Paint');self.change_tool();self.leave_comparison();self.rebind();self.refresh_layers('active');self.update_buttons()
            self.status.set(f'Projected {stats["pixels"]:,} texture pixels. Normal map preserved. Apply to save.'+(f' {stats["degenerate"]} degenerate faces skipped.' if stats['degenerate'] else ''))
        except PublishCancelled:self.status.set('Projection cancelled. No changes made.')
        except Exception as exc:messagebox.showerror('3D projected fill',str(exc),parent=self)
    def start_material_tool(self,mode):
        self.finish_stroke()
        if self.job or self.paint_jobs or self.unfinished_polygon():return
        if mode=='Clone':self.clone_source=None;self.clone_aligned=False
        if mode=='Gradient':self.gradient_start=None;self.gradient_end=None
        self.tool.set(mode);self.change_tool();self.draw_uv_now()
    def capture_material(self,source,destination=None):
        """Seal any old pass and make a new independent stamp from the visible result."""
        old=self.brush;mask=self.doc.image.getchannel('R');name='Cloned material' if destination is not None else 'Sampled material'
        def prepare():
            visible=visible_brush(old,mask,self.active_name)
            entry=capture(visible,source,destination)
            return visible,entry
        if self.high_res:
            from background_publish import run_job
            visible,entry=run_job(self,self.owner.studio.app,'Capturing material channels…',lambda control:prepare())
        else:visible,entry=prepare()
        from copy import copy
        # The snapshot is a stamp, not the source project's live texture.
        brush=copy(visible);brush.select(entry);brush.settings(brush.channels,1.,0.)
        key='capture:'+str(len(self.items));self.frozen[key]=entry;self.items.append(key);self.names.append(name);self.material_choice.configure(values=self.names)
        i=len(self.items)-1;self.material_choice.current(i)
        self.install_pass(brush,i,(old,self.doc,self.material_index))
    def transfer_click(self,uv,event):
        """Return True if the event is consumed; aligned clone clicks paint normally."""
        mode=self.tool.get()
        if mode not in ('Sample material','Clone','Gradient'):return False
        if self.job or self.paint_jobs or self.unfinished_polygon():return True
        self.finish_stroke()
        if uv is None:
            self.status.set('Click a point on the current texture or its mesh.');return True
        try:
            if mode=='Sample material':
                self.capture_material(uv);self.tool.set('Paint');self.change_tool();self.status.set('Sampled visible material. Paint with the new brush; select channels in Material.');return True
            if mode=='Clone':
                if self.clone_source is None or getattr(event,'state',0)&4:
                    self.clone_source=tuple(uv);self.clone_aligned=False;self.transfer_hint.set('Click the destination to align the clone. Ctrl-click sets a new source.');self.status.set(self.transfer_hint.get());self.draw_uv_now();return True
                if not self.clone_aligned or self.clone_material_key!=self.items[self.material_index]:
                    self.capture_material(self.clone_source,uv);self.clone_aligned=True;self.clone_material_key=self.items[self.material_index];self.transfer_hint.set('Aligned clone: paint normally. Ctrl-click or Set new clone source to realign.');self.status.set(self.transfer_hint.get())
                return False
            if not self.active_paint_ready():return True
            if self.gradient_start is None:
                self.gradient_start=tuple(uv);self.gradient_end=None;self.transfer_hint.set('Click the 0% end of the gradient.');self.status.set(self.transfer_hint.get());self.draw_uv_now();return True
            selection=self.effective_selection(force_faces=True)
            if selection is None:selection=self.face_groups.selection(self.face_groups.ids)
            gradient=GradientSelection(self.gradient_start,uv,selection,self.brush.size)
            self.leave_comparison();self.fill_selected(False,selection=gradient,solid=True)
            self.gradient_end=tuple(uv);self.gradient_start=None;self.transfer_hint.set('Gradient applied. Click to begin another gradient. Undo reverses the fill.');self.status.set(self.transfer_hint.get());self.draw_uv_now();return True
        except Exception as e:
            messagebox.showerror('Material tools',str(e),parent=self);return True
    def draw_transfer_overlay(self):
        c=self.uv_canvas;c.delete('material_transfer')
        l,t,r,b=self.uv_rectangle()
        if self.tool.get()=='Gradient' and self.gradient_start is not None:
            u,v=self.gradient_start;x=l+u*(r-l);y=t+v*(b-t)
            c.create_oval(x-5,y-5,x+5,y+5,fill='#65e5b5',outline='#10151b',width=2,tags='material_transfer')
            c.create_text(x+8,y-10,text='100%',anchor='w',fill='#e4f9e9',tags='material_transfer')

    def select_reflection_channels(self,brush,index):
        key=self.items[index]
        if key.startswith('reflection:'):
            brush.settings(rt.PRESETS[key.split(':',1)[1]][2],1.,0.)
    def build_reflection_tools(self,parent):
        self.reflection_environment=tk.StringVar(self,value='Neutral');self.reflection_view=tk.StringVar(self,value='Final material')
        self.point_enabled=tk.BooleanVar(self,value=True);w=ttk.Checkbutton(parent,text='Preview point light',variable=self.point_enabled,command=self.update_reflection_view);w.pack(anchor='w');self.controls.append(w)
        self.point_fields={};self.point_labels={}
        for name,label,lo,hi,default in [('x','X',-2,2,.35),('y','Y',-2,2,-.45),('z','Z',-2,2,.6),('power','Power',0,12,1.0)]:
            var=tk.DoubleVar(self,value=default);self.point_fields[name]=var;row=ttk.Frame(parent);row.pack(fill='x',pady=2);ttk.Label(row,text=label,width=6).pack(side='left');val=ttk.Label(row,text=f'{default:.2f}',width=5);val.pack(side='right');self.point_labels[name]=val
            w=ttk.Scale(row,from_=lo,to=hi,variable=var,command=lambda _,v=var,l=val:(l.configure(text=f'{v.get():.2f}'),self.update_reflection_view()));w.pack(side='left',fill='x',expand=True);self.controls.append(w)
        ttk.Label(parent,text='Preview light only • position relative to model size',style='Hint.TLabel',wraplength=290).pack(anchor='w',pady=3)
        ttk.Separator(parent).pack(fill='x',pady=5)
        for text,var,values in [('Environment',self.reflection_environment,tuple(rt.ENVIRONMENTS)),('View',self.reflection_view,tuple(rt.VIEWS))]:
            row=ttk.Frame(parent);row.pack(fill='x',pady=2);ttk.Label(row,text=text).pack(side='left');w=ttk.Combobox(row,textvariable=var,values=values,state='readonly',width=17);w.pack(side='right',fill='x',expand=True,padx=(6,0));w.bind('<<ComboboxSelected>>',self.update_reflection_view);self.controls.append(w)
        self.reflection_preset=tk.StringVar(self,value='Choose reflection brush…');w=ttk.Combobox(parent,textvariable=self.reflection_preset,values=tuple(rt.PRESETS),state='readonly');w.pack(fill='x',pady=3);w.bind('<<ComboboxSelected>>',self.choose_reflection_preset);self.controls.append(w)
        from ftt.materials.pbr_materials import SCALARS
        for name,label in [('roughness_scale','Roughness ×'),('reflectance','Non-metal reflectance'),('metal_gain','Metal brightness ×')]:
            lo,hi,_=SCALARS[name];var=tk.DoubleVar(self,value=self.reflection_scalars[name]);self.reflection_fields[name]=var
            cell=ttk.Frame(parent);cell.pack(fill='x',pady=2);ttk.Label(cell,text=label).pack(anchor='w')
            value=ttk.Label(cell,text=f'{var.get():.2f}',width=5);value.pack(side='right');self.reflection_scalar_labels[name]=value
            w=ttk.Scale(cell,from_=lo,to=hi,variable=var,command=lambda _v,k=name,v=var,t=value:self.queue_reflection_scalar(k,v,t));w.pack(side='left',fill='x',expand=True);self.controls.append(w)
        row=ttk.Frame(parent);row.pack(fill='x',pady=4)
        for text,cmd in [('Reset material',self.reset_reflection_scalars),('In-game views…',self.open_reflection_diagnostics)]:
            w=ttk.Button(row,text=text,command=cmd);w.pack(side='left',fill='x',expand=True,padx=2);self.controls.append(w)
    def build_uv_diagnostics(self,parent):
        ttk.Separator(parent).pack(fill='x',pady=6)
        ttk.Label(parent,text='Mesh & UV diagnostics',style='Section.TLabel').pack(anchor='w')
        self.flat_normal=tk.BooleanVar(self,value=False);self.geometric_normal=tk.BooleanVar(self,value=False);self.generated_tangents=tk.BooleanVar(self,value=False)
        for text,var in [('Ignore normal and height maps',self.flat_normal),('Use triangle normals (compare)',self.geometric_normal),('Ignore stored tangents (compare)',self.generated_tangents)]:
            w=ttk.Checkbutton(parent,text=text,variable=var,command=self.update_reflection_view);w.pack(anchor='w',pady=2);self.controls.append(w)
        for text,view in [('UV checker','UV checker'),('Uniform chrome','Uniform chrome'),('Vertex normals','Vertex normals'),('Tangent direction','Tangent direction'),('Return to material','Final material')]:
            w=ttk.Button(parent,text=text,command=lambda v=view:self.choose_uv_view(v));w.pack(fill='x',pady=2);self.controls.append(w)
        self.overlap_var=tk.BooleanVar(self,value=False);w=ttk.Checkbutton(parent,text='Show shared UV texels in red',variable=self.overlap_var,command=self.toggle_uv_overlap);w.pack(anchor='w',pady=2);self.controls.append(w)
        w=ttk.Button(parent,text='Inspect selected texture UVs…',command=self.show_uv_report);w.pack(fill='x',pady=2);self.controls.append(w)
        row=ttk.Frame(parent);row.pack(fill='x',pady=3);ttk.Label(row,text='Edge padding (px)').pack(side='left');self.padding_px=tk.StringVar(self,value='4');w=ttk.Combobox(row,textvariable=self.padding_px,values=('2','4','8','16'),state='readonly',width=4);w.pack(side='right');self.controls.append(w)
        w=ttk.Button(parent,text='Pad active material pass',command=self.pad_active_pass);w.pack(fill='x',pady=2);self.controls.append(w)
        ttk.Label(parent,text='Padding fills unused texture space only. It does not change UVs or other faces.',style='Hint.TLabel',wraplength=280).pack(anchor='w')
        ttk.Separator(parent).pack(fill='x',pady=5)
        ttk.Label(parent,text='Compare in NVForever',style='Section.TLabel').pack(anchor='w')
        for label,kind in [('Test UV checker in game…','checker'),('Test uniform chrome in game…','chrome'),('Compare current material in game…','current')]:
            w=ttk.Button(parent,text=label,command=lambda k=kind:self.native_uv_probe(k));w.pack(fill='x',pady=2);self.controls.append(w)
        ttk.Label(parent,text='Uses a separate diagnostic test profile. Your saved materials and normal playtest stay unchanged.',style='Hint.TLabel',wraplength=280).pack(anchor='w')
    def choose_uv_view(self,view):
        if self.job or self.paint_jobs:return
        self.reflection_view.set(view);self.update_reflection_view();self.schedule_preview()
    def uv_analysis(self):
        from ftt.materials.mesh_uv_diagnostics import analyze
        if self.uv_overlap is None:self.uv_overlap=analyze(self.mesh,sorted(self.face_groups.ids))
        return self.uv_overlap
    def toggle_uv_overlap(self):
        try:
            if self.overlap_var.get():self.uv_analysis()
            self.draw_uv_now()
        except Exception as exc:self.overlap_var.set(False);messagebox.showerror('UV inspection',str(exc),parent=self)
    def show_uv_report(self):
        try:
            info,_=self.uv_analysis();r=info['resolution'];coverage=info['covered_pixels'];overlap=info['overlap_pixels'];self.overlap_var.set(True);self.draw_uv_now()
            messagebox.showinfo('UV inspection',f"Triangles using this texture: {info['faces']}\nDegenerate UV/geometry triangles: {info['degenerate']}\nNegative UV winding: {info['mirrored']}\nTriangles outside the first UV tile: {info['repeated']}\nShared texels: {overlap:,} / {coverage:,} covered ({100*overlap/max(1,coverage):.1f}%) at {r} × {r}\nTexel density ratio (95th / 5th percentile): {info['density_ratio']:.2f}×\nSkipped excessive repeats: {info['skipped']}\n\nRed means multiple triangle interiors share texture pixels; intentional mirroring and tiling are common. This is a raster estimate, not an error verdict.",parent=self)
        except Exception as exc:messagebox.showerror('UV inspection',str(exc),parent=self)
    def pad_active_pass(self):
        from ftt.materials.mesh_uv_diagnostics import padding_mask
        from ftt.materials.weathering import paint_mask
        self.finish_stroke()
        if self.job or self.paint_jobs or self.painting or self.unfinished_polygon():return
        radius=int(self.padding_px.get());selection=self.face_groups.selection(self.face_groups.ids)
        def operation():
            mask=padding_mask(self.doc.image.getchannel('R'),selection.mask(self.doc.image.size),radius)
            return paint_mask(self.doc,mask)
        if self.high_res:
            def work():
                try:operation();self.doc.take_dirty();return self.doc.proxy(self.preview_size),None
                except Exception as exc:return self.doc.proxy(self.preview_size),str(exc)
            self.structure_busy=True;self.enqueue_paint(self.paint_executor.submit(work))
        else:
            try:
                if operation():self.changed=True;self.schedule_preview()
                else:self.status.set('No unpainted UV gutter adjacent to this pass.')
            except Exception as exc:messagebox.showerror('UV padding',str(exc),parent=self)
        self.update_buttons()
    def native_uv_probe(self,kind):
        from nvforever_playtest_ui import open_playtest
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        if kind=='current' and self.doc.revision!=self.saved_revision:
            messagebox.showinfo('Compare current material','Apply your material edits before comparing in NVForever.',parent=self);return
        open_playtest(self.owner.studio.app,diagnostics=True,uv_probe=(self.resource.path,kind))
    def point_position(self):
        bounds=self.mesh.bounds;extent=max(1.,*(b-a for a,b in bounds));center=[(a+b)/2 for a,b in bounds]
        return tuple(c+extent*self.point_fields[k].get() for c,k in zip(center,('x','y','z'))),extent
    def choose_reflection_preset(self,event=None):
        name=self.reflection_preset.get();key='reflection:'+name
        if key not in self.items:return
        self.material_choice.current(self.items.index(key));self.choose_material()
    def queue_reflection_scalar(self,key,var,label):
        label.configure(text=f'{var.get():.2f}')
        if self.reflection_update_job is not None:self.after_cancel(self.reflection_update_job)
        self.reflection_update_job=self.after_idle(self.update_reflection_scalars)
    def update_reflection_scalars(self):
        self.reflection_update_job=None
        if self.job or self.paint_jobs:return
        # Scalars are texture-wide, independent of the active material layer.
        values=rt.check_scalars({**self.reflection_scalars,**{k:v.get() for k,v in self.reflection_fields.items()}})
        if values==self.reflection_scalars:return
        self.finish_stroke();self.reflection_scalars=values;self.binding.scalar_override=values
        self.saved_revision=-1;self.update_reflection_view();self.update_buttons()
    def reset_reflection_scalars(self):
        for k,var in self.reflection_fields.items():
            var.set(self.initial_reflection_scalars[k]);self.reflection_scalar_labels[k].configure(text=f'{var.get():.2f}')
        self.update_reflection_scalars()
    def update_reflection_view(self,event=None):
        if self.job or self.paint_jobs:return
        self.mesh.reflection_preview={'lighting':rt.ENVIRONMENTS[self.reflection_environment.get()],'diagnostic':rt.VIEWS[self.reflection_view.get()]}
        if hasattr(self,'flat_normal'):self.mesh.reflection_preview.update(flat_normal=self.flat_normal.get(),geometric_normal=self.geometric_normal.get(),generated_tangents=self.generated_tangents.get())
        if hasattr(self,'point_enabled') and self.point_enabled.get():
            pos,extent=self.point_position();self.mesh.reflection_preview.update(point_position=pos,point_extent=extent,point_power=self.point_fields['power'].get())
        self.schedule_preview()
        before=self.reflection_view.get()=='Before active pass'
        changed=before!=self.binding.before_pass;self.binding.before_pass=before
        if changed:self.rebind()
        else:
            for a in self.binding.selected:
                entry=self.mesh.asset_pbr.get(a)
                if entry:self.mesh.asset_pbr[a]=(entry[0],self.reflection_scalars)
            self.view.draw()
    def open_reflection_diagnostics(self):
        from nvforever_playtest_ui import open_diagnostics
        if self.doc.revision!=self.saved_revision:
            messagebox.showinfo('In-game views','Apply your material changes first, then build an isolated test. In-game diagnostics inspect the published build.',parent=self);return
        open_diagnostics(self.owner.studio.app)
    def build_paint_tools(self,parent):
        self.selection_text=tk.StringVar(self,value='No faces selected');self.clip_selection=tk.BooleanVar(self,value=True);self.mode_buttons=getattr(self,'mode_buttons',{})
        row=ttk.Frame(parent);row.pack(fill='x',pady=3)
        for text,tool in [('Select face','Select Face'),('Select island','Select Island')]:
            w=ttk.Button(row,text=text,command=lambda t=tool:self.set_select_tool(t));w.pack(side='left',fill='x',expand=True,padx=2);self.controls.append(w);self.mode_buttons[tool]=w
        self.selection_label=ttk.Label(parent,textvariable=self.selection_text);self.selection_label.pack(anchor='w',pady=3)
        row=ttk.Frame(parent);row.pack(fill='x',pady=3)
        for text,action in [('Fill area',lambda:self.fill_selected(False)),('Erase area',lambda:self.fill_selected(True))]:
            w=ttk.Button(row,text=text,command=action);w.pack(side='left',fill='x',expand=True,padx=2);self.controls.append(w)
        w=ttk.Button(parent,text='Clear face selection',command=self.clear_selection);w.pack(fill='x',pady=2);self.controls.append(w)
        w=ttk.Checkbutton(parent,text='Restrict strokes',variable=self.clip_selection);w.pack(anchor='w');self.controls.append(w)
        self.pattern_btn=ttk.Button(parent,text='Brush pattern: Solid',command=self.open_pattern);self.pattern_btn.pack(fill='x',pady=4);self.controls.append(self.pattern_btn)
        ttk.Separator(parent).pack(fill='x',pady=5);ttk.Label(parent,text='Polygon work area',style='Section.TLabel').pack(anchor='w')
        self.polygon_mode=tk.StringVar(self,value='Paint inside');self.polygon_status=tk.StringVar(self,value='No polygon')
        row=ttk.Frame(parent);row.pack(fill='x',pady=3)
        for text,command in [('Draw / edit',self.edit_polygon),('Done / paint',self.finish_polygon),('Clear',self.clear_polygon)]:
            w=ttk.Button(row,text=text,command=command);w.pack(side='left',fill='x',expand=True,padx=1);self.controls.append(w)
            if text=='Draw / edit':self.mode_buttons['Polygon']=w
        ttk.Label(parent,text='Primary polygon mode',style='Hint.TLabel').pack(anchor='w')
        for value in ('Paint inside','Protect inside','Off'):
            w=ttk.Radiobutton(parent,text=value,value=value,variable=self.polygon_mode,command=self.refresh_polygon);w.pack(anchor='w');self.controls.append(w)
        ttk.Label(parent,textvariable=self.polygon_status).pack(anchor='w',pady=3)
        ttk.Label(parent,text='UV: click to add, drag to adjust, Shift-click edge to insert, Ctrl-click point to remove.',style='Hint.TLabel',wraplength=285).pack(anchor='w')
        ttk.Separator(parent).pack(fill='x',pady=5);ttk.Label(parent,text='Saved work areas',style='Section.TLabel').pack(anchor='w')
        self.area_name=tk.StringVar(self);self.area_choice=ttk.Combobox(parent,textvariable=self.area_name,values=tuple(self.brush.work_areas));self.area_choice.pack(fill='x',pady=3);self.controls.append(self.area_choice)
        row=ttk.Frame(parent);row.pack(fill='x')
        for text,cmd in [('Save',self.save_work_area),('Recall',self.load_work_area),('Delete',self.delete_work_area)]:
            w=ttk.Button(row,text=text,command=cmd);w.pack(side='left',fill='x',expand=True,padx=1);self.controls.append(w)
        ttk.Label(parent,text='Save a named area or recall one. Apply retains it in the project.',style='Hint.TLabel',wraplength=290).pack(anchor='w',pady=4)
        ttk.Separator(parent).pack(fill='x',pady=5);ttk.Label(parent,text='Combine work areas',style='Section.TLabel').pack(anchor='w')
        ttk.Label(parent,text='Choose a saved area above, then add it to, subtract it from, or intersect it with the current area.',style='Hint.TLabel',wraplength=290).pack(anchor='w')
        row=ttk.Frame(parent);row.pack(fill='x',pady=3)
        for op in OPERATIONS:
            w=ttk.Button(row,text=op,command=lambda o=op:self.combine_work_area(o));w.pack(side='left',fill='x',expand=True,padx=1);self.controls.append(w)
        self.area_ops_label=tk.StringVar(self,value='No combined areas');ttk.Label(parent,textvariable=self.area_ops_label,wraplength=285).pack(anchor='w')
        w=ttk.Button(parent,text='Remove last combination',command=self.remove_area_operation);w.pack(fill='x',pady=2);self.controls.append(w)
        ttk.Separator(parent).pack(fill='x',pady=5);ttk.Label(parent,text='Refine selection edge',style='Section.TLabel').pack(anchor='w')
        self.area_grow_var=tk.StringVar(self,value='0');self.area_feather_var=tk.StringVar(self,value='0')
        for label,var,lo in [('Expand / contract (px)',self.area_grow_var,-64),('Feather inward (px)',self.area_feather_var,0)]:
            row=ttk.Frame(parent);row.pack(fill='x',pady=2);ttk.Label(row,text=label).pack(side='left');w=ttk.Spinbox(row,from_=lo,to=64,textvariable=var,width=5,command=self.refine_work_area);w.pack(side='right');w.bind('<Return>',lambda e:self.refine_work_area());self.controls.append(w)
        row=ttk.Frame(parent);row.pack(fill='x',pady=3)
        for text,cmd in [('Apply edge',self.refine_work_area),('Reset edge',self.reset_work_area_edge)]:
            w=ttk.Button(row,text=text,command=cmd);w.pack(side='left',fill='x',expand=True,padx=1);self.controls.append(w)
        ttk.Label(parent,text='Positive expands, negative contracts. Feather softens inside the allowed area only. Distances use original texture pixels. Shading shows the combined result; dots edit the primary polygon.',style='Hint.TLabel',wraplength=290).pack(anchor='w',pady=3)
    def area_recipe(self):
        from copy import deepcopy
        area={'points':[list(p) for p in self.polygon_points],'mode':self.polygon_mode.get()}
        if self.area_operations:area['operations']=deepcopy(self.area_operations)
        if self.area_grow:area['grow']=self.area_grow
        if self.area_feather:area['feather']=self.area_feather
        return area
    def sync_area_controls(self):
        self.area_grow_var.set(str(self.area_grow));self.area_feather_var.set(str(self.area_feather))
        self.area_ops_label.set(' → '.join(o['operation'] for o in self.area_operations) or 'No combined areas')
    def combine_work_area(self,operation):
        from copy import deepcopy
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        if self.polygon is None or not self.polygon_closed:self.status.set('Finish an active work area first.');return
        area=self.brush.work_areas.get(self.area_name.get())
        if area is None:self.status.set('Choose a saved work area to combine.');return
        candidate=self.area_recipe();candidate.setdefault('operations',[]).append({'operation':operation,'area':deepcopy(area)})
        try:validate_recipe(candidate)
        except ValueError as exc:self.status.set(str(exc));return
        self.area_operations=candidate['operations'];self.sync_area_controls();self.refresh_polygon();self.status.set(operation+' saved work area: '+self.area_name.get())
    def remove_area_operation(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        if self.area_operations:self.area_operations.pop();self.sync_area_controls();self.refresh_polygon()
    def refine_work_area(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        if self.polygon is None or not self.polygon_closed:self.status.set('Finish an active work area first.');return
        try:
            grow,feather=int(self.area_grow_var.get()),int(self.area_feather_var.get())
            if not -64<=grow<=64 or not 0<=feather<=64:raise ValueError()
        except ValueError:self.status.set('Use whole pixels: expand/contract -64 to 64; feather 0 to 64.');self.sync_area_controls();return
        self.area_grow=grow;self.area_feather=feather;self.sync_area_controls();self.refresh_polygon();self.status.set('Work area edge updated.')
    def reset_work_area_edge(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        self.area_grow=self.area_feather=0;self.sync_area_controls();self.refresh_polygon()
    def refresh_work_areas(self):
        if hasattr(self,'area_choice'):self.area_choice.configure(values=tuple(self.brush.work_areas))
    def save_work_area(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        name=self.area_name.get().strip()
        if not name or len(name)>80 or not self.polygon_closed or len(self.polygon_points)<3 or len(self.polygon_points)>512 or self.polygon_mode.get()=='Off':
            self.status.set('Enter a name and finish an active polygon first.');return
        if name not in self.brush.work_areas and len(self.brush.work_areas)>=64:self.status.set('Maximum 64 saved work areas.');return
        self.brush.work_areas={**self.brush.work_areas,name:self.area_recipe()};self.saved_revision=-1;self.refresh_work_areas();self.update_buttons();self.status.set('Saved work area: '+name+' • Apply to retain it.')
    def load_work_area(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        area=self.brush.work_areas.get(self.area_name.get())
        if area is None:self.status.set('Choose a saved work area.');return
        from copy import deepcopy
        self.polygon_points=[tuple(p) for p in area['points']];self.polygon_closed=True;self.polygon_drag=None;self.area_operations=deepcopy(area.get('operations',[]));self.area_grow=area.get('grow',0);self.area_feather=area.get('feather',0);self.sync_area_controls();self.polygon_mode.set(area['mode']);self.refresh_polygon();self.tool.set('Paint');self.change_tool()
    def delete_work_area(self):
        if self.job or self.paint_jobs:return
        name=self.area_name.get()
        if name in self.brush.work_areas:
            self.brush.work_areas={k:v for k,v in self.brush.work_areas.items() if k!=name};self.area_name.set('');self.saved_revision=-1;self.refresh_work_areas();self.update_buttons()

    def edit_polygon(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        if self.polygon_mode.get()=='Off':self.polygon_mode.set('Paint inside');self.refresh_polygon()
        self.tool.set('Polygon');self.change_tool();self.draw_polygon_overlay()
    def finish_polygon(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        if len(self.polygon_points)<3:
            self.status.set('Add at least three points on the UV texture, or Clear to cancel.');return
        self.polygon_closed=True;self.polygon_drag=None;self.refresh_polygon();self.tool.set('Paint');self.change_tool();self.status.set('Polygon closed. Choose Paint or Erase on the mesh or UV texture.')
    def clear_polygon(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        self.polygon_points.clear();self.polygon_closed=False;self.polygon_drag=None;self.area_operations=[];self.area_grow=self.area_feather=0;self.sync_area_controls();self.refresh_polygon()
        if self.tool.get()=='Polygon':self.tool.set('Paint');self.change_tool()
    def refresh_polygon(self):
        self.polygon=work_area_selection(self.area_recipe(),self.brush.size) if self.polygon_closed and len(self.polygon_points)>=3 and self.polygon_mode.get()!='Off' else None
        self.polygon_status.set((f'{len(self.polygon_points)} points' + (' • active' if self.polygon else ' • off' if self.polygon_closed else '')) if self.polygon_points else 'No polygon')
        self.draw_uv_now();self.invalidate_polygon_preview();self.queue_polygon_preview();self.view.draw()
    def polygon_screen(self):
        l,t,r,b=self.uv_rectangle();return [(l+u*(r-l),t+v*(b-t)) for u,v in self.polygon_points]
    def polygon_uv(self,e,clamp=False):
        l,t,r,b=self.uv_rectangle();u,v=(e.x-l)/(r-l),(e.y-t)/(b-t)
        if not clamp and not (0<=u<=1 and 0<=v<=1):return None
        return (max(0,min(1,u)),max(0,min(1,v)))
    def polygon_press(self,e):
        if self.job or self.paint_jobs:return 'break'
        self.uv_canvas.focus_set();self.finish_stroke();points=self.polygon_screen();i=nearest_handle(points,e.x,e.y)
        if i is not None:
            if e.state&4:
                if self.polygon_closed and len(points)<=3:self.status.set('A closed polygon needs three points. Use Clear to remove it.')
                else:self.polygon_points.pop(i);self.refresh_polygon()
            else:self.polygon_drag=i
        else:
            uv=self.polygon_uv(e)
            if uv is None:return 'break'
            if len(self.polygon_points)>=512:self.status.set('Maximum 512 polygon points. Remove a point before adding another.');return 'break'
            if self.polygon_closed:
                index=nearest_edge(points,e.x,e.y) if e.state&1 else None
                if index is None:self.status.set('Drag a dot, Shift-click an edge to insert, or Clear to draw a new polygon.');return 'break'
                self.polygon_points.insert(index,uv);self.polygon_drag=index
            else:self.polygon_points.append(uv);self.polygon_drag=len(self.polygon_points)-1
        self.polygon_status.set(f'{len(self.polygon_points)} points');self.draw_polygon_overlay();return 'break'
    def uv_move(self,e):
        if self.tool.get()=='Polygon' and self.polygon_drag is not None:
            self.polygon_points[self.polygon_drag]=self.polygon_uv(e,True);self.draw_polygon_overlay();return 'break'
        return super().uv_move(e)
    def uv_release(self,e=None):
        if self.tool.get()=='Polygon':
            if self.polygon_drag is not None:
                if e is not None:self.polygon_points[self.polygon_drag]=self.polygon_uv(e,True)
                self.polygon_drag=None;self.refresh_polygon()
            return 'break'
        return super().uv_release(e)
    def draw_polygon_overlay(self):
        if not hasattr(self,'uv_canvas'):return
        c=self.uv_canvas;c.delete('polygon_area');pts=self.polygon_screen()
        if not pts:return
        l,t,r,b=self.uv_rectangle()
        for op in self.area_operations:
            path=[(l+u*(r-l),t+v*(b-t)) for u,v in op['area']['points']];path.append(path[0]);coords=[v for p in path for v in p]
            c.create_line(*coords,fill={'Add':'#77c6fa','Subtract':'#f4b85b','Intersect':'#c6a7f5'}[op['operation']],width=1,dash=(4,4),tags='polygon_area')
        color='#f4b85b' if self.polygon_mode.get()=='Protect inside' else '#65e5b5' if self.polygon_mode.get()!='Off' else '#a0a8b2'
        if len(pts)>1:
            path=pts+[pts[0]] if self.polygon_closed or len(pts)>=3 else pts
            coords=[v for p in path for v in p];c.create_line(*coords,fill='#111820',width=4,tags='polygon_area');c.create_line(*coords,fill=color,width=2,dash=() if self.polygon_closed else (5,3),tags='polygon_area')
        for x,y in pts:c.create_oval(x-5,y-5,x+5,y+5,fill=color,outline='#10151b',width=2,tags='polygon_area')
        c.tag_raise('brush_cursor')
    def draw_uv(self):
        super().draw_uv()
        if self.winfo_exists() and self.uv_canvas.winfo_ismapped():self.draw_polygon_overlay();self.draw_transfer_overlay()
    def unfinished_polygon(self):
        if self.polygon_points and not self.polygon_closed:
            self.status.set('Finish or clear the polygon before applying material.');return True
        return False
    def effective_selection(self,force_faces=False):
        return combine(self.selection if force_faces or self.clip_selection.get() else None,self.polygon)
    def refresh_brush_overlay(self,*_):
        overlay=getattr(self,'active_brush_overlay',None)
        if overlay is not None:overlay.refresh()
    def refresh_active_tool(self,*_):
        # One source of truth for dropdown, shortcuts, and programmatic mode changes.
        mode=self.tool.get()
        self.active_tool_label.configure(text='Active: '+('Edit polygon' if mode=='Polygon' else mode))
        for name,button in self.mode_buttons.items():
            button.configure(style='Accent.TButton' if name==mode else 'TButton')
        self.refresh_brush_overlay()
    def set_select_tool(self,tool):
        self.tool.set(tool);self.change_tool()
        if self.tool.get()==tool:self.status.set('Click the visible mesh to select. Shift adds; Ctrl removes.')
    def change_tool(self):
        if self.tool.get()!='Polygon' and self.polygon_points and not self.polygon_closed:
            if len(self.polygon_points)>=3:self.polygon_closed=True;self.refresh_polygon()
            else:self.tool.set('Polygon')
        super().change_tool()
        if self.tool.get()=='Polygon':
            self.uv_canvas.configure(cursor='crosshair');self.status.set('Draw or edit the work area on the UV texture. Click Done / paint to finish.');return
        if self.tool.get() in ('Select Face','Select Island'):
            self.canvas.configure(cursor='crosshair');self.status.set('Click a visible face. Shift adds; Ctrl removes. Use Fill or Erase selected.')
        elif self.tool.get() in ('Sample material','Clone','Gradient'):
            mode=self.tool.get();self.canvas.configure(cursor='crosshair');self.uv_canvas.configure(cursor='crosshair')
            hint={'Sample material':'Click either view to sample the visible PBR channels.','Clone':'Click a source, then the destination. Ctrl-click selects a new source.','Gradient':'Click the 100% start, then the 0% end. Uses the current material and selection.'}[mode]
            self.transfer_hint.set(hint);self.status.set(hint)
    def leave_comparison(self):
        if self.binding.before_pass or (hasattr(self,'reflection_view') and self.reflection_view.get() in ('UV checker','Uniform chrome','Vertex normals','Tangent direction')):
            self.reflection_view.set('Final material');self.update_reflection_view()
    def active_paint_ready(self):
        if not hasattr(self,'layer_tree') or self.selected_layer()[0]=='active':return True
        self.status.set('Select the Active row, or double-click an unlocked, visible layer to edit its mask.');return False
    def press(self,e):
        if self.tool.get() in ('Sample material','Clone','Gradient'):
            if self.job or self.paint_jobs:return 'break'
            self.canvas.focus_set()
            if self.transfer_click(self.project().hit_uv(e.x,e.y),e):return 'break'
        if self.tool.get() in ('Paint','Erase','Clone'):
            if not self.active_paint_ready():return 'break'
            self.leave_comparison()
        if self.tool.get()=='Polygon':self.status.set('Edit the polygon on the UV texture at right.');return 'break'
        if self.tool.get() not in ('Select Face','Select Island'):return super().press(e)
        self.finish_stroke()
        if self.job or self.paint_jobs:return 'break'
        self.canvas.focus_set()
        if self.route_surface_click(e):return 'break'
        i=hit_face(self.project(),e.x,e.y)
        if i is None:return 'break'
        ids=self.face_groups.island(i) if self.tool.get()=='Select Island' else {i}
        state=getattr(e,'state',0)
        if state&4:self.selected_faces.difference_update(ids)
        elif state&1:self.selected_faces.update(ids)
        else:self.selected_faces=set(ids)
        self.refresh_selection();return 'break'
    def uv_press(self,e):
        if self.tool.get() in ('Sample material','Clone','Gradient'):
            if self.job or self.paint_jobs:return 'break'
            self.uv_canvas.focus_set()
            if self.transfer_click(self.polygon_uv(e),e):return 'break'
        if self.tool.get() in ('Paint','Erase','Clone'):
            if not self.active_paint_ready():return 'break'
            self.leave_comparison()
        if self.tool.get()=='Polygon':return self.polygon_press(e)
        if self.tool.get() in ('Select Face','Select Island'):
            self.status.set('Select faces in the 3D viewport; switch to Paint or Erase to use the UV view.');return 'break'
        return super().uv_press(e)
    def refresh_selection(self):
        self.selection_photo=None;self.selection_photo_key=None
        self.selection=self.face_groups.selection(self.selected_faces) if self.selected_faces else None
        self.selection_text.set(f'{len(self.selected_faces):,} faces selected' if self.selected_faces else 'No faces selected')
        self.view.draw();self.schedule_preview()
    def clear_selection(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        self.selected_faces.clear();self.refresh_selection()
    def request_surface(self,path,hit=None):
        if (hit is not None or getattr(self,'routing_surface_click',False)) and self.polygon_points:
            self.status.set('Polygon work area is locked to this texture. Select another surface explicitly to switch.');return True
        return super().request_surface(path,hit)
    def route_surface_click(self,e):
        # Even a mesh click without a valid barycentric hit must not replace
        # the editor while a polygon is being drawn or is temporarily Off.
        self.routing_surface_click=True
        try:return super().route_surface_click(e)
        finally:self.routing_surface_click=False
    def filter_projection(self,projection):
        selection=self.effective_selection()
        return MaskedProjection(projection,selection,self.pattern) if selection is not None or self.pattern is not None else projection
    def fill_selected(self,erase=False,selection=None,solid=False):
        if not self.active_paint_ready():return
        self.finish_stroke()
        if self.job or self.paint_jobs or self.unfinished_polygon():return
        selection=selection if selection is not None else self.effective_selection(force_faces=True)
        if selection is None:
            self.status.set('Select faces or create a polygon work area first.');return
        selection=selection.copy();pattern=None if solid else self.pattern;color=(0,0,0) if erase else (255,255,255);opacity=1 if solid else self.opacity.get()/100
        def work():
            try:fill(self.doc,selection,pattern,color,opacity);self.doc.take_dirty();return self.doc.proxy(self.preview_size),None
            except Exception as exc:return self.doc.proxy(self.preview_size),str(exc)
        if self.high_res:
            self.structure_busy=True;self.enqueue_paint(self.paint_executor.submit(work))
        else:
            try:
                if fill(self.doc,selection,pattern,color,opacity):self.changed=True;self.schedule_preview()
            except Exception as exc:messagebox.showerror('Selective fill',str(exc),parent=self)
        self.update_buttons()
    def open_pattern(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        if self.pattern_window is not None and self.pattern_window.winfo_exists():self.pattern_window.lift();return
        d=tk.Toplevel(self);self.pattern_window=d;d.title('Brush Pattern / UV Stencil');d.transient(self);d.geometry('420x390')
        f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
        name=tk.StringVar(d,value=self.pattern_name);scale=tk.StringVar(d,value=str(self.pattern.scale if self.pattern else 1));rotation=tk.StringVar(d,value=str(self.pattern.rotation if self.pattern else 0));repeat=tk.BooleanVar(d,value=self.pattern.repeat if self.pattern else True)
        u=tk.StringVar(d,value=str(self.pattern.center[0] if self.pattern else .5));v=tk.StringVar(d,value=str(self.pattern.center[1] if self.pattern else .5));img_label=ttk.Label(f);thumb=[None]
        def source():return self.custom_pattern if name.get()=='Custom' else builtin(name.get()) if name.get()!='Solid' else Image.new('L',(128,128),255)
        def preview(event=None):
            im=source()
            if im is not None:thumb[0]=ImageTk.PhotoImage(im.resize((112,112)),master=d);img_label.configure(image=thumb[0])
        def load():
            path=filedialog.askopenfilename(parent=d,title='Import grayscale or alpha brush',filetypes=[('Images','*.png *.jpg *.jpeg *.bmp *.tif *.tiff'),('All files','*')])
            if not path:return
            try:self.custom_pattern=read_pattern(path);name.set('Custom');preview()
            except Exception as exc:messagebox.showerror('Brush pattern',str(exc),parent=d)
        def apply():
            self.finish_stroke()
            if self.job or self.paint_jobs:return
            try:
                if name.get()=='Solid':p=None
                else:
                    im=source()
                    if im is None:raise ValueError('Import a custom pattern first.')
                    p=Pattern(np.asarray(im,dtype=np.float32)/255,float(scale.get()),float(rotation.get()),repeat.get(),(float(u.get()),float(v.get())))
                self.pattern=p;self.pattern_name=name.get();self.pattern_btn.configure(text='Brush pattern: '+self.pattern_name);self.refresh_brush_overlay();d.destroy()
                self.status.set('Brush pattern updated. Paint or fill; pattern affects new coverage only.')
            except Exception as exc:messagebox.showerror('Brush pattern',str(exc),parent=d)
        row=ttk.Frame(f);row.pack(fill='x');combo=ttk.Combobox(row,textvariable=name,values=('Solid','Speckle','Grain','Custom'),state='readonly',width=14);combo.pack(side='left');combo.bind('<<ComboboxSelected>>',preview);ttk.Button(row,text='Import image…',command=load).pack(side='right');img_label.pack(pady=5)
        for label,var in [('UV scale (0.25–64)',scale),('Rotation °',rotation),('Center U (0–1)',u),('Center V (0–1)',v)]:
            row=ttk.Frame(f);row.pack(fill='x',pady=2);ttk.Label(row,text=label).pack(side='left');ttk.Entry(row,textvariable=var,width=9).pack(side='right')
        ttk.Checkbutton(f,text='Tile pattern (off = single UV stencil)',variable=repeat).pack(anchor='w',pady=4)
        ttk.Label(f,text='White paints, black protects. Transparent images use alpha. Scale, rotation and center are in UV space.',wraplength=385).pack(anchor='w')
        ttk.Button(f,text='Use pattern',command=apply).pack(anchor='e',pady=6);preview()
    def change_blend(self,event=None):
        self.finish_stroke()
        if self.job or self.paint_jobs or self.painting:
            self.blend_var.set(self.brush.blend_mode);return
        mode=self.blend_var.get()
        if mode not in BLEND_MODES:return
        self.brush.blend_mode=mode
        if self.doc.image.getchannel('R').getbbox():self.saved_revision=-1
        self.rebind();self.update_buttons()
    def open_weathering(self):
        from ftt.materials.weathering_ui import open_weathering
        open_weathering(self)
    def apply_weathering(self,kind,coverage,scale,seed):
        from ftt.materials.weathering import weather_mask,paint_mask
        self.finish_stroke()
        if self.job or self.paint_jobs or self.painting or self.unfinished_polygon():return False
        selection=self.effective_selection();selection=selection.copy() if selection is not None else None
        opacity=self.opacity.get()/100
        def operation():
            mask=weather_mask(self.doc.image.size,kind,coverage,scale,seed)
            return paint_mask(self.doc,mask,selection,opacity)
        if self.high_res:
            def work():
                try:operation();self.doc.take_dirty();return self.doc.proxy(self.preview_size),None
                except Exception as exc:return self.doc.proxy(self.preview_size),str(exc)
            self.structure_busy=True;self.enqueue_paint(self.paint_executor.submit(work))
        elif operation():self.changed=True;self.schedule_preview()
        self.update_buttons();return True
    def refresh_material_controls(self):
        if hasattr(self,'blend_var'):self.blend_var.set(self.brush.blend_mode)
        try:self.thumb=ImageTk.PhotoImage(self.library.thumbnail(self.items[self.material_index]),master=self);self.thumb_label.configure(image=self.thumb)
        except Exception:self.thumb_label.configure(image='')
        for c,w in self.channel_buttons.items():
            available=ROLES[c] in self.brush.stamp;self.channel_vars[c].set(c in self.brush.channels);w.state(['!disabled'] if available else ['disabled'])
        self.refresh_brush_overlay()
    def build_layer_dock(self):
        dock=ttk.Frame(self.sidebar_split,padding=(5,4));self.sidebar_split.insert(0,dock,weight=2)
        head=ttk.Frame(dock);head.pack(fill='x');ttk.Label(head,text='Layers',style='Section.TLabel').pack(side='left')
        for text,action in [('+ Paint','seal'),('+ Fill','fill')]:
            w=ttk.Button(head,text=text,command=lambda a=action:self.layer_action(a));w.pack(side='right',padx=1);self.controls.append(w)
        table=ttk.Frame(dock);table.pack(fill='both',expand=True,pady=3)
        t=ttk.Treeview(table,columns=('state','opacity'),show='tree headings',height=5,selectmode='browse');self.layer_tree=t;t.tag_configure('active',foreground='#a8d9ef');t.tag_configure('hidden',foreground='#87909d')
        t.heading('#0',text='Material / mask');t.column('#0',width=190,minwidth=90,stretch=True)
        t.heading('state',text='State');t.column('state',width=61,minwidth=54,stretch=False);t.heading('opacity',text='%');t.column('opacity',width=42,minwidth=34,stretch=False)
        scroll=ttk.Scrollbar(table,orient='vertical',command=t.yview);t.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');t.pack(side='left',fill='both',expand=True)
        t.bind('<<TreeviewSelect>>',self.layer_selected);t.bind('<Double-1>',lambda e:self.layer_action('edit'))
        self.layer_name=tk.StringVar(self);self.layer_opacity=tk.StringVar(self,value='100');self.layer_blend=tk.StringVar(self,value='Normal')
        row=ttk.Frame(dock);row.pack(fill='x',pady=2)
        for text,action in [('Edit mask','edit'),('Show/hide','visibility'),('Lock','lock')]:
            w=ttk.Button(row,text=text,command=lambda a=action:self.layer_action(a));w.pack(side='left',fill='x',expand=True,padx=1);self.controls.append(w)
        row=ttk.Frame(dock);row.pack(fill='x',pady=2)
        for text,action in [('↑','up'),('↓','down'),('Duplicate','duplicate'),('Delete','remove')]:
            w=ttk.Button(row,text=text,command=lambda a=action:self.layer_action(a));w.pack(side='left',fill='x',expand=True,padx=1);self.controls.append(w)
        row=ttk.Frame(dock);row.pack(fill='x',pady=2);ttk.Label(row,text='Name').pack(side='left');w=ttk.Entry(row,textvariable=self.layer_name,width=16);w.pack(side='left',fill='x',expand=True,padx=3);w.bind('<Return>',lambda e:self.layer_action('rename'));self.controls.append(w)
        w=ttk.Button(row,text='Rename',command=lambda:self.layer_action('rename'));w.pack(side='right');self.controls.append(w)
        row=ttk.Frame(dock);row.pack(fill='x',pady=2);ttk.Label(row,text='Opacity %').pack(side='left');w=ttk.Entry(row,textvariable=self.layer_opacity,width=5);w.pack(side='left',padx=2);w.bind('<Return>',lambda e:self.layer_action('opacity'));self.controls.append(w)
        w=ttk.Combobox(row,textvariable=self.layer_blend,values=BLEND_MODES,state='readonly',width=9);w.pack(side='left',fill='x',expand=True,padx=2);self.controls.append(w)
        w=ttk.Button(row,text='Set',command=lambda:self.layer_action('properties'));w.pack(side='right');self.controls.append(w)
        self.layer_hint=tk.StringVar(self,value='Paint into active layer • top layers win');ttk.Label(dock,textvariable=self.layer_hint,style='Hint.TLabel',wraplength=310).pack(anchor='w',pady=2)
    def refresh_layers(self,select=None):
        if not hasattr(self,'layer_tree') or not self.layer_tree.winfo_exists():return
        t=self.layer_tree;sel=t.selection();t.delete(*t.get_children());b=self.brush
        edit=b.edit_template is not None;index=len(b.layers)
        rows=[(str(i),l) for i,l in enumerate(b.layers)]
        rows.append(('active',None))
        rows.extend((str(index+1+i),l) for i,l in enumerate(b.above))
        for iid,l in reversed(rows):
            if l is None:t.insert('','end',iid=iid,text=('Editing: ' if edit else 'Paint: ')+self.active_name,values=('Active',f'{b.active_opacity:g}'),tags=('active',))
            else:t.insert('','end',iid=iid,text=l['name'],values=('Hidden' if not l.get('visible',True) else 'Locked' if l.get('locked') else 'Visible',f"{l['opacity']:g}"),tags=('hidden',) if not l.get('visible',True) else ())
        t.insert('','end',iid='base',text='Original game material',values=('Source','100'))
        chosen=select or (sel[0] if sel and t.exists(sel[0]) else 'active');t.selection_set(chosen if t.exists(chosen) else 'active');self.layer_selected()
        self.refresh_work_areas()
    def selected_layer(self):
        sel=self.layer_tree.selection();iid=sel[0] if sel else 'active'
        if iid in ('active','base'):return iid,None
        i=int(iid);b=self.brush
        return iid,b.layers[i] if i<len(b.layers) else b.above[i-len(b.layers)-1]
    def layer_selected(self,event=None):
        iid,l=self.selected_layer()
        if iid=='base':name,opacity,blend='Original game material',100,'Normal';hint='Protected source • cannot be edited directly'
        elif l is None:name,opacity,blend=self.active_name,self.brush.active_opacity,self.brush.blend_mode;hint='Active paint mask • Edit mask on another layer to switch'
        else:name,opacity,blend=l['name'],l['opacity'],l.get('blend','Normal');hint='Double-click to paint its mask • upper layers stay above it'
        self.layer_name.set(name);self.layer_opacity.set(str(opacity));self.layer_blend.set(blend);self.layer_hint.set(hint)
    def open_layers(self):
        self.layer_tree.focus_set();self.layer_tree.see('active')
    def fill_mask(self):
        if not self.active_paint_ready():return
        self.finish_stroke()
        if self.job or self.paint_jobs or self.painting or self.unfinished_polygon():return
        selection=self.effective_selection()
        if selection is not None:
            self.fill_selected(False, selection=selection, solid=True);return
        def fill():
            doc=self.doc;before=doc.state();keys=doc.keys();replacement=doc_from_mask(Image.new('L',doc.image.size,255));doc.layer().paint=replacement.layer().paint;keys|=doc.keys();doc.composite(keys);doc.commit(before,keys,doc.image.width*doc.image.height*4)
        if self.high_res:
            def work():
                fill();self.doc.take_dirty();return self.doc.proxy(self.preview_size),None
            self.structure_busy=True;self.enqueue_paint(self.paint_executor.submit(work))
        else:fill();self.changed=True;self.schedule_preview()
        self.update_buttons()
    def layer_action(self,action):
        self.finish_stroke()
        if self.job or self.paint_jobs or self.painting or self.unfinished_polygon():return
        try:
            from ftt.materials.material_layers import MAX_LAYERS
            from copy import deepcopy
            mask=self.doc.image.getchannel('R');iid,l=self.selected_layer();old=self.brush
            if action=='fill':
                # A fill is a new material layer, preserving the current work.
                if old.edit_template is not None or mask.getbbox():self.layer_action('seal')
                if self.job or self.paint_jobs:return
                if self.brush.edit_template is not None or self.doc.image.getchannel('R').getbbox():return
                self.layer_tree.selection_set('active');self.fill_mask();return
            if action=='seal':
                if old.edit_template is None and not mask.getbbox():self.layer_tree.selection_set('active');return
                entry=old.stamp_entry
                if self.high_res:
                    from background_publish import run_job
                    brush=run_job(self,self.owner.studio.app,'Compositing material layers…',lambda control:old.next_pass(mask,entry,self.active_name))
                else:brush=old.next_pass(mask,entry,self.active_name)
                self.install_pass(brush,self.material_index,(old,self.doc,self.material_index));self.refresh_layers('active');return
            if iid=='base':return
            if iid=='active':
                if action=='edit':return
                if action=='rename':
                    name=self.layer_name.get().strip()[:120]
                    if not name:raise ValueError('Enter a layer name.')
                    self.active_name=name
                elif action in ('opacity','blend','properties'):
                    v=float(self.layer_opacity.get());mode=self.layer_blend.get()
                    if not 0<=v<=100 or mode not in BLEND_MODES:raise ValueError('Invalid layer properties.')
                    if action!='blend':old.active_opacity=v
                    if action!='opacity':old.blend_mode=mode
                else:self.status.set('Seal the active pass to manage it as a saved layer.');return
                self.saved_revision=-1;self.refresh_material_controls();self.rebind();self.refresh_layers('active');self.update_buttons();return
            # Commit any current mask at its original stack position before switching.
            i=int(iid)
            def seal_current():
                if old.edit_template is not None:return old.finish_edit(mask,self.active_name)
                if mask.getbbox():return old.next_pass(mask,old.stamp_entry,self.active_name)
                return old
            if self.high_res and (old.edit_template is not None or mask.getbbox()):
                from background_publish import run_job
                full=run_job(self,self.owner.studio.app,'Saving current layer mask…',lambda control:seal_current())
            else:full=seal_current()
            layers=list(full.layers);l=layers[i]
            if l.get('locked') and action not in ('lock','visibility','duplicate'):raise ValueError('Unlock this layer before changing it.')
            selected=i
            if action=='up' and i<len(layers)-1:layers[i],layers[i+1]=layers[i+1],layers[i];selected=i+1
            elif action=='down' and i>0:layers[i],layers[i-1]=layers[i-1],layers[i];selected=i-1
            elif action=='remove':layers.pop(i);selected=min(i,len(layers)-1)
            elif action=='duplicate':
                if len(layers)>=MAX_LAYERS:raise ValueError('Maximum 24 material layers.')
                duplicate=deepcopy(l);duplicate['name']=(l['name']+' copy')[:120];duplicate.pop('locked',None);layers.insert(i+1,duplicate);selected=i+1
            elif action=='visibility':layers[i]={**l,'visible':not l.get('visible',True)}
            elif action=='lock':layers[i]={**l,'locked':not l.get('locked',False)}
            elif action=='rename':
                name=self.layer_name.get().strip()[:120]
                if not name:raise ValueError('Enter a layer name.')
                layers[i]={**l,'name':name}
            elif action in ('opacity','blend','properties'):
                v=float(self.layer_opacity.get());mode=self.layer_blend.get()
                if not 0<=v<=100 or mode not in BLEND_MODES:raise ValueError('Invalid layer properties.')
                layers[i]={**l}
                if action!='blend':layers[i]['opacity']=v
                if action!='opacity':
                    if mode=='Normal':layers[i].pop('blend',None)
                    else:layers[i]['blend']=mode
            elif action=='edit':pass
            else:return
            data=full.document(layers)
            def rebuild():
                brush=Brush.restore(data)
                if action=='edit':return brush.begin_edit(i)
                brush.select(old.stamp_entry);brush.settings(old.channels,old.scale,old.rotation);brush.blend_mode=old.blend_mode;return brush
            if self.high_res:
                from background_publish import run_job
                brush=run_job(self,self.owner.studio.app,'Recompositing material layers…',lambda control:rebuild())
            else:brush=rebuild()
            doc=LayerDocument(Image.new('RGBA',brush.size,(0,0,0,255)))
            if action=='edit':
                doc=doc_from_mask(mask_image(l['mask'],brush.size));self.active_name=l['name'];key='editing:'+str(len(self.frozen));self.frozen[key]=l['stamp'];self.items.append(key);self.names.append(l['name']+' (saved brush)');self.material_choice.configure(values=self.names);self.material_index=len(self.items)-1;self.material_choice.current(self.material_index);self.tool.set('Paint');self.change_tool()
            self.brush=brush;self.binding.brush=brush;self.doc=doc;self.live_doc=doc.proxy(self.preview_size) if self.high_res else doc;self.previous_passes.clear();self.saved_revision=-1
            self.scale_var.set(str(brush.scale));self.rotation_var.set(str(brush.rotation));self.refresh_material_controls();self.rebind();self.refresh_layers('active' if action=='edit' or selected<0 else str(selected));self.update_buttons();self.status.set('Editing layer in place.' if action=='edit' else 'Layer stack changed. Apply to save.')
        except Exception as e:messagebox.showerror('Material Layers',str(e),parent=self)

    def transfer_settings(self,projection,e):return (0,0,0) if self.tool.get()=='Erase' else (255,255,255)
    def update_buttons(self):
        super().update_buttons()
        ready=not self.job and not self.paint_jobs and not self.painting
        for w in self.controls:w.state(['!disabled'] if ready else ['disabled'])
        for c,w in getattr(self,'channel_buttons',{}).items():w.state(['!disabled'] if ready and ROLES[c] in self.brush.stamp else ['disabled'])
        if self.reflection_scalars!=self.initial_reflection_scalars and not (self.brush.entry['maps'] or self.brush.committed_roles or self.live_doc.image.getchannel('R').getbbox()):self.apply_btn.state(['disabled'])
        if self.saved_revision!=-1 and not self.brush.committed_roles and (not self.brush.channels or not self.live_doc.image.getchannel('R').getbbox()):self.apply_btn.state(['disabled'])
        if ready and self.previous_passes and not self.doc.undo_stack and not self.live_doc.image.getchannel('R').getbbox():self.undo_btn.state(['!disabled'])
    def clear_pass(self):
        self.finish_stroke()
        if self.job or self.paint_jobs or self.unfinished_polygon():return
        selection=self.effective_selection()
        if selection is not None:
            self.fill_selected(True, selection=selection, solid=True);return
        def clear():
            doc=self.doc;before=doc.state();keys=doc.keys()
            if not keys:return False
            cost=sum(p.width*p.height*4 for l in doc.layers for p in l.paint.values())
            for l in doc.layers:l.paint.clear()
            doc.composite(keys);doc.commit(before,keys,cost);return True
        if self.high_res:
            def work():
                clear();self.doc.take_dirty();return self.doc.proxy(self.preview_size),None
            self.structure_busy=True;self.enqueue_paint(self.paint_executor.submit(work))
        elif clear():self.changed=True;self.schedule_preview()
        self.update_buttons()
    def choose_material(self,event=None):
        self.finish_stroke();i=self.material_choice.current()
        if i==self.material_index:return
        if i<0 or self.job or self.paint_jobs:
            self.material_choice.current(self.material_index);return
        try:
            if self.tool.get()=='Clone':self.clone_aligned=False;self.tool.set('Paint');self.change_tool()
            entry=self.brush_entry(i)
            if self.brush.edit_template is None and not self.doc.image.getchannel('R').getbbox():
                self.brush.select(entry);self.select_reflection_channels(self.brush,i);self.material_index=i;self.active_name=self.names[i];self.scale_var.set(str(self.brush.scale));self.rotation_var.set(str(self.brush.rotation));self.refresh_material_controls();self.rebind();self.refresh_layers('active');self.update_buttons();return
            # Switching seals only the current pass in memory. DDS is encoded once, at Apply.
            old=(self.brush,self.doc,self.material_index)
            if self.high_res:
                self.status.set('Preparing next material brush…')
                self.job=track_future(self,'Compositing material pass…',self.executor.submit(self.brush.next_pass,self.doc.image.getchannel('R'),entry,self.active_name));self.update_buttons()
                self.poll=self.after(40,lambda:self.finish_switch(i,old));return
            self.install_pass(self.brush.next_pass(self.doc.image.getchannel('R'),entry,self.active_name),i,old)
        except Exception as e:self.material_choice.current(self.material_index);messagebox.showerror('Material Brush',str(e),parent=self)
    def finish_switch(self,i,old):
        self.poll=None
        if not self.job:return
        if not self.job.done():self.poll=self.after(40,lambda:self.finish_switch(i,old));return
        job=self.job;self.job=None
        try:self.install_pass(job.result(),i,old)
        except Exception as e:self.material_choice.current(self.material_index);messagebox.showerror('Material Brush',str(e),parent=self);self.update_buttons()
    def install_pass(self,brush,i,old):
        self.previous_passes.append(old);self.previous_passes=self.previous_passes[-4:]
        # Large maps can consume hundreds of MiB per historical pass. Keep a
        # bounded undo window without discarding their flattened paint results.
        def retained_bytes():
            images={id(im):im for b,d,_ in self.previous_passes for im in (*b.base.values(),*b.stamp.values(),d.image,d.base)}
            return sum(im.width*im.height*4 for im in images.values())
        while self.previous_passes and retained_bytes()>256*1024*1024:self.previous_passes.pop(0)
        self.select_reflection_channels(brush,i);self.brush=brush;self.binding.brush=brush;self.material_index=i;self.active_name=self.names[i]
        self.doc=LayerDocument(Image.new('RGBA',brush.size,(0,0,0,255)));self.live_doc=self.doc.proxy(self.preview_size) if self.high_res else self.doc
        self.saved_revision=-1;self.scale_var.set(str(brush.scale));self.rotation_var.set(str(brush.rotation));self.refresh_material_controls();self.rebind();self.update_buttons()
        self.refresh_layers('active');self.status.set('Previous material retained. Paint with '+self.names[i]+'; Apply saves all passes.')
    def history_action(self,action):
        self.finish_stroke()
        if self.job or self.paint_jobs:return 'break'
        if action=='undo' and not self.doc.undo_stack and self.previous_passes and not self.doc.image.getchannel('R').getbbox():
            self.brush,self.doc,self.material_index=self.previous_passes.pop();self.binding.brush=self.brush
            if self.tool.get()=='Clone':self.clone_aligned=False;self.clone_source=None;self.tool.set('Paint');self.change_tool()
            self.live_doc=self.doc.proxy(self.preview_size) if self.high_res else self.doc
            self.saved_revision=-1 if self.brush.committed_roles or self.reflection_scalars!=self.initial_reflection_scalars else 0;self.active_name=self.names[self.material_index];self.refresh_layers('active')
            self.material_choice.current(self.material_index);self.scale_var.set(str(self.brush.scale));self.rotation_var.set(str(self.brush.rotation));self.refresh_material_controls();self.rebind();self.update_buttons()
            self.status.set('Returned to previous material pass. Undo its strokes or continue painting.');return 'break'
        return super().history_action(action)
    def update_settings(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        try:
            self.brush.settings([c for c,v in self.channel_vars.items() if v.get()],float(self.scale_var.get()),float(self.rotation_var.get()));
            if self.doc.image.getchannel('R').getbbox():self.saved_revision=-1
            self.rebind();self.update_buttons()
        except Exception as e:messagebox.showerror('Material Brush',str(e),parent=self)
    def rebind(self):
        self.refresh_brush_overlay()
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        self.live_texture.update(self.live_doc.image);self.binding.configure(self.texture_key,self.live_texture,self.mask_view.get());self.view.draw();self.schedule_preview()
    def uv_display_image(self):
        image=self.live_doc.image if self.mask_view.get() or not self.binding.live else self.binding.live['albedo'].image
        try:
            if hasattr(self,'reflection_view') and self.reflection_view.get()=='UV checker' and not self.mask_view.get():
                from ftt.materials.mesh_uv_diagnostics import checker
                image=checker(image.size).convert('RGBA')
            if hasattr(self,'overlap_var') and self.overlap_var.get():
                _,mask=self.uv_analysis();mask=mask.resize(image.size,Image.Resampling.NEAREST).point(lambda x:round(x*.65));image=Image.composite(Image.new('RGBA',image.size,(255,50,48,255)),image.convert('RGBA'),mask)
            if self.selection is not None:
                mask=self.selection.mask(image.size).point(lambda x:round(x*.35));image=Image.composite(Image.new('RGBA',image.size,(40,205,240,255)),image.convert('RGBA'),mask)
            if self.polygon is not None and self.polygon_drag is None:
                mask=self.polygon.mask(image.size).point(lambda x:round(112*(1-x/255)));image=Image.composite(Image.new('RGBA',image.size,(15,20,30,255)),image.convert('RGBA'),mask)
            return image
        except ValueError:return image
    def update_live_preview(self,image,box=None):
        super().update_live_preview(image,box);self.binding.update(image,box)
    def invalidate_polygon_preview(self):
        if self.polygon_overlay_job is not None:
            self.after_cancel(self.polygon_overlay_job);self.polygon_overlay_job=None
        if self.polygon_overlay_future is not None:
            self.polygon_overlay_future[1].cancel();self.polygon_overlay_future=None
        self.polygon_overlay_key=None;self.polygon_photo=None
    def invalidate_projection(self):
        super().invalidate_projection()
        self.selection_photo=None;self.selection_photo_key=None
        self.invalidate_polygon_preview();self.queue_polygon_preview()
    def projection_ready(self):
        if self.selected_faces:self.view.draw()
    def release_nav(self,e=None):
        result=super().release_nav(e);self.queue_polygon_preview();return result
    def queue_polygon_preview(self):
        if self.polygon is not None and self.polygon_overlay_job is None and self.polygon_overlay_future is None and self.winfo_exists():
            _,key=self.projection_camera()
            if self.polygon_overlay_key!=(key,self.polygon):self.polygon_overlay_job=self.after(140,self.start_polygon_preview)
    def start_polygon_preview(self):
        self.polygon_overlay_job=None
        if self.polygon is None or not self.canvas.winfo_ismapped():return
        if self.drag or self.painting:
            self.queue_polygon_preview();return
        from dataclasses import replace
        from ftt.characters.face_paint import Projection
        cam,key=self.projection_camera();selection=self.polygon
        # Reuse the normal warm projection when possible. A stale camera's
        # result is never displayed or used as the current paint selection.
        projection=self.projection if self.projection_key==key else None
        warm=self.projection_future[1] if self.projection_future is not None and self.projection_future[0]==key else None
        if projection is None and warm is not None and not warm.done():
            self.queue_polygon_preview();return
        if projection is None and warm is not None and warm.done() and not warm.cancelled():
            try:projection=warm.result()
            except Exception:pass
        mesh,camera,ids=self.mesh,replace(cam),self.face_ids
        def work():return projected_protection(projection if projection is not None else Projection(mesh,camera,ids),selection)
        self.polygon_overlay_future=((key,selection),self.executor.submit(work));self.polygon_overlay_job=self.after(40,self.finish_polygon_preview)
    def finish_polygon_preview(self):
        self.polygon_overlay_job=None
        if self.polygon_overlay_future is None:return
        token,future=self.polygon_overlay_future
        if not future.done():self.polygon_overlay_job=self.after(40,self.finish_polygon_preview);return
        self.polygon_overlay_future=None
        _,key=self.projection_camera()
        if token!=(key,self.polygon):self.queue_polygon_preview();return
        try:self.polygon_photo=ImageTk.PhotoImage(future.result(),master=self.canvas)
        except Exception:return
        self.polygon_overlay_key=token;self.view.draw()
    def paint_overlays(self):
        label='Material mask' if self.mask_view.get() else (self.reflection_view.get() if hasattr(self,'reflection_view') else 'Material Preview')+' • '+self.names[self.material_index]
        if not self.view.renderer:label='OpenGL unavailable • use UV mask view'
        elif getattr(self.mesh,'asset_pbr_error',None):label='Material shader unavailable • use Show Mask'
        if self.selected_faces:
            # Use the cached frontmost screen ownership, never show occluded faces.
            cam,key=self.projection_camera();p=self.projection
            if p is not None and self.projection_key==key:
                token=(key,frozenset(self.selected_faces))
                if token!=self.selection_photo_key or self.selection_photo is None:
                    selected=np.isin(p.owner,list(self.selected_faces));rgba=np.zeros((p.h,p.w,4),dtype=np.uint8);rgba[selected]=(30,200,240,75)
                    self.selection_photo=ImageTk.PhotoImage(Image.fromarray(rgba),master=self.canvas);self.selection_photo_key=token
                self.canvas.create_image(0,0,anchor='nw',image=self.selection_photo,tags='face_selection_overlay')
        if self.polygon is not None:
            _,key=self.projection_camera()
            if self.polygon_overlay_key==(key,self.polygon) and self.polygon_photo is not None:
                self.canvas.create_image(0,0,anchor='nw',image=self.polygon_photo,tags='polygon_mesh_overlay')
            else:self.queue_polygon_preview()
            self.canvas.create_text(8,49,anchor='nw',text=('Combined work area' if self.area_operations else 'Polygon active')+' • '+self.polygon_mode.get(),fill='#f4b85b' if self.polygon.inverted else '#65e5b5',tags='polygon_mesh_status')
        if hasattr(self,'point_enabled') and self.point_enabled.get() and self.view.renderer:
            pos,_=self.point_position();x,y,_=self.view.camera.project(*pos)
            if 0<=x<=self.canvas.winfo_width() and 0<=y<=self.canvas.winfo_height():
                self.canvas.create_oval(x-6,y-6,x+6,y+6,outline='#ffe0a0',width=2,tags='point_light');self.canvas.create_text(x+10,y,anchor='w',text='Light',fill='#ffe0a0',tags='point_light')
        self.canvas.create_text(8,30,anchor='nw',text=label,fill='#80c6df')
    def repair_saved_edges(self):
        self.finish_stroke()
        if self.job or self.paint_jobs or self.painting or self.unfinished_polygon():return
        if not (self.brush.layers or self.doc.image.getchannel('R').getbbox()):
            self.status.set('There are no editable material paint layers to repair.');return
        if not messagebox.askyesno('Repair painted edges','Rebuild this texture from its saved material layers and fill unused UV gutters? Painted and unpainted faces keep their existing coverage. Other models using the same texture may use these gutters. The project edit can be undone.',parent=self):return
        self.edge_repair_requested=True;self.saved_revision=-1;self.apply()
    def apply(self):
        if self.reflection_update_job is not None:
            self.after_cancel(self.reflection_update_job);self.update_reflection_scalars()
        self.apply_edge_radius=4 if self.edge_repair_requested or self.auto_edge_padding.get() else 0
        return super().apply()
    def encode_project_paint(self):
        old=self.brush;mask=self.doc.image.getchannel('R');saved=self.saved_material_entry
        if old.edit_template is not None:old=old.finish_edit(mask,self.active_name);mask=Image.new('L',old.size)
        metadata_change=old.work_areas!=saved.get('paint_layers',{}).get('work_areas',{})
        layer_change=bool(mask.getbbox()) or old.layers!=saved.get('paint_layers',{}).get('layers',[])
        if getattr(self,'apply_edge_radius',0) and (layer_change or getattr(self,'edge_repair_requested',False)):
            from ftt.materials.mesh_uv_diagnostics import padded_material_passes
            occupied=self.face_groups.selection(self.face_groups.ids).mask(old.size)
            old,mask,_=padded_material_passes(old,mask,occupied,self.apply_edge_radius)
        if not metadata_change and (saved.get('maps') or 'albedo' in saved) and not mask.getbbox() and old.layers==saved.get('paint_layers',{}).get('layers',[]):
            entry=saved # Scalar-only/no-op change: retain exact baked DDS bytes.
        elif metadata_change and (saved.get('maps') or 'albedo' in saved) and not mask.getbbox() and not layer_change:
            entry={**saved,'paint_layers':old.document(old.layers)}
        else:entry=old.bake(mask,self.active_name)
        if entry['maps']:entry=rt.apply_scalars(entry,self.reflection_scalars)
        restored=Brush.restore(entry['paint_layers']) if 'paint_layers' in entry else Brush(entry,old.source,old.legacy_normal)
        restored.select(old.stamp_entry);restored.settings(old.channels,old.scale,old.rotation);restored.blend_mode=old.blend_mode
        return entry,restored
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
            entry,restored=job.result();self.apply_result(entry)
            self.brush=restored;self.binding.brush=self.brush;self.initial_reflection_scalars=dict(self.reflection_scalars);self.saved_material_entry=entry
            self.doc=LayerDocument(Image.new('RGBA',self.brush.size,(0,0,0,255)));self.live_doc=self.doc.proxy(self.preview_size) if self.high_res else self.doc
            self.previous_passes.clear();self.saved_revision=self.doc.revision;self.refresh_material_controls();self.refresh_layers('active');self.rebind();self.schedule_preview();self.status.set('Rebaked saved material layers and UV edge padding.' if self.edge_repair_requested else 'Baked textures and editable material layers saved to project.');self.edge_repair_requested=False
            if self.complete_surface_switch():return
        except Exception as e:self.pending_surface=None;self.pending_surface_hit=None;self.status.set('Apply failed: '+str(e));messagebox.showerror('Material Brush',str(e),parent=self)
        self.update_buttons()
    def destroyed(self,event):
        if event.widget is self and self.reflection_update_job is not None:
            try:self.after_cancel(self.reflection_update_job)
            except tk.TclError:pass
            self.reflection_update_job=None
        if event.widget is self and hasattr(self,'view'):
            self.invalidate_polygon_preview();self.binding.forget(self.view.renderer)
        super().destroyed(event)
