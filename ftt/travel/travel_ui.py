"""A single project travel workspace. No change to binary teleport encoding."""
import math
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from ftt.travel.travel import locations,door_rows,endpoints,lookup,set_link,warnings
from design_ui import BG,FG,ACC,SELECT
from asset_visuals import RowVisuals,entry_for

class GeneratedEntrances(ttk.Frame):
    def __init__(self,app,manager,parent):
        super().__init__(parent);self.app=app;self.manager=manager
        cell_slot=door_slot=None
        self.cell_slot=cell_slot;self.door_slot=door_slot;self.loading=False;self.draft=False;self.drafts={};self.bounds_world=None;self.zoom=1.;self.cx,self.cy=(v/2 for v in app.world.extent);self.pan=None;self.render_id=None;self.marker_positions=[];self.query=tk.StringVar(self);self.filter=tk.StringVar(self,value='All locations');self.summary=tk.StringVar(self);self.status=tk.StringVar(self);self.detail=tk.StringVar(self);self.values={k:tk.StringVar(self) for k in ('label','x','y','offset','angle','distance')}
        header=ttk.Frame(self,padding=(12,8));header.pack(fill='x');ttk.Label(header,textvariable=self.summary,style='Hint.TLabel').pack(anchor='w');ttk.Label(header,text='Optional: generate an exterior door for an existing interior door. For two already placed doors, use Project doors.',style='Hint.TLabel',wraplength=800).pack(anchor='w')
        body=ttk.Panedwindow(self,orient='horizontal');body.pack(fill='both',expand=True,padx=10,pady=5)
        left=ttk.Frame(body,padding=5);right=ttk.Frame(body,padding=5);body.add(left,weight=2);body.add(right,weight=4)
        ttk.Label(left,text='Your project locations',style='Section.TLabel').pack(anchor='w');search=ttk.Entry(left,textvariable=self.query);search.pack(fill='x',pady=4);app.tooltips.attach(search,'Search your interior names, Editor IDs, door assets and entrance names')
        ttk.Combobox(left,textvariable=self.filter,state='readonly',values=('All locations','Unconnected','Connected','Has unlinked doors','No doors placed')).pack(fill='x',pady=(0,4))
        self.cells=self.tree(left,('state','doors'),('Status','Doors'),(105,75),3);self.cells.heading('#0',text='Interior');self.cells.column('#0',width=170,minwidth=120);self.cells.bind('<<TreeviewSelect>>',self.choose_cell)
        actions=ttk.Frame(left);actions.pack(fill='x',pady=4);ttk.Button(actions,text='New location…',command=self.new_interior).pack(side='left',fill='x',expand=True);ttk.Button(actions,text='Open interior',command=self.open_interior).pack(side='left',fill='x',expand=True,padx=(4,0));ttk.Button(actions,text='Copy COC',command=self.copy_coc).pack(side='left',fill='x',expand=True,padx=(4,0))
        ttk.Label(left,text='Doors in selected interior',style='Section.TLabel').pack(anchor='w',pady=(8,3));self.doors=self.tree(left,('state',),('Status',),(110,),3);self.doors.heading('#0',text='Placed door / entrance');self.doors.column('#0',width=250,minwidth=140);self.doors.bind('<<TreeviewSelect>>',self.choose_door);self.doors.bind('<Double-Button-1>',lambda e:self.open_interior());self.doors.visuals=RowVisuals(self.doors,app,self.row_asset)
        ttk.Label(left,textvariable=self.detail,wraplength=360,style='Hint.TLabel').pack(fill='x',pady=4)
        ttk.Label(right,text='Exterior entrance',style='Section.TLabel').pack(anchor='w');bar=ttk.Frame(right);bar.pack(fill='x',pady=3)
        for text,fn in [('Fit world',self.fit),('Center entrance',self.center),('Camera center',self.camera_center),('Selected object',self.selected_object)]:ttk.Button(bar,text=text,command=fn).pack(side='left',padx=(0,3))
        self.map=tk.Canvas(right,bg='#151b22',highlightthickness=0,height=120);self.map.pack(fill='both',expand=True);self.map.bind('<Configure>',lambda e:self.schedule());self.map.bind('<Button-1>',self.map_click);self.map.bind('<B1-Motion>',self.map_click);self.map.bind('<MouseWheel>',self.wheel);self.map.bind('<Button-4>',lambda e:self.zoom_at(e,1.25));self.map.bind('<Button-5>',lambda e:self.zoom_at(e,.8));self.map.bind('<Button-2>',self.pan_start);self.map.bind('<B2-Motion>',self.pan_move);self.map.bind('<Button-3>',self.pick_marker)
        ttk.Label(right,text='Click or drag to position • Wheel to zoom • Middle drag to pan • Right-click a purple marker to select it',style='Hint.TLabel',wraplength=650).pack(anchor='w',pady=3)
        form=ttk.Frame(right);form.pack(fill='x'); labels={'label':'Entrance name','x':'Exterior X','y':'Exterior Y','offset':'Height above terrain','angle':'Facing (degrees)','distance':'Arrival distance'}
        self.entries={};self.reverse={side:tk.BooleanVar(self) for side in ('inside','outside')};self.turn={side:tk.BooleanVar(self) for side in self.reverse};self.previews={}
        for i,(key,var) in enumerate(self.values.items()):
            row=i//2;col=(i%2)*2;ttk.Label(form,text=labels[key]).grid(row=row,column=col,sticky='w',padx=(0,6),pady=2);en=ttk.Entry(form,textvariable=var,width=13);en.grid(row=row,column=col+1,sticky='ew',padx=(0,10),pady=2);self.entries[key]=en;var.trace_add('write',self.changed)
        form.columnconfigure(1,weight=1);form.columnconfigure(3,weight=1)
        for side,parent in [('inside',left),('outside',right)]:
            bar=ttk.Frame(parent);bar.pack(fill='x');ttk.Checkbutton(bar,text='Other side',variable=self.reverse[side]).pack(side='left');ttk.Checkbutton(bar,text='Turn player 180°',variable=self.turn[side]).pack(side='left',padx=4);self.reverse[side].trace_add('write',self.changed);self.turn[side].trace_add('write',self.changed);c=tk.Canvas(parent,bg='#151b22',height=85,highlightthickness=0);c.pack(fill='x');c.bind('<Configure>',lambda e:self.draw_previews());self.previews[side]=c
        actions=ttk.Frame(right);actions.pack(side='bottom',fill='x',pady=3,before=self.map);self.apply_btn=ttk.Button(actions,text='Save two-way connection',style='Accent.TButton',command=self.apply);self.apply_btn.pack(side='left');self.remove_btn=ttk.Button(actions,text='Remove link',command=self.remove);self.remove_btn.pack(side='left',padx=5);ttk.Button(actions,text='Show exterior',command=self.show_exterior).pack(side='right')
        footer=ttk.Frame(self,padding=(12,6));footer.pack(side='bottom',fill='x',before=body);ttk.Label(footer,textvariable=self.status,foreground=ACC,wraplength=720).pack(side='left',fill='x',expand=True)
        self.query.trace_add('write',self.refresh_locations);self.filter.trace_add('write',self.refresh_locations);self.refresh_locations();search.focus_set()
    def tree(self,parent,cols,heads,widths,height):
        f=ttk.Frame(parent);f.pack(fill='both',expand=True);tree=ttk.Treeview(f,columns=cols,show='tree headings',selectmode='browse',height=height);scroll=ttk.Scrollbar(f,command=tree.yview);tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
        for c,h,w in zip(cols,heads,widths):tree.heading(c,text=h);tree.column(c,width=w,minwidth=55,stretch=False)
        tree.tag_configure('connected',foreground='#93c7a5');tree.tag_configure('pending',foreground='#e5c18a');return tree
    def row_asset(self,iid):
        _,o=lookup(self.app.world,self.cell_slot,int(iid))
        return entry_for(self.app,o['base']) if o else None
    def selected(self):return lookup(self.app.world,self.cell_slot,self.door_slot)
    def refresh_locations(self,*_):
        if self.loading:return
        self.loading=True
        w=self.app.world;m=self.app.game_master;rows=locations(w,m,self.query.get(),self.filter.get());self.cells.delete(*self.cells.get_children());valid=[]
        for c,n,l in rows:
            s=c['slot'];valid.append(s);state='Connected' if l else 'Unconnected' if n else 'No doors';self.cells.insert('','end',iid=str(s),text=c['name'],values=(state,f'{l}/{n}'),tags=('connected' if l else 'pending',))
        self.summary.set(f'{len(w.interiors)} project interiors  ·  {len(endpoints(w))} generated entrances  ·  {len(rows)} shown  ·  {len(self.drafts)} unsaved')
        if self.cell_slot not in valid:self.cell_slot=valid[0] if valid else None;self.door_slot=None
        if self.cell_slot is not None:self.cells.selection_set(str(self.cell_slot));self.cells.see(str(self.cell_slot))
        self.loading=False;self.refresh_doors()
    def refresh_doors(self):
        self.loading=True;c,o=self.selected();self.doors.delete(*self.doors.get_children());rows=door_rows(self.app.world,self.app.game_master,c) if c else [];ids=[]
        from ftt.travel.door_network import pairs
        paired=pairs(self.app.world)
        for o,e in rows:
            s=o['slot'];ids.append(s);l=o.get('link');name=(l or {}).get('label') or getattr(e,'name','') or getattr(e,'edid','') or f"Missing asset {o['base']:08X}";self.doors.insert('','end',iid=str(s),text=f'{s:03} · {name}',values=('Generated' if l else 'Home linked' if o.get('original_home_link') else 'Placed pair' if (self.cell_slot,s) in paired else 'Unlinked',),tags=('connected' if l or o.get('original_home_link') or (self.cell_slot,s) in paired else 'pending',))
        if self.door_slot not in ids:self.door_slot=ids[0] if ids else None
        if self.door_slot is not None:self.doors.selection_set(str(self.door_slot));self.doors.see(str(self.door_slot))
        self.loading=False;self.load_fields()
    def choose_cell(self,e=None):
        if self.loading:return
        s=self.cells.selection();new=int(s[0]) if s else None
        if new==self.cell_slot:return
        self.cell_slot=new;self.door_slot=None;self.refresh_doors()
    def choose_door(self,e=None):
        if self.loading:return
        s=self.doors.selection();new=int(s[0]) if s else None
        if new==self.door_slot:return
        self.door_slot=new;self.load_fields()
    def load_fields(self):
        c,o=self.selected();self.loading=True;lim=self.app.world.size*4096;cam=self.app.view.camera
        link=self.drafts.get((self.cell_slot,self.door_slot)) or (o.get('link') if o else None) or dict(label='',x=round(max(200,min(lim-200,cam.x)),2),y=round(max(200,min(self.app.world.extent[1]-200,cam.y)),2),offset=0,angle=0,distance=160)
        from ftt.travel.door_network import pairs
        paired=(self.cell_slot,self.door_slot) in pairs(self.app.world) or bool(o and o.get('original_home_link'))
        for key,var in self.values.items():var.set(str(link.get(key,'')) if o else '');self.entries[key].configure(state='normal' if o and not paired else 'disabled')
        for side in self.reverse:
            self.reverse[side].set(bool(link.get('reverse_'+side)));self.turn[side].set(bool(link.get('turn_'+side)))
        self.apply_btn.state(['!disabled'] if o and not paired else ['disabled']);self.remove_btn.state(['!disabled'] if o and o.get('link') else ['disabled']);self.loading=False;self.draft=(self.cell_slot,self.door_slot) in self.drafts
        self.detail.set('Create an interior using the Interiors workspace.' if not c else 'No doors placed. Open this interior and place a door from the Doors category.' if not o else f"Interior door: X {o['x']:.1f}  Y {o['y']:.1f}  Z {o['offset']:.1f}  ·  {o['angle']:.0f}°")
        self.status.set('Already linked to a placed door. Use Project doors.' if paired else 'Unsaved entrance changes — click Save two-way connection.' if self.draft else 'Saved connection. Edit its exterior endpoint and save again.' if o and o.get('link') else 'Position the entrance, then save the two-way connection.' if o else 'Select a location containing a door.');self.schedule()
    def changed(self,*_):
        if self.loading:return
        self.draft=True;self.drafts[(self.cell_slot,self.door_slot)]=self.get_values();self.summary.set(f'{len(self.app.world.interiors)} project interiors  ·  {len(endpoints(self.app.world))} generated entrances  ·  {len(self.cells.get_children())} shown  ·  {len(self.drafts)} unsaved');self.status.set('Unsaved entrance changes — click Save two-way connection.');self.schedule()
    def get_values(self):return {**{k:v.get() for k,v in self.values.items()},**{'reverse_'+k:v.get() for k,v in self.reverse.items()},**{'turn_'+k:180 if v.get() else 0 for k,v in self.turn.items()}}
    def apply(self):
        c,o=self.selected()
        if not o:return
        try:
            self.app.snapshot_scene('Save travel connection');set_link(self.app.world,self.app.game_master,self.cell_slot,self.door_slot,self.get_values())
        except (ValueError,KeyError,TypeError) as e:
            self.app.history_pending=None;self.status.set(str(e));return
        self.drafts.pop((self.cell_slot,self.door_slot),None);self.app.finish_edit();self.app.dirty=True;self.app.queue_project_autosave();self.loading=True;self.filter.set('All locations');self.query.set('');self.loading=False;self.refresh_locations();c,o=self.selected();self.status.set('Connection saved. '+ ' · '.join(warnings(self.app.world,c,o,o.get('link')) if o else []));self.refresh_editor();self.app.redraw();self.manager.refresh()
    def remove(self):
        c,o=self.selected()
        if not o or not o.get('link'):return
        if not messagebox.askyesno('Remove connection','Remove the exterior entrance and two-way link? The placed interior door will remain.',parent=self.manager):return
        self.app.snapshot_scene('Remove travel connection')
        try:set_link(self.app.world,self.app.game_master,self.cell_slot,self.door_slot,None)
        except ValueError as e:self.app.history_pending=None;self.status.set(str(e));return
        self.drafts.pop((self.cell_slot,self.door_slot),None);self.app.finish_edit();self.app.dirty=True;self.app.queue_project_autosave();self.refresh_locations();self.refresh_editor();self.app.redraw();self.manager.refresh()
    def history(self,redo):self.manager.history(redo)
    def refresh_editor(self):
        win=self.app.interior_window
        if win and win.winfo_exists():win.refresh()
    def discard_ok(self):return not self.drafts or messagebox.askyesno('Unsaved entrances','Discard all unsaved entrance changes?',parent=self.manager)
    def cancel_render(self):
        if self.render_id is not None:self.after_cancel(self.render_id);self.render_id=None
    def close(self,force=False):return self.manager.close(force)
    def new_interior(self):
        return self.app.locations.new_location('Interior',lambda:self.refresh_locations() if self.winfo_exists() else None)
    def open_interior(self):
        c,o=self.selected()
        if not c:return
        slot=c['slot'];door=o['slot'] if o else None
        win=self.app.open_interiors(slot)
        if win:win.cell_slot=slot;win.obj_slot=door;win.refresh();win.fit();win.focus_object();win.lift();win.canvas.focus_set()
    def show_exterior(self):
        try:x,y=float(self.values['x'].get()),float(self.values['y'].get());lim=self.app.world.size*4096
        except ValueError:return
        if not (0<=x<lim and 0<=y<self.app.world.extent[1]):return
        if self.app.locations.open((self.app.world.world_slot,-1)):
            self.app.focus(x,y);self.app.lift();self.app.canvas.focus_set()
    def copy_coc(self):
        c,o=self.selected()
        if c:self.clipboard_clear();self.clipboard_append('coc '+c['edid']);self.status.set('Copied teleport command: coc '+c['edid'])
    def set_xy(self,x,y):
        if not self.selected()[1] or 'disabled' in self.apply_btn.state():return
        lim=self.app.world.size*4096;self.values['x'].set(f'{max(0,min(lim-.01,x)):.2f}');self.values['y'].set(f'{max(0,min(self.app.world.extent[1]-.01,y)):.2f}')
    def camera_center(self):self.set_xy(self.app.view.camera.x,self.app.view.camera.y);self.center()
    def selected_object(self):
        i=self.app.selected
        if i is None or not 0<=i<len(self.app.world.objects):self.status.set('Select an exterior object in World Builder first.');return
        o=self.app.world.objects[i];self.set_xy(o['x'],o['y']);self.center()
    def fit(self):self.zoom=1.;self.cx,self.cy=(v/2 for v in self.app.world.extent);self.schedule()
    def center(self):
        try:x,y=float(self.values['x'].get()),float(self.values['y'].get())
        except ValueError:return
        if math.isfinite(x) and math.isfinite(y):self.cx=x;self.cy=y;self.zoom=max(self.zoom,min(32,max(self.app.world.dimensions)*4));self.schedule()
    def scale(self):return max(1,min(self.map.winfo_width(),self.map.winfo_height())-20)*self.zoom/(max(self.app.world.dimensions)*4096)
    def project(self,x,y):
        s=self.scale();return self.map.winfo_width()/2+(x-self.cx)*s,self.map.winfo_height()/2-(y-self.cy)*s
    def unproject(self,x,y):
        s=self.scale();return self.cx+(x-self.map.winfo_width()/2)/s,self.cy-(y-self.map.winfo_height()/2)/s
    def map_click(self,e):self.set_xy(*self.unproject(e.x,e.y))
    def zoom_at(self,e,factor):
        x,y=self.unproject(e.x,e.y);self.zoom=max(1,min(128,self.zoom*factor));nx,ny=self.unproject(e.x,e.y);self.cx+=x-nx;self.cy+=y-ny;self.schedule();return 'break'
    def wheel(self,e):return self.zoom_at(e,1.25 if e.delta>0 else .8)
    def pan_start(self,e):self.pan=(e.x,e.y,self.cx,self.cy)
    def pan_move(self,e):
        if self.pan:
            x,y,cx,cy=self.pan;self.cx=cx-(e.x-x)/self.scale();self.cy=cy+(e.y-y)/self.scale();self.schedule()
    def pick_marker(self,e):
        if not self.marker_positions:return
        dist,c,o=min((math.hypot(e.x-x,e.y-y),cs,os) for x,y,cs,os in self.marker_positions)
        if dist>14:return
        self.loading=True;self.query.set('');self.filter.set('All locations');self.loading=False;self.cell_slot=c;self.door_slot=o;self.refresh_locations()
    def schedule(self):
        if self.render_id is None:self.render_id=self.after(35,self.draw)
    def draw_previews(self):
        from ftt.travel.landing_visual import transform,local_preview
        cell,o=self.selected();w=self.app.world
        try:
            x,y,h,a,d=(float(self.values[k].get()) for k in ('x','y','offset','angle','distance'))
            if not o or not all(map(math.isfinite,(x,y,h,a,d))) or not 16<=d<=2048:raise ValueError()
            for side,door,objects in [('inside',(o['x'],o['y'],o['offset'],o['angle']),cell['objects']),('outside',(x,y,w.height(x,y)+h,a),w.objects)]:
                arr=transform(*door,-d if self.reverse[side].get() else d,180 if self.turn[side].get() else 0);local_preview(self.previews[side],door,arr,objects,'Arrival • '+('interior' if side=='inside' else 'exterior'))
        except (ValueError,TypeError):
            for c in self.previews.values():c.delete('all');c.create_text(8,8,text='Select a door and valid coordinates',anchor='nw',fill='#a5b2bf')
    def draw(self):
        self.draw_previews();self.render_id=None;m=self.map;w=self.app.world;lim=w.size*4096;m.delete('all');self.marker_positions=[];width=m.winfo_width();height=m.winfo_height();s=self.scale();a,b=self.unproject(0,height);d,e=self.unproject(width,0);step=max(128,math.ceil(14/s/128)*128)
        if self.bounds_world is not w:self.bounds_world=w;self.bounds=__import__('paged_terrain').elevation_bounds(w.heights)
        lo,hi=self.bounds;span=max(1,hi-lo)
        for y in range(max(0,int(b//step)*step),min(w.extent[1],int(e)+step),step):
            for x in range(max(0,int(a//step)*step),min(lim,int(d)+step),step):
                v=(w.height(x,y)/8-lo)/span;col='#%02x%02x%02x'%(int(65+100*v),int(80+95*v),int(66+65*v));px,py=self.project(x,y);qx,qy=self.project(min(lim,x+step),min(w.extent[1],y+step));m.create_rectangle(px,qy,qx+1,py+1,fill=col,outline='')
        for i in range(w.size+1):
            x,y=self.project(i*4096,0);_,top=self.project(0,w.extent[1]);m.create_line(x,y,x,top,fill='#78857c',dash=(2,3))
        for i in range(w.height_cells+1):
            left,_=self.project(0,0);right,_=self.project(lim,0);_,yy=self.project(0,i*4096);m.create_line(left,yy,right,yy,fill='#78857c',dash=(2,3))
        for o in w.objects:
            x,y=self.project(o['x'],o['y'])
            if 0<=x<=width and 0<=y<=height:m.create_rectangle(x-2,y-2,x+2,y+2,fill='#e2e3dc',outline='')
        for c,o,l in endpoints(w):
            x,y=self.project(l['x'],l['y'])
            if 0<=x<=width and 0<=y<=height:
                self.marker_positions.append((x,y,c['slot'],o['slot']));m.create_rectangle(x-5,y-7,x+5,y+7,outline='#d6b4f4',width=2);m.create_text(x+9,y-8,text=l.get('label') or c['name'],anchor='w',fill='#e5cff9')
        if self.selected()[1]:
            try:x,y,angle,dist,off=(float(self.values[k].get()) for k in ('x','y','angle','distance','offset'))
            except ValueError:return
            if all(map(math.isfinite,(x,y,angle,dist,off))) and 0<=x<lim and 0<=y<self.app.world.extent[1] and 16<=dist<=2048:
                from ftt.travel.landing_visual import transform,draw_marker
                px,py=self.project(x,y);door=(x,y,w.height(x,y)+off,angle);arr=transform(*door,-dist if self.reverse['outside'].get() else dist,180 if self.turn['outside'].get() else 0);draw_marker(m,lambda x,y,z:self.project(x,y),door,arr,label='');m.create_oval(px-8,py-8,px+8,py+8,outline='#8ee5b2',width=2);m.create_text(px+11,py+12,text='Proposed' if self.draft else 'Selected',anchor='w',fill='#b6f4d0')
        m.create_text(10,10,text=f'N ↑   {self.zoom:.1f}×  ·  Purple: saved  ·  Green: selected',anchor='nw',fill=FG)
