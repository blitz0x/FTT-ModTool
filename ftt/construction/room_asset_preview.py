"""A shared live preview and searchable, role-specific room asset chooser."""
import re
import tkinter as tk
from tkinter import ttk
from mesh_view import Preview
from preview_link import PreviewLink
from lighting import lookup


def friendly(entry):
    if entry.name:return entry.name
    text=re.sub(r'(?<=[a-z])(?=[A-Z])|(?<=[A-Za-z])(?=\d)',' ',entry.edid).replace('_',' ')
    return text or 'Unnamed asset'

class RoomAssetPreview(ttk.Frame):
    def __init__(self,parent,dialog):
        super().__init__(parent);self.dialog=dialog;self.app=dialog.app;self.role=None;self.mapping={};self.var=None;self.results=[];self.job=None;self.preview_id=None
        self.title=tk.StringVar(self,value='Preview');self.detail=tk.StringVar(self);self.query=tk.StringVar(self);self.fit=tk.StringVar(self)
        ttk.Label(self,textvariable=self.title,style='Section.TLabel').pack(anchor='w')
        ttk.Label(self,textvariable=self.detail,wraplength=330,style='Hint.TLabel').pack(fill='x',pady=(2,4))
        self.canvas=tk.Canvas(self,bg='#10151b',height=150,highlightthickness=0);self.canvas.pack(fill='both',expand=True)
        self.preview=Preview(self.canvas,getattr(self.app.view,'renderer',None));self.preview.show_render_details=False;self.link=PreviewLink(self,self.app)
        self.light=tk.Label(self,bg='#10151b',fg='#dce4ed',wraplength=320,height=8)
        self.hint=ttk.Label(self,text='Drag the model to rotate • wheel to zoom',style='Hint.TLabel');self.hint.pack(anchor='w',pady=3)
        ttk.Label(self,textvariable=self.fit,wraplength=330,style='Hint.TLabel').pack(fill='x');ttk.Label(self,text='Search alternatives').pack(anchor='w');self.search=ttk.Entry(self,textvariable=self.query);self.search.pack(fill='x',pady=(4,2))
        listframe=ttk.Frame(self);listframe.pack(fill='x');self.list=tk.Listbox(listframe,height=4,exportselection=False,bg='#10151b',fg='#dce4ed',selectbackground='#385b74',highlightthickness=0);sb=ttk.Scrollbar(listframe,command=self.list.yview);sb.pack(side='right',fill='y');self.list.configure(yscrollcommand=sb.set);self.list.pack(fill='both',expand=True)
        self.use=ttk.Button(self,text='Use selected piece',command=self.accept,style='Accent.TButton');self.use.pack(fill='x',pady=(5,0));self.query.trace_add('write',self.refresh);self.list.bind('<<ListboxSelect>>',self.select);self.list.bind('<Double-Button-1>',self.accept);self.list.bind('<Return>',self.accept)
        self.bind('<Destroy>',self.close,add='+');self.tick()
    def close(self,event=None):
        if event is not None and event.widget is not self:return
        if self.job is not None:self.after_cancel(self.job);self.job=None
    def open(self,role,var,mapping):
        self.role=role;self.var=var;self.mapping=mapping;self.title.set('Choose '+role.lower());self.query.set('');self.refresh();self.show_current()
    def show_current(self):
        if self.var is None:return
        key=self.var.get();self.list.selection_clear(0,'end')
        if key in self.results:
            i=self.results.index(key);self.list.selection_set(i);self.list.see(i)
        self.show(key)
    def refresh(self,*_):
        words=self.query.get().casefold().split();self.results=[];self.list.delete(0,'end')
        for key,n in self.mapping.items():
            e=self.dialog.master_data.entries.get(n) if n is not None else None
            hay=(key+' '+(friendly(e)+' '+e.edid+' '+e.model if e else '')).casefold()
            if all(w in hay for w in words):self.results.append(key);self.list.insert('end',friendly(e) + (f' · {e.edid}' if e.name and key!=e.name else '') if e else key)
        self.show_current()
    def select(self,*_):
        sel=self.list.curselection()
        if sel:self.show(self.results[sel[0]])
    def show(self,key):
        self.preview_id=self.mapping.get(key);e=self.dialog.master_data.entries.get(self.preview_id)
        self.detail.set(friendly(e) if e else key);self.fit.set('');self.use.configure(state='normal' if self.list.curselection() and self.dialog.role_enabled(self.role) else 'disabled')
        if e and e.typ=='LIGH' and not e.model:
            l=lookup(self.app.game_master,e.id);self.canvas.pack_forget()
            if not self.light.winfo_manager():self.light.pack(before=self.hint,fill='both',expand=True)
            self.light.configure(bg=l.color if l else '#10151b',fg='#10151b' if l and sum(l.rgb)>400 else '#dce4ed',text=(f'Light color preview\nRadius: {l.radius} game units' if l else 'Light preset • visual data unavailable'))
        else:
            self.light.pack_forget()
            if not self.canvas.winfo_manager():self.canvas.pack(before=self.hint,fill='both',expand=True)
            if self.app.game_master is self.dialog.master_data:self.link.show(self.preview,e);self.check_fit(e)
    def check_fit(self,e):
        from ftt.construction.room_layouts import PARTS,check_piece
        if not e or self.role not in PARTS:return
        if self.preview.mesh is None:
            self.fit.set('Model unavailable' if e.id in self.app.mesh_cache else 'Loading model to check fit…');return
        try:check_piece(self.preview.mesh,self.role,self.dialog.size.get());text='Suitable size and shape for this room'
        except ValueError as exc:text=str(exc)
        if text!=self.fit.get():self.fit.set(text)
    def tick(self):
        self.job=None
        if self.app.game_master is self.dialog.master_data and self.preview_id is not None and self.canvas.winfo_ismapped():
            e=self.app.game_master.entries.get(self.preview_id) if self.app.game_master else None
            self.link.show(self.preview,e);self.check_fit(e)
        self.job=self.after(180,self.tick)
    def accept(self,*_):
        sel=self.list.curselection()
        if not sel or self.var is None or self.app.game_master is not self.dialog.master_data or not self.dialog.role_enabled(self.role):return
        self.dialog.choose_asset(self.role,self.var,self.results[sel[0]])
