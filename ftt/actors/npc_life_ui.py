"""Optional beginner controls for the same NPC schedule and membership draft."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow, center_dialog
from dark_dialogs import messagebox
from ftt.actors.npc_schedule import validate as validate_schedule
from ftt.actors.npc_factions import validate_members, rank_titles

ROUTINES={
    'No custom routine': 'Keep the default game behavior. No authored daily schedule.',
    'Stay close to their starting spot': 'Wander within a small area around where you place the character, all day.',
    'Live near their starting spot': 'Try to sleep from 10 PM to 6 AM, eat at 6 AM, then use nearby objects or wander. Requires an accessible bed and food.',
    'Work near their starting spot': 'Work nearby from 8 AM to 6 PM, then use nearby objects or wander. This does not enforce shop opening hours.',
}

def routine_rows(name, services=False):
    def row(activity, hour=-1, duration=24, radius=512, offers=False):
        return dict(id=None,type=activity,day=-1,hour=hour,duration=duration,target=['spawn'],radius=radius,services=offers,quest=None,stage=None)
    if name=='No custom routine':return []
    if name=='Stay close to their starting spot':return [row('Wander',radius=256,offers=services)]
    if name=='Live near their starting spot':return [row('Sleep',22,8),row('Eat',6,1),row('Sandbox',offers=services)]
    if name=='Work near their starting spot':return [row('Work (sandbox)',8,10,offers=services),row('Sandbox',offers=services)]
    raise ValueError('Choose a daily routine.')

class LifeWindow(EditorWindow):
    def __init__(self, wizard, kind):
        super().__init__(wizard);self.wizard=wizard;self.kind=kind
        self.title('Daily routine' if kind=='routine' else 'Friends and factions');self.transient(wizard)
        self.geometry('650x520');self.minsize(480,360)
        body=ttk.Frame(self,padding=16);body.pack(fill='both',expand=True)
        footer=ttk.Frame(body);footer.pack(side='bottom',fill='x',pady=(12,0));ttk.Button(footer,text='Cancel',command=self.destroy).pack(side='right');ttk.Button(footer,text='Use these choices',style='Accent.TButton',command=self.apply).pack(side='right',padx=6)
        if kind=='routine':
            ttk.Label(body,text='What do they do during the day?',style='Title.TLabel').pack(anchor='w')
            ttk.Button(body,text='Plan home, work & leisure…',style='Accent.TButton',command=self.plan_routine).pack(anchor='w',pady=(5,0))
            ttk.Label(body,text='These activities happen near their starting position, not at a specific bed, shop or patrol route. Companions follow the player when recruited; their normal routine resumes after dismissal.',wraplength=585,justify='left',style='Hint.TLabel').pack(fill='x',pady=8)
            self.pick=tk.StringVar(self,value='Keep current routine');opts={'Keep current routine':'Leave the current schedule unchanged.',**ROUTINES}
            for name,note in opts.items():
                ttk.Radiobutton(body,text=name,variable=self.pick,value=name).pack(anchor='w');ttk.Label(body,text=note,wraplength=560,justify='left',style='Hint.TLabel').pack(anchor='w',padx=22,pady=(0,5))
        else:
            p=wizard.faction_panel;self.rows=deepcopy(p.rows);self.names={};
            for label,n in p.labels.items():
                base=label.split(' | ',1)[0];base+= ' · Project' if isinstance(n,str) else ' · Game';display=base;i=2
                while display in self.names:display=f'{base} ({i})';i+=1
                self.names[display]=n
            ttk.Label(body,text='Which groups do they belong to?',style='Title.TLabel').pack(anchor='w')
            ttk.Label(body,text='Optional. A faction is a group such as a town, gang or army. Membership can affect who treats the character as a friend or enemy. It does not guarantee friendliness toward the player.',wraplength=585,justify='left',style='Hint.TLabel').pack(fill='x',pady=8)
            self.search=tk.StringVar(self);self.pick=tk.StringVar(self);ttk.Entry(body,textvariable=self.search).pack(fill='x');self.combo=ttk.Combobox(body,textvariable=self.pick,state='readonly',values=list(self.names));self.combo.pack(fill='x',pady=4);self.search.trace_add('write',lambda *_:self.filter());self.combo.bind('<MouseWheel>',lambda e:'break')
            ttk.Button(body,text='Join selected group',command=self.add_group).pack(anchor='w');self.tree=ttk.Treeview(body,show='tree',height=5,selectmode='browse');self.tree.pack(fill='both',expand=True,pady=6);ttk.Button(body,text='Leave selected group',command=self.remove_group).pack(anchor='w');self.refresh()
        center_dialog(self,wizard);self.grab_set()
    def plan_routine(self):
        from ftt.actors.daily_routine_ui import RoutineWindow
        def applied():
            self.wizard.refresh_life_summary();self.destroy()
        return RoutineWindow(self.wizard.schedule_panel,self,applied)
    def filter(self):
        vals=[k for k in self.names if all(w in k.casefold() for w in self.search.get().casefold().split())];self.combo.configure(values=vals)
        if self.pick.get() not in vals:self.pick.set(vals[0] if vals else '')
    def add_group(self):
        n=self.names.get(self.pick.get())
        if n is None or any(r['faction']==n for r in self.rows):return
        p=self.wizard.faction_panel;ranks=[k for k in rank_titles(n,p.s,p.m) if 0<=k<=127];self.rows.append(dict(faction=n,rank=min(ranks,default=0)));self.refresh()
    def remove_group(self):
        if self.tree.selection():self.rows.pop(int(self.tree.selection()[0]));self.refresh()
    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i,r in enumerate(self.rows):self.tree.insert('','end',iid=str(i),text=next((k for k,n in self.names.items() if n==r['faction']),'Previously selected group'))
    def apply(self):
        w=self.wizard
        try:
            if self.kind=='routine':
                name=self.pick.get();p=w.schedule_panel
                if name!='Keep current routine':
                    rows=routine_rows(name,w.roles_panel.enabled.get());validate_schedule({'clone':True,'schedule':rows},w.world,w.s)
                    if p.rows and not messagebox.askyesno('Replace daily routine?','This replaces the current daily activities. Continue?',parent=self):return
                    p.rows=rows;p.refresh()
            else:
                validate_members({'clone':True,'factions':self.rows},w.s);w.faction_panel.rows=deepcopy(self.rows);w.faction_panel.refresh()
            w.refresh_life_summary();self.destroy()
        except ValueError as e:messagebox.showerror('Cannot use these choices',str(e),parent=self)
