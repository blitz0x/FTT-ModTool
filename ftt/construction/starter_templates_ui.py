"""Starter template entry points for guided authoring."""
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow,center_dialog
from ftt.construction.starter_layouts import LAYOUTS,candidates,apply

QUEST_PRESETS={
    'Conversation task':dict(name='A favor for a friend',objective='Speak to the contact.',target='Conversation only',offer='Do you need help?',response='Yes. Come back when you are ready.',finish='I am ready.',thanks='Thank you for helping.'),
    'Collect supplies':dict(name='Missing supplies',objective='Collect the requested supplies and return to the contact.',target='Collect items',offer='What supplies do you need?',response='Bring me the supplies I asked for.',finish='I brought the supplies.',thanks='These will help. Thank you.'),
    'Deliver a package':dict(name='Special delivery',objective='Deliver the package to the recipient.',target='Deliver supplied items',offer='Have a delivery for me?',response='Take this package to the recipient.',finish='Here is your package.',thanks='Just what I was waiting for.'),
    'Visit a location':dict(name='Scout ahead',objective='Visit the destination and report back.',target='Visit interior',offer='Need someone to scout?',response='Visit the location and return to me.',finish='I visited the location.',thanks='Good work.'),
}

def quest_preset(builder,name):
    """Fill an untouched guided quest form; leave all actual references to the user."""
    preset=QUEST_PRESETS[name]
    for key,value in preset.items():
        field=builder.fields[key]
        if isinstance(field,tk.Text):field.delete('1.0','end');field.insert('1.0',value)
        else:field.set(value)
    builder.fields['xp'].set('50');builder.fields['caps'].set('0')
    builder.show_page(0);builder.status.set('Template loaded. Choose the contact, destination or item as applicable, then review each page.')

