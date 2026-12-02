"""Shared project picker for actor links; existing base-game tabs stay intact."""
import tkinter as tk
from tkinter import ttk
from copy import deepcopy
from ftt.projects.project_record_ui import ProjectPicker
from ftt.actors.npc_record_links import SCALARS,COLLECTIONS,options
from dark_dialogs import messagebox

class ActorLinksPanel(ttk.Frame):
    def __init__(self,parent,dialog,d):
        super().__init__(parent,padding=10);self.dialog=dialog;self.data=deepcopy(d.get('record_links',{}));self.names={};self.field=tk.StringVar(self,value='Class');self.fields={v[1]:k for k,v in {**SCALARS,**COLLECTIONS}.items()};self.current=None;self.picker=None
        ttk.Label(self,text='Project record assignments',style='Title.TLabel').pack(anchor='w')
        ttk.Label(self,text='Race must be a duplicate of the starting race. Class and combat style override the normal tabs at publish. Factions and abilities are added; custom packages follow companion and generated schedule packages. Character preview uses the starting race.',wraplength=660,style='Hint.TLabel').pack(anchor='w',pady=5)
        top=ttk.Frame(self);top.pack(fill='x');combo=ttk.Combobox(top,textvariable=self.field,values=list(self.fields),state='readonly');combo.pack(side='left',fill='x',expand=True);combo.bind('<<ComboboxSelected>>',self.change)
        ttk.Button(top,text='Refresh records',command=self.change).pack(side='left',padx=5)
        body=ttk.Frame(self);body.pack(fill='both',expand=True,pady=6);self.left=ttk.Frame(body);self.left.pack(side='left',fill='both',expand=True);right=ttk.Frame(body);right.pack(side='left',fill='both',expand=True,padx=(8,0))
        self.tree=ttk.Treeview(right,show='tree',selectmode='browse',height=8);self.tree.pack(fill='both',expand=True)
        bar=ttk.Frame(right);bar.pack(fill='x',pady=4);ttk.Button(bar,text='Remove',command=self.remove).pack(side='left');ttk.Button(bar,text='↑',width=3,command=lambda:self.move(-1)).pack(side='left');ttk.Button(bar,text='↓',width=3,command=lambda:self.move(1)).pack(side='left')
        bottom=ttk.Frame(self);bottom.pack(fill='x');self.rank=tk.StringVar(self,value='0');self.rank_label=ttk.Label(bottom,text='Faction rank');self.rank_entry=ttk.Spinbox(bottom,from_=0,to=127,textvariable=self.rank,width=5);self.add_btn=ttk.Button(bottom,text='Assign selected',command=self.add);self.add_btn.pack(side='right');self.change()
    def change(self,event=None):
        self.current=self.fields[self.field.get()];typ=({**SCALARS,**COLLECTIONS})[self.current][0];opts=options(self.dialog.app.world,typ)
        if typ=='RACE':
            from ftt.actors.npc_record_links import matching_race
            from ftt.actors.npc_design import traits
            seed=self.dialog.templates.get(self.dialog.current_base());t=traits(seed) if seed else None
            opts=[r for r in opts if t and matching_race(self.dialog.app.world,r[0][1],t[0])]
        self.names={k[1]:n for k,n,t,a in opts}
        if self.picker:self.picker.destroy()
        self.picker=ProjectPicker(self.left,opts);self.picker.pack(fill='both',expand=True)
        self.rank_label.pack_forget();self.rank_entry.pack_forget()
        if self.current=='factions':self.rank_label.pack(side='left');self.rank_entry.pack(side='left',padx=4)
        self.refresh()
    def rows(self):
        k=self.current
        return ([self.data[k]] if k in self.data else []) if k in SCALARS else self.data.get(k,[])
    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i,r in enumerate(self.rows()):
            n=r['id'] if isinstance(r,dict) else r;name=self.names.get(n,f'Missing record {n:06X}');self.tree.insert('','end',iid=str(i),text=name+(f" · Rank {r['rank']}" if isinstance(r,dict) else ''))
    def add(self):
        n=self.picker.value;k=self.current
        if n is None or not self.picker.tree.exists(str(n)):return
        if k in SCALARS:self.data[k]=n
        else:
            rows=self.data.setdefault(k,[])
            if any((r['id'] if isinstance(r,dict) else r)==n for r in rows):return
            if k=='factions':
                try:rank=int(self.rank.get());assert 0<=rank<=127
                except (ValueError,AssertionError):messagebox.showerror('Faction rank','Enter a rank from 0 to 127.',parent=self.dialog);return
                rows.append({'id':n,'rank':rank})
            else:rows.append(n)
        self.refresh()
    def remove(self):
        sel=self.tree.selection()
        if not sel:return
        if self.current in SCALARS:self.data.pop(self.current,None)
        else:self.data[self.current].pop(int(sel[0]))
        self.refresh()
    def move(self,delta):
        sel=self.tree.selection();k=self.current
        if not sel or k in SCALARS:return
        i=int(sel[0]);j=i+delta;rows=self.data[k]
        if 0<=j<len(rows):rows[i],rows[j]=rows[j],rows[i];self.refresh();self.tree.selection_set(str(j))
    def value(self):return deepcopy({k:v for k,v in self.data.items() if v or k in SCALARS})
