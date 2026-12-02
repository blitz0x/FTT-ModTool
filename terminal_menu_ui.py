"""Reusable small menu editor: labels and response text, no script rewriting."""
import json
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow
from object_schema import terminal_rows

class TerminalMenuEditor(EditorWindow):
    def __init__(self,parent,studio,value,accept):
        super().__init__(parent);self.rows=terminal_rows(value);self.accept=accept;self.title('Terminal menu');self.geometry('880x560');self.minsize(610,400)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True);ttk.Label(f,text='TERMINAL MENU',font=('Segoe UI',13,'bold')).pack(anchor='w');ttk.Label(f,text='Create text-only entries. Select an entry to edit its label and result. Scripted and conditional menus retain their original structure.',wraplength=780).pack(anchor='w',pady=(4,8))
        body=ttk.Panedwindow(f,orient='horizontal');body.pack(fill='both',expand=True);left=ttk.Frame(body);right=ttk.Frame(body);body.add(left,weight=1);body.add(right,weight=2)
        self.tree=ttk.Treeview(left,columns=('label',),show='headings',selectmode='browse');self.tree.heading('label',text='Menu option');self.tree.column('label',width=220);self.tree.pack(fill='both',expand=True);self.tree.bind('<<TreeviewSelect>>',self.selected)
        buttons=ttk.Frame(left);buttons.pack(fill='x',pady=5)
        for label,fn in [('Add',self.add),('Remove',self.remove),('↑',lambda:self.move(-1)),('↓',lambda:self.move(1))]:studio.button(buttons,label,fn).pack(side='left',padx=2)
        ttk.Label(right,text='Menu label').pack(anchor='w');self.label=tk.StringVar();ttk.Entry(right,textvariable=self.label).pack(fill='x',pady=5);ttk.Label(right,text='Result text').pack(anchor='w');self.text=tk.Text(right,wrap='word',bg='#151b22',fg='#e1e7ee',insertbackground='#e1e7ee',undo=True);self.text.pack(fill='both',expand=True,pady=4);studio.button(right,'Update entry',self.update_entry).pack(anchor='e')
        self.status=tk.StringVar();ttk.Label(f,textvariable=self.status,foreground='#d7b77c',wraplength=760).pack(anchor='w');bar=ttk.Frame(f);bar.pack(fill='x',pady=5);studio.button(bar,'Cancel',self.destroy).pack(side='right');studio.button(bar,'Apply menu',self.commit).pack(side='right',padx=4);self.draw(0 if self.rows else None)
    def index(self):
        sel=self.tree.selection();return int(sel[0]) if sel else None
    def draw(self,i=None):
        self.tree.delete(*self.tree.get_children());
        for j,(label,_) in enumerate(self.rows):self.tree.insert('','end',iid=str(j),values=(label,))
        if i is not None and 0<=i<len(self.rows):self.tree.selection_set(str(i));self.tree.see(str(i))
        self.selected()
    def selected(self,*_):
        i=self.index();self.label.set(self.rows[i][0] if i is not None else '');self.text.delete('1.0','end');self.text.insert('1.0',self.rows[i][1] if i is not None else '')
    def add(self):
        if len(self.rows)>=128:return
        self.rows.append(['New entry','']);self.draw(len(self.rows)-1)
    def remove(self):
        i=self.index()
        if i is not None:self.rows.pop(i);self.draw(min(i,len(self.rows)-1))
    def move(self,d):
        i=self.index()
        if i is not None and 0<=i+d<len(self.rows):self.rows[i],self.rows[i+d]=self.rows[i+d],self.rows[i];self.draw(i+d)
    def update_entry(self):
        i=self.index()
        if i is None:return True
        r=[self.label.get(),self.text.get('1.0','end-1c')]
        try:terminal_rows(json.dumps([r]));self.rows[i]=r;self.tree.item(str(i),values=(r[0],));self.status.set('');return True
        except ValueError as e:self.status.set(str(e));return False
    def commit(self):
        if not self.update_entry():return
        value=json.dumps(self.rows,ensure_ascii=False)
        try:terminal_rows(value)
        except ValueError as e:self.status.set(str(e));return
        self.accept(value);self.destroy()