class FurnishingDialog(EditorWindow):
    def __init__(self,guide=None,*,app=None,task=None,route=None):
        from guided_workflows import scope
        super().__init__(guide if guide is not None else app);self.guide=guide;self.app=guide.app if guide is not None else app;self.route=guide.route if guide is not None else route;self.project_scope=scope(self.app);self.master_data=self.app.game_master;self.creation_task=task;self.new_room=task is not None;self.world_slot=self.app.world.world_slot
        from ftt.construction.room_layouts import PARTS,SIZES,candidates as room_candidates
        title='Create a player home' if task=='home' else 'Create an indoor area' if self.new_room else 'Build a starter room'
        self.title(title);self.geometry('1080x720' if self.new_room else '1080x650');self.resizable(True,True);self.minsize(870,650 if self.new_room else 600);self.pending=None;self.default_job=None;self.default_queue=[];self.default_wait=0;self.manual_roles=set();self.asset_buttons=[]
        f=ttk.Frame(self,padding=16);f.pack(fill='both',expand=True)
        ttk.Label(f,text=title,style='Title.TLabel').pack(anchor='w')
        self.name=tk.StringVar(self,value='My home' if task=='home' else '')
        self.blank=tk.BooleanVar(self,value=False)
        if self.new_room:
            ttk.Label(f,text='Name shown in the game').pack(anchor='w',pady=(8,2));entry=ttk.Entry(f,textvariable=self.name);entry.pack(fill='x')
            ttk.Checkbutton(f,text='Start with an empty area instead',variable=self.blank,command=self.toggle_shell).pack(anchor='w',pady=(6,0))
        ttk.Label(f,text='Choose the room pieces and furnishings. Everything will remain editable. An opening is left for a future entrance; you will still need to connect doors and prepare navigation.',wraplength=1010,justify='left',style='Hint.TLabel').pack(fill='x',pady=(4,12))
        columns=self.columns=ttk.Frame(f);columns.pack(fill='both',expand=True);columns.columnconfigure(0,weight=1,uniform='room');columns.columnconfigure(1,weight=1,uniform='room');columns.columnconfigure(2,weight=2)
        left=ttk.Frame(columns,padding=(0,0,10,0));left.grid(row=0,column=0,sticky='nsew');right=ttk.Frame(columns,padding=(10,0,0,0));right.grid(row=0,column=1,sticky='nsew');from ftt.construction.room_asset_preview import RoomAssetPreview;self.visual=RoomAssetPreview(columns,self);self.visual.grid(row=0,column=2,sticky='nsew',padx=(12,0))
        options={part:room_candidates(self.master_data,part) for part in PARTS}
        self.shell=tk.BooleanVar(self,value=bool(options['Floor tile'] and options['Wall panel']))
        if self.new_room and not self.shell.get():self.blank.set(True)
        ttk.Checkbutton(left,text='Build floors and walls',variable=self.shell,command=self.toggle_shell).pack(anchor='w')
        self.structure=ttk.Frame(left);self.structure.pack(fill='x')
        ttk.Label(self.structure,text='Room size').pack(anchor='w');self.size=tk.StringVar(self,value='Medium room')
        size_cb=ttk.Combobox(self.structure,textvariable=self.size,values=list(SIZES),state='readonly');size_cb.pack(fill='x',pady=(2,6));size_cb.bind('<<ComboboxSelected>>',lambda e:self.start_defaults())
        self.parts=[]
        for part in PARTS:
            ttk.Label(self.structure,text=part).pack(anchor='w')
            mapping=self.asset_mapping(options[part], 'Leave ceiling open' if part=='Ceiling tile' else 'Choose a piece')
            v=tk.StringVar(self,value=next(iter(mapping)))
            self.asset_control(self.structure,part,v,mapping);self.parts.append((v,mapping))
        ttk.Label(right,text='Furnishing layout').pack(anchor='w')
        self.layout=tk.StringVar(self,value=next(iter(LAYOUTS)));cb=ttk.Combobox(right,textvariable=self.layout,state='readonly',values=list(LAYOUTS));cb.pack(fill='x',pady=(2,6));cb.bind('<<ComboboxSelected>>',lambda e:self.rebuild())
        self.rows=ttk.Frame(right);self.rows.pack(fill='both',expand=True)
        self.status=tk.StringVar(self);status_label=ttk.Label(f,textvariable=self.status,style='Hint.TLabel',wraplength=830);status_label.pack(fill='x')
        bar=ttk.Frame(f);bar.pack(fill='x',pady=(6,0));ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');self.submit_button=ttk.Button(bar,text='Build room',style='Accent.TButton',command=self.submit);self.submit_button.pack(side='right',padx=6)
        bar.pack_configure(side='bottom',before=columns);status_label.pack_configure(side='bottom',before=columns,pady=(4,0));columns.pack_configure(side='top')
        self.rebuild();self.shell_changed();self.start_defaults();self.visual.open('Floor tile' if self.shell.get() else LAYOUTS[self.layout.get()][0].label,*(self.parts[0] if self.shell.get() else self.picks[0]));center_dialog(self,self.app);self.transient(self.app);self.grab_set();self.bind('<Escape>',lambda e:self.destroy());self.protocol('WM_DELETE_WINDOW',self.destroy)
    def asset_control(self,parent,role,var,mapping):
        from ftt.construction.room_asset_preview import friendly
        label=tk.StringVar(self)
        def update(*_):
            n=mapping.get(var.get());e=self.master_data.entries.get(n) if n is not None else None
            text=friendly(e) if e else var.get();label.set((text if len(text)<=30 else text[:29]+'…')+'  ▸')
        var.trace_add('write',update);update()
        b=ttk.Button(parent,textvariable=label,command=lambda:self.visual.open(role,var,mapping));b.pack(fill='x',pady=(2,6));self.asset_buttons.append((role,b))
    def role_enabled(self,role):
        from ftt.construction.room_layouts import PARTS
        return not self.blank.get() and (role not in PARTS or self.shell.get())
    def choose_asset(self,role,var,key):
        if not self.role_enabled(role):return
        self.manual_roles.add(role);var.set(key);self.visual.show_current();self.prefetch()
        self.status.set('Selected '+role.lower()+'. Review the preview before creating your room.')
    def start_defaults(self):
        from ftt.construction.room_layouts import PARTS
        if self.default_job is not None:self.after_cancel(self.default_job);self.default_job=None
        self.default_queue=[];self.default_wait=0
        if not self.shell.get() or self.blank.get():return
        # Wall first: use its kit to rank the floor and optional ceiling.
        self.default_queue=[(role,None) for role in ('Wall panel','Floor tile','Ceiling tile') if role not in self.manual_roles]
        self.find_defaults()
    def find_defaults(self):
        from ftt.construction.room_layouts import PARTS,ranked_parts,check_piece,kit_key
        self.default_job=None
        if not self.shell.get() or self.blank.get() or self.app.game_master is not self.master_data:self.default_queue=[];return
        while self.default_queue:
            role,remaining=self.default_queue[0];i=list(PARTS).index(role);v,mapping=self.parts[i]
            if role in self.manual_roles:self.default_queue.pop(0);self.default_wait=0;continue
            if remaining is None:
                wall=self.master_data.entries.get(self.part_ids()[1]) if role!='Wall panel' else None
                entries=ranked_parts(self.master_data,role,wall)
                if role=='Wall panel':
                    floor_keys={kit_key(e) for e in ranked_parts(self.master_data,'Floor tile')}
                    entries.sort(key=lambda e:not (kit_key(e) and kit_key(e) in floor_keys))
                if role=='Ceiling tile':
                    # Prefer an open ceiling to an unrelated vehicle/roof kit.
                    entries=[e for e in entries if wall and kit_key(wall) and kit_key(e)==kit_key(wall)]
                remaining=entries[:20];self.default_queue[0]=(role,remaining)
            if not remaining:
                v.set(next(iter(mapping)));self.default_queue.pop(0);self.default_wait=0
                if self.visual.var is v:self.visual.show_current()
                continue
            e=remaining[0];mesh=self.app.mesh_for(e.id,True)
            if mesh is None and e.id not in self.app.mesh_cache and self.default_wait<12:
                self.default_wait+=1;self.status.set('Finding usable '+role.lower()+' models…');self.default_job=self.after(150,self.find_defaults);return
            self.default_wait=0;remaining.pop(0)
            try:check_piece(mesh,role,self.size.get())
            except ValueError:continue
            key=next(k for k,n in mapping.items() if n==e.id);was_current=self.visual.preview_id==mapping.get(v.get());v.set(key);self.default_queue.pop(0)
            if self.visual.var is v and was_current:self.visual.show_current()
        if all(self.part_ids()[:2]):self.status.set('Suggested pieces are ready. Select any piece to preview or change it. Manually chosen pieces are checked when you create the room.')
        else:self.status.set('No usable suggested floor or wall was found. Browse other pieces, or start with an empty area.')
    @staticmethod
    def asset_mapping(entries,empty):
        mapping={empty:None}
        for e in entries:
            label=e.name or e.edid
            if label in mapping:label+=f' · {e.edid} · {e.source}'
            if label in mapping:label+=f' ({e.id:08X})'
            mapping[label]=e.id
        return mapping
    def part_ids(self):return [m[v.get()] for v,m in self.parts]
    def prefetch(self):
        if self.app.game_master is self.master_data and self.shell.get() and not self.blank.get():
            for n in self.part_ids():
                if n is not None:self.app.mesh_for(n,True)
    def toggle_shell(self):
        self.shell_changed();self.start_defaults()
    def shell_changed(self):
        if self.new_room:
            def state_widgets(parent):
                for widget in parent.winfo_children():
                    if isinstance(widget,ttk.Combobox):widget.configure(state='disabled' if self.blank.get() else 'readonly')
                    elif isinstance(widget,ttk.Checkbutton):widget.state(['disabled'] if self.blank.get() else ['!disabled'])
                    else:state_widgets(widget)
            state_widgets(self.columns)
        for widget in self.structure.winfo_children():
            if isinstance(widget,ttk.Combobox):widget.configure(state='readonly' if self.shell.get() and not self.blank.get() else 'disabled')
        for role,button in self.asset_buttons:button.configure(state='normal' if self.role_enabled(role) else 'disabled')
        self.visual.use.configure(state='normal' if self.visual.role and self.role_enabled(self.visual.role) and self.visual.list.curselection() else 'disabled')
        self.submit_button.configure(text=('Create empty area' if self.blank.get() else 'Create & open in World Builder') if self.new_room else ('Build room' if self.shell.get() else 'Add furnishings'));self.prefetch()
    def rebuild(self):
        self.asset_buttons=[(role,b) for role,b in self.asset_buttons if role in __import__('ftt.construction.room_layouts', fromlist=["*"]).PARTS]
        for widget in self.rows.winfo_children():widget.destroy()
        self.picks=[]
        for role in LAYOUTS[self.layout.get()]:
            ttk.Label(self.rows,text=role.label).pack(anchor='w')
            mapping=self.asset_mapping(candidates(self.app.game_master,role),'Skip this furnishing')
            v=tk.StringVar(self,value=next(iter(list(mapping)[1:]),'Skip this furnishing'))
            self.asset_control(self.rows,role.label,v,mapping);self.picks.append((v,mapping))
        self.status.set('Select any piece to see it and browse alternatives. You can skip any furnishing.')
        if self.visual.role and self.visual.role not in __import__('ftt.construction.room_layouts', fromlist=["*"]).PARTS:
            role=LAYOUTS[self.layout.get()][0];self.visual.open(role.label,*self.picks[0])
        if hasattr(self,'submit_button'):self.shell_changed()
    def destroy(self):
        if self.pending is not None:
            self.after_cancel(self.pending);self.pending=None
        if self.default_job is not None:self.after_cancel(self.default_job);self.default_job=None
        super().destroy()
    def signature(self):return (self.name.get(),self.blank.get(),self.shell.get(),self.size.get(),tuple(self.part_ids()),self.layout.get(),tuple(m[v.get()] for v,m in self.picks))
    def wait_for_defaults(self,attempt):
        self.pending=None
        if self.default_queue and attempt<160:self.pending=self.after(250,lambda:self.wait_for_defaults(attempt+1))
        else:self.status.set('Review the suggested pieces, then select Create to continue.')
    def retry(self,sig,attempt):
        self.pending=None
        if sig!=self.signature():self.status.set('Choices changed. Confirm when ready.');return
        self.submit(attempt)
    def submit(self,attempt=0):
        from guided_workflows import scope,choices
        from ftt.construction.room_layouts import plan_shell
        a=self.app;g=self.guide;r=self.route
        if self.pending is not None:self.after_cancel(self.pending);self.pending=None
        if scope(a)!=self.project_scope or a.game_master is not self.master_data or (self.new_room and a.world.world_slot!=self.world_slot) or (not self.new_room and (r not in choices(a,'interior') or (g is not None and g.route!=r))):
            self.status.set('The selected project or interior changed. Close and reopen this template.');return False
        if self.default_queue and self.shell.get() and not self.blank.get():
            self.status.set('Finding usable room pieces… You can browse alternatives while this finishes.');self.pending=self.after(250,lambda:self.wait_for_defaults(attempt+1));return False
        if self.new_room:
            from interiors import new_cell
            if not self.name.get().strip():self.status.set('Give your location a name first.');return False
            try:cell=new_cell(a.world,self.name.get().strip())
            except ValueError as exc:self.status.set(str(exc));return False
        else:
            world_data=vars(a.world) if a.world.world_slot==r[1] else a.world.other_worlds.get(str(r[1]),{})
            cell=next((c for c in world_data.get('interiors',[]) if c['slot']==r[2]),None)
        if not cell or cell['objects']:self.status.set('Choose an empty interior. Existing rooms are never replaced.');return False
        shell=None
        try:
            if self.shell.get() and not self.blank.get():
                ids=self.part_ids()
                if not all(ids[:2]):raise ValueError('Choose both a floor tile and a wall panel.')
                loaded={n:a.mesh_for(n,True) for n in ids if n is not None}
                if any(m is None and n not in a.mesh_cache for n,m in loaded.items()):
                    if attempt>=80:raise ValueError('Models are taking too long to load. Try again or choose other pieces.')
                    self.status.set('Loading the selected room models…')
                    sig=self.signature();self.pending=self.after(250,lambda:self.retry(sig,attempt+1));return False
                shell=plan_shell(cell,a.game_master,self.size.get(),ids,loaded.get)
            if self.new_room:
                from ftt.construction.starter_layouts import plan_room
                objects=[] if self.blank.get() else plan_room(cell,a.game_master,self.layout.get(),[m[v.get()] for v,m in self.picks],shell,self.size.get())
                if not a.locations.create_interior(cell['name'],objects):self.status.set('Could not create the room. Finish any active editing first.');return False
                ed=a.interior_window
                if ed and a.locations.active==(a.world.world_slot,cell['slot']):
                    ed.fit()
                    if shell:ed.plane.set(str(cell['spawn'][2]-8.));ed.cut_height.set('112');ed.cut.set(True);ed.schedule()
            else:
                if not a.locations.open(r[1:]):self.status.set('Could not open this interior. Finish any active editing first.');return False
                if not apply(a.interior_window,self.layout.get(),[m[v.get()] for v,m in self.picks],shell,self.size.get()):return False
        except (ValueError,KeyError) as exc:self.status.set(str(exc));return False
        self.destroy()
        message='Room created. Add or adjust objects, then use Travel & connections to link a door.' if self.new_room else 'Starter furnishings added. Review the layout and connect an entrance.'
        if g is not None:g.refresh(force=True);g.notice.set(message)
        else:a.status.set(message)
        return True

