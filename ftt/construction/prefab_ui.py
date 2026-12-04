"""Prefab library and placement UI; world changes use the existing history system."""
from world_capacity import MAX_EXTERIOR_OBJECTS
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog
from dark_dialogs import simpledialog, messagebox
import math
from ftt.construction.prefabs import capture, instantiate, positions, load_library, save_library, new_entry, import_prefab, export_prefab, resolve, dependency_review
from ftt.construction.construction import snapped

class PrefabUI:
    def build_prefabs(self,owner=None):
        self.prefab_owner=owner or self
        self.prefab_pending=None;self.prefab_point=None
        if owner is None:
            self.prefab_path=self.preferences_path.with_name('prefabs.json');self.prefabs=[];self.prefab_error=None
            try:self.prefabs=load_library(self.prefab_path)
            except (ValueError,OSError,TypeError) as e:self.prefab_error=str(e)
        panel=ttk.Frame(self.right_tabs,padding=6);self.prefab_panel=panel;self.right_tabs.add(panel,text='Prefabs')
        ttk.Label(panel,text='REUSABLE STRUCTURES',foreground='#79b7d6',font=('Segoe UI',11,'bold')).pack(anchor='w',pady=(2,5))
        self.prefab_query=tk.StringVar();ttk.Entry(panel,textvariable=self.prefab_query).pack(fill='x');ttk.Label(panel,text='Search saved assemblies',foreground='#a4b2c0').pack(anchor='w')
        frame=ttk.Frame(panel);frame.pack(fill='both',expand=True,pady=4);self.prefab_list=tk.Listbox(frame,bg='#171b22',fg='#e3e8ef',selectbackground='#385b74',highlightthickness=0,exportselection=False,height=5,width=28);sc=ttk.Scrollbar(frame,command=self.prefab_list.yview);self.prefab_list.configure(yscrollcommand=sc.set);sc.pack(side='right',fill='y');self.prefab_list.pack(side='left',fill='both',expand=True)
        self.prefab_list.bind('<<ListboxSelect>>',lambda e:self.prefab_details());self.prefab_list.bind('<Double-Button-1>',lambda e:self.prefab_place_mode());self.prefab_query.trace_add('write',lambda *_:self.prefab_refresh())
        self.prefab_canvas=tk.Canvas(panel,bg='#10151b',height=145,highlightthickness=0);self.prefab_canvas.pack(fill='x');self.prefab_canvas.bind('<Configure>',lambda e:self.prefab_details())
        preview_bar=ttk.Frame(panel);preview_bar.pack(fill='x');ttk.Button(preview_bar,text='Refresh preview',command=self.prefab_details).pack(side='left',fill='x',expand=True);ttk.Button(preview_bar,text='Dependencies…',command=self.prefab_dependencies).pack(side='left',fill='x',expand=True)
        self.prefab_label=tk.StringVar();ttk.Label(panel,textvariable=self.prefab_label,wraplength=245,justify='left',foreground='#a4b2c0').pack(anchor='w',pady=4)
        self.prefab_angle=tk.StringVar(value='0');self.prefab_scale=tk.StringVar(value='1');self.prefab_lift=tk.StringVar(value='0')
        for label,var in [('Rotation (°)',self.prefab_angle),('Scale',self.prefab_scale),('Height offset',self.prefab_lift)]:
            row=ttk.Frame(panel);row.pack(fill='x',pady=1);ttk.Label(row,text=label).pack(side='left');ttk.Entry(row,textvariable=var,width=9).pack(side='right');var.trace_add('write',lambda *_:self.prefab_preview(self.prefab_point))
        self.prefab_place_btn=self.prefab_owner.button(panel,'Place prefab',self.prefab_place_mode);self.prefab_place_btn.pack(fill='x',pady=(4,2));self.prefab_owner.button(panel,'Save selection as prefab',self.prefab_capture).pack(fill='x',pady=2)
        row=ttk.Frame(panel);row.pack(fill='x');self.prefab_owner.button(row,'Import',self.prefab_import).pack(side='left',fill='x',expand=True);self.prefab_owner.button(row,'Export',self.prefab_export).pack(side='left',fill='x',expand=True)
        row=ttk.Frame(panel);row.pack(fill='x');self.prefab_owner.button(row,'Rename',self.prefab_rename).pack(side='left',fill='x',expand=True);self.prefab_owner.button(row,'Delete',self.prefab_delete).pack(side='left',fill='x',expand=True)
        self.prefab_refresh()
        self.right_tabs.bind('<<NotebookTabChanged>>',lambda e:self.prefab_refresh() if self.right_tabs.select()==str(self.prefab_panel) else None,add='+')
    def prefab_current(self):
        sel=self.prefab_list.curselection();return self.prefab_rows[sel[0]] if sel and sel[0]<len(self.prefab_rows) else None
    def prefab_refresh(self,select=None):
        old=self.prefab_current() if hasattr(self,'prefab_rows') else None;key=select or (old and old['id']);q=self.prefab_query.get().strip().casefold();self.prefab_rows=[p for p in sorted(self.prefab_owner.prefabs,key=lambda p:p['name'].casefold()) if q in p['name'].casefold()];self.prefab_list.delete(0,'end')
        for i,p in enumerate(self.prefab_rows):
            self.prefab_list.insert('end',f'{p["name"]}  ({len(p["objects"])})')
            if p['id']==key:self.prefab_list.selection_set(i);self.prefab_list.see(i)
        self.prefab_details()
    def prefab_details(self):
        c=self.prefab_canvas;c.delete('all');p=self.prefab_current()
        if hasattr(self,'prefab_place_btn'):self.prefab_place_btn.configure(state='disabled')
        if self.prefab_owner.prefab_error:self.prefab_label.set('Library could not be read: '+self.prefab_owner.prefab_error);return
        if not p:self.prefab_label.set('Select objects, then save a prefab.');return
        master=getattr(self.prefab_owner,'game_master',None);review=dependency_review(p,master);missing=sum(r['resolved'] is None for r in review);remapped=sum(r['status']=='Remapped' for r in review)
        from ftt.construction.prefab_thumbnail import draw
        mesh_for=getattr(self.prefab_owner,'mesh_for',lambda base:None)
        draw(c,p,review,mesh_for)
        objects=p['objects'];sources=sorted({o['source'] for o in objects});xs=[o['x'] for o in objects];ys=[o['y'] for o in objects]
        detail='Load game Data to resolve assets.' if not master else f'{missing} missing · {remapped} remapped' if missing or remapped else 'All dependencies available'
        self.prefab_label.set(f'{len(objects)} objects • {max(xs)-min(xs):,.0f} × {max(ys)-min(ys):,.0f} units\n'+detail+'\n'+', '.join(sources))
        if hasattr(self,'prefab_place_btn') and master and not missing:self.prefab_place_btn.configure(state='normal')
    def prefab_dependencies(self):
        p=self.prefab_current()
        if not p:return
        from window_policy import EditorWindow
        w=EditorWindow(self);w.title('Prefab dependencies');w.geometry('700x420')
        ttk.Label(w,text=p['name']+' — required assets',style='Title.TLabel').pack(anchor='w',padx=10,pady=8)
        frame=ttk.Frame(w,padding=8);frame.pack(fill='both',expand=True);tree=ttk.Treeview(frame,columns=('source','status'),show='tree headings');tree.heading('#0',text='Asset');tree.heading('source',text='Required master');tree.heading('status',text='Availability');tree.column('#0',width=190);tree.column('source',width=140);tree.column('status',width=290);sb=ttk.Scrollbar(frame,command=tree.yview);tree.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
        for r in dependency_review(p,getattr(self.prefab_owner,'game_master',None)):
            tree.insert('','end',text=r['edid'] or f"{r['base']:08X}",values=(r['source'],r['status']))
        ttk.Button(w,text='Close',command=w.destroy).pack(pady=8)
    def prefab_write(self,items,select=None):
        if self.prefab_owner is not self:
            self.prefab_owner.prefab_write(items,select);self.prefab_refresh(select);return
        if self.prefab_error:raise ValueError('Library is unreadable; existing file has been preserved. '+self.prefab_error)
        save_library(self.prefab_path,items);self.prefabs=items;self.prefab_refresh(select)
        original=getattr(getattr(self,'locations',None),'original_editor',None)
        for editor in (getattr(self,'interior_window',None),getattr(original,'scene',None)):
            if editor is not None and editor.winfo_exists() and hasattr(editor,'prefab_rows'):editor.prefab_refresh()
    def prefab_capture(self):
        if not self.selected_items():return self.prefab_owner.error('Select placed objects first.')
        if not self.require_master():return
        name=simpledialog.askstring('Save prefab','Structure name:',parent=self)
        if name is None:return
        try:
            p=new_entry(capture(self.world,self.selected_items(),self.game_master,name));self.prefab_query.set('');self.prefab_write(self.prefab_owner.prefabs+[p],p['id']);self.right_tabs.select(self.prefab_panel);self.status.set('Saved prefab: '+p['name'])
        except (ValueError,OSError,TypeError) as e:self.prefab_owner.error(e)
    def prefab_rename(self):
        p=self.prefab_current()
        if not p:return
        name=simpledialog.askstring('Rename prefab','Structure name:',initialvalue=p['name'],parent=self)
        if name is None:return
        try:
            self.prefab_write([dict(i,name=name.strip()) if i['id']==p['id'] else i for i in self.prefab_owner.prefabs],p['id'])
            if self.prefab_pending and self.prefab_pending['id']==p['id']:self.prefab_pending=dict(p,name=name.strip())
        except (ValueError,OSError) as e:self.prefab_owner.error(e)
    def prefab_delete(self):
        p=self.prefab_current()
        if not p or not messagebox.askyesno('Delete prefab','Delete '+p['name']+' from the library? Placed copies will remain.',parent=self):return
        try:
            self.prefab_write([i for i in self.prefab_owner.prefabs if i['id']!=p['id']]);
            if self.prefab_pending and self.prefab_pending['id']==p['id']:self.prefab_cancel()
        except (ValueError,OSError) as e:self.prefab_owner.error(e)
    def prefab_import(self):
        path=filedialog.askopenfilename(parent=self,filetypes=[('NVF prefab','*.nvfprefab'),('JSON','*.json'),('All files','*.*')])
        if not path:return
        try:
            p=import_prefab(path);self.prefab_query.set('');self.prefab_write(self.prefab_owner.prefabs+[p],p['id'])
        except (ValueError,OSError,TypeError) as e:self.prefab_owner.error(e)
    def prefab_export(self):
        p=self.prefab_current()
        if not p:return
        path=filedialog.asksaveasfilename(parent=self,defaultextension='.nvfprefab',filetypes=[('NVF prefab','*.nvfprefab')])
        if path:
            try:export_prefab(path,p)
            except (ValueError,OSError) as e:self.prefab_owner.error(e)
    def prefab_options(self):
        angle,scale,lift=map(float,(self.prefab_angle.get(),self.prefab_scale.get(),self.prefab_lift.get()))
        if not all(map(math.isfinite,(angle,scale,lift))) or not .01<=scale<=10 or abs(lift)>1000000:raise ValueError('Scale must be .01–10; rotation and height must be finite.')
        if self.angle_snap.get():angle=snapped(angle,self.snap_step(self.angle_step))
        return angle,scale,lift
    def prefab_place_mode(self):
        p=self.prefab_current()
        if not p:return
        if not self.require_master():return
        try:resolve(p,self.game_master);self.prefab_options()
        except ValueError as e:return self.prefab_owner.error(e)
        self.prefab_pending=p;self.prefab_point=None;self.placement_alt=False;self.tool.set('Prefab');self.canvas.focus_set();self.status.set('Click terrain to place '+p['name']+' • R rotates • Alt bypass snap • Esc to stop')
    def prefab_cancel(self):
        self.prefab_pending=None;self.prefab_point=None;self.canvas.delete('prefab_preview')
        if self.tool.get()=='Prefab':self.tool.set('Select')
        return 'break'
    def prefab_preview(self,p):
        if not hasattr(self,'canvas'):return
        c=self.canvas;c.delete('prefab_preview');self.prefab_point=p
        self.refresh_native_overlays()
        if not p or self.tool.get()!='Prefab' or not self.prefab_pending:return
        try:angle,scale,lift=self.prefab_options();x,y=self.snap_xy(p,self.placement_alt);z=self.world.height(x,y)+lift
        except (ValueError,TypeError):return
        lim=self.world.size*4096;pts=list(positions(self.prefab_pending,x,y,z,angle,scale));valid=len(pts)<=MAX_EXTERIOR_OBJECTS-len(self.world.objects) and all(0<=a<lim and 0<=b<self.world.extent[1] and abs(d-self.world.height(a,b))<=1000000 and .01<=o['scale']*scale<=10 for (a,b,d),o in zip(pts,self.prefab_pending['objects']));color='#79b7d6' if valid else '#ef7474'
        for a,b,d in pts[:512]:
            if self.mode.get()=='3D terrain':u,v=self.view.camera.project(a,b,d)[:2]
            elif self.mapbox:
                x0,y0,s=self.mapbox;u,v=x0+a/lim*s,y0+s-b/lim*s
            else:return
            c.create_rectangle(u-4,v-4,u+4,v+4,outline=color,width=2,tags='prefab_preview')
        if pts:c.create_text(12,12,anchor='nw',text=f'{self.prefab_pending["name"]} • {len(pts)} objects • '+('Click to place' if valid else 'Invalid placement'),fill=color,tags='prefab_preview')
    def prefab_place(self,p,alt=False):
        if not self.prefab_pending or not self.require_master():return False
        try:
            x,y=self.snap_xy(p,alt);angle,scale,lift=self.prefab_options();new=instantiate(self.world,self.prefab_pending,self.game_master,x,y,angle,scale,lift)
        except (ValueError,TypeError) as e:self.status.set(str(e));return False
        self.snapshot_scene('Place prefab');start=len(self.world.objects);self.world.objects.extend(new);self.select_many(range(start,len(self.world.objects)));self.refresh_objects();self.finish_edit();self.redraw();self.status.set(f'Placed {self.prefab_pending["name"]} ({len(new)} objects)');return True


