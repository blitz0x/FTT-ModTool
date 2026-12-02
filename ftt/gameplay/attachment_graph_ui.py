"""Event-specific graph editor over the existing structured action compiler.
No quest wrapper, no automatic execution guard, no unsupported local declarations.
"""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from window_policy import EditorWindow
from ftt.gameplay.visual_gameplay import VisualEditor,FORMS,READ_FORMS,identify,token
from ftt.gameplay.gameplay_graph import GraphCanvas
from ftt.narrative.quest_actions import compile_topic,parse_source

class AttachmentGraph(VisualEditor):
    attachment_mode=True
    trigger_title='Native event'
    available_forms=tuple(k for k in FORMS if '(NVF)' not in k and k not in READ_FORMS and k not in ('Set numeric variable','If variable matches'))
    def __init__(self,studio,parent):
        self.s=studio;self.dialog=None;self.graph_slot=None;self.pending_repeat=True;self.list_mode=False
        self.mode=tk.StringVar(parent,value='repeat');self.when_hint=tk.StringVar(parent,value=studio.event_label)
        tools=ttk.Frame(parent);tools.pack(fill='x',pady=4)
        for text,cmd in [('Fit',lambda:self.graph.fit()),('Auto arrange',lambda:self.graph.auto_layout()),('+ Node…',self.add),('Append node…',self.append_node),('Debug…',self.open_debugger)]:ttk.Button(tools,text=text,command=cmd).pack(side='left',padx=2)
        self.edit_btn=ttk.Button(tools,text='Edit…',command=self.edit);self.edit_btn.pack(side='left',padx=2)
        self.remove_btn=ttk.Button(tools,text='Remove…',command=self.remove);self.remove_btn.pack(side='left',padx=2)
        self.graph=GraphCanvas(parent,self);self.graph.pack(fill='both',expand=True)
        self.tree=ttk.Treeview(parent,show='tree',selectmode='browse') # internal selection only
        self.refresh()
    def trigger_label(self):return self.s.event_label
    def protection(self):return False
    def managed_names(self):return ()
    def refresh(self,select=None):
        lines=self.lines();self.tree.delete(*self.tree.get_children())
        for i,line in enumerate(lines):self.tree.insert('','end',iid=str(i),text=line)
        if select is not None and self.tree.exists(str(select)):self.tree.selection_set(str(select))
        self.actions();prior=self.graph.signature
        self.graph.rebuild(lines,False,self.selected(),(id(self.s.owner),self.s.event))
        if prior is None or len(prior[1])!=len(lines) or any(token(a)!=token(b) for a,b in zip(prior[1],lines)):self.graph.request_fit()
    def apply(self,decl,body,registered=None,select=None,registered_cells=None):
        if decl.strip():raise ValueError('Local variables and extended-source functions are not yet supported in attached events.')
        base=deepcopy(self.s.baseline);reg=dict(self.s.registered if registered is None else registered)
        if reg:base.setdefault('script_items',{}).update(reg)
        rows=parse_source(body,base,attached=True);compile_topic({'actions':rows},base,attached=True)
        from ftt.gameplay.script_references import validate_interactions
        validate_interactions(self.s.world,rows,self.s.app.game_master)
        self.s.body.delete('1.0','end');self.s.body.insert('1.0',body);self.s.registered=reg
        self.refresh(select);self.s.status.set('Draft updated. Apply event to retain changes.')

class AttachmentGraphWindow(EditorWindow):
    def __init__(self,owner,event):
        super().__init__(owner);self.owner=owner;self.app=owner.owner.app;self.world=owner.world;self.key=owner.key;self.event=event;self.event_label=owner.labels[event];self.baseline=deepcopy(owner.s);self.registered=dict(self.baseline.get('script_items',{}));self.registered_cells={}
        self.title('Event graph • '+self.event_label);self.geometry('1080x690');self.minsize(780,480);self.start=tk.BooleanVar(self,value=True);self.edid=tk.StringVar(self,value=event);self.status=tk.StringVar(self,value='Drag execution ports to add nodes. Each event invocation runs its graph.')
        self.decl=tk.Text(self);self.body=tk.Text(self);rows=owner.events().get(event,[]);src=compile_topic({'actions':rows},self.baseline,attached=True)[0];self.body.insert('1.0',src);self.original=src
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text=self.event_label,style='Title.TLabel').pack(anchor='w');ttk.Label(f,text='Native event • runs each time the engine fires it. Conditions limit repeated effects. No automatic once-per-save guard.',style='Hint.TLabel',wraplength=730).pack(anchor='w',pady=(0,6))
        bar=ttk.Frame(f);bar.pack(side='bottom',fill='x',pady=(6,0));ttk.Button(bar,text='Cancel',command=self.close).pack(side='right');ttk.Button(bar,text='Apply event',style='Accent.TButton',command=self.save).pack(side='right',padx=4);ttk.Button(bar,text='View source…',command=self.source).pack(side='left');ttk.Label(f,textvariable=self.status,style='Hint.TLabel',wraplength=730).pack(side='bottom',anchor='w',fill='x')
        self.visual=AttachmentGraph(self,f);self.protocol('WM_DELETE_WINDOW',self.close);self.grab_set();self.bind('<Destroy>',lambda e:owner.grab_set() if e.widget is self and owner.winfo_exists() else None,add='+')
    def text_value(self,t):return t.get('1.0','end-1c')
    def draft(self):return (self.event,self.event,True,'',self.text_value(self.body))
    def source(self):
        if not self.visual.graph.commit_inline():return
        w=EditorWindow(self);w.title('Generated event source');w.geometry('650x400');t=tk.Text(w,wrap='none',bg='#171c24',fg='#dce4eb');t.pack(fill='both',expand=True);t.insert('1.0','Begin '+self.event+'\n'+self.text_value(self.body)+'\nEnd');t.configure(state='disabled')
    def dirty(self):return self.text_value(self.body)!=self.original or self.visual.graph.pending_inline()
    def close(self):
        if self.dirty():
            if not messagebox.askyesno('Discard event draft?','Discard unsaved graph changes?',parent=self):return
        self.destroy()
    def save(self):
        if not self.visual.graph.commit_inline():return
        try:
            if self.owner.s!=self.baseline or self.world is not self.app.world:raise ValueError('Project or event draft changed. Reopen the graph.')
            candidate=deepcopy(self.baseline)
            if self.registered:candidate.setdefault('script_items',{}).update(self.registered)
            rows=parse_source(self.text_value(self.body),candidate,attached=True)
            from ftt.gameplay.script_references import validate_interactions
            validate_interactions(self.world,rows,self.app.game_master)
            self.owner.apply_candidate(self.event,rows,candidate);self.destroy()
        except (ValueError,KeyError,TypeError,UnicodeError) as exc:self.status.set(str(exc))