class QuestTemplateDialog(EditorWindow):
    def __init__(self,guide):
        super().__init__(guide);self.guide=guide;self.title('Choose a quest template');self.resizable(False,False)
        f=ttk.Frame(self,padding=16);f.pack(fill='both',expand=True);ttk.Label(f,text='Choose a quest starting point',style='Title.TLabel').pack(anchor='w')
        ttk.Label(f,text='Each template fills in editable dialogue and objectives. You choose the NPC and any required item or destination before creating the quest.',wraplength=460,style='Hint.TLabel').pack(fill='x',pady=(4,10))
        self.template=tk.StringVar(self,value=next(iter(QUEST_PRESETS)))
        for name in QUEST_PRESETS:ttk.Radiobutton(f,text=name,value=name,variable=self.template).pack(anchor='w',pady=3)
        bar=ttk.Frame(f);bar.pack(fill='x',pady=(10,0));ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');ttk.Button(bar,text='Use template',style='Accent.TButton',command=self.submit).pack(side='right',padx=5)
        center_dialog(self,guide.app);self.transient(guide.app);self.grab_set();self.bind('<Escape>',lambda e:self.destroy())
    def submit(self):
        g=self.guide;name=self.template.get();self.destroy();w=g.create_new()
        if w and hasattr(w,'fields'):quest_preset(w,name)
        return w