class LocationPrefabUI(PrefabUI):
    """Same library and controls; placement uses the destination's native pipeline."""
    def prefab_capture(self):
        from types import SimpleNamespace
        from reference_scene import copy_shape
        app=self.app;items=self.selected_items()
        if not items:return app.error('Select placed objects first.')
        if not app.require_master():return
        if self.assembly_original and (self.busy() or not self.editable_selection()):return app.error('Select editable scenery first.')
        if not self.assembly_original and self.drag:return app.error('Finish the active edit first.')
        name=simpledialog.askstring('Save prefab','Structure name:',parent=self)
        if name is None:return
        try:
            for o in items:
                if o.get('disabled'):raise ValueError('Disabled objects cannot be copied.')
                copy_shape(o,app.game_master)
            p=new_entry(capture(SimpleNamespace(height=lambda x,y:0),items,app.game_master,name))
            self.prefab_query.set('');self.prefab_write(app.prefabs+[p],p['id']);self.right_tabs.select(self.prefab_panel)
            (self.note if self.assembly_original else self.info).set('Saved prefab: '+p['name'])
        except (ValueError,OSError,TypeError) as e:app.error(e)
    def prefab_options(self):
        angle,scale,lift=map(float,(self.prefab_angle.get(),self.prefab_scale.get(),self.prefab_lift.get()))
        if not all(map(math.isfinite,(angle,scale,lift))) or not .01<=scale<=10 or abs(lift)>1000000:raise ValueError('Scale must be .01–10; rotation and height must be finite.')
        if self.angle_snap.get():angle=snapped(angle,self.app.snap_step(self.angle_size if self.assembly_original else self.angle_step))
        return angle,scale,lift
    def prefab_place_mode(self):
        from reference_scene import arm_prefab
        p=self.prefab_current()
        if not p or not self.app.require_master():return
        try:
            angle,scale,lift=self.prefab_options();arm_prefab(self,p,angle,scale,lift)
        except ValueError as e:self.app.error(e)
    def prefab_preview(self,p):
        if not getattr(self,'reference_group',None) or not getattr(self,'reference_prefab',None):return
        try:
            angle,scale,lift=self.prefab_options();self.reference_prefab=(self.reference_prefab[0],scale,lift);self.placement_angle=angle%360
            if hasattr(self,'place_angle_label'):self.place_angle_label.set(f'{self.placement_angle:g}°')
            self.refresh_ghost();self.schedule()
        except (ValueError,TypeError):pass
    def prefab_cancel(self):
        from reference_scene import cancel_group
        if getattr(self,'reference_prefab',None):cancel_group(self)
        self.prefab_pending=None;self.prefab_point=None
        return 'break'
