"""Editable quest stages/objectives without pipe-delimited text."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from records import textbytes
from design_ui import FG,PANEL

class QuestRows(ttk.Frame):
    def __init__(self,parent,rows,stages=False,marker_choices=None):
        super().__init__(parent);self.rows=deepcopy(rows);self.stages=stages;self.marker_choices=marker_choices or {}
        columns=('index','flag','text') if stages else ('index','text');self.tree=ttk.Treeview(self,columns=columns,show='headings',selectmode='browse',height=4)
        for col,title,width in [('index','ID',65),('flag','Outcome',80),('text','Quest journal text' if stages else 'Task shown in Pip-Boy',250)]:
            if col in columns:self.tree.heading(col,text=title);self.tree.column(col,width=width,stretch=col=='text')
        self.tree.pack(fill='x');self.tree.bind('<<TreeviewSelect>>',self.select)
        row=ttk.Frame(self);row.pack(fill='x',pady=4);self.index=tk.StringVar(self);self.flag=tk.StringVar(self,value='Normal');self.text=tk.StringVar(self)
        ttk.Label(row,text='ID').pack(side='left');ttk.Entry(row,textvariable=self.index,width=6).pack(side='left',padx=4)
        if stages:
            c=ttk.Combobox(row,textvariable=self.flag,values=['Normal','Complete','Fail'],width=9,state='readonly');c.pack(side='left',padx=4);c.bind('<MouseWheel>',lambda e:'break')
        ttk.Entry(row,textvariable=self.text).pack(side='left',fill='x',expand=True,padx=4)
        bar=ttk.Frame(self);bar.pack(fill='x');ttk.Button(bar,text='+ Add',command=self.add).pack(side='left');ttk.Button(bar,text='Update selected',command=self.update_selected).pack(side='left',padx=4);ttk.Button(bar,text='Remove',command=self.remove).pack(side='right')
        if not stages:
            marker=ttk.Frame(self);marker.pack(fill='x',pady=4);ttk.Label(marker,text='Compass markers (where the player should go)').pack(anchor='w');self.marker_list=tk.Listbox(marker,selectmode='multiple',exportselection=False,height=4,bg=PANEL,fg=FG);self.marker_list.pack(fill='x');self.marker_keys=list(self.marker_choices.values())
            for label in self.marker_choices:self.marker_list.insert('end',label)
            ttk.Label(marker,text='Select any markers, then Update selected or Add.',style='Hint.TLabel').pack(anchor='w')
        self.status=tk.StringVar(self);ttk.Label(self,textvariable=self.status,style='Hint.TLabel',wraplength=480).pack(anchor='w');self.refresh();self.reset()
    def reset(self):
        self.index.set(str(max([0,*[r['index'] for r in self.rows]])+10));self.flag.set('Normal');self.text.set('')
        if not self.stages:self.marker_list.selection_clear(0,'end')
    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for r in sorted(self.rows,key=lambda x:x['index']):
            vals=[r['index']]+([['Normal','Complete','Fail'][r['flag']]] if self.stages else [])+[r['text']];self.tree.insert('','end',iid=str(r['index']),values=vals)
    def selected(self):
        sel=self.tree.selection();return int(sel[0]) if sel else None
    def select(self,event=None):
        i=self.selected();r=next((r for r in self.rows if r['index']==i),None)
        if r is not None:
            self.index.set(str(i));self.text.set(r['text']);self.flag.set(['Normal','Complete','Fail'][r.get('flag',0)])
            if not self.stages:
                self.marker_list.selection_clear(0,'end')
                for j,k in enumerate(self.marker_keys):
                    if k in r.get('targets',[]):self.marker_list.selection_set(j)
    def value(self):return deepcopy(self.rows)
    def store(self,old=None):
        try:
            i=int(self.index.get());t=self.text.get().strip();textbytes(t)
            if not 0<=i<=(32767 if self.stages else 2147483647):raise ValueError('ID out of range')
            if any(r['index']==i and r['index']!=old for r in self.rows):raise ValueError('ID already exists')
            if old is not None and i!=old:raise ValueError('Keep existing IDs stable; add a new row if needed.')
            r=next((deepcopy(r) for r in self.rows if r['index']==old),{});r.update(index=i,text=t)
            if self.stages:r['flag']=['Normal','Complete','Fail'].index(self.flag.get())
            elif self.marker_choices:r['targets']=[self.marker_keys[j] for j in self.marker_list.curselection()]
            self.rows=[x for x in self.rows if x['index']!=old]+[r];self.refresh();self.reset();self.status.set('Row saved in this draft.')
        except ValueError as e:self.status.set(str(e))
    def add(self):self.store()
    def update_selected(self):
        old=self.selected()
        if old is None:self.status.set('Select a row first.')
        else:self.store(old)
    def remove(self):
        old=self.selected()
        if old is not None:self.rows=[r for r in self.rows if r['index']!=old];self.refresh();self.reset();self.status.set('Row removed from draft; referenced IDs are checked on save.')
