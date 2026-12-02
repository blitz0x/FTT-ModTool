"""One actionable house-to-interior workflow with visual model placement."""
import math
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
from window_policy import EditorWindow,center_dialog
from guided_workflows import scope
from multiworld import worlds
from asset_visuals import choose_asset,SelectionVisual
from ftt.construction.player_home import houses,transform,build_home,home_interior_objects
from ftt.travel.door_network import is_door,is_travel_door
from ftt.actors.npc_guided_ui import RegionChoice
from ftt.projects.project_landing_ui import project_scene
from vanilla_interior_ui import VanillaInteriorPicker


class PlayerHomeWizard(EditorWindow):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.creation_task='home';self.project_scope=scope(app);self.master_data=app.game_master;self.revision=getattr(app,'workspace_revision',0)
        self.title('Create a player home');self.geometry('920x700');self.minsize(680,480);self.transient(app)
        self.house=None;self.door=None;self.layout=None;self.inside_new=None;self.inside_asset=None;self.inside_slots={};self.slot=None;self.original_cell=None;self.house_pose=None;self.door_pose=None
        self.name=tk.StringVar(self,value='My home');self.location=tk.StringVar(self);self.inside=tk.StringVar(self);self.reverse=tk.BooleanVar(self);self.remove_extra_doors=tk.BooleanVar(self,value=True);self.cleanup_label=tk.StringVar(self);self.status=tk.StringVar(self)
        outer=ttk.Frame(self,padding=12);outer.pack(fill='both',expand=True)
        bar=ttk.Frame(outer);bar.pack(side='bottom',fill='x');ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');self.finish_btn=ttk.Button(bar,text='Create connected home',style='Accent.TButton',command=self.submit);self.finish_btn.pack(side='right',padx=6);ttk.Label(outer,textvariable=self.status,style='Hint.TLabel',wraplength=760).pack(side='bottom',fill='x',pady=4)
        from design_ui import ScrollPanel
        self.scroll=ScrollPanel(outer,width=880,padding=4);self.scroll.pack(fill='both',expand=True);f=self.scroll.content
        ttk.Label(f,text='Create a player home',style='Title.TLabel').pack(anchor='w');ttk.Label(f,text='Choose a house, put it outdoors, and connect its front door to a furnished indoor area. The house and its linked doors are created when you finish.',style='Hint.TLabel',wraplength=760).pack(fill='x',pady=(4,10))
        ttk.Label(f,text='Name shown in the game').pack(anchor='w');ttk.Entry(f,textvariable=self.name).pack(fill='x',pady=(2,8))
        ttk.Label(f,text='1. Where should the house go?',style='Section.TLabel').pack(anchor='w');r=ttk.Frame(f);r.pack(fill='x',pady=4);self.locbox=ttk.Combobox(r,textvariable=self.location,state='readonly');self.locbox.pack(side='left',fill='x',expand=True);self.locbox.bind('<<ComboboxSelected>>',self.change_location);ttk.Button(r,text='New outdoor area…',command=self.new_exterior).pack(side='right',padx=(6,0))
        self.map_btn=ttk.Button(f,text='Choose original Mojave location on map…',command=self.choose_original);self.map_btn.pack(anchor='w',pady=(2,4));self.place_hint=ttk.Label(f,text='Choose a project outdoor area or a spot in the original Mojave. A new outdoor area is saved separately.',style='Hint.TLabel',wraplength=760);self.place_hint.pack(anchor='w')
        body=ttk.Frame(f);body.pack(fill='both',expand=True,pady=8);left=ttk.Frame(body);left.pack(side='left',fill='both',expand=True);right=ttk.Frame(body,width=250,height=330);right.pack(side='right',fill='y',padx=(12,0));right.pack_propagate(False)
        self.house_label=tk.StringVar(self,value='No house selected');self.door_label=tk.StringVar(self,value='No entrance selected');self.layout_label=tk.StringVar(self,value='No indoor layout selected')
        ttk.Label(left,text='2. Choose and place a house',style='Section.TLabel').pack(anchor='w');ttk.Label(left,textvariable=self.house_label,wraplength=400).pack(anchor='w');r=ttk.Frame(left);r.pack(fill='x',pady=3);ttk.Button(r,text='Browse houses…',command=self.choose_house).pack(side='left');ttk.Button(r,text='Other buildings…',command=lambda:self.choose_house(True)).pack(side='left',padx=(4,0));self.place_house_btn=ttk.Button(r,text='Place house…',command=lambda:self.place_house(advance=True));self.place_house_btn.pack(side='left',padx=5)
        ttk.Label(left,text='3. Add the front door',style='Section.TLabel').pack(anchor='w',pady=(10,0));ttk.Label(left,textvariable=self.door_label,wraplength=400).pack(anchor='w');r=ttk.Frame(left);r.pack(fill='x',pady=3);self.choose_door_btn=ttk.Button(r,text='Choose door…',command=self.choose_door);self.choose_door_btn.pack(side='left');self.place_door_btn=ttk.Button(r,text='Place front door…',command=self.place_door);self.place_door_btn.pack(side='left',padx=5);ttk.Checkbutton(left,text='Exit on the opposite side of the front door',variable=self.reverse).pack(anchor='w');ttk.Label(left,text='Put the door against the entrance. The player will arrive beside it when leaving the house.',style='Hint.TLabel',wraplength=400).pack(anchor='w')
        ttk.Label(left,text='4. Choose the inside of your home',style='Section.TLabel').pack(anchor='w',pady=(10,0));ttk.Label(left,textvariable=self.layout_label,wraplength=400).pack(anchor='w');self.layout_btn=ttk.Button(left,text='Browse original indoor layouts…',command=self.choose_layout);self.layout_btn.pack(anchor='w',pady=3);self.inside_box=ttk.Combobox(left,textvariable=self.inside,state='readonly');self.inside_box.pack(fill='x',pady=3);self.inside_box.bind('<<ComboboxSelected>>',lambda e:self.inside_changed());self.inside_asset_btn=ttk.Button(left,text='Choose / change indoor door model…',command=self.choose_inside_asset);self.inside_asset_btn.pack(anchor='w',pady=3);self.inside_asset_label=tk.StringVar(self,value='');ttk.Label(left,textvariable=self.inside_asset_label,style='Hint.TLabel',wraplength=400).pack(anchor='w');self.inside_btn=ttk.Button(left,text='Place a new indoor door…',command=self.place_inside);self.inside_btn.pack(anchor='w');self.inspect_btn=ttk.Button(left,text='Preview indoor entrance…',command=self.inspect_inside);self.inspect_btn.pack(anchor='w',pady=3)
        ttk.Checkbutton(left,text='Remove unused interior doors',variable=self.remove_extra_doors,command=self.refresh).pack(anchor='w',pady=(6,0));ttk.Label(left,textvariable=self.cleanup_label,style='Hint.TLabel',wraplength=400).pack(anchor='w')
        ttk.Label(right,text='House model',style='Section.TLabel').pack(anchor='w');self.visual=SelectionVisual(right,app,lambda:self.house,height=180);self.visual.pack(fill='both',expand=True);ttk.Label(right,text='Drag to rotate · wheel to zoom',style='Hint.TLabel',wraplength=240).pack(anchor='w')
        from ftt.travel.map_markers import ICONS,AVAILABILITY
        self.fast_travel=tk.BooleanVar(self,value=False);self.marker_name=tk.StringVar(self);self.marker_icon=tk.StringVar(self,value='Settlement');self.marker_availability=tk.StringVar(self,value='Discover by visiting')
        section=ttk.LabelFrame(f,text='5. Fast travel (optional)',padding=8);section.pack(fill='x',pady=(6,0))
        ttk.Checkbutton(section,text='Create a named Pip-Boy fast travel destination',variable=self.fast_travel).pack(anchor='w')
        ttk.Label(section,text='Leave the map name blank to use the home name. The arrival starts outside the front door; adjust it in Travel → Map markers.',style='Hint.TLabel',wraplength=740).pack(anchor='w',pady=4)
        r=ttk.Frame(section);r.pack(fill='x');ttk.Label(r,text='Map name').pack(side='left');self.marker_name_entry=ttk.Entry(r,textvariable=self.marker_name);self.marker_name_entry.pack(side='left',fill='x',expand=True,padx=6)
        r=ttk.Frame(section);r.pack(fill='x',pady=4);ttk.Label(r,text='Icon').pack(side='left');self.marker_icon_box=ttk.Combobox(r,textvariable=self.marker_icon,values=list(ICONS),state='readonly',width=15);self.marker_icon_box.pack(side='left',padx=6);ttk.Label(r,text='Availability').pack(side='left');self.marker_availability_box=ttk.Combobox(r,textvariable=self.marker_availability,values=list(AVAILABILITY),state='readonly');self.marker_availability_box.pack(side='left',fill='x',expand=True,padx=6)
        def marker_state(*_):
            self.marker_name_entry.configure(state='normal' if self.fast_travel.get() else 'disabled')
            for b in (self.marker_icon_box,self.marker_availability_box):b.configure(state='readonly' if self.fast_travel.get() else 'disabled')
        self.fast_travel.trace_add('write',marker_state);marker_state()
        self.scroll.bind_children()
        self.name.trace_add('write',lambda *_:self.refresh());self.refresh_locations();self.bind('<Escape>',lambda e:self.destroy());center_dialog(self,app);self.grab_set()
    def current(self):return scope(self.app)==self.project_scope and self.app.game_master is self.master_data and getattr(self.app,'workspace_revision',0)==self.revision
    def refresh_locations(self):
        ws=worlds(self.app.world);self.locations={f'{w.name} · Outdoor area {s+1}':s for s,w in ws.items() if not w.draft_anchor};self.locbox.configure(values=list(self.locations));key=next((k for k,v in self.locations.items() if v==self.slot),None) or next((k for k,v in self.locations.items() if v==self.app.world.world_slot),None) or next(iter(self.locations),'');self.location.set(key);self.change_location()
    def change_location(self,e=None):
        slot=self.locations.get(self.location.get())
        if self.location.get().startswith('Original · ') and self.original_cell is not None:return
        if slot!=self.slot or self.original_cell is not None:self.slot=slot;self.original_cell=None;self.house_pose=self.door_pose=None
        self.refresh()
    def choose_original(self):
        from mojave_map_ui import MojaveMap
        if not getattr(self.master_data,'mojave_cells',{}):self.status.set('No Mojave map data is available. Check game setup.');return
        def accept(xy):
            from original_locations import checked,persistent_sources
            cid=self.master_data.mojave_cells[xy].id
            try:v=checked(self.master_data,cid);persistent_sources(self.master_data,cid)
            except ValueError as exc:self.status.set(str(exc));return
            if cid!=self.original_cell:self.house_pose=self.door_pose=None
            self.original_cell=cid;self.slot=self.app.world.world_slot;self.location.set('Original · '+v[0]);self.refresh();self.status.set('Mojave location chosen. Choose and place your house.')
        win=MojaveMap(self,self.master_data,accept,app=self.app);win.transient(self);center_dialog(win,self);return win
    def new_exterior(self):
        def created():
            if self.winfo_exists():self.revision=getattr(self.app,'workspace_revision',0);self.master_data=self.app.game_master;self.slot=self.app.world.world_slot;self.original_cell=None;self.house_pose=self.door_pose=None;self.refresh_locations();self.grab_set();self.lift()
        d=self.app.locations.new_location('Exterior',on_created=created,guided=True,exterior_only=True)
        if d is None:return
        d.bind('<Destroy>',lambda e:self.after_idle(self.restore_grab) if e.widget is d else None,add='+')
    def restore_grab(self):
        if self.winfo_exists():self.grab_set()
    def choose_house(self,all_buildings=False):
        entries=houses(self.master_data,all_buildings)
        if not entries:self.status.set('No matching complete building models found. Try Other buildings or check game setup.');return
        def chosen(e):
            self.house=e;self.house_pose=self.door_pose=None;self.refresh()
            if self.slot is not None:self.place_house(advance=True)
            else:self.status.set('House selected. Choose an outdoor area or use the Mojave map, then place the house.')
        return choose_asset(self,self.app,entries,chosen,title='Choose a house exterior')
    def choose_door(self):
        if not self.house_pose:return
        def chosen(e):self.door=e;self.door_pose=None;self.refresh();self.place_door()
        choose_asset(self,self.app,[e for e in self.master_data.entries.values() if is_travel_door(e) and e.model],chosen,title='Choose a front door')
    def place_house(self,advance=False):
        if self.house is None or self.slot is None:return
        w=None if self.original_cell is not None else worlds(self.app.world)[self.slot]
        def accepted(o):
            self.set_house(o)
            if advance and not self.door:self.choose_door()
        if self.original_cell is not None:return self.pick_model(self.house,'Place your house',accepted,initial=self.house_pose,original=True)
        if w.size>3 and self.house_pose is None:return RegionChoice(self,w,lambda p:self.pick_model(self.house,'Place your house',accepted,w,initial=p))
        return self.pick_model(self.house,'Place your house',accepted,w,initial=self.house_pose)
    def set_house(self,o):self.house_pose=o;self.door_pose=None;self.refresh();self.status.set('House placed. Choose its front door next.')
    def place_door(self):
        if not self.house_pose or not self.door:return
        w=None if self.original_cell is not None else worlds(self.app.world)[self.slot];return self.pick_model(self.door,'Place the front door on the house',self.set_door,w,initial=self.door_pose or self.house_pose,extra=[self.house_pose],original=self.original_cell is not None)
    def set_door(self,o):self.door_pose=o;self.refresh();self.status.set('Front door placed. Choose the indoor layout next.')
    def choose_layout(self):
        from ftt.construction.housing_templates_ui import HousingDialog
        return HousingDialog(self.app,on_choose=self.set_layout,owner=self)
    def set_layout(self,p):
        self.layout=p;self.inside_new=None;self.inside_asset=None;self.inside_slots={f'{self.master_data.entries[o["base"]].name or self.master_data.entries[o["base"]].edid} · Door {o["slot"]+1}':o['slot'] for i,o in enumerate(p.objects) if is_door(self.master_data,o) and not o.get('angle_x') and not o.get('angle_y')};self.inside_box.configure(values=list(self.inside_slots));nearest=min((o for o in p.objects if o['slot'] in self.inside_slots.values()),key=lambda o:math.hypot(o['x']-p.spawn[0],o['y']-p.spawn[1]),default=None);self.inside.set(next((k for k,v in self.inside_slots.items() if nearest and v==nearest['slot']),''));self.refresh()
    def inside_changed(self):self.inside_new=None;self.inside_asset=None;self.refresh()
    def indoor_object(self):
        if not self.layout:return None
        return self.inside_new or next((o for o in self.layout.objects if o['slot']==self.inside_slots.get(self.inside.get())),None)
    def choose_inside_asset(self):
        if not self.layout:return
        o=self.indoor_object();current=o['base'] if o else (self.inside_asset or self.door).id if (self.inside_asset or self.door) else None
        return choose_asset(self,self.app,[e for e in self.master_data.entries.values() if is_travel_door(e) and e.model],self.set_inside_asset,title='Choose an indoor door',selected_id=current)
    def set_inside_asset(self,e):
        if not self.layout or not is_travel_door(e) or not e.model:return
        self.inside_asset=e
        if self.inside_new is not None:self.inside_new=dict(self.inside_new,base=e.id)
        elif self.inside.get() in self.inside_slots:
            # Change only the chosen copied reference. Preserve its transform and slot.
            from dataclasses import replace
            slot=self.inside_slots[self.inside.get()];old=self.inside.get();new=f'{e.name or e.edid} · Door {slot+1}'
            self.layout=replace(self.layout,objects=[dict(o,base=e.id) if o['slot']==slot else o for o in self.layout.objects]);self.inside_slots={new if k==old else k:v for k,v in self.inside_slots.items()};self.inside_box.configure(values=list(self.inside_slots));self.inside.set(new)
        self.refresh()
    def cleaned_layout(self,placing_new=False):
        if not self.layout:return []
        slot=None if placing_new or self.inside_new is not None else self.inside_slots.get(self.inside.get())
        return home_interior_objects(self.master_data,self.layout.objects,slot,self.remove_extra_doors.get())
    def place_inside(self):
        if not self.layout or not self.door:return
        return self.pick_model(self.inside_asset or self.door,'Place the inside door',self.set_inside,None,initial=self.inside_new or tuple(self.layout.spawn[:3]),extra=self.cleaned_layout(placing_new=True))
    def inspect_inside(self):
        if not self.layout:return
        o=self.inside_new or next((o for o in self.layout.objects if o['slot']==self.inside_slots.get(self.inside.get())),None)
        if not o:return
        refs=[dict(v,ref=v['slot'],movable=False,disabled=False) for v in self.cleaned_layout()]
        if self.inside_new:refs.append(dict(o,ref=-10000,movable=False,disabled=False))
        vals={k:tk.StringVar(self,value='160' if k=='distance' else '0') for k in ('x','y','z','angle','distance','turn')}
        marker=dict(x=o['x'],y=o['y'],z=o['offset'],angle=o['angle'])
        route=SimpleNamespace(manager=self,app=self.app,npc_mode=True,preview_mode=True,npc_name='',values=vals,labels={'cell':tk.StringVar(self,value='Indoor entrance')},moves={},manual_landing=None,markers=lambda:[('Selected indoor door',marker)])
        win=VanillaInteriorPicker(route,-1,None,project_scene=(refs,None));win.title('Preview indoor entrance');win.transient(self);win.camera.x,win.camera.y,win.camera.z=o['x'],o['y'],o['offset'];win.camera.extent=1500;win.plane.set(str(o['offset']));win.cut.set(True);win.schedule();center_dialog(win,self);return win
    def set_inside(self,o):self.inside_new=o;self.inside.set('New indoor door');self.refresh()
    def pick_model(self,entry,title,callback,w=None,initial=None,extra=(),original=False):
        if not self.current():self.status.set('Project changed. Close and reopen this wizard.');return
        xy=None;cid=-1
        if original:
            from original_locations import checked
            cid=self.original_cell;xy=checked(self.master_data,cid)[2]
            if initial is None:initial=((xy[0]+.5)*4096,(xy[1]+.5)*4096,0)
        if isinstance(initial,dict):x,y,z,angle=(initial[k] for k in ('x','y','offset','angle'));z+=w.height(x,y) if w else 0
        else:
            x,y,z=initial or (w.size*2048,w.size*2048,0);z+=w.height(x,y) if w else 0;angle=0
        if w:refs,terrain=project_scene(w,(-1,None),(x,y,z))
        else:refs,terrain=[],None
        for i,o in enumerate(extra):
            r=dict(o,ref=-10000-i,movable=False,disabled=False)
            if w:r['offset']+=w.height(r['x'],r['y'])
            refs.append(r)
        def accept(p):
            if not self.current():raise ValueError('Project changed; reopen the wizard.')
            if original:
                from original_locations import validate_position
                validate_position(self.master_data,cid,p['x'],p['y'],p['offset'],p['angle'])
                result=dict(base=entry.id,x=p['x'],y=p['y'],offset=p['offset'],angle=p['angle']%360,scale=1.,angle_x=0.,angle_y=0.)
            else:result=transform(entry.id,p,w)
            self.after_idle(lambda:callback(result) if self.winfo_exists() else None)
        vals={k:tk.StringVar(self,value=str(v)) for k,v in dict(x=x,y=y,z=z,angle=angle,distance=96,turn=0).items()};route=SimpleNamespace(manager=self,app=self.app,npc_mode=True,asset_mode=True,placement_title=title,npc_name=entry.name or entry.edid,values=vals,labels={'cell':tk.StringVar(self,value=w.name if w else self.location.get() if original else 'Indoor layout')},moves={},manual_landing=None,accept_position=accept,focus_initial=True)
        win=VanillaInteriorPicker(route,cid,entry.id,mojave=xy,project_scene=None if original else (refs,terrain));
        if original:
            for r in refs:win.refs.append(r);win.originals[r['ref']]=dict(r)
            if initial is not None and not isinstance(initial,dict) and win.terrain:
                mesh,t=win.terrain;z=t['offset']+sum(mesh.bounds[2])/2;win.vars['z'].set(str(z))
        win.title(title);win.transient(self);win.camera.x,win.camera.y,win.camera.z=x,y,z;win.camera.extent=1800 if extra and w else 3500;win.tool.set('Place');win.plane.set(str(z));win.note.set('Click a surface to position the model, then move or rotate it. Use the position when it looks right.');win.schedule();center_dialog(win,self);return win
    def refresh(self):
        def state(btn,ok):btn.state(['!disabled'] if ok else ['disabled'])
        self.house_label.set((self.house.name or self.house.edid)+(' · Placed' if self.house_pose else ' · Not placed') if self.house else 'No house selected');self.door_label.set((self.door.name or self.door.edid)+(' · Placed' if self.door_pose else ' · Not placed') if self.door else 'No entrance selected');self.layout_label.set(f'{len(self.layout.objects)} objects · Choose the inside door below' if self.layout else 'No indoor layout selected')
        state(self.place_house_btn,self.house and self.slot is not None);state(self.choose_door_btn,self.house_pose);state(self.place_door_btn,self.house_pose and self.door);state(self.layout_btn,self.door_pose);state(self.inside_asset_btn,self.layout);state(self.inside_btn,self.layout and self.door);o=self.indoor_object();e=self.master_data.entries.get(o['base']) if o else self.inside_asset or self.door;self.inside_asset_label.set('Indoor model: '+(e.name or e.edid) if self.layout and e else '');state(self.inspect_btn,self.layout and (self.inside_new or self.inside.get() in self.inside_slots));self.inside_box.configure(state='readonly' if self.layout else 'disabled');state(self.finish_btn,self.name.get().strip() and self.house_pose and self.door_pose and self.layout and (self.inside_new or self.inside.get() in self.inside_slots))
        removed=len(self.layout.objects)-len(self.cleaned_layout()) if self.layout else 0
        self.cleanup_label.set((f'{removed} unused door(s) will be removed. Bathroom/stall doors and the selected entrance stay.' if self.remove_extra_doors.get() else 'All copied doors will be kept.') if self.layout else 'Keep the chosen entrance and bathroom/stall doors; remove other copied doors.')
    def submit(self):
        if not self.current():self.status.set('Project changed. Close and reopen this wizard.');return False
        if self.finish_btn.instate(['disabled']):return False
        a=self.app
        try:
            if a.locations.busy():raise ValueError('Finish the active editing gesture first.')
            a.end_stroke();a.finish_edit();a.settings()
            from processing import processing
            nav_result=[]
            from ftt.travel.map_markers import ICONS,AVAILABILITY
            marker=dict(name=self.marker_name.get().strip(),icon=ICONS[self.marker_icon.get()],flags=AVAILABILITY[self.marker_availability.get()]) if self.fast_travel.get() else None
            with processing(self,'Creating home and generating navigation…'):
                candidate,cell=build_home(a.world,self.master_data,self.slot,self.name.get(),self.house_pose,self.door_pose,self.layout,self.inside_slots.get(self.inside.get()),self.inside_new,self.reverse.get(),original_cell=self.original_cell,nav_result=nav_result,remove_extra_doors=self.remove_extra_doors.get(),fast_travel=marker)
            a.commit_scoped_world('Create player home',candidate);a.sync()
        except (ValueError,KeyError,TypeError) as exc:self.status.set(str(exc));return False
        slot=self.slot;cid=self.original_cell;self.destroy();a.dirty=True;a.locations.open((-1,cid) if cid is not None else (slot,-1))
        if cid is not None and a.locations.visible_original():
            from ftt.travel.original_home_links import links
            for ws,_,c,o,l in links(a.world):
                if ws==slot and c['slot']==cell and l['cell']==cid:a.locations.original_editor.select_gate(ws,('home',cell,o['slot']));break
        a.refresh_objects();a.request_redraw();a.queue_project_autosave();a.status.set('Home created with a connected front door. '+nav_result[0]+' Open Travel & connections to adjust both arrivals.');return True
