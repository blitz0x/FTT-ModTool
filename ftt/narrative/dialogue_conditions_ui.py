"""Visual condition groups for a graph topic, edited as a transactional draft."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from window_policy import EditorWindow
from design_ui import BG
from ftt.narrative.dialogue_conditions import KINDS,OPS,INVERT,choices,describe,validate_row,validate

class ConditionEditor(EditorWindow):
    def __init__(self,owner,topic,s,m,on_apply,recruitment=False):
        super().__init__(owner);self.owner=owner;self.s=s;self.m=m;self.on_apply=on_apply;self.groups=deepcopy(topic.get('conditions',[]));self.refs={};self.title('Dialogue conditions • '+topic['name']);self.geometry('900x620');self.minsize(720,500);self.configure(bg=BG)
        outer=ttk.Frame(self,padding=12);outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='Every group must pass (AND). Within a group, any one check may pass (OR).',wraplength=820).pack(anchor='w',pady=(0,4))
        ttk.Label(outer,text='The companion must also not be a current teammate.' if recruitment else 'The speaker and exact quest stage in the topic properties are always required independently.',style='Hint.TLabel',wraplength=820).pack(anchor='w',pady=(0,8))
        area=ttk.Frame(outer);area.pack(fill='both',expand=True);self.tree=ttk.Treeview(area,show='tree',selectmode='browse',height=10);self.tree.column('#0',width=760);sb=ttk.Scrollbar(area,command=self.tree.yview);self.tree.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');self.tree.pack(side='left',fill='both',expand=True);self.tree.bind('<<TreeviewSelect>>',self.load_selected)
        buttons=ttk.Frame(outer);buttons.pack(fill='x',pady=6)
        for title,fn in [('Add AND group',lambda:self.add(False)),('Add OR check',lambda:self.add(True)),('Update selected',self.update_selected),('Invert selected',self.invert),('Remove selected',self.remove)]:ttk.Button(buttons,text=title,command=fn).pack(side='left',padx=(0,5))
        form=ttk.Frame(outer);form.pack(fill='x',pady=6);form.columnconfigure(1,weight=1)
        self.kind=tk.StringVar(value=KINDS[0]);self.query=tk.StringVar();self.ref=tk.StringVar();self.op=tk.StringVar(value='>=');self.value=tk.StringVar(value='50')
        def combo(row,label,var,values,width=32):
            ttk.Label(form,text=label).grid(row=row,column=0,sticky='w',pady=3);c=ttk.Combobox(form,textvariable=var,values=values,state='readonly',width=width);c.grid(row=row,column=1,sticky='ew',pady=3);c.bind('<MouseWheel>',lambda e:'break');return c
        c=combo(0,'Check',self.kind,KINDS);c.bind('<<ComboboxSelected>>',self.change_kind)
        ttk.Label(form,text='Filter records').grid(row=1,column=0,sticky='w');ttk.Entry(form,textvariable=self.query).grid(row=1,column=1,sticky='ew',pady=3)
        self.refbox=combo(2,'Actor value / record',self.ref,[]);combo(3,'Comparison',self.op,list(OPS));ttk.Label(form,text='Required value').grid(row=4,column=0,sticky='w');ttk.Entry(form,textvariable=self.value).grid(row=4,column=1,sticky='ew',pady=3)
        self.hint=tk.StringVar();ttk.Label(outer,textvariable=self.hint,style='Hint.TLabel',wraplength=820).pack(anchor='w')
        bar=ttk.Frame(outer);bar.pack(fill='x',pady=(8,0));ttk.Button(bar,text='Cancel',command=self.close).pack(side='right');ttk.Button(bar,text='Apply conditions',style='Accent.TButton',command=self.save).pack(side='right',padx=6)
        self.query.trace_add('write',lambda *_:self.filter());self.change_kind();self.refresh();self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Escape>',lambda e:self.close());self.transient(owner);self.grab_set()
    def change_kind(self,event=None):
        kind=self.kind.get();self.refs=choices(kind,self.s,self.m);self.query.set('');self.ref.set('Speech' if kind=='Skill / SPECIAL' else next(iter(self.refs),''));self.filter()
        self.op.set('=' if kind=='Faction membership' else '>=');self.value.set('1' if kind=='Faction membership' else '50' if kind=='Skill / SPECIAL' else '10' if kind=='Quest stage' else '1')
        self.hint.set('Faction membership: 1 = member, 0 = not a member.' if kind=='Faction membership' else 'Fame and infamy use raw reputation points, not named reputation ranks.' if kind in ('Fame','Infamy') else 'Use the opposite comparison on another linked choice for a failure branch. Skill checks are availability gates.')
    def filter(self):
        q=self.query.get().casefold();vals=[x for x in self.refs if q in x.casefold()];self.refbox.configure(values=vals)
        if self.ref.get() not in vals:self.ref.set(vals[0] if vals else '')
    def selection(self):
        a=self.tree.selection();return tuple(map(int,a[0].split(':'))) if a else ()
    def refresh(self,select=None):
        self.tree.delete(*self.tree.get_children())
        for i,g in enumerate(self.groups):
            self.tree.insert('','end',iid=str(i),text=f'Group {i+1} • '+('ANY of these checks' if len(g)>1 else 'Required check'),open=True)
            for j,r in enumerate(g):self.tree.insert(str(i),'end',iid=f'{i}:{j}',text=('OR  ' if j else '')+describe(r,self.s,self.m))
        if select is not None and self.tree.exists(select):self.tree.selection_set(select);self.tree.see(select)
    def load_selected(self,event=None):
        sel=self.selection()
        if len(sel)!=2:return
        i,j=sel;r=self.groups[i][j];self.kind.set(r['kind']);self.change_kind();self.ref.set(next((x for x,n in self.refs.items() if n==r['ref']),''));self.op.set(r['op']);self.value.set(str(r['value']))
    def row(self):
        if self.ref.get() not in self.refs:raise ValueError('Choose a valid actor value or record. Load game data if necessary.')
        r=dict(kind=self.kind.get(),ref=self.refs[self.ref.get()],op=self.op.get(),value=int(self.value.get()));validate_row(r,self.s);return r
    def add(self,as_or):
        try:
            r=self.row();sel=self.selection()
            if as_or:
                if not sel:raise ValueError('Select the group to add an alternative to.')
                i=sel[0];self.groups[i].append(r)
            else:i=len(self.groups);self.groups.append([r])
            self.refresh(f'{i}:{len(self.groups[i])-1}')
        except Exception as exc:messagebox.showerror('Condition',str(exc),parent=self)
    def update_selected(self):
        try:
            sel=self.selection()
            if len(sel)!=2:raise ValueError('Select a check to update.')
            i,j=sel;self.groups[i][j]=self.row();self.refresh(f'{i}:{j}')
        except Exception as exc:messagebox.showerror('Condition',str(exc),parent=self)
    def invert(self):
        sel=self.selection()
        if len(sel)==2:
            i,j=sel;r=self.groups[i][j];r['op']=INVERT[r['op']];self.refresh(f'{i}:{j}');self.load_selected()
    def remove(self):
        sel=self.selection()
        if not sel:return
        i=sel[0]
        if len(sel)==1:del self.groups[i]
        else:
            del self.groups[i][sel[1]]
            if not self.groups[i]:del self.groups[i]
        self.refresh()
    def save(self):
        try:validate({'conditions':self.groups},self.s);self.on_apply(deepcopy(self.groups));self.close()
        except Exception as exc:messagebox.showerror('Conditions',str(exc),parent=self)
    def close(self):
        self.destroy()
        if self.owner.winfo_exists():self.owner.grab_set()
