"""Shape sliders, reusable presets and anatomical region calibration."""
from window_policy import EditorWindow, hold_owner
import json
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog
from dark_dialogs import messagebox
from pathlib import Path
from ftt.characters.body_studio import (SLIDERS, FACE_SLIDERS, FACE_GROUPS, SLIDER_LABELS, ALL_SLIDERS, SHAPE_LIMIT, export_obj,
                         shape_settings, validated_regions, validated_masks, preset, read_preset,
                         shape_frames, is_body, piece_vertices)

class BodyStudio(ttk.Frame):
    def __init__(self,parent,workshop):
        super().__init__(parent);self.workshop=workshop;self.pending=None;self.sculpt_visible=False;self.vars={};self.labels={};self.bind('<Destroy>',self.destroyed,add='+')
        f=ttk.Frame(self,padding=5);f.pack(fill='both',expand=True)
        self.heading=ttk.Label(f,text='Body proportions',style='Section.TLabel');self.heading.pack(anchor='w')
        ttk.Label(f,text='Drag sliders to change shape. 0 = original; beyond ±100 is extreme.',style='Hint.TLabel',wraplength=300).pack(fill='x',pady=(0,3))
        footer=ttk.Frame(f);footer.pack(side='bottom',fill='x')
        row=ttk.Frame(footer);row.pack(fill='x',pady=2)
        presets=ttk.Menubutton(row,text='Presets',width=7);menu=tk.Menu(presets,tearoff=False,bg='#222832',fg='#dce4ed',activebackground='#385b74',activeforeground='#ffffff');menu.add_command(label='Load preset…',command=self.load_preset);menu.add_command(label='Save preset…',command=self.save_preset);presets.configure(menu=menu);presets.pack(side='left',fill='x',expand=True)
        ttk.Button(row,text='Reset section',width=10,command=self.reset).pack(side='left',fill='x',expand=True,padx=3);ttk.Button(row,text='Export OBJ…',width=10,command=self.export).pack(side='left',fill='x',expand=True)
        tools=ttk.Frame(f);tools.pack(fill='x',pady=3)
        ttk.Button(tools,text='Slider regions & masks…',command=self.edit_regions).pack(side='left',fill='x',expand=True)
        self.show_weights=tk.BooleanVar(self,value=False);ttk.Checkbutton(tools,text='Show influence',variable=self.show_weights,command=self.refresh_overlay).pack(side='left',padx=(4,0))
        self.target=tk.StringVar(self,value='Waist');self.region_hint=tk.StringVar(self);ttk.Label(f,textvariable=self.region_hint,style='Hint.TLabel',wraplength=300).pack(fill='x',pady=(0,3))
        self.sculpt_toggle=ttk.Button(f,text='Sculpt brushes…',command=self.toggle_sculpt);
        if not getattr(workshop,'shared_body',None):self.sculpt_toggle.pack(fill='x',pady=2)
        from sculpt_ui import SculptPanel
        self.sculpt=SculptPanel(f,workshop)
        ttk.Style(self).layout('ShapeContent.TNotebook.Tab',[]);tabs=self.tabs=ttk.Notebook(f,style='ShapeContent.TNotebook');tabs.pack(fill='both',expand=True)
        for name,sliders in ([('Body',SLIDERS)] if getattr(workshop,'shared_body',None) else [('Body',SLIDERS),('Face',FACE_SLIDERS)]):
            outer=ttk.Frame(tabs,padding=4);tabs.add(outer,text=name);canvas=tk.Canvas(outer,bg='#171b22',highlightthickness=0,width=240,height=120);scroll=ttk.Scrollbar(outer,orient='vertical',command=canvas.yview);canvas.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True);tab=ttk.Frame(canvas);window=canvas.create_window((0,0),window=tab,anchor='nw');tab.bind('<Configure>',lambda e,c=canvas:c.configure(scrollregion=c.bbox('all')));canvas.bind('<Configure>',lambda e,c=canvas,w=window:c.itemconfigure(w,width=e.width))
            def wheel(e,c=canvas):
                c.yview_scroll(-1 if getattr(e,'num',0)==4 or getattr(e,'delta',0)>0 else 1,'units');return 'break'
            headings={next(iter(group)):title for title,group in FACE_GROUPS.items()} if name=='Face' else {}
            for key in sliders:
                if key in headings:ttk.Label(tab,text=headings[key],style='Section.TLabel').pack(anchor='w',pady=(8,2))
                v=tk.DoubleVar(self,value=workshop.character.shape_values.get(key,0));self.vars[key]=v
                row=ttk.Frame(tab);row.pack(fill='x',pady=(5,0));name_label=ttk.Label(row,text=SLIDER_LABELS.get(key,key));name_label.pack(side='left');label=ttk.Label(row,text=f'{v.get():+.0f}');label.pack(side='right');self.labels[key]=label
                scale=ttk.Scale(tab,from_=-SHAPE_LIMIT,to=SHAPE_LIMIT,variable=v,command=lambda val,k=key:self.changed(k,val));scale.pack(fill='x');scale.bind('<ButtonPress-1>',lambda e,k=key:self.select_region(k),add='+');scale.bind('<FocusIn>',lambda e,k=key:self.select_region(k),add='+');name_label.bind('<Button-1>',lambda e,k=key:self.select_region(k))
                for widget in (row,name_label,label,scale):
                    for event in ('<MouseWheel>','<Button-4>','<Button-5>'):widget.bind(event,wheel)
            for widget in (canvas,tab):
                for event in ('<MouseWheel>','<Button-4>','<Button-5>'):widget.bind(event,wheel)
        self.update_hint()
    def set_section(self,face):
        self.tabs.select(int(face));self.heading.configure(text='Facial features' if face else 'Body proportions')
        if (self.target.get() in FACE_SLIDERS)!=face:self.target.set('Cheek width' if face else 'Waist')
        self.sculpt.scope.set('Face' if face else 'Body');self.update_hint()
    def toggle_sculpt(self):
        self.sculpt_visible=not self.sculpt_visible
        if self.sculpt_visible:
            self.sculpt.scope.set('Face' if self.tabs.index(self.tabs.select())==1 else 'Body');self.tabs.pack_forget();self.sculpt.pack(fill='both',expand=True);self.sculpt_toggle.configure(text='Back to shape sliders');self.sculpt.tool.set('Grab');self.sculpt.mode()
        else:
            self.sculpt.pack_forget();self.tabs.pack(fill='both',expand=True);self.sculpt_toggle.configure(text='Sculpt brushes…');self.sculpt.tool.set('Orbit');self.workshop.refresh_models()
    def select_region(self,key):
        self.target.set(key);self.update_hint();self.refresh_overlay()
    def update_hint(self):
        regions,masks=shape_settings(self.workshop.character);key=self.target.get();c,w=regions.get(key,ALL_SLIDERS[key]);self.region_hint.set(f'{SLIDER_LABELS.get(key,key)}: {c*100:.1f}% ±{w*100:.1f}% · {len(masks)} masks')
    def overlay(self):
        if not self.show_weights.get() or not self.workshop.shape_active():return []
        if bool(self.workshop.head_only.get())!=(self.target.get() in FACE_SLIDERS):return []
        from ftt.characters.character_preview import resolved_pieces
        c=self.workshop.character;pieces=resolved_pieces(c,self.workshop.pieces,True);frames=shape_frames(pieces,*shape_settings(c),getattr(c,'sculpt_strokes',[]));key=self.target.get();face=key in FACE_SLIDERS;frame=frames[1 if face else 0]
        if not frame:return []
        weights=[]
        for p in pieces:
            if is_body(p)==face:continue
            from ftt.characters.body_studio import sculptable
            if not sculptable(p):continue
            verts=p.mesh.vertices
            for v,new in zip(verts,piece_vertices(p,c.shape_values,frames)):
                weight=frame.region_weight(v,key)
                if weight>.015:weights.append((new,weight))
        step=max(1,(len(weights)+749)//750);return weights[::step]
    def refresh_overlay(self):
        self.update_hint();models=self.workshop.models
        if not models:return
        models[1].region_points=self.overlay();models[1].mask_points=self.sculpt.mask_points();models[1].draw()
        if (models[1].region_points or models[1].mask_points) and hasattr(self.workshop,'animation'):self.workshop.animation.stop()
    def changed(self,key,value):
        self.labels[key].configure(text=f'{float(value):+.0f}');self.target.set(key);self.update_hint();self.schedule()
    def schedule(self):
        if self.pending is not None:self.after_cancel(self.pending)
        self.pending=self.after(85,self.apply)
        if hasattr(self.workshop,'update_project_buttons'):self.workshop.update_project_buttons()
    def apply(self):
        self.pending=None;self.workshop.character.shape_values={k:v.get() for k,v in self.vars.items()};self.workshop.refresh_models();self.update_hint()
    def set_values(self,values):
        for key,v in self.vars.items():v.set(values.get(key,0));self.labels[key].configure(text=f'{v.get():+.0f}')
    def reset(self):
        keys=FACE_SLIDERS if self.tabs.index(self.tabs.select())==1 else SLIDERS
        for key in keys:
            self.vars[key].set(0);self.labels[key].configure(text='+0')
        self.schedule()
    def flush(self):
        if self.pending is not None:self.after_cancel(self.pending);self.apply()
    def safe_path(self,p):
        if Path(p).resolve().is_relative_to(self.workshop.character.library.root.resolve()):raise ValueError('Export outside the original game Data folder.')
    def save_preset(self):
        self.flush();p=filedialog.asksaveasfilename(parent=self.workshop,defaultextension='.json',filetypes=[('ModTool shape preset','*.json')]);c=self.workshop.character
        if not p:return
        try:self.safe_path(p);Path(p).write_text(json.dumps(preset(c.shape_values,*shape_settings(c)),indent=2),encoding='utf-8');self.workshop.status.set('Shape preset saved.')
        except Exception as e:messagebox.showerror('Save preset',str(e),parent=self.workshop)
    def load_preset(self):
        p=filedialog.askopenfilename(parent=self.workshop,filetypes=[('ModTool shape preset','*.json')]);c=self.workshop.character
        if not p:return
        try:
            data=read_preset(p)
            if not messagebox.askyesno('Load shape preset','Replace current shape sliders, regions and protection bands? Textures and imported meshes are retained.',parent=self.workshop):return
            self.set_values(data['sliders']);c.shape_regions={k:v for k,v in data['regions'].items() if not getattr(self.workshop,'shared_body',None) or k in SLIDERS};c.shape_masks=[m for m in data['masks'] if not getattr(self.workshop,'shared_body',None) or m[0]=='Body'];self.schedule();self.workshop.status.set('Shape preset loaded.')
        except Exception as e:messagebox.showerror('Load preset',str(e),parent=self.workshop)
    def edit_regions(self):
        self.flush();c=self.workshop.character;d=EditorWindow(self.workshop);d.title('Shape influence & protection');d.geometry('470x500');d.minsize(420,460);hold_owner(d,self.workshop);f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Calibrate a slider region',style='Section.TLabel').pack(anchor='w');ttk.Label(f,text='Height is measured from feet to crown (body) or the calibrated chin to crown (face). See Model load details for the alignment method. Radius is the falloff half-width. Changes update the preview on Apply.',wraplength=430).pack(fill='x',pady=5)
        target=tk.StringVar(d,value=self.target.get());combo=ttk.Combobox(f,textvariable=target,values=list(SLIDERS if getattr(self.workshop,'shared_body',None) else ALL_SLIDERS),state='readonly');combo.pack(fill='x');combo.bind('<MouseWheel>',lambda e:'break');combo.bind('<Button-4>',lambda e:'break');combo.bind('<Button-5>',lambda e:'break')
        region=dict(shape_settings(c)[0]);masks=[list(m) for m in shape_settings(c)[1]];center=tk.StringVar(d);radius=tk.StringVar(d)
        for label,var in [('Center height (%)',center),('Falloff radius (%)',radius)]:
            row=ttk.Frame(f);row.pack(fill='x',pady=3);ttk.Label(row,text=label).pack(side='left');ttk.Entry(row,textvariable=var,width=12).pack(side='right')
        diagram=tk.Canvas(f,bg='#10151b',height=55,highlightthickness=0);diagram.pack(fill='x',pady=4)
        def draw(*_):
            diagram.delete('all');w=max(1,diagram.winfo_width()-24);diagram.create_line(12,26,12+w,26,fill='#73818d',width=2)
            try:a,b=float(center.get())/100,float(radius.get())/100
            except ValueError:return
            if not (0<=a<=1 and .015<=b<=.45):return
            diagram.create_rectangle(12+w*max(0,a-b),15,12+w*min(1,a+b),37,fill='#385b74',outline='');diagram.create_line(12+w*a,10,12+w*a,42,fill='#79b7d6',width=2);diagram.create_text(12,45,anchor='w',text='0%',fill='#a4b2c0');diagram.create_text(12+w,45,anchor='e',text='100%',fill='#a4b2c0')
        center.trace_add('write',draw);radius.trace_add('write',draw);diagram.bind('<Configure>',draw)
        def fill(*_):
            a,b=region.get(target.get(),ALL_SLIDERS[target.get()]);center.set(f'{a*100:.8g}');radius.set(f'{b*100:.8g}')
        combo.bind('<<ComboboxSelected>>',fill);fill()
        def commit_region():
            candidate=dict(region);candidate[target.get()]=[float(center.get())/100,float(radius.get())/100];return validated_regions(candidate)
        def apply(close=False):
            try:
                new_regions=commit_region();new_masks=validated_masks(masks);c.shape_regions=new_regions;c.shape_masks=new_masks;region.clear();region.update(new_regions);self.target.set(target.get());face=target.get() in FACE_SLIDERS;(self.workshop.open_face if face else self.workshop.open_body)();self.workshop.head_only.set(face);self.show_weights.set(True);self.workshop.refresh_models();self.update_hint()
                if close:d.destroy()
            except Exception as e:messagebox.showerror('Shape region',str(e),parent=d)
        def defaults():
            a,b=ALL_SLIDERS[target.get()];center.set(str(a*100));radius.set(str(b*100))
        ttk.Button(f,text='Restore selected region defaults',command=defaults).pack(fill='x',pady=2)
        ttk.Label(f,text='Protected bands',style='Section.TLabel').pack(anchor='w',pady=(8,0));ttk.Label(f,text='Locks the center of a height band with smooth edges. Neck and end seam protection is always enabled.',wraplength=430).pack(fill='x')
        box=tk.Listbox(f,bg='#10151b',fg='#dce4ed',selectbackground='#385b74',height=3,exportselection=False);box.pack(fill='both',expand=True,pady=4)
        def update_list():
            box.delete(0,'end')
            for scope,a,b in masks:box.insert('end',f'{scope} · center {a*100:.1f}% · radius {b*100:.1f}%')
        def add():
            try:
                m=['Face' if target.get() in FACE_SLIDERS else 'Body',float(center.get())/100,float(radius.get())/100];validated_masks(masks+[m]);masks.append(m);update_list()
            except Exception as e:messagebox.showerror('Protection band',str(e),parent=d)
        def remove():
            if box.curselection():masks.pop(box.curselection()[0]);update_list()
        row=ttk.Frame(f);row.pack(fill='x');ttk.Button(row,text='Protect current band',command=add).pack(side='left');ttk.Button(row,text='Remove selected',command=remove).pack(side='right');update_list()
        row=ttk.Frame(f);row.pack(fill='x',pady=(8,0));ttk.Button(row,text='Close',command=d.destroy).pack(side='right');ttk.Button(row,text='Apply & close',command=lambda:apply(True)).pack(side='right',padx=4);ttk.Button(row,text='Apply',command=apply).pack(side='right')
    def export(self):
        self.flush();p=filedialog.asksaveasfilename(parent=self.workshop,defaultextension='.obj',filetypes=[('Geometry preview','*.obj')])
        if not p:return
        try:
            self.safe_path(p)
            from ftt.characters.character_preview import resolved_pieces
            c=self.workshop.character;pieces=resolved_pieces(c,self.workshop.pieces,True)
            export_obj(p,pieces,c.shape_values,*shape_settings(c),getattr(c,'sculpt_strokes',[]));messagebox.showinfo('Geometry exported','OBJ contains static preview geometry and UVs only. Use a compatible NIF editor to rebuild a skinned mesh. It cannot be installed directly in the game.',parent=self.workshop)
        except Exception as e:messagebox.showerror('Shape export',str(e),parent=self.workshop)
    def close(self):self.flush();self.workshop.open_textures()
    def destroyed(self,event):
        if event.widget is self and self.pending is not None:
            try:self.after_cancel(self.pending)
            except tk.TclError:pass
            self.pending=None
