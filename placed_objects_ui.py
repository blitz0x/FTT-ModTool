"""Shared searchable object list. Display positions are never record identities."""
import tkinter as tk
from tkinter import ttk
from design_ui import BG,FG

class PlacedObjects:
    def __init__(self,parent,app,on_select,focus,multiple=False):
        self.rows=();self.visible=();self.selected=();self.primary=None
        self.actions=None;self.clear_button=None;self.all_button=None
        self.query=tk.StringVar(parent);ttk.Label(parent,text='Filter objects',style='Hint.TLabel').pack(anchor='w')
        self.entry=ttk.Entry(parent,textvariable=self.query);self.entry.pack(fill='x',pady=(0,4))
        self.count=tk.StringVar(parent);self.count_label=ttk.Label(parent,textvariable=self.count,style='Hint.TLabel');self.count_label.pack(fill='x',pady=(1,3));app.tooltips.attach(self.count_label,'Object count and selection count')
        # Reserve fixed actions before allocating the flexible list.
        parent.placed_footer=ttk.Frame(parent);parent.placed_footer.pack(side='bottom',fill='x')
        frame=ttk.Frame(parent);frame.pack(fill='both',expand=True)
        self.list=tk.Listbox(frame,selectmode=tk.EXTENDED if multiple else tk.BROWSE,bg=BG,fg=FG,selectbackground='#385b74',selectforeground=FG,highlightthickness=0,activestyle='none',width=24,height=5,exportselection=False,font=('Segoe UI',9))
        sb=ttk.Scrollbar(frame,command=self.list.yview);sb.pack(side='right',fill='y');self.list.configure(yscrollcommand=sb.set);self.list.pack(side='left',fill='both',expand=True)
        self.list.bind('<<ListboxSelect>>',lambda e:self.changed(e,on_select));self.list.bind('<Double-Button-1>',lambda e:focus());self.query.trace_add('write',lambda *_:self.render())
        app.tooltips.attach(self.entry,'Filter by object name, ID or state. Filtering does not change the project selection.')
    def replace(self,rows,selected=(),primary=None):
        rows=tuple(rows);selected=tuple(selected)
        if (rows,selected,primary)==(self.rows,self.selected,self.primary):
            self.select_keys(selected,primary);return
        reveal=primary is not None and primary!=self.primary
        self.rows,self.selected,self.primary=rows,selected,primary;self.render()
        if reveal:self.reveal_primary()
    def render(self):
        q=self.query.get().casefold().strip();old=self.list.yview();self.visible=tuple((k,t) for k,t in self.rows if q in t.casefold());self.list.delete(0,'end')
        if self.visible:self.list.insert('end',*(t for _,t in self.visible))
        self.select_keys(self.selected,self.primary);self.list.yview_moveto(old[0] if old else 0)
        self.update_count()
    def select_keys(self,keys,primary=None):
        reveal=primary is not None and primary!=self.primary
        self.selected=tuple(keys);self.primary=primary;self.list.selection_clear(0,'end')
        chosen=set(self.selected)
        for i,(k,_) in enumerate(self.visible):
            if k in chosen:self.list.selection_set(i)
            if k==primary:self.list.activate(i)
        self.update_count()
        if reveal:self.reveal_primary()
    def reveal_primary(self):
        for i,(k,_) in enumerate(self.visible):
            if k==self.primary:self.list.see(i);break
    def changed(self,e,callback):
        self.selected=self.selection();self.primary=self.active();self.update_count();callback(e)
    def update_count(self):
        hidden=len(set(self.selected)-{k for k,_ in self.visible})
        total=len(self.selected)
        self.count.set(f'{len(self.visible)} / {len(self.rows)} · {total} selected'+(f' ({hidden} hidden)' if hidden else ''))
        self.count_label.tooltip_text=f'{len(self.visible)} visible of {len(self.rows)} objects. {total} selected; {hidden} outside the filter.'
        if self.clear_button is not None:self.clear_button.state(['!disabled'] if total else ['disabled'])
        if self.all_button is not None:self.all_button.state(['!disabled'] if self.rows else ['disabled'])
    def bind_actions(self,actions,bar,*,busy=lambda:False):
        self.actions=actions;self.all_button,self.clear_button=bar.winfo_children()
        self.update_count()
        def invoke(name):
            if not busy():actions[name].invoke()
            return 'break'
        for key,name in (('<Return>','Focus selected mesh'),('<Control-d>','Duplicate (Ctrl+D)'),('<Delete>','Delete selected')):
            self.list.bind(key,lambda e,n=name:invoke(n))
        self.list.bind('<Escape>',lambda e:(self.clear_button.invoke() if not busy() else None,'break')[1])
    def action_state(self,*,focus=False,preview=False,duplicate=False,delete=False):
        if self.actions is None:return
        for name,enabled in zip(('Focus selected mesh','Preview selected model','Duplicate (Ctrl+D)','Delete selected'),(focus,preview,duplicate,delete)):
            self.actions[name].state(['!disabled'] if enabled else ['disabled'])
    def selection(self):return tuple(self.visible[i][0] for i in self.list.curselection() if i<len(self.visible))
    def active(self):
        i=self.list.index(tk.ACTIVE);return self.visible[i][0] if 0<=i<len(self.visible) else None

def object_actions(parent,app,focus,preview,duplicate,delete):
    buttons={}
    parent=getattr(parent,'placed_footer',parent)
    for i,(name,fn) in enumerate([('Focus selected mesh',focus),('Preview selected model',preview),('Duplicate (Ctrl+D)',duplicate),('Delete selected',delete)]):
        if i%2==0:
            row=ttk.Frame(parent);row.pack(fill='x',pady=1);row.columnconfigure((0,1),weight=1,uniform='actions')
        b=app.button(row,('Focus' if i==0 else 'Preview' if i==1 else 'Duplicate (Ctrl+D)' if i==2 else 'Delete'),fn or (lambda:None),width=0,style='Compact.TButton');b.grid(row=0,column=i%2,sticky='ew',padx=1);app.tooltips.attach(b,name+(' (Enter)' if i==0 else ' (Delete)' if i==3 else ''));buttons[name]=b
        if fn is None:b.state(['disabled'])
    return buttons


def selection_actions(parent,app,select_all,clear):
    """Common group-selection actions; adapters retain their own identity rules."""
    bar=ttk.Frame(getattr(parent,'placed_footer',parent));bar.pack(fill='x',pady=2)
    for label,fn in (('Select all',select_all),('Clear selection',clear)):
        b=app.button(bar,label,fn,width=0,style='Compact.TButton');b.pack(side='left',expand=True,fill='x',padx=1)
        app.tooltips.attach(b,'Select all eligible objects in this location, including filtered-out rows (Ctrl+A).' if label=='Select all' else 'Clear the entire selection, including filtered-out rows (Esc).')
    return bar
