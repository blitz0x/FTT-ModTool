"""Beginner branching and structural dialogue walkthrough windows."""
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from design_ui import BG, FG, PANEL
from window_policy import EditorWindow
from ftt.narrative.dialogue_branches import add_branch, Walkthrough
from ftt.narrative.dialogue_conditions import AV, describe

class BranchDialog(EditorWindow):
    def __init__(self, graph):
        super().__init__(graph);self.graph=graph;self.parent_key=graph.current
        self.title('Create dialogue branch');self.geometry('790x610');self.minsize(660,540);self.configure(bg=BG)
        outer=ttk.Frame(self,padding=12);outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='Create two player choices',style='Title.TLabel').pack(anchor='w')
        ttk.Label(outer,text='Both choices are linked to the selected topic. A skill check creates complementary availability conditions.',wraplength=690).pack(anchor='w',pady=6)
        self.mode=tk.StringVar(value='Two choices');self.skill=tk.StringVar(value='Speech');self.threshold=tk.StringVar(value='50')
        row=ttk.Frame(outer);row.pack(fill='x',pady=4)
        for var,values,width in [(self.mode,['Two choices','Skill check'],17),(self.skill,list(AV),20)]:
            c=ttk.Combobox(row,textvariable=var,values=values,state='readonly',width=width);c.pack(side='left',padx=(0,6));c.bind('<MouseWheel>',lambda e:'break')
            if var is self.skill:self.skillbox=c
        self.valuebox=ttk.Entry(row,textvariable=self.threshold,width=7);self.valuebox.pack(side='left');self.mode.trace_add('write',self.mode_changed)
        self.stage_options={'No stage change':None,**{str(r['index']):r['index'] for r in graph.s['quests'][graph.q]['stages']}}
        columns=ttk.Frame(outer);columns.pack(fill='both',expand=True,pady=6);columns.columnconfigure((0,1),weight=1);columns.rowconfigure(0,weight=1)
        self.forms=[]
        for i in range(2):
            f=ttk.LabelFrame(columns,text=f'Choice {i+1}',padding=8);f.grid(row=0,column=i,sticky='nsew',padx=4)
            name=tk.StringVar(value=('Yes, I will.' if i==0 else 'No, thanks.'));end=tk.BooleanVar();stage=tk.StringVar(value='No stage change')
            ttk.Label(f,text='Player choice').pack(anchor='w');ttk.Entry(f,textvariable=name).pack(fill='x',pady=(0,8));ttk.Label(f,text='NPC response').pack(anchor='w')
            response=tk.Text(f,height=5,width=24,wrap='word',bg=PANEL,fg=FG,insertbackground=FG);response.pack(fill='both',expand=True);response.insert('1.0',('Thank you.' if i==0 else 'Very well.'))
            ttk.Checkbutton(f,text='End conversation',variable=end).pack(anchor='w',pady=5)
            ttk.Label(f,text='After response: set quest stage').pack(anchor='w');ttk.Combobox(f,textvariable=stage,values=list(self.stage_options),state='readonly').pack(fill='x')
            self.forms.append((f,name,response,end,stage))
        self.mode_changed();bar=ttk.Frame(outer);bar.pack(fill='x');ttk.Button(bar,text='Cancel',command=self.close).pack(side='right');ttk.Button(bar,text='Create branch',style='Accent.TButton',command=self.save).pack(side='right',padx=6)
        self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Escape>',lambda e:self.close());self.transient(graph);self.grab_set()
    def mode_changed(self,*_):
        skill=self.mode.get()=='Skill check';self.skillbox.configure(state='readonly' if skill else 'disabled');self.valuebox.configure(state='normal' if skill else 'disabled')
        for i,(f,*_) in enumerate(self.forms):f.configure(text=('Pass • at least threshold' if i==0 else 'Fail • below threshold') if skill else f'Choice {i+1}')
    def save(self):
        try:
            options=[dict(name=n.get(),response=r.get('1.0','end-1c'),goodbye=e.get(),set_stage=self.stage_options[st.get()]) for _,n,r,e,st in self.forms]
            check=dict(kind='Skill / SPECIAL',ref=self.skill.get(),op='>=',value=int(self.threshold.get())) if self.mode.get()=='Skill check' else None
            keys=add_branch(self.graph.s,self.graph.q,self.parent_key,options,check)
            self.graph.select(keys[0],False);self.graph.fit_graph();self.close()
        except (ValueError,KeyError) as exc:messagebox.showerror('Create branch',str(exc),parent=self)
    def close(self):
        self.destroy();self.graph.grab_set()

