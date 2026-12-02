"""Searchable official/project faction selectors and structured rank/relationship editors."""
import tkinter as tk
from tkinter import ttk
from copy import deepcopy
from dark_dialogs import messagebox
from ftt.actors.npc_factions import choices,label,rank_titles,seed_rows,warnings,REACTIONS,FLAGS,validate_members

class FactionRows(ttk.Frame):
    def __init__(self,parent,s,m,rows,relations=False,exclude=None,seed=None):
        super().__init__(parent,padding=8);self.s=s;self.m=m;self.rows=deepcopy(rows);self.relations=relations;self.seed=seed
        self.labels=choices(s,m,exclude);self.search=tk.StringVar(self);self.pick=tk.StringVar(self);self.rank=tk.StringVar(self,value='0');self.reaction=tk.StringVar(self,value='Neutral');self.modifier=tk.StringVar(self,value='0')
        top=ttk.Frame(self);top.pack(fill='x');ttk.Label(top,text='Search factions').pack(side='left');ttk.Entry(top,textvariable=self.search).pack(side='left',fill='x',expand=True,padx=6);self.search.trace_add('write',lambda *_:self.filter())
        self.combo=ttk.Combobox(self,textvariable=self.pick,state='readonly',values=list(self.labels));self.combo.pack(fill='x',pady=4);self.combo.bind('<MouseWheel>',lambda e:'break');self.combo.bind('<<ComboboxSelected>>',self.selected_faction)
        controls=ttk.Frame(self);controls.pack(fill='x',pady=4)
        if relations:
            ttk.Label(controls,text='Reaction').pack(side='left');c=ttk.Combobox(controls,textvariable=self.reaction,values=REACTIONS,state='readonly',width=10);c.pack(side='left',padx=5);c.bind('<MouseWheel>',lambda e:'break');ttk.Label(controls,text='Disposition modifier').pack(side='left',padx=(8,0));ttk.Entry(controls,textvariable=self.modifier,width=8).pack(side='left',padx=5)
        else:
            ttk.Label(controls,text='Rank').pack(side='left');self.rank_box=ttk.Combobox(controls,textvariable=self.rank,width=8);self.rank_box.pack(side='left',padx=5);self.rank_box.bind('<MouseWheel>',lambda e:'break')
        ttk.Button(controls,text='Add / update',command=self.add).pack(side='left',padx=6)
        ttk.Button(controls,text='Remove selected',command=self.remove).pack(side='right')
        if seed is not None:ttk.Button(controls,text='Copy starting factions',command=self.copy_seed).pack(side='right',padx=4)
        cols=('reaction','modifier') if relations else ('rank','title');frame=ttk.Frame(self);frame.pack(fill='both',expand=True)
        self.tree=ttk.Treeview(frame,columns=cols,show='tree headings',selectmode='browse',height=5);self.tree.heading('#0',text='Faction / source');self.tree.column('#0',width=300,minwidth=140)
        for c in cols:self.tree.heading(c,text=c.title());self.tree.column(c,width=100,minwidth=65)
        scroll=ttk.Scrollbar(frame,command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True);self.tree.bind('<<TreeviewSelect>>',self.select_row)
        self.hint=tk.StringVar(self);ttk.Label(self,textvariable=self.hint,style='Hint.TLabel',wraplength=650,justify='left').pack(fill='x',pady=4);self.refresh()
    def filter(self):
        words=self.search.get().casefold().split();vals=[k for k in self.labels if all(w in k.casefold() for w in words)];self.combo.configure(values=vals)
        if self.pick.get() not in vals:self.pick.set(vals[0] if vals else '')
        self.selected_faction()
    def selected_faction(self,event=None):
        if self.relations:return
        n=self.labels.get(self.pick.get());titles=rank_titles(n,self.s,self.m) if n is not None else {};self.rank_box.configure(values=[str(k) for k in sorted(titles) if 0<=k<=127]);self.rank.set(str(min(titles)) if titles and min(titles)>=0 else '0')
    def add(self):
        try:
            n=self.labels.get(self.pick.get())
            if n is None:raise ValueError('Choose a faction from the list.')
            if self.relations:
                r=dict(faction=n,reaction=REACTIONS.index(self.reaction.get()),modifier=int(self.modifier.get()))
                if not -2147483648<=r['modifier']<=2147483647:raise ValueError('Modifier is outside the signed 32-bit range.')
            else:
                r=dict(faction=n,rank=int(self.rank.get()));validate_members({'clone':True,'factions':[r]},self.s)
            self.rows=[q for q in self.rows if q['faction']!=n]+[r];self.refresh()
        except ValueError as e:messagebox.showerror('Cannot set faction',str(e),parent=self)
    def remove(self):
        sel=self.tree.selection()
        if sel:del self.rows[int(sel[0])];self.refresh()
    def select_row(self,event=None):
        sel=self.tree.selection()
        if not sel:return
        r=self.rows[int(sel[0])];n=r['faction'];v=next((k for k,x in self.labels.items() if x==n),'');self.pick.set(v)
        if self.relations:self.reaction.set(REACTIONS[r['reaction']]);self.modifier.set(str(r['modifier']))
        else:self.selected_faction();self.rank.set(str(r['rank']))
    def copy_seed(self):
        if self.rows and not messagebox.askyesno('Replace memberships?','Replace the current faction list with the starting actor’s memberships?',parent=self):return
        self.rows=seed_rows(self.seed());self.refresh()
    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i,r in enumerate(self.rows):
            n=r['faction'];values=(REACTIONS[r['reaction']],r['modifier']) if self.relations else (r['rank'],rank_titles(n,self.s,self.m).get(r['rank'],''));self.tree.insert('','end',iid=str(i),text=label(n,self.s,self.m),values=values)
        if self.relations:self.hint.set('Relationships are directional, from this project faction toward the target. To make two project factions mutual, edit both. Existing game factions are never overwritten.')
        else:
            ws=warnings(self.rows,self.s,self.m);self.hint.set(('Warning: '+'\n'.join(ws)) if ws else 'New NPCs start without faction allegiances. Add memberships or explicitly copy the starting actor’s factions. Combat also depends on actor AI settings.')

