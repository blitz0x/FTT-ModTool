"""No-code ending and failure authoring from the dialogue graph."""
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from window_policy import EditorWindow
from design_ui import PANEL, FG
from ftt.narrative.quest_outcomes import configure

class OutcomeDialog(EditorWindow):
    def __init__(self,graph):
        super().__init__(graph);self.graph=graph;self.topic=graph.current
        self.title('Quest outcome');self.geometry('750x680');self.minsize(650,590)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        q=graph.s['quests'][graph.q];d=q['topics'].get(self.topic,{})
        ttk.Label(f,text='Create a quest outcome',style='Title.TLabel').pack(anchor='w')
        ttk.Label(f,text='Create a native ending stage and guarded actions. For alternate endings, add separate linked choices first. Existing dialogue actions are never replaced.',wraplength=680).pack(anchor='w',pady=5)
        self.mode=tk.StringVar(value='Complete via dialogue' if self.topic else 'Fail when NPC dies')
        modes=['Complete via dialogue','Fail via dialogue','Fail when NPC dies'] if self.topic else ['Fail when NPC dies']
        ttk.Combobox(f,textvariable=self.mode,values=modes,state='readonly').pack(fill='x')
        self.stage_options={f"{r['index']} — {r['text'][:100]}":r['index'] for r in sorted(q['stages'],key=lambda r:r['index']) if r['flag']==0 and r['index']>0}
        self.stage=tk.StringVar(value=next((k for k,n in self.stage_options.items() if n==d.get('stage')),next(iter(self.stage_options),'')))
        ttk.Label(f,text='Only while quest is at this stage').pack(anchor='w',pady=(6,0));ttk.Combobox(f,textvariable=self.stage,values=list(self.stage_options),state='readonly').pack(fill='x')
        self.npcs={f"{n['name']} [{n['edid']}]":k for k,n in graph.s['npcs'].items() if n.get('clone') and n.get('placement') and not n.get('stats',{}).get('essential')}
        self.npc=tk.StringVar(value=next(iter(self.npcs),''));self.target_label=ttk.Label(f,text='');self.target_label.pack(anchor='w',pady=(6,0));self.npcbox=ttk.Combobox(f,textvariable=self.npc,values=list(self.npcs),state='readonly');self.npcbox.pack(fill='x')
        ttk.Label(f,text='Journal outcome text').pack(anchor='w',pady=(6,0));self.journal=tk.StringVar(value='Quest completed.');ttk.Entry(f,textvariable=self.journal).pack(fill='x')
        self.pay=ttk.LabelFrame(f,text='Completion objectives and rewards',padding=8);self.pay.pack(fill='both',expand=True,pady=8)
        self.objective_rows=sorted(q['objectives'],key=lambda r:r['index']);self.objs=tk.Listbox(self.pay,height=4,selectmode='multiple',exportselection=False,bg=PANEL,fg=FG);self.objs.pack(fill='x')
        for r in self.objective_rows:self.objs.insert('end',f"{r['index']} — {r['text']}")
        ttk.Label(self.pay,text='Select only objectives completed by this ending.',style='Hint.TLabel').pack(anchor='w')
        row=ttk.Frame(self.pay);row.pack(fill='x',pady=4);self.xp=tk.StringVar(value='100');self.caps=tk.StringVar(value='0')
        for text,var in [('XP',self.xp),('Caps',self.caps)]:ttk.Label(row,text=text).pack(side='left',padx=4);ttk.Entry(row,textvariable=var,width=10).pack(side='left')
        self.items=[];self.itemlist=tk.Listbox(self.pay,height=3,bg=PANEL,fg=FG,exportselection=False);self.itemlist.pack(fill='both',expand=True)
        row=ttk.Frame(self.pay);row.pack(fill='x',pady=(4,0));ttk.Button(row,text='+ Reward item',command=self.pick).pack(side='left');ttk.Button(row,text='Remove selected',command=self.remove).pack(side='left',padx=5)
        self.hint=tk.StringVar();self.hint_widget=ttk.Label(f,textvariable=self.hint,wraplength=680,style='Hint.TLabel');self.hint_widget.pack(anchor='w')
        bar=ttk.Frame(f);bar.pack(fill='x',pady=4);ttk.Button(bar,text='Cancel',command=self.close).pack(side='right');ttk.Button(bar,text='Create outcome',style='Accent.TButton',command=self.save).pack(side='right',padx=6)
        self.mode.trace_add('write',self.refresh);self.stage.trace_add('write',self.select_objective);self.select_objective();self.refresh();self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Escape>',lambda e:self.close());self.transient(graph);self.grab_set()
    def select_objective(self,*_):
        self.objs.selection_clear(0,'end')
        for i,r in enumerate(self.objective_rows):
            if r['index']==self.stage_options.get(self.stage.get()):self.objs.selection_set(i)
    def refresh(self,*_):
        death=self.mode.get()=='Fail when NPC dies';failed=self.mode.get()!='Complete via dialogue'
        if death:self.target_label.configure(text='NPC whose death fails this stage');self.npcbox.pack(after=self.target_label,fill='x')
        else:self.target_label.configure(text='Selected dialogue: '+self.graph.topics.get(self.topic,{}).get('name','None'));self.npcbox.pack_forget()
        if failed:self.pay.pack_forget()
        else:self.pay.pack(before=self.hint_widget,fill='both',expand=True,pady=8)
        if self.journal.get() in ('Quest completed.','Quest failed.'):self.journal.set('Quest failed.' if failed else 'Quest completed.')
        self.hint.set('Death must occur during the selected stage. Earlier deaths are not tracked.' if death else 'This ending changes the quest stage once and ends the conversation. Save the graph to commit.')
    def pick(self):
        from ftt.narrative.quest_item_picker import QuestItemPicker
        from ftt.gameplay.script_inventory import project_options,register,label
        from copy import deepcopy
        g=self.graph;m=g.owner.app.game_master
        if m is None:messagebox.showerror('Reward item','Load game data first.',parent=self);return
        def add(n,count):
            draft=deepcopy(g.s);register(draft,n,m,g.world);self.items.append((n,count));self.itemlist.insert('end',f'{label(draft,n)} × {count}')
        QuestItemPicker(self,m,add,with_quantity=True,project=g.s,registry_items=project_options(g.world))
    def remove(self):
        if self.itemlist.curselection():i=self.itemlist.curselection()[0];self.itemlist.delete(i);self.items.pop(i)
    def save(self):
        g=self.graph;failed=self.mode.get()!='Complete via dialogue';death=self.mode.get()=='Fail when NPC dies'
        try:
            end=configure(g.world,g.s,g.q,self.stage_options.get(self.stage.get()),self.journal.get(),topic=None if death else self.topic,death_npc=self.npcs.get(self.npc.get()) if death else None,failed=failed,objectives=[] if failed else [self.objective_rows[i]['index'] for i in self.objs.curselection()],xp=0 if failed else int(self.xp.get()),caps=0 if failed else int(self.caps.get()),rewards=[] if failed else self.items,master=g.owner.app.game_master)
            g.select(g.current,False);g.status.set(f'Outcome stage {end} created. Save graph to commit.');self.close()
        except (ValueError,KeyError) as e:messagebox.showerror('Quest outcome',str(e),parent=self)
    def close(self):self.destroy();self.graph.grab_set()
