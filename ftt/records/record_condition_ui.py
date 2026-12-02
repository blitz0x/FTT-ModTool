"""Reusable draft-only condition builder for the universal record inspector."""
import copy
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow,hold_owner
from ftt.records.record_conditions import FUNCTIONS,RUNS,validate,resolve_rows
from ftt.narrative.dialogue_conditions import OPS
from ftt.records.record_lists import local_targets,resolve
from ftt.records.record_list_ui import ACTOR_VALUES

class ConditionEditor(EditorWindow):
    def __init__(self,parent,studio,row,rows,apply,title='Conditions'):
        super().__init__(parent);self.title(title);self.geometry('980x570');self.minsize(720,440)
        self.studio=studio;self.row=row;self.rows=copy.deepcopy(validate(rows));self.apply=apply;self.locals=local_targets(studio.index,studio.patch.data['edits']);self.options={};self.names={f.name:n for n,f in FUNCTIONS.items()}
        root=ttk.Frame(self,padding=12);root.pack(fill='both',expand=True)
        ttk.Label(root,text=title,font=('Segoe UI',14,'bold')).pack(anchor='w');ttk.Label(root,text='All groups must pass. OR joins a check to the next check; AND starts a new group.').pack(anchor='w',pady=(2,8))
        table=ttk.Frame(root);table.pack(fill='both',expand=True);cols=('Function','Parameter','Run on','Comparison','Next')
        self.tree=ttk.Treeview(table,columns=cols,show='headings',selectmode='browse');sb=ttk.Scrollbar(table,command=self.tree.yview);self.tree.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True)
        for c,w in zip(cols,(175,250,95,120,60)):self.tree.heading(c,text=c);self.tree.column(c,width=w,minwidth=55,stretch=c=='Parameter')
        self.tree.bind('<<TreeviewSelect>>',self.selected)
        panel=ttk.LabelFrame(root,text='Condition parameters',padding=8);panel.pack(fill='x',pady=6);panel.columnconfigure(1,weight=1);panel.columnconfigure(3,weight=1)
        self.fn=tk.StringVar(value='Actor value');self.param=tk.StringVar();self.q=tk.StringVar();self.op=tk.StringVar(value='>=');self.value=tk.StringVar(value='50');self.run=tk.StringVar(value='Subject');self.join=tk.BooleanVar();self.status=tk.StringVar()
        def combo(label,var,values,r,c):
            ttk.Label(panel,text=label).grid(row=r,column=c,sticky='w',padx=4,pady=3);w=ttk.Combobox(panel,textvariable=var,values=values,state='readonly');w.grid(row=r,column=c+1,sticky='ew',padx=4);return w
        combo('Function',self.fn,list(self.names),0,0).bind('<<ComboboxSelected>>',lambda e:self.refresh())
        combo('Run on',self.run,list(RUNS),0,2);combo('Operator',self.op,list(OPS),1,2)
        ttk.Label(panel,text='Search parameter').grid(row=1,column=0,sticky='w',padx=4);self.search=ttk.Entry(panel,textvariable=self.q);self.search.grid(row=1,column=1,sticky='ew',padx=4);self.search.bind('<Return>',lambda e:self.refresh());self.studio.button(panel,'Search',self.refresh).grid(row=2,column=0,sticky='w',padx=4)
        self.pick=ttk.Combobox(panel,textvariable=self.param,state='readonly');self.pick.grid(row=2,column=1,sticky='ew',padx=4);ttk.Label(panel,text='Value').grid(row=2,column=2,sticky='w',padx=4);ttk.Entry(panel,textvariable=self.value).grid(row=2,column=3,sticky='ew',padx=4)
        ttk.Checkbutton(panel,text='OR with next condition',variable=self.join).grid(row=3,column=1,sticky='w',padx=4,pady=3)
        bar=ttk.Frame(root);bar.pack(fill='x');
        for label,fn in [('Add',self.add),('Update selected',self.update_row),('Remove',self.remove),('Move up',lambda:self.move(-1)),('Move down',lambda:self.move(1))]:self.studio.button(bar,label,fn).pack(side='left',padx=2)
        self.studio.button(bar,'Apply',self.commit).pack(side='right',padx=2);self.studio.button(bar,'Cancel',self.destroy).pack(side='right',padx=2);ttk.Label(root,textvariable=self.status,foreground='#d7b77c',wraplength=850).pack(anchor='w',pady=4)
        self.refresh();self.draw();hold_owner(self,parent)
    def refresh(self,keep=None):
        f=FUNCTIONS[self.names[self.fn.get()]];words=self.q.get().casefold().split();options={}
        if f.actor_value:options={f'{name} ({n})':n for n,name in ACTOR_VALUES.items() if n>=0}
        elif f.types:
            for n,(typ,name) in sorted(self.locals.items(),key=lambda x:x[1][1].casefold()):
                if typ in f.types and all(w in f'{name} {typ} project'.casefold() for w in words):options[f'{name} [Project:{n:06X}]']=f'project:{n:06X}'
            game=[]
            for r in self.studio.index.winners.values():
                if r.typ not in f.types or r.flags&0x20:continue
                token=f'{r.owner}:{r.object_id:06X}';label=f'{r.name or r.edid or r.typ} [{token}]'
                if all(w in f'{label} {r.edid}'.casefold() for w in words):game.append((label,token))
            options.update(sorted(game,key=lambda x:x[0].casefold())[:250])
        else:options={'Not required':None}
        if keep is not None:
            try:
                if f.types:
                    identity=resolve(self.studio.index,self.row.source,f,keep,self.locals);keep=f'project:{identity[1]:06X}' if identity[0]=='@project' else f'{identity[0]}:{identity[1]:06X}'
            except ValueError:pass
            if keep not in options.values():options[f'Existing: {keep}']=keep
        self.options=options;self.pick.configure(values=list(options));self.param.set(next((k for k,v in options.items() if v==keep),next(iter(options),'')))
        self.status.set('Enter search terms and press Enter or Search to filter compatible records.' if f.types else '')
    def describe(self,fn,p):
        f=FUNCTIONS[fn]
        if f.actor_value:return ACTOR_VALUES.get(p,str(p))
        if not f.types:return '—'
        try:
            ident=resolve(self.studio.index,self.row.source,f,p,self.locals)
            if ident[0]=='@project':return self.locals[ident[1]][1]+' [Project]'
            r=self.studio.index.winners[ident];return r.name or r.edid or p
        except ValueError:return 'Unresolved: '+str(p)
    def draw(self,i=None):
        self.tree.delete(*self.tree.get_children())
        for j,(fn,p,op,v,run,join) in enumerate(self.rows):self.tree.insert('','end',iid=str(j),values=(FUNCTIONS[fn].name,self.describe(fn,p),run,f'{op} {v:g}','OR' if join else 'AND' if j<len(self.rows)-1 else '—'))
        if i is not None and 0<=i<len(self.rows):self.tree.selection_set(str(i));self.tree.see(str(i))
    def idx(self):
        sel=self.tree.selection();return int(sel[0]) if sel else None
    def selected(self,*_):
        i=self.idx()
        if i is None:return
        fn,p,op,v,run,join=self.rows[i];self.fn.set(FUNCTIONS[fn].name);self.q.set('');self.refresh(p);self.op.set(op);self.value.set(str(v));self.run.set(run);self.join.set(join)
    def entry(self):
        if self.param.get() not in self.options:raise ValueError('Choose a parameter.')
        r=[self.names[self.fn.get()],self.options[self.param.get()],self.op.get(),float(self.value.get()),self.run.get(),self.join.get()];validate([r[:-1]+[False]]);return r
    def add(self):
        try:self.rows.append(self.entry());self.draw(len(self.rows)-1)
        except ValueError as e:self.status.set(str(e))
    def update_row(self):
        i=self.idx()
        if i is None:return
        try:self.rows[i]=self.entry();self.draw(i)
        except ValueError as e:self.status.set(str(e))
    def remove(self):
        i=self.idx()
        if i is not None:self.rows.pop(i);self.draw(min(i,len(self.rows)-1))
    def move(self,d):
        i=self.idx()
        if i is not None and 0<=i+d<len(self.rows):self.rows[i],self.rows[i+d]=self.rows[i+d],self.rows[i];self.draw(i+d)
    def commit(self):
        try:resolve_rows(self.studio.index,self.row.source,self.rows,self.locals);self.apply(copy.deepcopy(self.rows));self.destroy()
        except ValueError as e:self.status.set(str(e))
