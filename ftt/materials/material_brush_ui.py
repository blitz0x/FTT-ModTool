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
from ftt.materials.material_brush import Brush, Preview, CHANNELS, ROLES, BLEND_MODES
from ftt.materials.material_layers import mask_image, doc_from_mask
from pbr_library import Library
from processing import track_future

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
        if not items:raise ValueError('Material library is empty. Create or import materials in PBR Material Studio first.')
        self.items=sorted(items,key=lambda k:(k.startswith('saved:'),items[k].casefold(),k));self.names=[items[k] for k in self.items]
        if history and max(history['size'])>1024:
            from background_publish import run_job
            self.brush=run_job(owner,owner.studio.app,'Restoring material layers…',lambda control:Brush.restore(history))
        else:self.brush=Brush.restore(history) if history else Brush(entry,source,legacy_normal)
        self.brush.select(self.brush_entry(0));self.binding=Preview(mesh,key,self.brush)
        buf=io.BytesIO();Image.new('RGBA',self.brush.size,(0,0,0,255)).save(buf,'PNG')
        self.face_groups=FaceGroups(mesh,face_ids);self.selected_faces=set();self.selection=None;self.pattern=None;self.pattern_name="Solid";self.custom_pattern=None;self.selection_photo=None;self.pattern_window=None;
        self.material_index=0;self.previous_passes=[];self.thumb=None;self.controls=[];self.settings_job=None;self.layer_window=None;self.active_name=self.names[0]
        super().__init__(owner,mesh,resource,buf.getvalue(),face_ids,key,apply,executor,asset_mode=True,material_mode=True)
        self.apply_btn.configure(text='Apply material paint');self.opacity.set(100)
        self.binding.configure(self.texture_key,self.live_texture);self.view.draw()
        self.status.set('Choose a material and paint. Apply saves editable layers; only baked target maps are published.')
    def surface_state(self):
        state=super().surface_state();state.update(stamp=self.brush.stamp_entry,material_key=self.items[self.material_index],material_name=self.active_name,channels=self.brush.channels,scale=self.brush.scale,rotation=self.brush.rotation,active_opacity=self.brush.active_opacity,blend_mode=self.brush.blend_mode,pattern=self.pattern,pattern_name=self.pattern_name,custom_pattern=self.custom_pattern,mask_view=self.mask_view.get(),clip=self.clip_selection.get());return state
    def restore_surface_state(self,state):
        super().restore_surface_state(state);key=state['material_key']
        # A saved brush belongs to its original layer stack, not the same index on another surface.
        if key.startswith('saved:') or key not in self.items:
            key='transfer:'+str(len(self.items));self.frozen[key]=state['stamp'];self.items.append(key);self.names.append(state['material_name']);self.material_choice.configure(values=self.names)
        self.material_index=self.items.index(key);self.material_choice.current(self.material_index);self.active_name=state['material_name'];self.brush.select(state['stamp']);self.brush.settings(state['channels'],state['scale'],state['rotation']);self.brush.active_opacity=state['active_opacity'];self.brush.blend_mode=state.get('blend_mode','Normal');self.scale_var.set(str(state['scale']));self.rotation_var.set(str(state['rotation']));self.refresh_material_controls();self.pattern=state['pattern'];self.pattern_name=state['pattern_name'];self.custom_pattern=state['custom_pattern'];self.pattern_btn.configure(text='Brush pattern: '+self.pattern_name);self.mask_view.set(state['mask_view']);self.clip_selection.set(state['clip']);self.rebind();self.update_buttons()
    def brush_entry(self,i):
        k=self.items[i];return self.frozen[k] if k in self.frozen else self.library.get(k)[1]
    def build_layers(self,parent):
        row=ttk.Frame(parent);row.pack(fill='x',pady=4);ttk.Label(row,text='Material Brush',style='Section.TLabel').pack(side='left')
        self.thumb_label=ttk.Label(row);self.thumb_label.pack(side='left',padx=6)
        self.material_choice=ttk.Combobox(row,values=self.names,state='readonly',width=25);self.material_choice.current(0);self.material_choice.pack(side='left',padx=4);self.material_choice.bind('<<ComboboxSelected>>',self.choose_material);self.controls.append(self.material_choice)
        self.scale_var=tk.StringVar(self,value='1.0');self.rotation_var=tk.StringVar(self,value='0');self.channel_vars={}
        for label,var in [('UV Scale',self.scale_var),('UV Rotation °',self.rotation_var)]:
            ttk.Label(row,text=label).pack(side='left',padx=(8,2));w=ttk.Entry(row,textvariable=var,width=6);w.pack(side='left');w.bind('<Return>',lambda e:self.update_settings());self.controls.append(w)
        btn=ttk.Button(row,text='Update brush',command=self.update_settings);btn.pack(side='left',padx=5);self.controls.append(btn)
        btn=ttk.Button(row,text='Clear pass',command=self.clear_pass);btn.pack(side='left',padx=4);self.controls.append(btn)
        self.layer_btn=ttk.Button(row,text='Material layers…',command=self.open_layers);self.layer_btn.pack(side='left',padx=4);self.controls.append(self.layer_btn)
        self.mask_view=tk.BooleanVar(self,value=False);w=ttk.Checkbutton(row,text='Show Mask',variable=self.mask_view,command=self.rebind);w.pack(side='right');self.controls.append(w)
        channels=ttk.Frame(parent);channels.pack(fill='x',pady=2);ttk.Label(channels,text='Paint channels:').pack(side='left')
        self.channel_buttons={}
        for c in CHANNELS:
            var=tk.BooleanVar(self,value=c in self.brush.channels);self.channel_vars[c]=var;w=ttk.Checkbutton(channels,text=c,variable=var,command=self.update_settings);w.pack(side='left',padx=4);self.channel_buttons[c]=w
        ttk.Label(parent,text='Switch materials anytime. Previous passes stay in the preview. Erase / Clear affect the active pass only.',style='Hint.TLabel').pack(anchor='w',pady=(0,4))
        blendrow=ttk.Frame(parent);blendrow.pack(fill='x',pady=2)
        ttk.Label(blendrow,text='Base Color blend:').pack(side='left');self.blend_var=tk.StringVar(self,value=self.brush.blend_mode)
        w=ttk.Combobox(blendrow,textvariable=self.blend_var,values=BLEND_MODES,state='readonly',width=12);w.pack(side='left',padx=4);w.bind('<<ComboboxSelected>>',self.change_blend);self.controls.append(w)
        w=ttk.Button(blendrow,text='Weathering mask…',command=self.open_weathering);w.pack(side='left',padx=6);self.controls.append(w)
        ttk.Label(blendrow,text='Other channels use standard blending.',style='Hint.TLabel').pack(side='left')
        self.build_paint_tools(parent)
        self.refresh_material_controls()
    def build_paint_tools(self,parent):
        row=ttk.Frame(parent);row.pack(fill='x',pady=(0,4))
        self.selection_text=tk.StringVar(self,value='No faces selected');self.clip_selection=tk.BooleanVar(self,value=True)
        for text,tool in [('Select face','Select Face'),('Select island','Select Island')]:
            w=ttk.Button(row,text=text,command=lambda t=tool:self.set_select_tool(t));w.pack(side='left',padx=2);self.controls.append(w)
        self.selection_label=ttk.Label(row,textvariable=self.selection_text);self.selection_label.pack(side='left',padx=5)
        for text,action in [('Fill',lambda:self.fill_selected(False)),('Erase',lambda:self.fill_selected(True)),('Clear selection',self.clear_selection)]:
            w=ttk.Button(row,text=text,command=action);w.pack(side='left',padx=2);self.controls.append(w)
        w=ttk.Checkbutton(row,text='Restrict strokes',variable=self.clip_selection);w.pack(side='left',padx=5);self.controls.append(w)
        self.pattern_btn=ttk.Button(row,text='Brush pattern: Solid',command=self.open_pattern);self.pattern_btn.pack(side='right');self.controls.append(self.pattern_btn)
        ttk.Label(parent,text='Select faces in 3D; Shift adds, Ctrl removes. Fill/Erase uses brush opacity and pattern. UV overlap shares paint.',style='Hint.TLabel').pack(anchor='w')
    def set_select_tool(self,tool):
        self.tool.set(tool);self.change_tool();self.status.set('Click the visible mesh to select. Shift adds; Ctrl removes.')
    def change_tool(self):
        super().change_tool()
        if self.tool.get() in ('Select Face','Select Island'):
            self.canvas.configure(cursor='crosshair');self.status.set('Click a visible face. Shift adds; Ctrl removes. Use Fill or Erase selected.')
    def press(self,e):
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
        if self.tool.get() in ('Select Face','Select Island'):
            self.status.set('Select faces in the 3D viewport; switch to Paint or Erase to use the UV view.');return 'break'
        return super().uv_press(e)
    def refresh_selection(self):
        self.selection=self.face_groups.selection(self.selected_faces) if self.selected_faces else None
        self.selection_text.set(f'{len(self.selected_faces):,} faces selected' if self.selected_faces else 'No faces selected')
        self.view.draw();self.schedule_preview()
    def clear_selection(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        self.selected_faces.clear();self.refresh_selection()
    def filter_projection(self,projection):
        selection=self.selection if self.clip_selection.get() else None
        return MaskedProjection(projection,selection,self.pattern) if selection is not None or self.pattern is not None else projection
    def fill_selected(self,erase=False):
        self.finish_stroke()
        if self.job or self.paint_jobs or not self.selection:
            self.status.set('Select one or more faces first.');return
        selection=self.selection.copy();pattern=self.pattern;color=(0,0,0) if erase else (255,255,255);opacity=self.opacity.get()/100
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
                self.pattern=p;self.pattern_name=name.get();self.pattern_btn.configure(text='Brush pattern: '+self.pattern_name);d.destroy()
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
        if self.job or self.paint_jobs or self.painting:return False
        selection=self.selection.copy() if self.selection is not None and self.clip_selection.get() else None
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
    def refresh_layers(self):
        if not hasattr(self,'layer_tree') or not self.layer_tree.winfo_exists():return
        t=self.layer_tree;sel=t.selection();t.delete(*t.get_children())
        for i,l in enumerate(self.brush.layers):t.insert('','end',iid=str(i),values=(l['name'],str(l['opacity'])+'%',l.get('blend','Normal')))
        if sel and t.exists(sel[0]):t.selection_set(sel[0])
    def open_layers(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        if self.layer_window is not None and self.layer_window.winfo_exists():self.layer_window.lift();return
        d=tk.Toplevel(self);self.layer_window=d;d.title('Material Layers');d.geometry('650x420');d.transient(self)
        f=ttk.Frame(d,padding=10);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Bottom to top. The active brush paints above these layers.',wraplength=480).pack(anchor='w')
        t=ttk.Treeview(f,columns=('name','opacity','blend'),show='headings',selectmode='browse');self.layer_tree=t;t.heading('name',text='Material');t.heading('opacity',text='Opacity');t.column('opacity',width=80);t.heading('blend',text='Blend');t.column('blend',width=100);t.pack(fill='both',expand=True,pady=5)
        row=ttk.Frame(f);row.pack(fill='x')
        for title,action in [('Seal pass','seal'),('Move up','up'),('Move down','down'),('Remove','remove'),('Edit top mask','edit')]:ttk.Button(row,text=title,command=lambda a=action:self.layer_action(a)).pack(side='left',padx=2)
        row=ttk.Frame(f);row.pack(fill='x',pady=5);self.layer_opacity=tk.StringVar(d,value='100');ttk.Label(row,text='Opacity %').pack(side='left');ttk.Entry(row,textvariable=self.layer_opacity,width=6).pack(side='left');ttk.Button(row,text='Set opacity',command=lambda:self.layer_action('opacity')).pack(side='left',padx=4);ttk.Button(row,text='Fill active mask',command=self.fill_mask).pack(side='right')
        row=ttk.Frame(f);row.pack(fill='x',pady=4);self.layer_blend=tk.StringVar(d,value='Normal');ttk.Label(row,text='Base Color blend').pack(side='left');ttk.Combobox(row,textvariable=self.layer_blend,values=BLEND_MODES,state='readonly',width=12).pack(side='left',padx=4);ttk.Button(row,text='Set blend',command=lambda:self.layer_action('blend')).pack(side='left')
        ttk.Label(f,text='Seal the current pass before editing the stack. To edit a lower mask, move it to the top first. Apply saves the layer document and baked maps.',wraplength=480).pack(anchor='w')
        self.refresh_layers()
    def fill_mask(self):
        self.finish_stroke()
        if self.job or self.paint_jobs or self.painting:return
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
        if self.job or self.paint_jobs or self.painting:return
        try:
            mask=self.doc.image.getchannel('R')
            if action=='seal':
                if not mask.getbbox():return
                old=(self.brush,self.doc,self.material_index)
                if self.high_res:
                    self.job=track_future(self,'Compositing material pass…',self.executor.submit(self.brush.next_pass,mask,self.brush.stamp_entry,self.active_name));self.update_buttons();self.poll=self.after(40,lambda:self.finish_switch(self.material_index,old));return
                self.install_pass(self.brush.next_pass(mask,self.brush.stamp_entry,self.active_name),self.material_index,old);self.refresh_layers();return
            if mask.getbbox():raise ValueError('Seal the active pass before editing saved layers.')
            sel=self.layer_tree.selection()
            if not sel:return
            i=int(sel[0]);layers=list(self.brush.layers);l=layers[i];active=self.brush.stamp_entry
            if action=='up' and i<len(layers)-1:layers[i],layers[i+1]=layers[i+1],layers[i]
            elif action=='down' and i>0:layers[i],layers[i-1]=layers[i-1],layers[i]
            elif action=='remove':layers.pop(i)
            elif action=='opacity':
                v=float(self.layer_opacity.get())
                if not 0<=v<=100:raise ValueError('Opacity must be 0–100.')
                layers[i]={**l,'opacity':v}
            elif action=='blend':
                mode=self.layer_blend.get()
                if mode not in BLEND_MODES:raise ValueError('Invalid blend mode.')
                layers[i]={**l,'blend':mode}
                if mode=='Normal':layers[i].pop('blend',None)
            elif action=='edit':
                if i!=len(layers)-1:raise ValueError('Move the layer to the top before editing its mask.')
                layers.pop();active=l['stamp']
            else:return
            data=self.brush.document(layers)
            if self.high_res:
                from background_publish import run_job
                brush=run_job(self,self.owner.studio.app,'Recompositing material layers…',lambda control:Brush.restore(data))
            else:brush=Brush.restore(data)
            brush.select(active)
            doc=LayerDocument(Image.new('RGBA',brush.size,(0,0,0,255)))
            if action=='edit':
                brush.settings(l['channels'],l['scale'],l['rotation']);brush.active_opacity=l['opacity'];brush.blend_mode=l.get('blend','Normal');doc=doc_from_mask(mask_image(l['mask'],brush.size));self.active_name=l['name']
                k='editing:'+str(len(self.frozen));self.frozen[k]=active;self.items.append(k);self.names.append(l['name']+' (saved brush)');self.material_choice.configure(values=self.names);self.material_index=len(self.items)-1;self.material_choice.current(self.material_index)
            self.brush=brush;self.binding.brush=brush;self.doc=doc;self.live_doc=doc.proxy(self.preview_size) if self.high_res else doc;self.previous_passes.clear();self.saved_revision=-1
            self.scale_var.set(str(brush.scale));self.rotation_var.set(str(brush.rotation));self.refresh_material_controls();self.rebind();self.refresh_layers();self.update_buttons();self.status.set('Layer stack changed. Apply to save.')
        except Exception as e:messagebox.showerror('Material Layers',str(e),parent=self)

    def transfer_settings(self,projection,e):return (0,0,0) if self.tool.get()=='Erase' else (255,255,255)
    def update_buttons(self):
        super().update_buttons()
        ready=not self.job and not self.paint_jobs and not self.painting
        for w in self.controls:w.state(['!disabled'] if ready else ['disabled'])
        for c,w in getattr(self,'channel_buttons',{}).items():w.state(['!disabled'] if ready and ROLES[c] in self.brush.stamp else ['disabled'])
        if self.saved_revision!=-1 and not self.brush.committed_roles and (not self.brush.channels or not self.live_doc.image.getchannel('R').getbbox()):self.apply_btn.state(['disabled'])
        if ready and self.previous_passes and not self.doc.undo_stack and not self.live_doc.image.getchannel('R').getbbox():self.undo_btn.state(['!disabled'])
    def clear_pass(self):
        self.finish_stroke()
        if self.job or self.paint_jobs:return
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
            entry=self.brush_entry(i)
            if not self.doc.image.getchannel('R').getbbox():
                self.brush.select(entry);self.material_index=i;self.active_name=self.names[i];self.scale_var.set(str(self.brush.scale));self.rotation_var.set(str(self.brush.rotation));self.refresh_material_controls();self.rebind();self.update_buttons();return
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
        self.brush=brush;self.binding.brush=brush;self.material_index=i;self.active_name=self.names[i]
        self.doc=LayerDocument(Image.new('RGBA',brush.size,(0,0,0,255)));self.live_doc=self.doc.proxy(self.preview_size) if self.high_res else self.doc
        self.saved_revision=-1;self.scale_var.set(str(brush.scale));self.rotation_var.set(str(brush.rotation));self.refresh_material_controls();self.rebind();self.update_buttons()
        self.refresh_layers();self.status.set('Previous material retained. Paint with '+self.names[i]+'; Apply saves all passes.')
    def history_action(self,action):
        self.finish_stroke()
        if self.job or self.paint_jobs:return 'break'
        if action=='undo' and not self.doc.undo_stack and self.previous_passes and not self.doc.image.getchannel('R').getbbox():
            self.brush,self.doc,self.material_index=self.previous_passes.pop();self.binding.brush=self.brush
            self.live_doc=self.doc.proxy(self.preview_size) if self.high_res else self.doc
            self.saved_revision=-1 if self.brush.committed_roles else 0;self.active_name=self.names[self.material_index];self.refresh_layers()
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
        self.finish_stroke()
        if self.job or self.paint_jobs:return
        self.live_texture.update(self.live_doc.image);self.binding.configure(self.texture_key,self.live_texture,self.mask_view.get());self.view.draw();self.schedule_preview()
    def uv_display_image(self):
        image=self.live_doc.image if self.mask_view.get() or not self.binding.live else self.binding.live['albedo'].image
        if self.selection is None:return image
        try:mask=self.selection.mask(image.size).point(lambda x:round(x*.35));return Image.composite(Image.new('RGBA',image.size,(40,205,240,255)),image.convert('RGBA'),mask)
        except ValueError:return image
    def update_live_preview(self,image,box=None):
        super().update_live_preview(image,box);self.binding.update(image,box)
    def paint_overlays(self):
        label='Material mask' if self.mask_view.get() else 'Material Preview • '+self.names[self.material_index]
        if not self.view.renderer:label='OpenGL unavailable • use UV mask view'
        elif getattr(self.mesh,'asset_pbr_error',None):label='Material shader unavailable • use Show Mask'
        if self.selected_faces:
            # Use the cached frontmost screen ownership, never show occluded faces.
            cam,key=self.projection_camera();p=self.projection
            if p is not None and self.projection_key==key:
                selected=np.isin(p.owner,list(self.selected_faces));rgba=np.zeros((p.h,p.w,4),dtype=np.uint8);rgba[selected]=(30,200,240,75)
                self.selection_photo=ImageTk.PhotoImage(Image.fromarray(rgba),master=self.canvas);self.canvas.create_image(0,0,anchor='nw',image=self.selection_photo)
        self.canvas.create_text(8,30,anchor='nw',text=label,fill='#80c6df')
    def encode_project_paint(self):
        old=self.brush;entry=old.bake(self.doc.image.getchannel('R'),self.active_name)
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
            self.brush=restored;self.binding.brush=self.brush
            self.doc=LayerDocument(Image.new('RGBA',self.brush.size,(0,0,0,255)));self.live_doc=self.doc.proxy(self.preview_size) if self.high_res else self.doc
            self.previous_passes.clear();self.saved_revision=self.doc.revision;self.refresh_material_controls();self.refresh_layers();self.rebind();self.schedule_preview();self.status.set('Baked textures and editable material layers saved to project.')
            if self.complete_surface_switch():return
        except Exception as e:self.pending_surface=None;self.pending_surface_hit=None;self.status.set('Apply failed: '+str(e));messagebox.showerror('Material Brush',str(e),parent=self)
        self.update_buttons()
    def destroyed(self,event):
        if event.widget is self and hasattr(self,'view'):self.binding.forget(self.view.renderer)
        super().destroyed(event)
