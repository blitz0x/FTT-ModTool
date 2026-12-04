"""Choose supported state-change triggers using existing project record pickers."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from window_policy import EditorWindow
from ftt.gameplay.gameplay_events import KINDS
from ftt.narrative.quest_targets import locations,register as register_cell,label as cell_label
from narrative import is_background_script

class EventDialog(EditorWindow):
    def __init__(self,editor):
        super().__init__(editor.s);self.v=editor;self.s=editor.s;self.title('Gameplay event');self.geometry('620x470');self.minsize(550,440)
        self.snapshot=self.s.draft();self.baseline=deepcopy(self.s.baseline);self.items=dict(self.s.registered);self.cells=dict(self.s.registered_cells)
        self.locations=locations(self.s.world,self.s.app.game_master)
        self.quests={q['edid']:q for q in self.baseline['quests'].values() if not is_background_script(q)}
        old=editor.event();self.kind=tk.StringVar(self,value=old.kind if old else KINDS[0]);self.target=tk.StringVar(self);self.amount=tk.StringVar(self);self.recurring=tk.BooleanVar(self,value=old.recurring if old else False);self.error=tk.StringVar(self)
        f=ttk.Frame(self,padding=14);f.pack(fill='both',expand=True)
        ttk.Label(f,text='When should these actions happen?',style='Section.TLabel').pack(anchor='w')
        cb=ttk.Combobox(f,textvariable=self.kind,values=KINDS,state='readonly');cb.pack(fill='x',pady=5);cb.bind('<<ComboboxSelected>>',lambda _:self.build())
        self.fields=ttk.Frame(f);self.fields.pack(fill='x',pady=5)
        ttk.Checkbutton(f,text='Repeat whenever the condition becomes true again',variable=self.recurring).pack(anchor='w',pady=6)
        ttk.Label(f,text='Checks during active gameplay. If the condition is already true when the script starts, it counts as the first occurrence. Repeating triggers rearm only after the condition is observed false. These are state checks, not engine event callbacks.',wraplength=490,style='Hint.TLabel').pack(anchor='w',pady=5)
        ttk.Label(f,textvariable=self.error,wraplength=490).pack(anchor='w',pady=3)
        b=ttk.Frame(f);b.pack(side='bottom',fill='x');ttk.Button(b,text='Cancel',command=self.destroy).pack(side='right');ttk.Button(b,text='Apply event',style='Accent.TButton',command=self.apply).pack(side='right',padx=5)
        self.build(old);self.grab_set()
    def build(self,old=None):
        for w in self.fields.winfo_children():w.destroy()
        k=self.kind.get();r=ttk.Frame(self.fields);r.pack(fill='x',pady=3)
        ttk.Label(r,text={KINDS[0]:'Inventory item',KINDS[1]:'Interior',KINDS[2]:'Project quest',KINDS[3]:'Combat condition',KINDS[4]:'Equipment',KINDS[5]:'Player level',KINDS[6]:'Opening quest'}[k],width=18).pack(side='left')
        if k in (KINDS[0],KINDS[4]):
            self.target.set(old.target if old else 'Caps001' if k==KINDS[0] else '');ttk.Entry(r,textvariable=self.target).pack(side='left',fill='x',expand=True);ttk.Button(r,text='Browse…',command=self.pick).pack(side='left',padx=3)
            if k==KINDS[0]:
                self.amount.set(str(old.amount if old else 500));r=ttk.Frame(self.fields);r.pack(fill='x',pady=3);ttk.Label(r,text='At least this many',width=18).pack(side='left');ttk.Entry(r,textvariable=self.amount).pack(side='left',fill='x',expand=True)
            else:
                self.amount.set('1');ttk.Label(self.fields,text='Choose an equipped weapon or wearable. This checks equipment state, not the equip animation.',wraplength=490,style='Hint.TLabel').pack(anchor='w')
        elif k==KINDS[1]:
            choices=list(self.locations);base=deepcopy(self.baseline);base.setdefault('visit_cells',{}).update(self.cells)
            selected=next((n for n,t in self.locations.items() if any(d['target']==t and d['edid'].casefold()==old.target.casefold() for d in base['visit_cells'].values())),None) if old else None
            self.target.set(selected or next(iter(choices),''));ttk.Combobox(r,textvariable=self.target,values=choices,state='readonly').pack(side='left',fill='x',expand=True);self.amount.set('1')
            if not choices:ttk.Label(self.fields,text='No interiors available. Create an indoor area in World Builder or connect game data, then reopen event settings.',style='Hint.TLabel',wraplength=490).pack(anchor='w',pady=4)
        elif k==KINDS[3]:
            self.target.set('Player');self.amount.set(str(old.amount if old else 1));self.combat_choice=tk.StringVar(self,value='In combat / being hunted' if self.amount.get()=='1' else 'Out of combat');cb=ttk.Combobox(r,textvariable=self.combat_choice,values=('In combat / being hunted','Out of combat'),state='readonly');cb.pack(side='left',fill='x',expand=True);cb.bind('<<ComboboxSelected>>',lambda _:self.amount.set('1' if self.combat_choice.get().startswith('In ') else '0'))
            ttk.Label(self.fields,text='NVForever includes enemies actively searching for you. Out of combat can be true at startup; it is not a combat-ended callback.',wraplength=490,style='Hint.TLabel').pack(anchor='w')
        elif k==KINDS[6]:
            self.target.set('VCG01');self.amount.set('1');ttk.Label(r,text='Doc Mitchell — completed').pack(side='left')
            ttk.Label(self.fields,text='Waits until vanilla character creation is complete. Does not force quest stages or change original records.',wraplength=490,style='Hint.TLabel').pack(anchor='w')
        elif k==KINDS[5]:
            self.target.set('Player');self.amount.set(str(old.amount if old else 2));ttk.Entry(r,textvariable=self.amount).pack(side='left',fill='x',expand=True)
        else:
            self.target.set(old.target if old else next(iter(self.quests),''));cb=ttk.Combobox(r,textvariable=self.target,values=list(self.quests),state='readonly');cb.pack(side='left',fill='x',expand=True)
            r=ttk.Frame(self.fields);r.pack(fill='x',pady=3);ttk.Label(r,text='Exact quest stage',width=18).pack(side='left');self.stages=ttk.Combobox(r,textvariable=self.amount,state='readonly');self.stages.pack(side='left',fill='x',expand=True)
            def stages(event=None):
                vals=[str(x['index']) for x in self.quests.get(self.target.get(),{}).get('stages',[])];self.stages.configure(values=vals);self.amount.set(vals[0] if vals else '')
            cb.bind('<<ComboboxSelected>>',stages);stages()
            if old:self.amount.set(str(old.amount))
            if not self.quests:ttk.Label(self.fields,text='No project quests available. Create a quest first, then select its stage here.',style='Hint.TLabel',wraplength=490).pack(anchor='w',pady=4)
    def pick(self):
        from ftt.narrative.quest_item_picker import QuestItemPicker
        from ftt.gameplay.script_inventory import register,label,project_options,TYPES
        if not self.s.app.game_master and not project_options(self.s.world,{'ARMO','WEAP'} if self.kind.get()==KINDS[4] else TYPES):self.error.set('Connect game data in Game setup or create a compatible project item first.');return
        def apply(n):
            base=deepcopy(self.baseline);base.setdefault('script_items',{}).update(self.items);register(base,n,self.s.app.game_master,self.s.world);self.items=dict(base['script_items']);self.target.set(label(base,n))
        QuestItemPicker(self,self.s.app.game_master,apply,project=self.baseline,allowed_types={'ARMO','WEAP'} if self.kind.get()==KINDS[4] else None,registry_items=project_options(self.s.world,{'ARMO','WEAP'}) if self.kind.get()==KINDS[4] else project_options(self.s.world),app=self.s.app,registry_provider=lambda w:project_options(w,{"ARMO","WEAP"}) if self.kind.get()==KINDS[4] else project_options(w),creation_types={"ARMO","WEAP"} if self.kind.get()==KINDS[4] else __import__('ftt.gameplay.script_inventory', fromlist=["*"]).TYPES,context='Choose equipment to detect' if self.kind.get()==KINDS[4] else 'Choose inventory item to detect')
    def apply(self):
        try:
            if self.snapshot!=self.s.draft() or self.baseline!=self.s.baseline:raise ValueError('Draft changed; reopen event settings.')
            k=self.kind.get();target=self.target.get().strip();amount=int(self.amount.get());cells=dict(self.cells)
            if k==KINDS[1]:
                if target not in self.locations:raise ValueError('Choose an interior location.')
                base=deepcopy(self.baseline);base.setdefault('visit_cells',{}).update(cells);key=register_cell(base,self.s.world,self.s.app.game_master,self.locations[target]);target=cell_label(base,key);cells=dict(base['visit_cells'])
            if k==KINDS[4]:
                from ftt.gameplay.script_inventory import resolve
                from ftt.actors.npc_inventory import catalog
                base=deepcopy(self.baseline);base.setdefault('script_items',{}).update(self.items);item=resolve(base,target);rec=catalog(self.s.app.game_master).get(item) if type(item) is int else None
                if (rec is None or rec.typ not in ('ARMO','WEAP')) and item not in __import__('ftt.gameplay.script_inventory', fromlist=["*"]).project_options(self.s.world,{'ARMO','WEAP'}):raise ValueError('Choose a weapon or wearable from connected game data.')
            if k==KINDS[2] and amount not in [x['index'] for x in self.quests.get(target,{}).get('stages',[])]:raise ValueError('Select an existing quest stage.')
            old=self.v.event()
            if self.recurring.get() and (not old or not old.recurring) and not messagebox.askyesno('Enable repeating event?','Actions can execute again each time the condition becomes true. Continue?',parent=self):return
            self.v.configure_event(k,target,amount,self.recurring.get(),registered=self.items,registered_cells=cells);self.destroy()
        except (ValueError,KeyError,TypeError) as e:self.error.set(str(e))
