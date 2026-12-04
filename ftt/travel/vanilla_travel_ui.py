from ftt.travel.door_network import is_travel_door
"""One workspace for the world arrival point and optional original-game gate."""
import math, copy
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from design_ui import ACC,ScrollPanel
from ftt.travel.arrival import anchor,landing,validate,vanilla_landing
from world_gates import gates,get,put,free_slot,gate_view,validate_extra,has_gates
from ftt.travel.landing_visual import local_preview,draw_marker
from asset_visuals import choose_asset,SelectionVisual,entry_for
from ftt.travel.arrival_controls import ArrivalControls

class VanillaRoute(ttk.Frame):
    def __init__(self,parent,manager):
        super().__init__(parent,padding=12);self.manager=manager;self.app=manager.app
        self.moves={};self.manual_landing=None;self.project_manual=None;self.ids={};self.labels={};self.values={};self.search={};self.choices={};self.status=tk.StringVar(self);self.kind=tk.StringVar(self,value='Game interior');self.loading=True;self.slot=0
        ttk.Label(self,text='World entry & exit',style='Title.TLabel').pack(anchor='w')
        ttk.Label(self,text='Select an entrance or add a new one. Set both ends, then save the two-way connection.',style='Hint.TLabel',wraplength=800).pack(anchor='w',pady=(2,8))
        selector=ttk.Frame(self);selector.pack(fill='x',pady=(0,6));self.gate_choice=tk.StringVar(self);self.gate_combo=ttk.Combobox(selector,textvariable=self.gate_choice,state='readonly');self.gate_combo.pack(side='left',fill='x',expand=True);self.gate_combo.bind('<<ComboboxSelected>>',self.select_gate);ttk.Button(selector,text='+ New entrance',command=self.new_gate).pack(side='left',padx=(6,0))
        body=ttk.Frame(self);body.pack(fill='both',expand=True);body.columnconfigure(0,weight=1,uniform='entry');body.columnconfigure(1,weight=1,uniform='entry');body.rowconfigure(0,weight=1)
        left_col=ttk.Frame(body,padding=(0,0,8,0));left_col.grid(row=0,column=0,sticky='nsew');right_col=ttk.Frame(body,padding=(8,0,0,0));right_col.grid(row=0,column=1,sticky='nsew')
        left_actions=ttk.Frame(left_col);left_actions.pack(side='bottom',fill='x',pady=3);right_actions=ttk.Frame(right_col);right_actions.pack(side='bottom',fill='x',pady=3)
        self.left_panel=ScrollPanel(left_col,width=330);self.left_panel.pack(fill='both',expand=True);left=self.left_panel.content
        self.right_panel=ScrollPanel(right_col,width=330);self.right_panel.pack(fill='both',expand=True);right=self.right_panel.content
        ttk.Label(left,text='1  Your world · click the map',style='Section.TLabel').pack(anchor='w');self.canvas=tk.Canvas(left,bg='#151b22',highlightthickness=0,height=190);self.canvas.pack(fill='both',expand=True,pady=4);self.canvas.bind('<Configure>',lambda e:self.draw());self.canvas.bind('<Button-1>',self.pick)
        self.dest={k:tk.StringVar(self) for k in ('x','y','offset','angle','distance','turn')}
        form=ttk.Frame(left);form.pack(fill='x');form.columnconfigure(1,weight=1);form.columnconfigure(3,weight=1)
        for i,(key,title) in enumerate((('x','X'),('y','Y'),('angle','Facing °'),('offset','Height offset'),('distance','Landing distance'))):
            r,c=divmod(i,2);ttk.Label(form,text=title).grid(row=r,column=c*2,sticky='w',padx=(0,4),pady=2);ttk.Entry(form,textvariable=self.dest[key],width=9).grid(row=r,column=c*2+1,sticky='ew',padx=(0,8));self.dest[key].trace_add('write',lambda *_:self.draw_markers())
        tools=ttk.Frame(left);tools.pack(fill='x',pady=4);ttk.Button(tools,text='Use editor view center',command=self.use_center).pack(side='left');ttk.Button(tools,text='Reverse side',command=self.reverse).pack(side='left',padx=5);ttk.Button(tools,text='Turn 180°',command=lambda:self.flip_turn(self.dest)).pack(side='left');self.local_controls=ArrivalControls(left,self.set_project_landing,self.edit_project_landing,stacked=True);self.local_controls.pack(fill='both',expand=True);self.local=self.local_controls.canvas
        self.landing_text=tk.StringVar(self);ttk.Label(left,textvariable=self.landing_text,style='Hint.TLabel',wraplength=380).pack(anchor='w');self.arrival_btn=ttk.Button(left_actions,text='Save arrival position',command=self.save_arrival);self.arrival_btn.pack(anchor='w')
        ttk.Label(right,text='2  Original game connection (optional)',style='Section.TLabel').pack(anchor='w');ttk.Combobox(right,textvariable=self.kind,values=('Game interior','Mojave exterior'),state='readonly').pack(fill='x',pady=4);self.kind.trace_add('write',lambda *_:self.mode_changed());self.last_kind=self.kind.get()
        for key,title,typ in (('cell','Game interior','CELL'),('door','Door appearance (both sides)','DOOR')):
            f=ttk.Frame(right);f.pack(fill='x',pady=3);self.search[key]=tk.StringVar(self);self.labels[key]=tk.StringVar(self);self.ids[key]={}
            label_widget=ttk.Label(f,text=title);label_widget.pack(anchor='w');
            if key=='cell':self.cell_title=label_widget
            fields=ttk.Frame(f);fields.pack(fill='x',side='left',expand=True);ttk.Entry(fields,textvariable=self.search[key]).pack(fill='x',pady=2);cb=ttk.Combobox(fields,textvariable=self.labels[key],state='readonly');cb.pack(fill='x');self.choices[key]=cb
            self.search[key].trace_add('write',lambda *_,k=key,t=typ:self.filter(k,t));self.filter(key,typ)
            if key=='cell':self.cell_frame=f
            if key=='door':
                self.labels[key].trace_add('write',lambda *_:self.draw_markers());ttk.Button(fields,text='Browse doors visually…',command=self.visual_doors).pack(anchor='w',pady=(3,0));self.door_visual=SelectionVisual(f,self.app,lambda:entry_for(self.app,self.ids['door'].get(self.labels['door'].get())),height=80);self.door_visual.canvas.configure(width=110);self.door_visual.pack(side='right',padx=(6,0))
        self.location_notice=tk.StringVar(self);ttk.Label(right,textvariable=self.location_notice,style='Hint.TLabel',wraplength=380).pack(anchor='w',pady=(2,0))
        self.browse_cells=ttk.Button(right,text='Browse Mojave map…',command=self.open_mojave_map)
        self.place_btn=ttk.Button(right,text='Open interior & place door…',style='Accent.TButton',command=self.open_interior);self.place_btn.pack(fill='x',pady=5)
        self.manual_open=False;self.manual_btn=ttk.Button(right,text='Manual coordinates…',command=self.toggle_manual);self.manual_btn.pack(anchor='w',pady=2)
        self.manual=ttk.Frame(right);self.manual.pack(fill='x');self.source_hint=tk.StringVar(self);ttk.Label(self.manual,textvariable=self.source_hint,style='Hint.TLabel',wraplength=380).pack(anchor='w',pady=4)
        pos=ttk.Frame(self.manual);pos.pack(fill='x');pos.columnconfigure(1,weight=1);pos.columnconfigure(3,weight=1)
        for i,(key,title) in enumerate((('x','X'),('y','Y'),('z','Z'),('angle','Facing °'),('distance','Landing distance'))):
            r,c=divmod(i,2);self.values[key]=tk.StringVar(self);ttk.Label(pos,text=title).grid(row=r,column=c*2,sticky='w',padx=(0,4),pady=3);ttk.Entry(pos,textvariable=self.values[key],width=10).grid(row=r,column=c*2+1,sticky='ew',padx=(0,8))
        self.values['turn']=tk.StringVar(self,value='0');controls=ttk.Frame(self.manual);controls.pack(fill='x');ttk.Button(controls,text='Reverse side',command=lambda:self.flip_distance(self.values)).pack(side='left');ttk.Button(controls,text='Turn 180°',command=lambda:self.flip_turn(self.values)).pack(side='left',padx=5);self.back_controls=ArrivalControls(right,self.set_original_landing,self.edit_original_landing,stacked=True);self.back_controls.pack(fill='both',expand=True);self.back_preview=self.back_controls.canvas;
        for v in self.values.values():v.trace_add('write',lambda *_:self.draw_back())
        self.dest['turn'].trace_add('write',lambda *_:self.draw_markers())
        ttk.Label(right,text='Adds new doors and any explicitly moved room objects. ESP overrides may conflict with other mods.',style='Hint.TLabel',wraplength=380).pack(anchor='w',pady=6)
        bar=right_actions;self.save_btn=ttk.Button(bar,text='Save connection',style='Accent.TButton',command=self.save);self.save_btn.pack(side='left');self.remove_btn=ttk.Button(bar,text='Remove',command=self.remove);self.remove_btn.pack(side='left',padx=5)
        foot=ttk.Frame(self);foot.pack(side='bottom',fill='x',pady=(5,0),before=body);ttk.Button(foot,text='Reset fields',command=self.reset_fields).pack(side='right');ttk.Label(foot,textvariable=self.status,foreground=ACC,wraplength=740).pack(side='left',fill='x',expand=True);self.load();self.last_cell=self.labels['cell'].get();self.labels['cell'].trace_add('write',self.cell_changed);self.labels['door'].trace_add('write',lambda *_:self.update_place_button());self.update_place_button();self.left_panel.bind_children();self.right_panel.bind_children()
    def visual_doors(self):
        def selected(a):
            self.search['door'].set('');self.labels['door'].set(next(label for label,fid in self.ids['door'].items() if fid==a.id))
        return choose_asset(self,self.app,[e for e in self.app.game_master.search('',{'DOOR'}) if is_travel_door(e)],selected,initial=self.search['door'].get(),selected_id=self.ids['door'].get(self.labels['door'].get()))
    def cell_changed(self,*_):
        if not self.loading and self.labels['cell'].get()!=self.last_cell:
            for k in ('x','y','z'):self.values[k].set('')
            self.moves={};self.manual_landing=None;self.draw_back();self.status.set('New location selected. Place the door and save the connection.')
        self.last_cell=self.labels['cell'].get();self.update_place_button()
    def update_place_button(self):
        if not hasattr(self,'place_btn'):return
        c=self.ids['cell'].get(self.labels['cell'].get());d=self.ids['door'].get(self.labels['door'].get());exterior=self.kind.get()=='Mojave exterior';m=self.app.game_master;self.place_btn.configure(text='Open Mojave cell & place door…' if exterior else 'Open interior & place door…');self.place_btn.state(['!disabled'] if (c in getattr(m,'mojave_cells',{}) if exterior else c in m.interiors) and d in m.entries else ['disabled'])
        if hasattr(self,'location_notice'):
            target=getattr(m,'mojave_persistent',None) if exterior else None
            blocked=getattr(m,'location_blocked',{}).get(target.id if target else c)
            winner=getattr(m,'location_winners',{}).get(c) if not exterior else None
            self.location_notice.set(f'Preview only: unsupported override by {blocked}. Saving is blocked to protect the other mod.' if blocked else f'Winning CELL from {winner} will be preserved; export requires this plugin.' if winner else 'MO2 profile scenery loaded; original objects are read-only.' if getattr(m,'location_profile',False) else 'DLC interiors are supported; their original objects are read-only.' if not exterior and isinstance(c,int) and c>>24 else '')
    def toggle_manual(self):
        self.manual_open=not self.manual_open;self.update_manual()
    def update_manual(self):
        if self.manual_open:self.manual.pack(fill='x',before=self.back_controls)
        else:self.manual.pack_forget()
        self.manual_btn.configure(text='Hide manual coordinates' if self.manual_open else 'Manual coordinates…',state='normal');self.right_panel.request_layout()
    def open_interior(self):
        c=self.ids['cell'].get(self.labels['cell'].get());d=self.ids['door'].get(self.labels['door'].get())
        exterior=self.kind.get()=='Mojave exterior';m=self.app.game_master
        if (c not in getattr(m,'mojave_cells',{}) if exterior else c not in m.interiors) or d not in m.entries:self.status.set('Select a game location and door appearance first.');return
        try:
            from vanilla_interior_ui import VanillaInteriorPicker
            return VanillaInteriorPicker(self,m.mojave_cells[c].id if exterior else c,d,mojave=c) if exterior else VanillaInteriorPicker(self,c,d)
        except (ValueError,OSError,TypeError) as e:self.status.set('Cannot load location: '+str(e))
    def open_mojave_map(self):
        from mojave_map_ui import MojaveMap
        def choose(coords):
            self.search['cell'].set('');self.labels['cell'].set(next(k for k,v in self.ids['cell'].items() if v==coords))
        return MojaveMap(self.manager,self.app.game_master,choose,self.ids['cell'].get(self.labels['cell'].get()),app=self.app)
    def mode_changed(self):
        exterior=self.kind.get()=='Mojave exterior'
        if not self.loading and self.kind.get()!=self.last_kind:
            for k in ('x','y','z'):self.values[k].set('')
            self.moves={};self.manual_landing=None;self.draw_back();self.status.set('Connection type changed. Set a new original-game placement.')
        self.last_kind=self.kind.get();self.choices['cell'].configure(state='readonly');self.cell_title.configure(text='Mojave cell (X, Y)' if exterior else 'Game interior')
        if exterior:self.browse_cells.pack(fill='x',before=self.place_btn,pady=2)
        else:self.browse_cells.pack_forget()
        if not self.loading:self.labels['cell'].set('');self.filter('cell','CELL')
        self.update_place_button();self.update_manual();self.source_hint.set(('Stand at the desired Mojave gate location. ' if exterior else 'Stand at the desired door location inside the selected interior. ')+'Console: player.getpos x / y / z, player.getangle z. Enter the results below.')
    def filter(self,key,typ):
        m=self.app.game_master;q=self.search[key].get().casefold().split();selected=self.labels[key].get();items={}
        if key=='cell' and self.kind.get()=='Mojave exterior':
            from original_locations import exterior_title,landmarks
            names=landmarks(m)
            for coords,r in sorted(getattr(m,'mojave_cells',{}).items(),key=lambda item:(item[0] not in names,exterior_title(m,item[0]).casefold() if item[0] in names else '',item[0])):
                label=exterior_title(m,coords)
                if all(v in label.casefold() for v in q) or label==selected:items[label]=coords
            self.ids[key]=items;self.choices[key].configure(values=list(items));self.update_place_button();return
        for e in m.search('',{typ}):
            if typ=='CELL' and e.id not in m.interiors:continue
            if typ=='DOOR' and not is_travel_door(e):continue
            label=f'{e.name or e.edid or "Unnamed"} · {e.edid} [{e.id:08X}]' + (f' · {e.source}' if e.source!='FalloutNV.esm' else '')
            if all(v in label.casefold() for v in q) or label==selected:items[label]=e.id
        self.ids[key]=items;self.choices[key].configure(values=sorted(items,key=str.casefold));self.update_place_button()
    def selected_route(self):return get(self.app.world,self.slot)[0]
    def refresh_gate_choices(self):
        from ftt.travel.door_network import vanilla_name
        w=self.app.world;items={0:'Primary entrance / console arrival'}
        for slot,q,a in gates(w):items[slot]=('Primary · ' if slot==0 else f'Entrance {slot+1} · ')+vanilla_name(gate_view(w,q,a),self.app.game_master)
        if self.slot not in items:items[self.slot]=f'New entrance {self.slot+1} (unsaved)'
        self.gate_options=items;self.gate_combo.configure(values=list(items.values()));self.gate_choice.set(items[self.slot])
    def choose_slot(self,slot):
        if slot==self.slot:return True
        if self.dirty() and not messagebox.askyesno('Unsaved entrance','Discard unsaved entrance changes?',parent=self.manager):self.refresh_gate_choices();return False
        self.slot=slot;self.load();return True
    def select_gate(self,event=None):
        slot=next((s for s,label in self.gate_options.items() if label==self.gate_choice.get()),self.slot);self.choose_slot(slot)
    def new_gate(self):
        w=self.app.world;slot=0 if not w.route else free_slot(w)
        if slot is None:self.status.set('Entrance limit reached.');return
        self.choose_slot(slot)
    def new_at_original(self,cid):
        """Start a new gate without overwriting a saved route or unsaved draft."""
        from original_locations import checked
        try:entry=checked(self.app.game_master,cid)
        except ValueError as exc:self.status.set(str(exc));return False
        w=self.app.world;slot=0 if not w.route else free_slot(w)
        if slot is None:self.status.set('Entrance limit reached.');return False
        if slot==self.slot:
            if self.dirty() and not messagebox.askyesno('Unsaved entrance','Discard unsaved entrance changes?',parent=self.manager):return False
            self.load()
        elif not self.choose_slot(slot):return False
        xy=entry[2];self.kind.set('Mojave exterior' if xy is not None else 'Game interior');self.search['cell'].set('')
        label=next((k for k,v in self.ids['cell'].items() if v==(xy if xy is not None else cid)),None)
        if label is None:self.status.set('Original location is not available for gates.');return False
        self.labels['cell'].set(label);self.status.set('Choose a door appearance, place it in the original location, then save both ends.');return True
    def reset_fields(self):
        if not self.dirty() or messagebox.askyesno('Reset fields','Discard unsaved world entry changes?',parent=self.manager):self.load()
    def state(self):return (copy.deepcopy(self.moves),copy.deepcopy(self.manual_landing),copy.deepcopy(self.project_manual),self.kind.get(),*(v.get() for v in (*self.labels.values(),*self.values.values(),*self.dest.values())))
    def dirty(self):return self.state()!=self.saved
    def load(self):
        self.loading=True;self.refresh_gate_choices();route,arrival=get(self.app.world,self.slot);q=route or {}; self.moves=copy.deepcopy(q.get('moves',{}));self.manual_landing=copy.deepcopy(q.get('landing'));self.project_manual=copy.deepcopy((arrival or {}).get('landing'));self.kind.set('Mojave exterior' if q.get('kind')=='mojave' else 'Game interior')
        for key in ('cell','door'):
            self.search[key].set('');e=self.app.game_master.entries.get(q.get(key));label=f'{e.name or e.edid or "Unnamed"} · {e.edid} [{e.id:08X}]' + (f' · {e.source}' if e.source!='FalloutNV.esm' else '') if e else (f'Missing record [{q[key]:08X}]' if key in q else '')
            self.labels[key].set(label);self.filter(key,'CELL' if key=='cell' else 'DOOR')
        for k,v in self.values.items():v.set(str(q.get(k,160 if k=='distance' else '0' if k in ('angle','turn') else '')))
        if q.get('kind')=='mojave':
            coords=(math.floor(q['x']/4096),math.floor(q['y']/4096));self.labels['cell'].set(next((label for label,value in self.ids['cell'].items() if value==coords),''))
        for k,v in zip(self.dest,(*anchor(gate_view(self.app.world,q,arrival or self.app.world.arrival)),float((arrival or self.app.world.arrival).get('turn',0)))):self.dest[k].set(f'{v:g}')
        self.last_cell=self.labels['cell'].get();self.saved=self.state();self.arrival_btn.state(['!disabled'] if self.slot==0 else ['disabled']);self.remove_btn.state(['!disabled'] if q else ['disabled']);self.status.set('Saved · two-way vanilla gate (ESP).' if q else 'No saved connection for this entrance.');self.loading=False;self.update_place_button();self.draw();self.draw_back()
    def draft(self,route):
        vals={k:float(v.get()) for k,v in self.dest.items()}
        if route and self.project_manual is not None:vals['landing']=copy.deepcopy(self.project_manual)
        w=gate_view(self.app.world,route,vals);validate(w);return w
    def draw(self):
        if self.loading:return
        c=self.canvas;c.delete('all');w=self.app.world;cw,ch=c.winfo_width(),c.winfo_height();side=max(1,min(cw,ch)-16);x0=(cw-side)/2;y0=(ch-side)/2;self.mapbox=(x0,y0,side);n=min(48,max(w.n,w.ny)-1);lo,hi=__import__('paged_terrain').elevation_bounds(w.heights)
        for j in range(n):
            for i in range(n):
                t=(w.heights[round(j*(w.ny-1)/n)][round(i*(w.n-1)/n)]-lo)/max(1,hi-lo);col='#%02x%02x%02x'%(int(44+94*t),int(65+70*t),int(63+60*t));c.create_rectangle(x0+i*side/n,y0+(n-j-1)*side/n,x0+(i+1)*side/n+1,y0+(n-j)*side/n+1,fill=col,outline='')
        for i in range(w.size+1):
            t=i*side/w.size;c.create_line(x0+t,y0,x0+t,y0+side,fill='#64766e')
        for i in range(w.height_cells+1):
            t=i*side/w.height_cells;c.create_line(x0,y0+t,x0+side,y0+t,fill='#64766e')
        for o in w.objects:
            x,y=self.pos(o['x'],o['y']);c.create_oval(x-2,y-2,x+2,y+2,fill='#d1d4d3',outline='')
        for slot,q,arr in gates(w):
            if slot==self.slot:continue
            x,y,*_=anchor(gate_view(w,q,arr));px,py=self.pos(x,y);c.create_oval(px-5,py-5,px+5,py+5,outline='#a7b2c0',width=2);c.create_text(px+8,py+8,text=f'Gate {slot+1}',anchor='w',fill='#a7b2c0')
        self.draw_markers()
    def pos(self,x,y):
        x0,y0,s=self.mapbox;limit=self.app.world.size*4096;return x0+x*s/limit,y0+s-y*s/self.app.world.extent[1]
    def set_original_landing(self,p):
        self.manual_landing=copy.deepcopy(p);self.draw_back();self.status.set('Unsaved arrival — save connection to apply.')
    def set_project_landing(self,p):
        self.project_manual=copy.deepcopy(p);self.draw_markers();self.status.set('Unsaved arrival — save connection to apply.')
    def edit_original_landing(self):
        picker=self.open_interior()
        if picker:picker.select_landing()
    def edit_project_landing(self):
        try:
            w=self.draft(self.selected_route() or {'door':0,'x':0,'y':0,'z':0,'angle':0,'cell':0});d=self.ids['door'].get(self.labels['door'].get());x,y,off,a,_=anchor(w)
            if d is None:raise ValueError('Choose a door appearance first.')
            from ftt.projects.project_landing_ui import ProjectLandingEditor
            clean=gate_view(w,w.route,{k:v for k,v in w.arrival.items() if k!='landing'});auto=landing(clean);pose=landing(w)
            def as_pose(v):return (*v[:3],0.,0.,math.radians(v[3]))
            fixed=dict(base=d,x=x,y=y,offset=off,angle=a,scale=1.)
            return ProjectLandingEditor(self,(-1,None),as_pose(pose),as_pose(auto),self.set_project_landing,self.project_manual,world=w,fixed=fixed)
        except (ValueError,TypeError) as exc:self.status.set(str(exc))
    def draw_markers(self):
        if self.loading or not hasattr(self,'mapbox') or not hasattr(self,'landing_text'):return
        c=self.canvas;c.delete('marker')
        try:
            route=self.selected_route()
            if not route and self.labels['door'].get():route=dict(x=0,y=0,z=0,angle=0)
            vals={k:float(v.get()) for k,v in self.dest.items()}
            if not all(math.isfinite(v) and abs(v)<1e8 for v in vals.values()):raise ValueError()
            if route and self.project_manual is not None:vals['landing']=self.project_manual
            w=gate_view(self.app.world,route,vals);x,y,_,a,d=anchor(w);lx,ly,lz,angle=landing(w)
            if not all(math.isfinite(v) for v in (lx,ly,lz,angle)):raise ValueError()
        except (ValueError,TypeError):self.landing_text.set('Enter valid project coordinates.');self.local_controls.set(None);return
        arr=(lx,ly,lz,0,0,math.radians(angle));self.local_controls.set(((x,y,w.height(x,y)+anchor(w)[2],a),arr,w.objects,self.project_manual) if route else None)
        px,py=self.pos(x,y);qx,qy=self.pos(lx,ly);c.create_oval(px-6,py-6,px+6,py+6,outline='#ffffff',fill='#e0b66b',tags='marker');c.create_text(px+9,py-10,text='Gate' if w.route else 'Arrival',anchor='w',fill='white',tags='marker');c.create_line(px,py,qx,qy,fill='#76e8c0',width=2,arrow='last',tags='marker');c.create_oval(qx-3,qy-3,qx+3,qy+3,fill='#76e8c0',outline='',tags='marker');self.landing_text.set(f'{"Gate landing" if w.route else "Console arrival"}: X {lx:.0f}  Y {ly:.0f}  Z {lz:.0f} · Cell {int(lx//4096)}, {int(ly//4096)}')
    def draw_back(self):
        if self.loading or not hasattr(self,'back_controls'):return
        try:
            q={k:float(v.get()) for k,v in self.values.items()};q['landing']=self.manual_landing;arr=vanilla_landing(q)
            if not all(map(math.isfinite,arr)) or not 16<=abs(q['distance'])<=2048:raise ValueError()
            self.back_controls.set((tuple(q[k] for k in ('x','y','z','angle')),arr,(),self.manual_landing))
        except (ValueError,TypeError):self.back_controls.set(None)
    def flip_turn(self,values):
        if values is self.dest and self.project_manual is not None:
            p=copy.deepcopy(self.project_manual);p['angle']=(p['angle']+180)%360;self.set_project_landing(p);return
        if values is self.values and self.manual_landing is not None:
            self.manual_landing['angle']=(self.manual_landing['angle']+180)%360;self.draw_back();return
        values['turn'].set('0' if values['turn'].get()=='180' else '180')
    def flip_distance(self,values):
        if values is self.values and self.manual_landing is not None:
            self.status.set('Edit the custom landing point in the placement editor, or reset it to automatic.');return
        try:values['distance'].set(f'{-float(values["distance"].get()):g}')
        except ValueError:values['distance'].set('-160')
    def pick(self,event):
        x0,y0,s=self.mapbox;limit=self.app.world.size*4096
        if x0<=event.x<x0+s and y0<event.y<=y0+s:
            self.dest['x'].set(f'{(event.x-x0)*limit/s:.1f}');self.dest['y'].set(f'{(y0+s-event.y)*self.app.world.extent[1]/s:.1f}')
    def use_center(self):
        cam=self.app.view.camera;lim=self.app.world.size*4096;self.dest['x'].set(f'{max(0,min(lim-1,cam.x)):.1f}');self.dest['y'].set(f'{max(0,min(self.app.world.extent[1]-1,cam.y)):.1f}')
    def reverse(self):
        if self.project_manual is not None:self.local_controls.other_side();return
        try:self.dest['distance'].set(f'{-float(self.dest["distance"].get()):g}')
        except ValueError:self.dest['distance'].set('-160')
    def save_arrival(self):
        if self.slot!=0:return
        try:
            w=self.draft(self.selected_route());candidate=copy.copy(self.app.world);candidate.arrival=w.arrival;validate_extra(candidate)
        except (ValueError,TypeError) as e:self.status.set(str(e));return
        # Keep any partially entered original-game connection fields intact.
        self.app.snapshot_scene('Move world arrival');self.app.world.arrival=w.arrival;self.saved=self.saved[:2]+(copy.deepcopy(self.project_manual),)+self.saved[3:-len(self.dest)]+tuple(v.get() for v in self.dest.values());self.draw();self.manager.changed('World arrival position saved.');self.status.set('Arrival saved. Save the two-way connection separately if desired.')
    def save(self):
        try:
            exterior=self.kind.get()=='Mojave exterior';m=self.app.game_master
            source=getattr(m,'mojave_persistent',None);c=(source.id if source else None) if exterior else self.ids['cell'].get(self.labels['cell'].get());d=self.ids['door'].get(self.labels['door'].get());vals={k:float(v.get()) for k,v in self.values.items()}
            if exterior and not source:raise ValueError('Mojave persistent CELL is unavailable in the loaded master.')
            if (not exterior and c not in m.interiors) or d not in m.entries or not is_travel_door(m.entries[d]):raise ValueError('Select a game location and door appearance.')
            from location_sources import export_guard
            export_guard(m,c)
            route=dict(cell=c,door=d,**vals)
            winner=getattr(m,'location_winners',{}).get(c)
            if winner:route['cell_source']=winner
            previous=self.selected_route() or {}
            if previous.get('cell')==c and previous.get('cell_source'):
                export_guard(m,c,previous['cell_source'])
            if self.manual_landing is not None:route['landing']=copy.deepcopy(self.manual_landing)
            if exterior:
                selected_cell=self.ids['cell'].get(self.labels['cell'].get())
                if selected_cell is not None and (math.floor(vals['x']/4096),math.floor(vals['y']/4096))!=selected_cell:raise ValueError('Door coordinates must match the selected Mojave cell.')
                route['kind']='mojave'
            elif self.moves:route['moves']=copy.deepcopy(self.moves)
            w=self.draft(route)
        except (ValueError,TypeError) as e:self.status.set(str(e));return
        if route.get('moves') and route.get('moves')!=(self.selected_route() or {}).get('moves') and not messagebox.askyesno('Move original objects',f'Export {len(self.moves)} original object transform override(s)? This may conflict with other mods and does not update navmesh.',parent=self.manager):return
        if not self.selected_route() and not messagebox.askyesno('Original-game override','This creates two doors and requires ESP export. Continue?',parent=self.manager):return
        candidate=copy.copy(self.app.world);put(candidate,self.slot,route,w.arrival)
        try:
            validate_extra(candidate)
            from dlc import dependencies
            dependencies(candidate,m)
        except ValueError as exc:self.status.set(str(exc));return
        self.app.snapshot_scene('Save vanilla connection');put(self.app.world,self.slot,route,w.arrival);self.load();self.manager.changed('Vanilla connection saved. Export as ESP.')
    def remove(self):
        if not self.selected_route():return
        if not messagebox.askyesno('Remove vanilla connection','Remove this connection and both generated doors? Other entrances will remain.',parent=self.manager):return
        self.app.snapshot_scene('Remove vanilla connection');put(self.app.world,self.slot,None,{k:v for k,v in get(self.app.world,self.slot)[1].items() if k!='landing'});self.slot=0;self.load();self.manager.changed('Vanilla connection removed.')