class PreviewDialog(EditorWindow):
    def __init__(self,graph):
        super().__init__(graph);self.graph=graph;self.walk=Walkthrough(graph.topics);self.title('Conversation walkthrough');self.geometry('760x620');self.minsize(540,430);self.configure(bg=BG)
        outer=ttk.Frame(self,padding=12);outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='Conversation walkthrough',style='Title.TLabel').pack(anchor='w');ttk.Label(outer,text='Explore every authored branch. Conditions and actions are shown, not evaluated or executed. Nothing is changed in the project.',wraplength=640).pack(anchor='w',pady=6)
        self.transcript=tk.Text(outer,height=8,wrap='word',bg=PANEL,fg=FG);self.transcript.pack(fill='both',expand=True)
        ttk.Label(outer,text='Available graph choices (runtime checks may hide these)').pack(anchor='w',pady=5)
        area=ttk.Frame(outer);area.pack(fill='both',expand=True);self.options=ttk.Treeview(area,show='tree',height=7,selectmode='browse');sb=ttk.Scrollbar(area,command=self.options.yview);sb.pack(side='right',fill='y');self.options.configure(yscrollcommand=sb.set);self.options.pack(fill='both',expand=True);self.options.bind('<Double-1>',lambda e:self.choose())
        bar=ttk.Frame(outer);bar.pack(fill='x',pady=6)
        for text,fn in [('Back',self.back),('Restart',self.restart),('Choose selected',self.choose)]:ttk.Button(bar,text=text,command=fn).pack(side='left',padx=3)
        ttk.Button(bar,text='Close',command=self.close).pack(side='right');self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Escape>',lambda e:self.close());self.transient(graph);self.grab_set();self.refresh()
    def details(self,d):
        out=[]
        if d['stage'] is not None:out.append('Requires quest stage '+str(d['stage']))
        for group in d.get('conditions',[]):out.append(' OR '.join(describe(r,self.graph.s,self.graph.owner.app.game_master) for r in group))
        if d.get('once'):out.append('Say once')
        return out
    def refresh(self):
        self.transcript.configure(state='normal');self.transcript.delete('1.0','end')
        for key in self.walk.path:
            d=self.walk.topics[key];speaker=self.graph.s['npcs'].get(d['speaker'],{}).get('name','NPC');self.transcript.insert('end',f"Player: {d['name']}\n{speaker}: {d['response']}\n")
            for check in self.details(d):self.transcript.insert('end','  Requires: '+check+'\n')
            for row in d.get('actions',[]):self.transcript.insert('end','  Action: '+row['kind']+((' '+str(row['index'])) if row.get('index') is not None else '')+'\n')
            self.transcript.insert('end','\n')
        if not self.walk.choices():self.transcript.insert('end','[No further linked choices]\n')
        self.transcript.see('end');self.transcript.configure(state='disabled');self.options.delete(*self.options.get_children())
        for key in self.walk.choices():
            d=self.walk.topics[key];self.options.insert('','end',iid=key,text=d['name']+('  |  '+'; '.join(self.details(d)) if self.details(d) else ''))
        if self.walk.choices():self.options.selection_set(self.walk.choices()[0])
    def choose(self):
        if self.options.selection():self.walk.choose(self.options.selection()[0]);self.refresh()
    def back(self):self.walk.back();self.refresh()
    def restart(self):self.walk.restart();self.refresh()
    def close(self):self.destroy();self.graph.grab_set()
