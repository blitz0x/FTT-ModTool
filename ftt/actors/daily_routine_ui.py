"""Shared guided routine planner for new and existing project NPCs."""
import tkinter as tk
from tkinter import ttk
from copy import deepcopy
from dark_dialogs import messagebox
from window_policy import EditorWindow, center_dialog
from ftt.actors.daily_routine import PRESETS, daily_plan
from ftt.actors.npc_schedule import validate, locations


class RoutineWindow(EditorWindow):
    def __init__(self,panel,parent=None,on_apply=None):
        owner=panel.dialog
        super().__init__(parent or owner);self.panel=panel;self.owner=owner;self.on_apply=on_apply
        self.previous_grab=self.grab_current();self.protocol('WM_DELETE_WINDOW',self.destroy)
        self.title('Plan daily routine');self.transient(parent or owner);self.geometry('780x590');self.minsize(620,510)
        self.loc=locations(owner.world,owner.app.game_master)
        self.loc.update(panel.loc)
        from original_locations import catalog,browse_status
        master=owner.app.game_master
        # Read-only destinations: choosing a CELL does not add scenery overrides.
        for cid,v in catalog(master).items():
            if browse_status(master,cid,v)=='NPC placement ready':
                self.loc.setdefault(f'Game / {v[0]} [{cid:08X}]',['original',cid])
        self.default=next(k for k,v in self.loc.items() if v==['spawn'])
        self.vars={};self.combos={};self.rows=[]
        body=ttk.Frame(self,padding=12);body.pack(fill='both',expand=True)
        foot=ttk.Frame(body);foot.pack(side='bottom',fill='x',pady=(8,0))
        ttk.Button(foot,text='Cancel',command=self.destroy).pack(side='right')
        self.apply_button=ttk.Button(foot,text='Use this routine',style='Accent.TButton',command=self.apply);self.apply_button.pack(side='right',padx=6)
        ttk.Label(body,text='Where does this character spend the day?',style='Title.TLabel').pack(anchor='w')
        ttk.Label(body,text='Choose a home, workplace and leisure area. The game chooses furniture and paths within those areas. Recruited companions prioritize player commands.',style='Hint.TLabel',wraplength=710,justify='left').pack(fill='x',pady=(4,8))
        form=ttk.Frame(body);form.pack(fill='x');form.columnconfigure(1,weight=1);form.columnconfigure(3,weight=1)
        def choice(k,label,r,c,values,value,span=1):
            ttk.Label(form,text=label).grid(row=r,column=c,sticky='w',padx=(0,6),pady=2)
            v=self.vars[k]=tk.StringVar(self,value=value);e=ttk.Combobox(form,textvariable=v,values=values,state='readonly',width=14);e.grid(row=r,column=c+1,columnspan=span,sticky='ew',padx=(0,6),pady=2);e.bind('<MouseWheel>',lambda e:'break');e.bind('<<ComboboxSelected>>',lambda e:self.preview());self.combos[k]=e;return e
        choice('preset','Routine',0,0,PRESETS,PRESETS[0],3)
        self.search=tk.StringVar(self);ttk.Label(form,text='Find locations').grid(row=1,column=0,sticky='w');ttk.Entry(form,textvariable=self.search).grid(row=1,column=1,columnspan=3,sticky='ew',padx=(0,6))
        for r,k,label in [(2,'home','Home / bed'),(3,'work','Workplace'),(4,'leisure','Leisure area')]:
            choice(k,label,r,0,list(self.loc),self.default,3)
        times=[f'{i:02}:00' for i in range(24)]
        choice('sleep','Bedtime',5,0,times,'22:00');choice('wake','Wake up',5,2,times,'06:00')
        choice('start','Start work',6,0,times,'08:00');choice('end','Finish work',6,2,times,'17:00')
        choice('leisure_hours','Leisure hours',7,0,[str(i) for i in range(25)],'2')
        self.services=tk.BooleanVar(self,value=owner.roles_panel.enabled.get() or any(v.get() for v in owner.services_panel.enabled.values()))
        self.service_box=ttk.Checkbutton(form,text='Offers services during activity',variable=self.services,command=self.preview);self.service_box.grid(row=7,column=2,columnspan=2,sticky='w')
        self.search.trace_add('write',lambda *_:self.filter())
        ttk.Label(body,text='Daily preview',style='Title.TLabel').pack(anchor='w',pady=(8,2))
        f=ttk.Frame(body);f.pack(fill='both',expand=True)
        self.tree=ttk.Treeview(f,columns=('when','activity','where'),show='headings',height=5)
        for k,label,width in [('when','Time',125),('activity','Activity',140),('where','Destination',300)]:self.tree.heading(k,text=label);self.tree.column(k,width=width,stretch=k=='where')
        bar=ttk.Scrollbar(f,orient='vertical',command=self.tree.yview);bar.pack(side='right',fill='y');self.tree.configure(yscrollcommand=bar.set);self.tree.pack(fill='both',expand=True)
        self.note=tk.StringVar(self);ttk.Label(body,textvariable=self.note,style='Hint.TLabel',wraplength=710,justify='left').pack(fill='x',pady=(4,0))
        self.preview();center_dialog(self,parent or owner);self.grab_set()

    def destroy(self):
        previous=self.previous_grab
        super().destroy()
        if previous is not None and previous.winfo_exists():previous.grab_set()

    def filter(self):
        tokens=self.search.get().casefold().split()
        for k in ('home','work','leisure'):
            selected=self.vars[k].get();values=[n for n in self.loc if all(t in n.casefold() for t in tokens)]
            self.combos[k].configure(values=list(dict.fromkeys([selected,*values])))

    def plan(self):
        v={k:x.get() for k,x in self.vars.items()}
        return daily_plan(v['preset'],self.loc[v['home']],self.loc[v['work']],self.loc[v['leisure']],
                          *(int(v[k][:2]) for k in ('sleep','wake','start','end')),int(v['leisure_hours']),self.services.get())

    def preview(self):
        preset=self.vars['preset'].get();working=preset=='Home and work';sleeping=preset!='Stay near home'
        for k in ('work','start','end'):self.combos[k].configure(state='readonly' if working else 'disabled')
        for k in ('sleep','wake','leisure','leisure_hours'):self.combos[k].configure(state='readonly' if sleeping else 'disabled')
        self.service_box.configure(state='normal' if working or not sleeping else 'disabled')
        self.tree.delete(*self.tree.get_children())
        try:
            self.rows=self.plan();validate({'clone':True,'schedule':self.rows},self.owner.world,self.owner.s)
            for r in self.rows:
                h=r['hour'];n=r['duration'];when='All day' if h==-1 else f'{h:02}:00–{(h+n)%24:02}:00'+(' (+1d)' if h+n>24 else '')
                activity='Work' if r['type']=='Work (sandbox)' else 'Return home / relax' if r['type']=='Sandbox' else r['type']
                label=next((k for k,v in self.loc.items() if v==r['target']),str(r['target']))
                self.tree.insert('','end',values=(when,activity,label))
            self.note.set('24 hours covered. '+('Sleeping requires an accessible bed. ' if sleeping else '')+'Different locations require connected doors and navmesh; verify in game.')
            self.apply_button.state(['!disabled'])
        except (ValueError,KeyError) as e:self.rows=[];self.note.set(str(e));self.apply_button.state(['disabled'])

    def apply(self):
        self.preview()
        if not self.rows:return
        p=self.panel
        if p.rows and not messagebox.askyesno('Replace routine?','Replace the current custom schedule with this daily plan? Other NPC settings are unchanged.',parent=self):return
        for r in self.rows:
            if r['target'] not in p.loc.values():
                name=next(k for k,v in self.loc.items() if v==r['target']);p.loc[name]=deepcopy(r['target'])
        p.target.configure(values=list(p.loc));p.rows=deepcopy(self.rows);p.refresh()
        callback=self.on_apply
        self.destroy()
        if callback:callback()
