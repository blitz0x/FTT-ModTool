"""Project NPC daily/weekly schedule editor with ordered packages and coverage preview."""
import tkinter as tk
from tkinter import ttk
from copy import deepcopy
from dark_dialogs import messagebox
from ftt.actors.npc_schedule import TYPES,DAYS,locations,validate,warnings,hours

class SchedulePanel(ttk.Frame):
    def __init__(self,parent,dialog,d):
        super().__init__(parent,padding=8);self.dialog=dialog;self.rows=deepcopy(d.get('schedule',[]));self.loc=locations(dialog.world,dialog.app.game_master);self.vars={};self.selected=None
        for r in self.rows:
            if r['target'] not in self.loc.values():self.loc['Saved target '+str(r['target'])]=r['target']
        ttk.Button(self,text='Plan daily routine…',style='Accent.TButton',command=self.plan_routine).pack(anchor='w',pady=(0,4))
        ttk.Label(self,text='First matching package wins. Select a row to edit; use Move up/down to set priority. Changes commit with Save to project.',style='Hint.TLabel',wraplength=700,justify='left').pack(fill='x')
        f=ttk.Frame(self);f.pack(fill='both',expand=True,pady=5)
        cols=('type','day','time','location');self.tree=ttk.Treeview(f,columns=cols,show='tree headings',height=5,selectmode='browse');self.tree.heading('#0',text='Priority');self.tree.column('#0',width=65,stretch=False)
        for k,title,width in [('type','Activity',120),('day','Days',85),('time','Window',95),('location','Destination',260)]:self.tree.heading(k,text=title);self.tree.column(k,width=width,stretch=k=='location')
        scroll=ttk.Scrollbar(f,orient='vertical',command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True);self.tree.bind('<<TreeviewSelect>>',self.select)
        toolbar=ttk.Frame(self);toolbar.pack(fill='x');
        for title,cmd in [('Add package',self.add),('Update selected',self.update_row),('Remove',self.remove),('Move up',lambda:self.move(-1)),('Move down',lambda:self.move(1)),('Validate',self.show_warnings)]:ttk.Button(toolbar,text=title,command=cmd).pack(side='left',padx=(0,4))
        body=ttk.LabelFrame(self,text='Package settings',padding=6);body.pack(fill='x',pady=4);body.columnconfigure(1,weight=1);body.columnconfigure(3,weight=1)
        self.quests={'No condition':None,**{f'{q["name"]} [{q["edid"]}]':k for k,q in dialog.s['quests'].items()}}
        def field(k,label,row,col,choices=None,span=1):
            ttk.Label(body,text=label).grid(row=row,column=col,sticky='w',padx=(0,4),pady=2);v=self.vars[k]=tk.StringVar(self);e=ttk.Combobox(body,textvariable=v,values=list(choices),state='readonly',width=16) if choices is not None else ttk.Entry(body,textvariable=v,width=8);e.grid(row=row,column=col+1,columnspan=span,sticky='ew',padx=(0,8),pady=2)
            if choices is not None:e.bind('<MouseWheel>',lambda e:'break')
            return e
        field('type','Activity',0,0,TYPES);field('day','Days',0,2,DAYS.values());self.hour=field('hour','Start',1,0,['Any time']+[f'{i:02}:00' for i in range(24)]);self.duration=field('duration','Hours',1,2);self.target=field('target','Destination',2,0,self.loc,3);self.radius=field('radius','Spawn radius',3,0);self.vars['services']=tk.BooleanVar(self);ttk.Checkbutton(body,text='Offers services',variable=self.vars['services']).grid(row=3,column=2,columnspan=2,sticky='w');self.quest=field('quest','Quest condition',4,0,self.quests);self.stage=field('stage','Exact stage',4,2,[])
        self.hour.bind('<<ComboboxSelected>>',self.controls);self.target.bind('<<ComboboxSelected>>',self.controls);self.quest.bind('<<ComboboxSelected>>',self.controls)
        self.preview_day=tk.StringVar(self,value='Monday');pr=ttk.Frame(self);pr.pack(fill='x');ttk.Label(pr,text='Coverage preview:').pack(side='left');day=ttk.Combobox(pr,textvariable=self.preview_day,values=[DAYS[i] for i in range(7)],state='readonly',width=12);day.pack(side='left',padx=5);day.bind('<MouseWheel>',lambda e:'break');day.bind('<<ComboboxSelected>>',lambda e:self.preview());ttk.Label(pr,text='Numbers = first scheduled priority; ? = conditional',style='Hint.TLabel').pack(side='left')
        self.canvas=tk.Canvas(self,height=38,highlightthickness=0,background='#252a30');self.canvas.pack(fill='x');self.canvas.bind('<Configure>',lambda e:self.preview());self.hint=tk.StringVar(self);ttk.Label(self,textvariable=self.hint,style='Hint.TLabel',wraplength=710,justify='left').pack(fill='x',pady=(4,0));self.load(dict(id=None,type='Sandbox',day=-1,hour=-1,duration=24,target=['spawn'],radius=512,services=False,quest=None,stage=None));self.refresh()
    def plan_routine(self):
        from ftt.actors.daily_routine_ui import RoutineWindow
        return RoutineWindow(self)
    def label(self,t):return next((k for k,v in self.loc.items() if v==t),str(t))
    def controls(self,event=None):
        any_time=self.vars['hour'].get()=='Any time'
        if any_time:self.vars['duration'].set('24')
        self.duration.configure(state='disabled' if any_time else 'normal');spawn=self.loc.get(self.vars['target'].get())==['spawn']
        if not spawn:self.vars['radius'].set('0')
        self.radius.configure(state='normal' if spawn else 'disabled');q=self.quests.get(self.vars['quest'].get());stages=sorted({0,*[r['index'] for r in self.dialog.s['quests'][q]['stages']]}) if q else []
        self.stage.configure(values=[str(i) for i in stages],state='readonly' if q else 'disabled')
        if self.vars['stage'].get() not in [str(i) for i in stages]:self.vars['stage'].set(str(stages[0]) if stages else '')
    def load(self,r):
        values={'type':r['type'],'day':DAYS[r['day']],'hour':'Any time' if r['hour']==-1 else f'{r["hour"]:02}:00','duration':str(r['duration']),'target':self.label(r['target']),'radius':str(r['radius']),'services':r['services'],'quest':next((k for k,v in self.quests.items() if v==r['quest']),'No condition'),'stage':str(r['stage']) if r['stage'] is not None else ''}
        for k,v in values.items():self.vars[k].set(v)
        self.controls()
    def read(self,k=None):
        v={k:v.get() for k,v in self.vars.items()};q=self.quests[v['quest']];r=dict(id=k,type=v['type'],day=next(i for i,n in DAYS.items() if n==v['day']),hour=-1 if v['hour']=='Any time' else int(v['hour'][:2]),duration=int(v['duration']),target=deepcopy(self.loc[v['target']]),radius=int(v['radius']),services=v['services'],quest=q,stage=int(v['stage']) if q else None);validate({'clone':True,'schedule':[r]},self.dialog.world,self.dialog.s);return r
    def select(self,event=None):
        sel=self.tree.selection()
        if sel:self.selected=int(sel[0]);self.load(self.rows[self.selected])
        else:self.selected=None
    def refresh(self,index=None):
        self.tree.delete(*self.tree.get_children());self.selected=None
        for i,r in enumerate(self.rows):
            h=r['hour'];time='Any time' if h==-1 else f'{h:02}:00–{(h+r["duration"])%24:02}:00'+(' +1d' if h+r['duration']>24 else '')
            self.tree.insert('','end',iid=str(i),text=str(i+1),values=(r['type'],DAYS[r['day']],time,self.label(r['target'])))
        if index is not None and 0<=index<len(self.rows):self.tree.selection_set(str(index));self.tree.see(str(index));self.select()
        d={'clone':True,'schedule':self.rows,'placement':self.dialog.locations.get(self.dialog.get('location'))};ws=warnings(d,self.dialog.world,self.dialog.app.game_master);self.hint.set(('  •  '.join(ws[:3])+ (f'  •  +{len(ws)-3} more (Validate)' if len(ws)>3 else '')) if ws else 'No schedule warnings. Runtime behavior still requires a playtest.');self.preview()
    def preview(self):
        c=self.canvas;c.delete('all');width=max(24,c.winfo_width());step=width/24;day=next(i for i in range(7) if DAYS[i]==self.preview_day.get());windows=[hours(r) for r in self.rows];palette=['#3d718a','#8a6845','#59784a','#75628d','#4e7972']
        for h in range(24):
            n=next((i for i,hs in enumerate(windows) if day*24+h in hs),None);x=h*step;fill=palette[n%len(palette)] if n is not None else '#42464c';c.create_rectangle(x,1,x+step-1,21,fill=fill,outline='');c.create_text(x+step/2,11,text=('?' if self.rows[n]['quest'] else str(n+1)) if n is not None else '–',fill='white',font=('TkDefaultFont',8));
            if h%3==0:c.create_text(x+2,30,text=f'{h:02}',anchor='w',fill='#ddd',font=('TkDefaultFont',8))
    def add(self):
        try:
            if len(self.rows)>=128:raise ValueError('Maximum 128 packages per actor')
            self.rows.append(self.read());self.refresh(len(self.rows)-1)
        except (ValueError,KeyError) as e:messagebox.showerror('AI schedule',str(e),parent=self.dialog)
    def update_row(self):
        if self.selected is None:return
        try:i=self.selected;self.rows[i]=self.read(self.rows[i]['id']);self.refresh(i)
        except (ValueError,KeyError) as e:messagebox.showerror('AI schedule',str(e),parent=self.dialog)
    def remove(self):
        if self.selected is not None:i=self.selected;self.rows.pop(i);self.refresh(min(i,len(self.rows)-1))
    def move(self,delta):
        i=self.selected
        if i is not None and 0<=i+delta<len(self.rows):self.rows[i],self.rows[i+delta]=self.rows[i+delta],self.rows[i];self.refresh(i+delta)
    def show_warnings(self):
        ws=warnings({'clone':True,'schedule':self.rows,'placement':self.dialog.locations.get(self.dialog.get('location'))},self.dialog.world,self.dialog.app.game_master)
        messagebox.showinfo('Schedule validation','\n'.join(ws) or 'No schedule warnings. Runtime behavior remains unverified.',parent=self.dialog)
    def value(self,s):
        from narrative import allocate
        rs=deepcopy(self.rows)
        # Save also commits edits to the selected row, without requiring Update.
        if self.selected is not None:rs[self.selected]=self.read(rs[self.selected]['id'])
        for r in rs:
            if r['id'] is None:r['id']=allocate(s)
        validate({'clone':True,'schedule':rs},self.dialog.world,s);return rs
