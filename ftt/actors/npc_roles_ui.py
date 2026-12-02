"""Guided NPC roles, with distinct merchant stock and companion commands."""
import tkinter as tk
from tkinter import ttk
from copy import deepcopy
from ftt.actors.npc_roles import CATEGORIES,MASK
from ftt.actors.npc_companion import defaults,DEFAULTS
from ftt.actors.npc_inventory import catalog,item_label,project_options
from ftt.narrative.voice_capture_ui import role_controls

class RolesPanel(ttk.Frame):
    def __init__(self,parent,dialog,d):
        super().__init__(parent,padding=10);self.dialog=dialog;self.master_data=dialog.app.game_master;self.old=deepcopy(d.get('merchant',{}));self.recordings={k:deepcopy(v) for k,v in d.get('role_voice',{}).items() if k=='merchant' or k.startswith('companion:')};self.rows=deepcopy(self.old.get('stock',[]));self.voice_controls={};self.hours=deepcopy(self.old.get('hours'))
        self.enabled=tk.BooleanVar(self,value=bool(self.old));self.prompt=tk.StringVar(self,value=self.old.get('prompt','What do you have for sale?'));self.response=tk.StringVar(self,value=self.old.get('response','Take a look.'));self.flags={k:tk.BooleanVar(self,value=bool(self.old.get('flags',MASK)&n)) for k,n in CATEGORIES.items()}
        ttk.Label(self,text='NPC role setup',style='Title.TLabel').pack(anchor='w')
        pre=ttk.Frame(self);pre.pack(fill='x',pady=5)
        ttk.Button(pre,text='Guard personality',command=self.guard).pack(side='left');ttk.Button(pre,text='Merchant personality',command=self.personality).pack(side='left',padx=5);ttk.Label(pre,text='Presets only change behavior; factions remain unchanged.',style='Hint.TLabel',wraplength=350).pack(side='left',padx=8)
        self.companion_old=deepcopy(d.get('companion',{}));config=self.companion_old or defaults()
        self.companion_enabled=tk.BooleanVar(self,value=bool(self.companion_old));self.distance=tk.StringVar(self,value=str(config['distance']));self.companion_lines={k:[tk.StringVar(self,value=x) for x in config['lines'][k]] for k in DEFAULTS}
        choices=ttk.Frame(self);choices.pack(fill='x',pady=4)
        ttk.Checkbutton(choices,text='Enable merchant role',variable=self.enabled,command=self.choose_merchant).pack(side='left')
        ttk.Checkbutton(choices,text='Enable companion role',variable=self.companion_enabled,command=self.choose_companion).pack(side='left',padx=12)
        self.role_heading=self.winfo_children()[0];self.role_presets=pre;self.role_choices=choices
        self.body=ttk.Frame(self);self.body.pack(fill='both',expand=True);self.body.columnconfigure(1,weight=1);self.body.rowconfigure(4,weight=1)
        for i,(label,var) in enumerate((('Player prompt',self.prompt),('NPC response',self.response))):
            ttk.Label(self.body,text=label).grid(row=i,column=0,sticky='w',pady=3);ttk.Entry(self.body,textvariable=var).grid(row=i,column=1,sticky='ew',pady=3)
        self.voice_row(self.body,'merchant',self.response,1,2)
        flags=ttk.LabelFrame(self.body,text='Merchandise categories',padding=6);flags.grid(row=2,column=0,columnspan=2,sticky='ew',pady=5)
        for i,(label,var) in enumerate(self.flags.items()):ttk.Checkbutton(flags,text=label,variable=var).grid(row=i//4,column=i%4,sticky='w',padx=6)
        ttk.Label(self.body,text='Private shop stock (add caps for purchasing power)',style='Hint.TLabel').grid(row=3,column=0,columnspan=2,sticky='w')
        self.tree=ttk.Treeview(self.body,columns=('qty',),show='tree headings',selectmode='browse',height=6);self.tree.heading('#0',text='Stock item');self.tree.heading('qty',text='Quantity');self.tree.column('qty',width=75,stretch=False);self.tree.grid(row=4,column=0,columnspan=2,sticky='nsew')
        bar=ttk.Frame(self.body);bar.grid(row=5,column=0,columnspan=2,sticky='ew',pady=4)
        ttk.Button(bar,text='+ Add stock…',command=self.pick).pack(side='left');ttk.Button(bar,text='Remove selected',command=self.remove).pack(side='left',padx=6);ttk.Button(bar,text='Shop setup…',command=self.shop_setup,style='Accent.TButton').pack(side='left',padx=4);ttk.Button(bar,text='Shop schedule…',command=self.shop_schedule).pack(side='right')
        self.companion_body=ttk.Frame(self);self.companion_body.columnconfigure(1,weight=1);self.companion_body.columnconfigure(2,weight=1)
        ttk.Button(self.companion_body,text='Friendly companion personality',command=self.companion_personality).grid(row=0,column=2,sticky='e',padx=3)
        ttk.Label(self.companion_body,text='Follow distance (game units)').grid(row=0,column=0,sticky='w',pady=4)
        ttk.Spinbox(self.companion_body,from_=64,to=1024,increment=32,textvariable=self.distance,width=8).grid(row=0,column=1,sticky='w')
        ttk.Label(self.companion_body,text='Action').grid(row=1,column=0,sticky='w');ttk.Label(self.companion_body,text='Player prompt').grid(row=1,column=1,sticky='w');ttk.Label(self.companion_body,text='NPC response').grid(row=1,column=2,sticky='w')
        for i,(k,vs) in enumerate(self.companion_lines.items(),2):
            ttk.Label(self.companion_body,text=k.title()).grid(row=i,column=0,sticky='w',pady=4)
            for col,var in enumerate(vs,1):ttk.Entry(self.companion_body,textvariable=var,width=22).grid(row=i,column=col,sticky='ew',padx=3,pady=4)
            self.voice_row(self.companion_body,'companion:'+k,vs[1],i,3)
        self.recruit_conditions=deepcopy(config.get('conditions',[]));self.recruit_summary=tk.StringVar(self)
        gate=ttk.Frame(self.companion_body);gate.grid(row=7,column=0,columnspan=3,sticky='ew',pady=5)
        ttk.Button(gate,text='Recruitment requirements…',command=self.edit_recruitment).pack(side='left')
        ttk.Label(gate,textvariable=self.recruit_summary,wraplength=470).pack(side='left',padx=8,fill='x',expand=True)
        self.refresh_recruitment()
        ttk.Label(self.companion_body,text='Place this NPC before publishing. Recruitment, wait, follow, trade and dismissal use generated actor-specific dialogue. Use normal conversation (Talk if the companion wheel appears). Supported native follower-wheel topics are linked when present in the loaded game data. On dismissal the normal schedule resumes, or the actor sandboxes near its original placement. Requires navigable paths and runtime testing. Dismiss the actor in game before removing the role from an existing playtest.',wraplength=690,justify='left',style='Hint.TLabel').grid(row=8,column=0,columnspan=3,sticky='ew',pady=8)
        self.help=ttk.Label(self,text='Place the merchant in an interior. Publishing generates a private stock container and a trade topic. Shop stock is separate from clothing and equipment; Use Shop setup for stock and opening hours. Stock does not restock automatically. Runtime testing required.',wraplength=690,justify='left',style='Hint.TLabel');self.help.pack(fill='x',pady=5)
        self.refresh()
    def voice_row(self,parent,key,var,row,col):
        bar=ttk.Frame(parent);bar.grid(row=row,column=col,padx=3,sticky='w')
        controls=role_controls(bar,self.recordings,key,var.get,compact=True);controls.pack(side='left');self.voice_controls[key]=controls
        ttk.Button(bar,text='Voice…',command=lambda:self.voice(key,var.get()),style='Compact.TButton',width=0).pack(side='left')
        var.trace_add('write',lambda *_:controls.refresh())
    def voice(self,kind,response):
        if any(c.recorder is not None for c in self.voice_controls.values()):return
        from ftt.actors.npc_role_voice import edit
        return edit(self.dialog,self.recordings,kind,response.strip(),changed=self.voice_controls[kind].refresh)
    def refresh_recruitment(self):
        from ftt.narrative.dialogue_conditions import describe
        groups=self.recruit_conditions
        text='Anyone can recruit' if not groups else ' AND '.join('('+ ' OR '.join(describe(r,self.dialog.s,self.master_data) for r in g)+')' for g in groups)
        self.recruit_summary.set(text if len(text)<=180 else text[:177]+'…')
    def edit_recruitment(self):
        from ftt.actors.companion_requirements_ui import RecruitmentEditor
        def apply(groups):
            self.recruit_conditions=deepcopy(groups);self.refresh_recruitment()
        return RecruitmentEditor(self.dialog,self.dialog.s,self.master_data,self.recruit_conditions,apply)
    def guard(self):
        p=self.dialog.behavior_panel;p.preset.set('Guard');p.apply_preset();self.dialog.npc_tabs.select(p)
    def personality(self):
        p=self.dialog.behavior_panel;p.preset.set('Civilian');p.apply_preset();self.enabled.set(True);self.choose_merchant()
    def companion_personality(self):
        p=self.dialog.behavior_panel;p.preset.set('Friendly traveler');p.apply_preset()
    def shop_setup(self):
        from ftt.actors.merchant_setup_ui import ShopSetup
        return ShopSetup(self.dialog,self)
    def shop_schedule(self):
        p=self.dialog.schedule_panel
        if not p.rows:
            p.load(dict(id=None,type='Sandbox',day=-1,hour=-1,duration=24,target=['spawn'],radius=256,services=True,quest=None,stage=None));p.add()
        self.dialog.npc_tabs.select(p)
    def choose_merchant(self):
        if self.enabled.get():self.companion_enabled.set(False)
        self.refresh()
    def choose_companion(self):
        if self.companion_enabled.get():self.enabled.set(False)
        self.refresh()
    def refresh(self):
        self.body.pack_forget();self.companion_body.pack_forget();self.help.pack_forget()
        if self.enabled.get():
            self.body.pack(fill='both',expand=True);self.help.pack(fill='x',pady=5)
        elif self.companion_enabled.get():self.companion_body.pack(fill='both',expand=True)
    
        self.tree.delete(*self.tree.get_children());items=catalog(self.master_data)
        project=project_options(self.dialog.app.world)
        for r in self.rows:
            n=r['item'];label=project[n][0]+' · Project' if n in project else item_label(n,items.get(n))
            self.tree.insert('','end',iid=str(n),text=label,values=(r['count'],))
    def pick(self):
        from ftt.narrative.quest_item_picker import QuestItemPicker
        def add(n,q):
            row=next((r for r in self.rows if r['item']==n),None)
            if row:
                if row['count']+q>2147483647:raise ValueError('Combined quantity too large')
                row['count']+=q
            else:
                if len(self.rows)>=256:raise ValueError('Maximum 256 stock entries')
                self.rows.append(dict(item=n,count=q))
            self.refresh()
        picker=QuestItemPicker(self.dialog,self.master_data,add,with_quantity=True,registry_items=project_options(self.dialog.app.world),app=self.dialog.app);picker.title('Add merchant stock');return picker
    def remove(self):
        if self.tree.selection():self.rows=[r for r in self.rows if str(r['item'])!=self.tree.selection()[0]];self.refresh()
    def value(self):
        if not self.enabled.get():return None
        result=dict(stock=deepcopy(self.rows),flags=sum(n for k,n in CATEGORIES.items() if self.flags[k].get()),prompt=self.prompt.get().strip(),response=self.response.get().strip())
        if self.hours is not None:result['hours']=deepcopy(self.hours)
        return result

    def companion_value(self):
        if not self.companion_enabled.get():return None
        try:distance=int(self.distance.get())
        except ValueError:raise ValueError('Follow distance must be an integer')
        result=dict(distance=distance,lines={k:[v.get().strip() for v in vs] for k,vs in self.companion_lines.items()})
        if self.recruit_conditions:result['conditions']=deepcopy(self.recruit_conditions)
        return result