class Ranks(ttk.Frame):
    def __init__(self,parent,rows):
        super().__init__(parent,padding=8);self.rows=deepcopy(rows);self.rank=tk.StringVar(self,value='0');self.male=tk.StringVar(self,value='Member');self.female=tk.StringVar(self,value='Member');bar=ttk.Frame(self);bar.pack(fill='x')
        for text,var,width in [('Rank',self.rank,5),('Male title',self.male,17),('Female title',self.female,17)]:ttk.Label(bar,text=text).pack(side='left');ttk.Entry(bar,textvariable=var,width=width).pack(side='left',padx=4,fill='x',expand=width>5)
        buttons=ttk.Frame(self);buttons.pack(fill='x',pady=4);ttk.Button(buttons,text='Add / update rank',command=self.add).pack(side='left');ttk.Button(buttons,text='Remove selected',command=self.remove).pack(side='right')
        self.tree=ttk.Treeview(self,columns=('male','female'),show='tree headings',height=4,selectmode='browse');self.tree.heading('#0',text='Rank');self.tree.column('#0',width=55,minwidth=45);self.tree.heading('male',text='Male title');self.tree.heading('female',text='Female title');self.tree.column('male',width=180);self.tree.column('female',width=180);self.tree.pack(fill='both',expand=True);self.tree.bind('<<TreeviewSelect>>',self.select);self.refresh()
    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for r in sorted(self.rows,key=lambda r:r['rank']):self.tree.insert('','end',iid=str(r['rank']),text=r['rank'],values=(r['male'],r['female']))
    def select(self,event=None):
        sel=self.tree.selection()
        if sel:
            r=next(r for r in self.rows if r['rank']==int(sel[0]));self.rank.set(str(r['rank']));self.male.set(r['male']);self.female.set(r['female'])
    def add(self):
        try:
            n=int(self.rank.get());a=self.male.get().strip();b=self.female.get().strip()
            if not 0<=n<=127 or not a or not b:raise ValueError('Rank must be 0–127 and both titles are required.')
            self.rows=[r for r in self.rows if r['rank']!=n]+[dict(rank=n,male=a,female=b)];self.refresh()
        except ValueError as e:messagebox.showerror('Cannot set rank',str(e),parent=self)
    def remove(self):
        sel=self.tree.selection()
        if sel:self.rows=[r for r in self.rows if r['rank']!=int(sel[0])];self.refresh()
