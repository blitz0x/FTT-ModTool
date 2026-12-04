"""One actionable house-to-interior workflow with visual model placement."""
import math
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
from window_policy import EditorWindow,center_dialog,monitor_work_area
from guided_workflows import scope
from multiworld import worlds
from asset_visuals import choose_asset,SelectionVisual
from ftt.construction.player_home import houses,transform,build_home,home_interior_objects,placement_scale
from ftt.travel.door_network import is_door,is_travel_door
from ftt.actors.npc_guided_ui import RegionChoice
from ftt.projects.project_landing_ui import project_scene
from vanilla_interior_ui import VanillaInteriorPicker


class PlayerHomeWizard(EditorWindow):
    STEP_COLORS={'done':'#7bd88f','current':'#6ec1ff','future':'#9aa6b2'}
    def __init__(self,app):
        super().__init__(app);self.app=app;self.creation_task='home';self.project_scope=scope(app);self.master_data=app.game_master;self.revision=getattr(app,'workspace_revision',0)
        self.title('Create a player home');x,y,r,b=monitor_work_area(app);self.geometry(f'{min(1080,max(820,r-x-36))}x{min(860,max(580,b-y-70))}');self.minsize(820,580);self.transient(app)
        self.house=None;self.door=None;self.layout=None;self.inside_new=None;self.inside_asset=None;self.inside_slots={};self.slot=None;self.original_cell=None;self.house_pose=None;self.door_pose=None
        self.name=tk.StringVar(self,value='My home');self.location=tk.StringVar(self);self.inside=tk.StringVar(self);self.reverse=tk.BooleanVar(self);self.remove_extra_doors=tk.BooleanVar(self,value=True);self.cleanup_label=tk.StringVar(self);self.status=tk.StringVar(self)
        self.step_title_labels={};self.step_note_labels={};self._configure_step_styles()
        outer=ttk.Frame(self,padding=14);outer.pack(fill='both',expand=True)
        header=ttk.Frame(outer);header.pack(fill='x',pady=(0,10))
        ttk.Label(header,text='Create a player home',style='Title.TLabel').pack(anchor='w')
        ttk.Label(header,text='Choose an exterior, place the house and front door, then connect an indoor layout.',style='Hint.TLabel',wraplength=850).pack(anchor='w',pady=(3,8))
        from wizard_steps import WizardSteps
        self.steps_ui=WizardSteps(header,('Location','House','Front door','Interior'));self.steps_ui.pack(fill='x');self.progress_bar=self.steps_ui.progress
        self.progress_text=tk.StringVar(self);ttk.Label(header,textvariable=self.progress_text,style='Hint.TLabel').pack(anchor='w',pady=(4,0))
        ttk.Separator(outer,style='Home.TSeparator').pack(fill='x')
        bar=ttk.Frame(outer);bar.pack(side='bottom',fill='x',pady=(8,0))
        ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right')
        self.finish_btn=ttk.Button(bar,text='Create connected home',style='Accent.TButton',command=self.submit);self.finish_btn.pack(side='right',padx=(8,6))
        self.next_hint=tk.StringVar(self);self.next_label=ttk.Label(bar,textvariable=self.next_hint,wraplength=460,style='Section.TLabel');self.next_label.pack(side='left',fill='x',expand=True)
        self.status_label=ttk.Label(outer,textvariable=self.status,style='Hint.TLabel',wraplength=850);self.status_label.pack(side='bottom',fill='x',pady=(3,0))
        ttk.Separator(outer,style='Home.TSeparator').pack(side='bottom',fill='x',pady=(6,0))
        from design_ui import ScrollPanel
        self.scroll=ScrollPanel(outer,width=940,padding=2);self.scroll.pack(fill='both',expand=True);f=self.scroll.content
        ttk.Label(f,text='Name shown in the game').pack(anchor='w',pady=(6,0));ttk.Entry(f,textvariable=self.name).pack(fill='x',pady=(3,10))
        body=ttk.Frame(f);body.pack(fill='both',expand=True)
        body.columnconfigure(0,weight=1,uniform='home');body.columnconfigure(2,weight=1,uniform='home')
        left=ttk.Frame(body);left.grid(row=0,column=0,sticky='nsew',padx=(0,12))
        ttk.Separator(body,orient='vertical',style='Home.TSeparator').grid(row=0,column=1,sticky='ns')
        right=ttk.Frame(body);right.grid(row=0,column=2,sticky='nsew',padx=(12,0))
        self.step1_title=self._make_step_title(left,1,'Choose an outdoor location')
        self.locbox=ttk.Combobox(left,textvariable=self.location,state='readonly',width=24);self.locbox.pack(fill='x',pady=(4,5));self.locbox.bind('<<ComboboxSelected>>',self.change_location)
        r=ttk.Frame(left);r.pack(fill='x');r.columnconfigure((0,1),weight=1)
        self.map_btn=ttk.Button(r,text='Mojave map…',command=self.choose_original);self.map_btn.grid(row=0,column=0,sticky='ew',padx=(0,3))
        ttk.Button(r,text='New outdoor area…',command=self.new_exterior).grid(row=0,column=1,sticky='ew',padx=(3,0))
        self.place_hint=self._make_step_note(left,1,'Choose an existing area or use the map.',360);self.place_hint.pack(anchor='w',pady=(4,0))
        ttk.Separator(left,style='Home.TSeparator').pack(fill='x',pady=9)
        self.house_label=tk.StringVar(self,value='No house selected');self.door_label=tk.StringVar(self,value='No entrance selected');self.layout_label=tk.StringVar(self,value='No indoor layout selected')
        self.step2_title=self._make_step_title(left,2,'Choose and place a house')
        ttk.Label(left,textvariable=self.house_label,wraplength=360).pack(anchor='w',pady=(3,3))
        r=ttk.Frame(left);r.pack(fill='x');r.columnconfigure((0,1),weight=1)
        self.browse_house_btn=ttk.Button(r,text='Browse houses…',command=self.choose_house);self.browse_house_btn.grid(row=0,column=0,sticky='ew',padx=(0,3))
        ttk.Button(r,text='Other buildings…',command=lambda:self.choose_house(True)).grid(row=0,column=1,sticky='ew',padx=(3,0))
        self.place_house_btn=ttk.Button(left,text='Place house…',command=lambda:self.place_house(advance=True));self.place_house_btn.pack(fill='x',pady=(5,4))
        self.visual=SelectionVisual(left,app,lambda:self.house,height=128);self.visual.pack(fill='x',pady=(0,2));ttk.Label(left,text='House preview · drag to rotate · wheel to zoom',style='Hint.TLabel',wraplength=360).pack(anchor='w')
        ttk.Separator(left,style='Home.TSeparator').pack(fill='x',pady=9)
        self.step3_title=self._make_step_title(left,3,'Add the front door');ttk.Label(left,textvariable=self.door_label,wraplength=360).pack(anchor='w',pady=(3,3))
        r=ttk.Frame(left);r.pack(fill='x');r.columnconfigure((0,1),weight=1)
        self.choose_door_btn=ttk.Button(r,text='Choose door…',command=self.choose_door);self.choose_door_btn.grid(row=0,column=0,sticky='ew',padx=(0,3))
        self.place_door_btn=ttk.Button(r,text='Place front door…',command=self.place_door);self.place_door_btn.grid(row=0,column=1,sticky='ew',padx=(3,0))
        ttk.Checkbutton(left,text='Exit on opposite side of front door',variable=self.reverse).pack(anchor='w',pady=(5,0))
        self.step3_note=self._make_step_note(left,3,'Position the door against the house entrance.',360);self.step3_note.pack(anchor='w',pady=(3,0))
        self.step4_title=self._make_step_title(right,4,'Choose the inside of your home');ttk.Label(right,textvariable=self.layout_label,wraplength=360).pack(anchor='w',pady=(4,3))
        self.layout_btn=ttk.Button(right,text='Browse original indoor layouts…',command=self.choose_layout);self.layout_btn.pack(fill='x',pady=(0,7))
        ttk.Label(right,text='Indoor entrance',style='Hint.TLabel').pack(anchor='w')
        self.inside_box=ttk.Combobox(right,textvariable=self.inside,state='readonly',width=24);self.inside_box.pack(fill='x',pady=(3,4));self.inside_box.bind('<<ComboboxSelected>>',lambda e:self.inside_changed())
        self.inside_asset_label=tk.StringVar(self,value='');ttk.Label(right,textvariable=self.inside_asset_label,style='Hint.TLabel',wraplength=360).pack(anchor='w')
        self.inside_asset_btn=ttk.Button(right,text='Change indoor door model…',command=self.choose_inside_asset);self.inside_asset_btn.pack(fill='x',pady=(4,0))
        self.inside_btn=ttk.Button(right,text='Place a new indoor door…',command=self.place_inside);self.inside_btn.pack(fill='x',pady=(4,0))
        self.inspect_btn=ttk.Button(right,text='Preview indoor entrance…',command=self.inspect_inside);self.inspect_btn.pack(fill='x',pady=(4,0))
        self.cleanup_check=ttk.Checkbutton(right,text='Remove unused interior doors',variable=self.remove_extra_doors,command=self.refresh);self.cleanup_check.pack(anchor='w',pady=(8,2));ttk.Label(right,textvariable=self.cleanup_label,style='Hint.TLabel',wraplength=360).pack(anchor='w')
        ttk.Separator(right,style='Home.TSeparator').pack(fill='x',pady=9)
        from ftt.travel.map_markers import ICONS,AVAILABILITY
        self.fast_travel=tk.BooleanVar(self,value=False);self.marker_name=tk.StringVar(self);self.marker_icon=tk.StringVar(self,value='Settlement');self.marker_availability=tk.StringVar(self,value='Discover by visiting')
        ttk.Label(right,text='Fast travel (optional)',style='Section.TLabel').pack(anchor='w')
        self.fast_check=ttk.Checkbutton(right,text='Add a Pip-Boy map marker',variable=self.fast_travel);self.fast_check.pack(anchor='w',pady=(5,2))
        self.marker_details=ttk.Frame(right)
        ttk.Label(self.marker_details,text='Map name (blank uses home name)',style='Hint.TLabel').pack(anchor='w',pady=(4,1))
        self.marker_name_entry=ttk.Entry(self.marker_details,textvariable=self.marker_name);self.marker_name_entry.pack(fill='x')
        ttk.Label(self.marker_details,text='Map icon',style='Hint.TLabel').pack(anchor='w',pady=(4,1));self.marker_icon_box=ttk.Combobox(self.marker_details,textvariable=self.marker_icon,values=list(ICONS),state='readonly',width=15);self.marker_icon_box.pack(fill='x')
        ttk.Label(self.marker_details,text='Availability',style='Hint.TLabel').pack(anchor='w',pady=(4,1));self.marker_availability_box=ttk.Combobox(self.marker_details,textvariable=self.marker_availability,values=list(AVAILABILITY),state='readonly',width=20);self.marker_availability_box.pack(fill='x')
        def marker_state(*_):
            if self.fast_travel.get():self.marker_details.pack(fill='x',pady=(0,5),before=self.finish_note) if hasattr(self,'finish_note') else self.marker_details.pack(fill='x',pady=(0,5))
            else:self.marker_details.pack_forget()
            self.scroll.request_layout()
        self.fast_travel.trace_add('write',marker_state);marker_state()
        self.finish_note=ttk.Label(right,text='Creating your home links both doors and generates an editable navigation draft. Review it before playtesting.',style='Hint.TLabel',wraplength=360);self.finish_note.pack(anchor='w',pady=(8,0))
        self.scroll.bind_children()
        # Preserve the 3D preview's own mouse-wheel zoom binding.
        self.visual.canvas.bindtags(tuple(t for t in self.visual.canvas.bindtags() if t!=self.scroll.tag))
        def wrap_column(event):
            width=max(180,event.width-8)
            for child in event.widget.winfo_children():
                if isinstance(child,ttk.Label) and int(child.cget('wraplength') or 0)>0:child.configure(wraplength=width)
        left.bind('<Configure>',wrap_column,add='+');right.bind('<Configure>',wrap_column,add='+')
        self.name.trace_add('write',lambda *_:self.refresh());self.refresh_locations();self.bind('<Escape>',lambda e:self.destroy());center_dialog(self,app);self.grab_set()
    def _configure_step_styles(self):
        style=ttk.Style(self);style.configure('Home.Horizontal.TProgressbar',background='#79b7d6',troughcolor='#10151b',bordercolor='#424c59',lightcolor='#79b7d6',darkcolor='#79b7d6');style.configure('Home.TSeparator',background='#424c59');section_font=style.lookup('Section.TLabel','font');hint_font=style.lookup('Hint.TLabel','font')
        for key,color in self.STEP_COLORS.items():
            style.configure(f'WizardStep.{key}.TLabel',foreground=color,font=section_font)
            style.configure(f'WizardStepNote.{key}.TLabel',foreground=color,font=hint_font)
    def _make_step_title(self,parent,step,text,pady=None):
        label=ttk.Label(parent,text=f'{step}. {text}',style='Section.TLabel')
        label.pack(anchor='w',pady=pady or (0,0))
        self.step_title_labels[step]=label
        return label
    def _make_step_note(self,parent,step,text,wraplength,pady=None):
        label=ttk.Label(parent,text=text,style='Hint.TLabel',wraplength=wraplength)
        if pady is not None:label.pack(anchor='w',pady=pady)
        self.step_note_labels[step]=label
        return label
    def _step_states(self):
        location_ready=self.slot is not None or self.original_cell is not None
        house_ready=bool(self.house_pose)
        door_ready=bool(self.door_pose)
        inside_ready=bool(self.layout and (self.inside_new or self.inside.get() in self.inside_slots))
        done={1:location_ready,2:location_ready and house_ready,3:location_ready and house_ready and door_ready,4:location_ready and house_ready and door_ready and inside_ready}
        current=1
        for step in (1,2,3,4):
            if not done[step]:
                current=step
                break
        else:
            current=4
        states={}
        for step in (1,2,3,4):
            states[step]='done' if done[step] else 'current' if step==current else 'future'
        return states
    def _apply_step_styles(self):
        states=self._step_states()
        titles={1:'Choose an outdoor location',2:'Choose and place a house',3:'Add the front door',4:'Choose the inside of your home'}
        prefixes={'done':'✓','current':'▶','future':'○'}
        for step,title in titles.items():
            state=states[step]
            label=self.step_title_labels.get(step)
            if label is not None:
                label.configure(text=f'{prefixes[state]} {step}. {title}',style=f'WizardStep.{state}.TLabel')
        count=sum(v=='done' for v in states.values());self.progress_bar.configure(value=count);self.progress_text.set(f'{count} of 4 required steps complete')
        next_step=next((i for i,v in states.items() if v=='current'),None)
        self.steps_ui.show(next_step-1 if next_step is not None else None,completed=[i-1 for i,v in states.items() if v=='done'],value=count)
        hints={1:'Next: choose an outdoor location.',2:'Next: place your house.' if self.house else 'Next: choose a house model.',3:'Next: place the front door.' if self.door else 'Next: choose a front door.',4:'Next: choose an indoor entrance.' if self.layout else 'Next: choose an indoor layout.'}
        self.next_hint.set(hints[next_step] if next_step else 'Ready to create your home.' if self.name.get().strip() else 'Enter a home name to finish.')
        self.next_label.configure(style='WizardStep.done.TLabel' if count==4 and self.name.get().strip() else 'WizardStep.current.TLabel')
        for button in (self.map_btn,self.browse_house_btn,self.place_house_btn,self.choose_door_btn,self.place_door_btn,self.layout_btn,self.inside_btn):button.configure(style='TButton')
        active={1:self.map_btn,2:self.place_house_btn if self.house else self.browse_house_btn,3:self.place_door_btn if self.door else self.choose_door_btn,4:self.inside_btn if self.layout else self.layout_btn}.get(next_step)
        if active is not None:active.configure(style='Accent.TButton')
    def current(self):return scope(self.app)==self.project_scope and self.app.game_master is self.master_data and getattr(self.app,'workspace_revision',0)==self.revision
    def refresh_locations(self):
        ws=worlds(self.app.world);self.locations={f'{w.name} · Outdoor area {s+1}':s for s,w in ws.items() if not w.draft_anchor};self.locbox.configure(values=list(self.locations));key=next((k for k,v in self.locations.items() if v==self.slot),None) or next((k for k,v in self.locations.items() if v==self.app.world.world_slot),None) or next(iter(self.locations),'');self.location.set(key);self.change_location()
    def change_location(self,e=None):
        slot=self.locations.get(self.location.get())
        if self.location.get().startswith('Original · ') and self.original_cell is not None:self.refresh();return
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
            self.original_cell=cid;self.slot=self.app.world.world_slot;self.location.set('Original · '+v[0]);self.refresh();self.status.set('Mojave location selected.')
        win=MojaveMap(self,self.master_data,accept,selected=next((xy for xy,c in self.master_data.mojave_cells.items() if c.id==self.original_cell),None),app=self.app);win.transient(self);center_dialog(win,self);return win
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
        return choose_asset(self,self.app,entries,chosen,title='Choose a house exterior',selected_id=self.house.id if self.house else None)
    def choose_door(self):
        if not self.house_pose:return
        def chosen(e):self.door=e;self.door_pose=None;self.refresh();self.place_door()
        choose_asset(self,self.app,[e for e in self.master_data.entries.values() if is_travel_door(e) and e.model],chosen,title='Choose a front door',selected_id=self.door.id if self.door else None)
    def place_house(self,advance=False):
        if self.house is None or self.slot is None:return
        w=None if self.original_cell is not None else worlds(self.app.world)[self.slot]
        def accepted(o):
            self.set_house(o)
            if advance and not self.door:self.choose_door()
        if self.original_cell is not None:return self.pick_model(self.house,'Place your house',accepted,initial=self.house_pose,original=True)
        if max(w.dimensions)>3 and self.house_pose is None:return RegionChoice(self,w,lambda p:self.pick_model(self.house,'Place your house',accepted,w,initial=p))
        return self.pick_model(self.house,'Place your house',accepted,w,initial=self.house_pose)
    def set_house(self,o):self.house_pose=o;self.door_pose=None;self.refresh();self.status.set('House position confirmed.')
    def place_door(self):
        if not self.house_pose or not self.door:return
        w=None if self.original_cell is not None else worlds(self.app.world)[self.slot];return self.pick_model(self.door,'Place the front door on the house',self.set_door,w,initial=self.door_pose or self.house_pose,extra=[self.house_pose],original=self.original_cell is not None)
    def set_door(self,o):self.door_pose=o;self.refresh();self.status.set('Front door position confirmed.')
    def choose_layout(self):
        from ftt.construction.housing_templates_ui import HousingDialog
        return HousingDialog(self.app,on_choose=self.set_layout,owner=self)
    def set_layout(self,p):
        self.layout=p;self.layout_name=getattr(p,'display_name','Selected layout');self.inside_new=None;self.inside_asset=None;self.inside_slots={f'{self.master_data.entries[o["base"]].name or self.master_data.entries[o["base"]].edid} · Door {o["slot"]+1}':o['slot'] for i,o in enumerate(p.objects) if is_door(self.master_data,o) and not o.get('angle_x') and not o.get('angle_y')};self.inside_box.configure(values=list(self.inside_slots));nearest=min((o for o in p.objects if o['slot'] in self.inside_slots.values()),key=lambda o:math.hypot(o['x']-p.spawn[0],o['y']-p.spawn[1]),default=None);self.inside.set(next((k for k,v in self.inside_slots.items() if nearest and v==nearest['slot']),''));self.refresh();self.status.set('Indoor layout selected. Preview the entrance to check its position.')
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
        scale=placement_scale(initial) if isinstance(initial,dict) and initial.get('base')==entry.id else 1.
        if isinstance(initial,dict):x,y,z,angle=(initial[k] for k in ('x','y','offset','angle'));z+=w.height(x,y) if w else 0
        else:
            x,y,z=initial or (w.size*2048,w.height_cells*2048,0);z+=w.height(x,y) if w else 0;angle=0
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
                result=dict(base=entry.id,x=p['x'],y=p['y'],offset=p['offset'],angle=p['angle']%360,scale=placement_scale(p),angle_x=0.,angle_y=0.)
            else:
                from interiors import required_extent
                result=transform(entry.id,p,w,interior_extent=required_extent(self.layout.objects,self.layout.spawn) if w is None and self.layout else 8192)
            self.after_idle(lambda:callback(result) if self.winfo_exists() else None)
        vals={k:tk.StringVar(self,value=str(v)) for k,v in dict(x=x,y=y,z=z,angle=angle,distance=96,turn=0,scale=scale).items()};route=SimpleNamespace(manager=self,app=self.app,npc_mode=True,asset_mode=True,placement_title=title,npc_name=entry.name or entry.edid,values=vals,labels={'cell':tk.StringVar(self,value=w.name if w else self.location.get() if original else 'Indoor layout')},moves={},manual_landing=None,accept_position=accept,focus_initial=True)
        win=VanillaInteriorPicker(route,cid,entry.id,mojave=xy,project_scene=None if original else (refs,terrain));
        if original:
            for r in refs:win.refs.append(r);win.originals[r['ref']]=dict(r)
            if initial is not None and not isinstance(initial,dict) and win.terrain:
                mesh,t=win.terrain;z=t['offset']+sum(mesh.bounds[2])/2;win.vars['z'].set(str(z))
        win.title(title);win.transient(self);win.apply_btn.configure(text='Use house position' if entry is self.house else 'Use front door position' if original or w else 'Use indoor door position');win.camera.x,win.camera.y,win.camera.z=x,y,z;win.camera.extent=1800 if extra and w else 3500;win.tool.set('Place');win.plane.set(str(z));win.note.set('Click a surface to position the model, then move, rotate or scale it. Use the position when it looks right.');win.schedule();center_dialog(win,self);return win
    def refresh(self):
        self.status.set('')
        def state(btn,ok):btn.state(['!disabled'] if ok else ['disabled'])
        self.house_label.set((self.house.name or self.house.edid)+(' · Placed' if self.house_pose else ' · Not placed') if self.house else 'No house selected');self.door_label.set((self.door.name or self.door.edid)+(' · Placed' if self.door_pose else ' · Not placed') if self.door else 'No entrance selected');self.layout_label.set(f'{getattr(self,"layout_name","Selected layout")} · {len(self.layout.objects)} objects' if self.layout else 'No indoor layout selected')
        location_ready=self.slot is not None or self.original_cell is not None
        state(self.place_house_btn,self.house and location_ready);state(self.choose_door_btn,self.house_pose);state(self.place_door_btn,self.house_pose and self.door);state(self.layout_btn,self.door_pose);state(self.inside_asset_btn,self.layout);state(self.inside_btn,self.layout and self.door);o=self.indoor_object();e=self.master_data.entries.get(o['base']) if o else self.inside_asset or self.door;self.inside_asset_label.set('Indoor model: '+(e.name or e.edid) if self.layout and e else '');state(self.inspect_btn,self.layout and (self.inside_new or self.inside.get() in self.inside_slots));self.inside_box.configure(state='readonly' if self.layout else 'disabled');state(self.cleanup_check,self.layout);state(self.finish_btn,location_ready and self.name.get().strip() and self.house_pose and self.door_pose and self.layout and (self.inside_new or self.inside.get() in self.inside_slots))
        removed=len(self.layout.objects)-len(self.cleaned_layout()) if self.layout else 0
        self.cleanup_label.set((f'{removed} unused door(s) will be removed. The entrance and stall doors stay.' if self.remove_extra_doors.get() else 'All copied doors will be kept.') if self.layout else 'Choose a layout to review unused doors.')
        self._apply_step_styles()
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
