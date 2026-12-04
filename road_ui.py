"""Docked road drafting panel. Only applied road edits enter the project."""
import math
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from roads import RoadSettings, centerline, segments, MAX_POINTS, update_saved_road, RoadConflict
from preferences import read_settings, update_settings

class RoadUI:
    def init_roads(self):
        self.road_window=None;self.road_owner=None;self.road_points=[];self.road_replace=None;self.road_texture=0
        self.road_path_cache=None;self.road_preview_job=None
        self.road_index=None;self.road_drag_index=None;self.road_show=tk.BooleanVar(value=False);self.road_saved_signature=None

    def road_dialog(self):
        if self.road_window is not None and self.road_window.winfo_exists():
            self.road_current();self.right_tabs.select(self.road_window);self.road_show.set(True)
            if self.tool.get()!='Road':self.tool.set('Road')
            self.road_reveal();self.road_refresh();return
        self.road_owner=self.world;self.road_points=[];self.road_replace=None;self.road_index=None;self.road_drag_index=None;self.road_saved_signature=None
        prefs=read_settings(self.preferences_path).get('road_settings',{})
        try:s=RoadSettings(**prefs);s.validate()
        except (TypeError,ValueError):s=RoadSettings()
        self.road_last_dimensions=(s.width,s.shoulder)
        d=self.road_window=ttk.Frame(self.right_tabs,padding=(6,6));self.right_tabs.add(d,text='Roads')
        header=ttk.Frame(d);header.pack(fill='x',pady=(0,5))
        ttk.Label(header,text='Road construction',style='Title.TLabel').pack(side='left')
        self.button(header,'Close',self.road_cancel,style='Compact.TButton').pack(side='right')
        ttk.Label(d,text='Click terrain to add points. Drag numbered handles to adjust the path.',style='Hint.TLabel',wraplength=260,justify='left').pack(fill='x',pady=(0,6))
        footer=ttk.Frame(d);footer.pack(side='bottom',fill='x',pady=(6,0))
        self.road_error=tk.StringVar(value='');ttk.Label(footer,textvariable=self.road_error,foreground='#f3ba86',wraplength=260,justify='left').pack(fill='x')
        self.road_message=tk.StringVar(value='Draft only until Apply road.');ttk.Label(footer,textvariable=self.road_message,style='Hint.TLabel',wraplength=260,justify='left').pack(fill='x',pady=3)
        row=ttk.Frame(footer);row.pack(fill='x');self.button(row,'Apply road',self.road_apply,style='Accent.TButton').pack(side='left',fill='x',expand=True);self.button(row,'Discard draft',self.road_cancel).pack(side='left',fill='x',expand=True,padx=(4,0))
        # Keep Apply reachable at short window heights and in full screen.
        scroller=ttk.Frame(d);scroller.pack(fill='both',expand=True)
        cv=tk.Canvas(scroller,bg='#171b22',highlightthickness=0,width=260,height=300);cv.pack(side='left',fill='both',expand=True)
        scroll=ttk.Scrollbar(scroller,orient='vertical',command=cv.yview);scroll.pack(side='right',fill='y');cv.configure(yscrollcommand=scroll.set)
        body=ttk.Frame(cv,padding=(2,2,5,2));win=cv.create_window(0,0,window=body,anchor='nw')
        body.bind('<Configure>',lambda e:cv.configure(scrollregion=cv.bbox('all')));cv.bind('<Configure>',lambda e:cv.itemconfigure(win,width=e.width))
        def wheel(e):
            cv.yview_scroll(-1 if getattr(e,'num',0)==4 or getattr(e,'delta',0)>0 else 1,'units');return 'break'
        def heading(text):
            ttk.Separator(body).pack(fill='x',pady=(8,5));ttk.Label(body,text=text,style='Section.TLabel').pack(anchor='w',pady=(0,4))
        ttk.Label(body,text='SAVED ROADS',style='Section.TLabel').pack(anchor='w')
        self.road_picker=ttk.Combobox(body,state='readonly',width=18);self.road_picker.pack(fill='x',pady=(3,4));self.road_picker.bind('<<ComboboxSelected>>',self.road_pick_saved)
        row=ttk.Frame(body);row.pack(fill='x');self.button(row,'New road',self.road_new).pack(side='left',fill='x',expand=True);self.button(row,'Delete road',self.road_delete).pack(side='left',fill='x',expand=True,padx=(4,0))
        self.road_name=tk.StringVar(value=self.road_default_name());ttk.Label(body,text='Road name',style='Hint.TLabel').pack(anchor='w',pady=(5,0));ttk.Entry(body,textvariable=self.road_name,width=18).pack(fill='x')
        ttk.Checkbutton(body,text='Show all roads in viewport',variable=self.road_show,command=self.road_preview).pack(anchor='w',pady=(4,0))
        heading('PROFILE · GAME UNITS')
        self.road_width=tk.StringVar(value=f'{s.width:g}');self.road_shoulder=tk.StringVar(value=f'{s.shoulder:g}')
        for label,var,lo in [('Road width',self.road_width,256),('Shoulder (each side)',self.road_shoulder,128)]:
            self.road_dimension_control(body,label,var,lo)
        self.road_smooth=tk.BooleanVar(value=s.smooth);self.road_grade=tk.BooleanVar(value=s.grade);self.road_paint=tk.BooleanVar(value=s.paint)
        for label,var in [('Smooth curves',self.road_smooth),('Grade terrain',self.road_grade),('Paint road and shoulders',self.road_paint)]:
            ttk.Checkbutton(body,text=label,variable=var,command=self.road_refresh).pack(anchor='w',pady=1)
        saved=read_settings(self.preferences_path).get('road_texture',0)
        self.road_texture=saved if type(saved) is int and saved>0 else self.paint_material
        self.road_material_label=tk.StringVar();ttk.Label(body,textvariable=self.road_material_label,wraplength=250,foreground='#79b7d6').pack(anchor='w',pady=(5,2))
        self.button(body,'Choose road material',self.road_choose_material).pack(fill='x')
        heading('WAYPOINTS')
        self.road_length=tk.StringVar();ttk.Label(body,textvariable=self.road_length,foreground='#a4b2c0').pack(anchor='w',pady=(0,3))
        listrow=ttk.Frame(body);listrow.pack(fill='x')
        self.road_list=tk.Listbox(listrow,height=5,width=20,background='#171b22',foreground='#e3e8ef',selectbackground='#385b74',exportselection=False,highlightthickness=0);self.road_list.pack(side='left',fill='both',expand=True)
        scroll=ttk.Scrollbar(listrow,orient='vertical',command=self.road_list.yview);scroll.pack(side='right',fill='y');self.road_list.configure(yscrollcommand=scroll.set)
        self.road_list.bind('<<ListboxSelect>>',self.road_point_selected)
        row=ttk.Frame(body);row.pack(fill='x',pady=(4,0));self.road_coordinate_vars=[tk.StringVar(d),tk.StringVar(d)]
        for axis,var in zip(('X','Y'),self.road_coordinate_vars):
            ttk.Label(row,text=axis).pack(side='left');entry=ttk.Entry(row,textvariable=var,width=9);entry.pack(side='left',fill='x',expand=True,padx=(3,4));entry.bind('<Return>',lambda e:(self.road_set_coordinates(),'break')[1])
        self.button(body,'Set waypoint coordinates',self.road_set_coordinates).pack(fill='x',pady=(3,0))
        row=ttk.Frame(body);row.pack(fill='x',pady=3)
        self.button(row,'Move',self.road_move_point).pack(side='left',expand=True,fill='x');self.button(row,'Insert',self.road_insert).pack(side='left',expand=True,fill='x',padx=2);self.button(row,'Remove',self.road_remove).pack(side='left',expand=True,fill='x')
        self.button(body,'Clear path',self.road_clear).pack(fill='x')
        # Local scroll bindings, not bind_all: never steal viewport or list scrolling.
        def bind_scroll(widget):
            if widget.winfo_class() not in ('Listbox','TScrollbar','TCombobox','TSpinbox','TScale'):
                for event in ('<MouseWheel>','<Button-4>','<Button-5>'):widget.bind(event,wheel,add='+')
            for child in widget.winfo_children():bind_scroll(child)
        bind_scroll(cv)
        self.right_tabs.select(d);self.road_show.set(True)
        if self.tool.get()!='Road':self.tool.set('Road')
        self.road_reveal();self.road_update_picker();self.road_refresh()

    def road_tab_changed(self,e=None):
        if self.road_window is not None and self.right_tabs.select()==str(self.road_window) and self.tool.get()!='Road':
            self.tool.set('Road');self.road_refresh()

    def road_reveal(self):
        focus=getattr(self,'focus_view',None)
        if focus and focus.active:focus.reveal()

    def road_dimension_control(self,parent,label,var,lo):
        row=ttk.Frame(parent);row.pack(fill='x',pady=(3,0));ttk.Label(row,text=label).pack(side='left')
        field=ttk.Spinbox(row,textvariable=var,from_=lo,to=8192,increment=128,width=8);field.pack(side='right')
        position=tk.DoubleVar(parent,float(var.get()));syncing=False
        def typed(*_):
            nonlocal syncing
            if syncing:return
            try:value=float(var.get())
            except (ValueError,tk.TclError):value=None
            if value is not None and math.isfinite(value) and lo<=value<=8192:
                syncing=True
                try:position.set(value)
                finally:syncing=False
            self.road_dimensions_changed()
        def slide(value):
            nonlocal syncing
            if syncing:return
            syncing=True
            try:
                v=max(lo,min(8192,round(float(value)/64)*64));var.set(str(v));position.set(v)
            finally:syncing=False
            self.road_dimensions_changed()
        ttk.Scale(parent,from_=lo,to=8192,variable=position,command=slide).pack(fill='x',pady=(0,3))
        var.trace_add('write',typed)
        field.bind('<Return>',lambda e:(self.road_dimensions_changed(),'break')[1])

    def road_dimensions_changed(self):
        if not self.road_window:return
        self.road_preview_settings()
        # Coalesce slider motion and rapid typing; never rebuild terrain here.
        if self.road_preview_job is None:self.road_preview_job=self.after(32,self.road_flush_preview)

    def road_flush_preview(self):
        self.road_preview_job=None
        if self.road_window is not None:self.road_preview()

    def road_preview_settings(self):
        # Numeric entries can be temporarily empty or out of range. Keep the
        # last valid dimensions independently so handles never vanish.
        values=list(self.road_last_dimensions);errors=[]
        for i,(label,var,lo) in enumerate((('Width',self.road_width,256),('Shoulder',self.road_shoulder,128))):
            try:
                v=float(var.get())
                if not math.isfinite(v) or not lo<=v<=8192:raise ValueError()
                values[i]=v
            except (ValueError,tk.TclError):errors.append(f'{label}: {lo}–8192')
        self.road_last_dimensions=tuple(values)
        if not (self.road_grade.get() or self.road_paint.get()):errors.append('Enable grading or painting')
        error=' • '.join(errors)
        if self.road_error.get()!=error:self.road_error.set(error)
        return RoadSettings(*values,self.road_smooth.get(),self.road_grade.get(),self.road_paint.get())

    def road_point_selected(self,e=None):
        self.road_sync_coordinates();self.road_preview()

    def road_sync_coordinates(self):
        selected=self.road_list.curselection()
        p=self.road_points[selected[0]] if selected and selected[0]<len(self.road_points) else ('','')
        for var,v in zip(self.road_coordinate_vars,p):var.set(f'{v:.12g}' if v!='' else '')

    def road_set_coordinates(self):
        selected=self.road_list.curselection()
        if not selected:self.road_message.set('Select a waypoint first.');return False
        try:
            p=tuple(float(v.get()) for v in self.road_coordinate_vars)
            if not all(math.isfinite(v) and 0<=v<=bound for v,bound in zip(p,self.world.extent)):raise ValueError()
        except (ValueError,tk.TclError):self.road_message.set('Enter finite X and Y within this world.');return False
        self.road_points[selected[0]]=p;self.road_replace=None;self.road_refresh();self.road_message.set('Waypoint updated. Apply road to commit.');return True

    def road_options(self):
        s=RoadSettings(float(self.road_width.get()),float(self.road_shoulder.get()),self.road_smooth.get(),self.road_grade.get(),self.road_paint.get());s.validate();return s

    def road_current(self):
        if self.road_window is None or not self.road_window.winfo_exists():return False
        if self.road_owner is not self.world:
            self.road_points=[];self.road_replace=None;self.road_owner=self.world;self.road_path_cache=None;self.road_index=None;self.road_drag_index=None;self.road_saved_signature=None
            self.road_name.set(self.road_default_name());self.road_update_picker();self.road_list.delete(0,'end');self.road_length.set('0 waypoints');self.road_sync_coordinates();self.road_message.set('World changed; previous road draft cleared.')
        return True

    def road_choose_material(self):
        def apply(e):
            self.road_texture=e.id;self.road_refresh()
        self.choose('Choose road landscape material',{'LTEX'},apply)

    def road_refresh(self):
        if not self.road_current():return
        selected=self.road_list.curselection();self.road_list.delete(0,'end')
        for i,(x,y) in enumerate(self.road_points):self.road_list.insert('end',f'{i+1:02d}  X {x:,.0f}   Y {y:,.0f}')
        if selected and selected[0]<len(self.road_points):self.road_list.selection_set(selected[0])
        self.road_sync_coordinates()
        e=self.game_master.entries.get(self.road_texture) if self.game_master else None
        self.road_material_label.set('Material: '+(e.edid if e and e.typ=='LTEX' else 'choose a landscape texture'))
        try:p=centerline(self.world,self.road_points,self.road_smooth.get());length=sum(math.dist(a[:2],b[:2]) for a,b in zip(p,p[1:]))
        except ValueError:length=0
        self.road_length.set(f'{len(self.road_points)} waypoints • {length:,.0f} units long');self.road_preview()

    def road_click(self,p):
        if not self.road_current():self.road_dialog()
        if self.road_replace is not None:
            self.road_points[self.road_replace]=p;self.road_replace=None
        elif len(self.road_points)<MAX_POINTS:self.road_points.append(p)
        else:self.road_message.set('Waypoint limit reached. Apply or clear this path.');return
        self.road_message.set('Add more waypoints or Apply road.');self.road_refresh()

    def road_move_point(self):
        s=self.road_list.curselection()
        if s:self.road_replace=s[0];self.tool.set('Road');self.road_message.set(f'Click terrain to move waypoint {s[0]+1}.')

    def road_remove(self):
        s=self.road_list.curselection()
        if s:self.road_points.pop(s[0]);self.road_replace=None;self.road_refresh()

    def road_clear(self):
        self.road_points=[];self.road_replace=None;self.road_refresh()

    def road_cancel_preview_job(self):
        if self.road_preview_job is not None:self.after_cancel(self.road_preview_job);self.road_preview_job=None

    def road_cancel(self):
        if not self.road_can_discard():return
        d=self.road_window;self.road_window=None;self.road_points=[];self.road_owner=None;self.road_replace=None;self.road_path_cache=None;self.road_index=None;self.road_drag_index=None;self.road_saved_signature=None
        self.road_cancel_preview_job()
        if d is not None:self.right_tabs.forget(d);d.destroy()
        if self.tool.get()=='Road':self.tool.set('Select')
        self.road_preview()

    def road_preview(self):
        if not hasattr(self,'canvas'):return
        c=self.canvas;c.delete('road_draft');c.delete('road_saved')
        self.refresh_native_overlays()
        active=self.road_current() and self.tool.get()=='Road'
        if self.road_show.get():self.road_draw_saved(active)
        if not active:return
        try:s=self.road_preview_settings();path=centerline(self.world,self.road_points,s.smooth)
        except (ValueError,tk.TclError):return
        project=self.road_project
        if self.mode.get()=='Map' and not self.mapbox:return
        lim=self.world.size*4096
        # Preview centerline and approximate carriageway/shoulder edges on terrain.
        line=[];length=sum(math.dist(a[:2],b[:2]) for a,b in zip(path,path[1:]));parts=list(segments(path,max(256,length/1000)))
        if parts:
            line=[parts[0][0]]+[b for _,b in parts]
            stride=max(1,math.ceil(len(line)/1500));line=line[::stride]+([line[-1]] if (len(line)-1)%stride else [])
            for offset,color,dash in ((0,'#f3d395',()),(-s.width/2,'#80cde8',()),(s.width/2,'#80cde8',()),(-s.width/2-s.shoulder,'#79909f',(4,4)),(s.width/2+s.shoulder,'#79909f',(4,4))):
                pts=[]
                for i,p in enumerate(line):
                    a=line[max(0,i-1)];b=line[min(len(line)-1,i+1)];dx=b[0]-a[0];dy=b[1]-a[1];n=max(1e-9,math.hypot(dx,dy));x=max(0,min(lim,p[0]-dy/n*offset));y=max(0,min(self.world.extent[1],p[1]+dx/n*offset));pts.extend(project(x,y))
                if len(pts)>=4:c.create_line(*pts,fill=color,width=2,dash=dash,tags='road_draft')
        selected=self.road_list.curselection()
        for i,p in enumerate(self.road_points):
            x,y=project(*p);c.create_oval(x-7,y-7,x+7,y+7,fill='#f3d395' if i in selected else '#79b7d6',outline='#171b22',width=2,tags=('road_draft','road_handle'));c.create_text(x+11,y-11,text=str(i+1),fill='#e3e8ef',tags=('road_draft','road_handle_label'))

    def road_apply(self):
        if not self.road_current():return False
        try:
            s=self.road_options();base=self.world.texture or getattr(self.game_master,'terrain_texture',0)
            if s.paint:
                if not self.require_master():return False
                e=self.game_master.entries.get(self.road_texture)
                if not e or e.typ!='LTEX':raise ValueError('Choose a road landscape material first.')
            self.settings();args=dict(name=self.road_name.get(),points=self.road_points,settings=s,texture=self.road_texture,base=base)
            candidate,graded,painted=self.road_rebuild(self.road_index,**args)
            if candidate is None:return False
        except (ValueError,TypeError,tk.TclError) as e:self.road_message.set(str(e));return False
        self.road_cancel_preview_job()
        self.road_commit(candidate,'Edit road' if self.road_index is not None else 'Construct road')
        try:update_settings(self.preferences_path,road_settings=s.__dict__,road_texture=self.road_texture)
        except OSError as e:self.status.set(str(e))
        self.road_reset_draft();self.redraw();msg=f'Road saved: {len(self.world.roads)} roads • {graded:,} graded, {painted:,} painted vertices.';self.status.set(msg);self.road_message.set(msg);self.queue_project_autosave();return True

    def road_rebuild(self,index,**args):
        try:return update_saved_road(self.world,index,**args)
        except RoadConflict as e:
            if not messagebox.askyesno('Overlapping manual edits',str(e)+'\n\nRebuild anyway? This will discard overlapping manual edits on the affected old road footprints. You can Undo the operation.',parent=self.road_window):return None,0,0
            return update_saved_road(self.world,index,force=True,**args)

    def road_commit(self,candidate,label):
        from paged_terrain import page_data
        page_data(vars(candidate))
        self.snapshot_fields(label,('heights','paint','roads'));self.world.heights=candidate.heights;self.world.paint=candidate.paint;self.world.roads=candidate.roads;self.view.invalidate_terrain();self.refresh_paint_panel();self.finish_edit()

    def road_default_name(self):
        names={r['name'] for r in self.world.roads};i=1
        while f'Road {i}' in names:i+=1
        return f'Road {i}'

    def road_update_picker(self):
        if self.road_window is None:return
        self.road_picker.configure(values=['New road']+[f"{i+1}. {r['name']}" for i,r in enumerate(self.world.roads)])
        self.road_picker.current(0 if self.road_index is None else self.road_index+1)

    def road_signature(self):
        try:return (self.road_name.get(),tuple(tuple(p) for p in self.road_points),self.road_options(),self.road_texture)
        except (ValueError,tk.TclError):return None

    def road_can_discard(self):
        if self.road_window is None or self.road_owner is not self.world:return True
        if (not self.road_points and self.road_index is None) or (self.road_saved_signature is not None and self.road_signature()==self.road_saved_signature):return True
        return messagebox.askyesno('Discard road draft?','There are unapplied waypoint or road setting changes. Discard them?',parent=self.road_window)

    def road_reset_draft(self):
        self.road_index=None;self.road_drag_index=None;self.road_replace=None;self.road_points=[];self.road_saved_signature=None;self.road_name.set(self.road_default_name());self.road_update_picker();self.road_refresh()

    def road_new(self):
        if self.road_can_discard():self.road_reset_draft();self.tool.set('Road');self.road_message.set('New road: click terrain to add points.')

    def road_pick_saved(self,e=None):
        i=self.road_picker.current()-1
        if i<0:self.road_new();self.road_update_picker()
        else:self.road_load(i)

    def road_load(self,index):
        if not self.road_current():self.road_dialog()
        if index==self.road_index:self.tool.set('Road');return True
        if not self.road_can_discard():self.road_update_picker();return False
        r=self.world.roads[index];self.road_index=index;self.road_points=[tuple(p) for p in r['points']];self.road_replace=None;self.road_drag_index=None
        self.road_name.set(r['name']);self.road_texture=r['texture'];s=RoadSettings(**r['settings'])
        self.road_width.set(str(s.width));self.road_shoulder.set(str(s.shoulder));self.road_smooth.set(s.smooth);self.road_grade.set(s.grade);self.road_paint.set(s.paint)
        self.road_saved_signature=self.road_signature();self.road_update_picker();self.tool.set('Road');self.road_refresh();self.road_message.set('Drag waypoints, change settings, then Apply road to rebuild.');return True

    def road_delete(self):
        if not self.road_current() or self.road_index is None:return
        if not messagebox.askyesno('Delete road','Remove this road and restore its previous terrain and paint? This is undoable.',parent=self.road_window):return
        try:
            self.settings();candidate,_,_=self.road_rebuild(self.road_index,delete=True)
            if candidate is None:return
            self.road_commit(candidate,'Delete road');self.road_reset_draft();self.redraw();self.queue_project_autosave();self.road_message.set('Road deleted.')
        except (ValueError,TypeError) as e:self.road_message.set(str(e))

    def road_insert(self):
        s=self.road_list.curselection()
        if not s or len(self.road_points)>=MAX_POINTS:return
        i=s[0]
        if i+1>=len(self.road_points):self.road_message.set('Select a point before the end to insert a midpoint.');return
        self.road_replace=None;a,b=self.road_points[i:i+2];self.road_points.insert(i+1,tuple((x+y)/2 for x,y in zip(a,b)));self.road_refresh();self.road_list.selection_clear(0,'end');self.road_list.selection_set(i+1);self.road_point_selected()

    def road_project(self,x,y):
        if self.mode.get()=='3D terrain':return self.view.camera.project(x,y,self.world.height(x,y)+16)[:2]
        if self.mapbox:
            x0,y0,side=self.mapbox;lim=self.world.size*4096;return x0+x/lim*side,y0+side-y/self.world.extent[1]*side
        return None

    def road_draw_saved(self,active):
        if self.mode.get()=='Map' and not self.mapbox:return
        c=self.canvas
        for i,r in enumerate(self.world.roads):
            if active and i==self.road_index:continue
            pts=r['points'];path=centerline(self.world,pts,r['settings']['smooth']);length=sum(math.dist(a[:2],b[:2]) for a,b in zip(path,path[1:]));parts=list(segments(path,max(512,length/500)));sampled=[parts[0][0]]+[b for _,b in parts] if parts else path;line=[v for p in sampled for v in self.road_project(*p[:2])]
            if len(line)>=4:c.create_line(*line,fill='#81b5d2',width=2,dash=(5,3),tags='road_saved')
            for j,p in enumerate(pts):
                x,y=self.road_project(*p);c.create_oval(x-5,y-5,x+5,y+5,fill='#b3d5e8',outline='#18222a',tags='road_saved');c.create_text(x+9,y-9,text=f'{i+1}.{j+1}',fill='#e3e8ef',tags='road_saved')
            if pts:
                x,y=self.road_project(*pts[0]);c.create_text(x+11,y+12,text=r['name'],anchor='nw',fill='#b3d5e8',tags='road_saved')

    def road_pointer_down(self,e,p):
        if not self.road_current():self.road_dialog()
        # Preserve the old explicit Move point command if selected.
        if self.road_replace is not None:
            if p:self.road_click(self.snap_xy(p))
            return
        # Prioritize the active draft's handles; other roads may overlap.
        candidates=[]
        for j,q in enumerate(self.road_points):
            xy=self.road_project(*q)
            if xy:candidates.append((math.dist((e.x,e.y),xy),0,j))
        if self.road_show.get():
            for i,r in enumerate(self.world.roads):
                if i==self.road_index:continue
                for j,q in enumerate(r['points']):
                    xy=self.road_project(*q)
                    if xy:candidates.append((math.dist((e.x,e.y),xy),i+1,j))
        near=min((q for q in candidates if q[0]<=12),key=lambda q:(q[1]!=0,q[0]),default=None)
        if near:
            _,i,j=near
            if i and not self.road_load(i-1):return
            self.road_list.selection_clear(0,'end');self.road_list.selection_set(j);self.road_list.see(j);self.road_drag_index=j;self.road_sync_coordinates();self.road_preview();self.road_message.set(f'Drag waypoint {j+1}; Apply road to save.');return
        if not self.road_points and self.road_show.get():
            hit=[]
            for i,r in enumerate(self.world.roads):
                path=centerline(self.world,r['points'],r['settings']['smooth']);screen=[self.road_project(*q[:2]) for q in path]
                for a,b in zip(screen,screen[1:]):
                    if a is None or b is None:continue
                    dx=b[0]-a[0];dy=b[1]-a[1];t=max(0,min(1,((e.x-a[0])*dx+(e.y-a[1])*dy)/max(1e-9,dx*dx+dy*dy)))
                    hit.append((math.hypot(e.x-a[0]-t*dx,e.y-a[1]-t*dy),i))
            if hit and min(hit)[0]<=8:self.road_load(min(hit)[1]);return
        if p:self.road_click(self.snap_xy(p))

    def road_pointer_drag(self,e):
        if self.road_drag_index is None or not self.road_current():return
        p=self.coords(e)
        if p is None:return
        i=self.road_drag_index;self.road_points[i]=self.snap_xy(p);self.road_refresh()

    def road_pointer_up(self):
        self.road_drag_index=None
