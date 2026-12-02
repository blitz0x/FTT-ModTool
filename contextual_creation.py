"""Create a compatible project record in context, using the native registry transaction."""
import re
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow, center_dialog
from records import editable_fields
from ftt.records.record_creation import occupied, check_id, template_rows, TEMPLATE_TYPES
from ftt.records.record_defaults import PRESETS, row_for
from ftt.projects.project_records import draft, prepare, official_paths


def available_types(types):
    return sorted(set(types)&(set(TEMPLATE_TYPES)|set(PRESETS)),key=lambda t:TEMPLATE_TYPES.get(t,t))


def changes_for(index,patch,row,name):
    name=name.strip()
    if not name:raise ValueError('Enter a name for your new record.')
    stem=('FTT_'+re.sub(r'[^A-Za-z0-9_]+','_',name).strip('_'))[:64]
    if stem=='FTT_':stem='FTT_'+row.typ
    edid=stem;i=2;used=occupied(index,patch)
    while any(edid.casefold() in names for names in used):
        suffix='_'+str(i);edid=stem[:64-len(suffix)]+suffix;i+=1
    check_id(index,patch,edid)
    fields=editable_fields(index.read(row));changes={'EDID':edid}
    if 'FULL' in fields:changes['FULL']=name
    return changes


def create_candidate(world,master,index,row,name,types):
    if row.typ not in available_types(types) or not index.editable(row,True):raise ValueError('Choose a compatible editable template.')
    patch=draft(world.record_registry)
    edit=patch.stage(index,row,changes_for(index,patch,row,name),True)
    candidate=prepare(world,master,index,patch)
    if candidate.record_registry['types'].get(str(edit['local']))!=row.typ:raise ValueError('New record did not compile to the requested type.')
    return candidate,edit['local']


def source_master(app):
    master=app.game_master
    return getattr(master,'_project_base',master)


class ContextCreation(EditorWindow):
    def __init__(self,owner,app,types,accept):
        super().__init__(owner);self.app=app;self.owner=owner.winfo_toplevel();self.world=app.world;self.source=source_master(app);self.baseline=deepcopy(self.world.record_registry);self.accept=accept;self.types=available_types(types);self.index=None;self.rows=[];self.job=None
        self.title('Create a compatible record');self.geometry('680x560');self.minsize(500,420);self.transient(self.owner)
        f=ttk.Frame(self,padding=14);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Create something new',style='Title.TLabel').pack(anchor='w')
        ttk.Label(f,text='Choose a starting template or a supported blank preset. The new record is saved to this project independently; your current editor stays open. Canceling that editor later will not delete the new record.',wraplength=620,style='Hint.TLabel').pack(anchor='w',pady=6)
        self.type_labels={TEMPLATE_TYPES.get(t,t):t for t in self.types};self.kind=tk.StringVar(self,value=next(iter(self.type_labels),''));self.name=tk.StringVar(self);self.query=tk.StringVar(self);self.status=tk.StringVar(self,value='Loading official game records…')
        ttk.Label(f,text='Record type').pack(anchor='w');self.combo=ttk.Combobox(f,textvariable=self.kind,values=list(self.type_labels),state='readonly');self.combo.pack(fill='x')
        ttk.Label(f,text='Name').pack(anchor='w',pady=(6,0));entry=ttk.Entry(f,textvariable=self.name);entry.pack(fill='x')
        ttk.Label(f,text='Search starting templates').pack(anchor='w',pady=(6,0));ttk.Entry(f,textvariable=self.query).pack(fill='x')
        body=ttk.Frame(f);body.pack(fill='both',expand=True,pady=5);self.template_preview=None
        if hasattr(app,'view'):
            from picker_visual import AssetInspector
            self.geometry('900x560');right=ttk.Frame(body,width=270);right.pack(side='right',fill='y',padx=(8,0));right.pack_propagate(False)
            def selected_visual():
                sel=self.listing.curselection()
                return self.rows[sel[0]] if sel and sel[0]<len(self.rows) and self.rows[sel[0]].offset>=0 else None
            self.template_preview=AssetInspector(right,app,selected_visual,index=lambda:self.index,compact=True);self.template_preview.pack(fill='both',expand=True)
        left=ttk.Frame(body);left.pack(side='left',fill='both',expand=True);self.listing=tk.Listbox(left,exportselection=False,bg='#10151b',fg='#e3e8ef',selectbackground='#385b74');bar=ttk.Scrollbar(left,command=self.listing.yview);bar.pack(side='right',fill='y');self.listing.configure(yscrollcommand=bar.set);self.listing.pack(fill='both',expand=True)
        ttk.Label(f,textvariable=self.status,wraplength=620).pack(fill='x',pady=4);bottom=ttk.Frame(f);bottom.pack(fill='x');ttk.Button(bottom,text='Cancel',command=self.destroy).pack(side='right');self.submit=ttk.Button(bottom,text='Create & select',style='Accent.TButton',command=self.commit,state='disabled');self.submit.pack(side='right',padx=5)
        self.kind.trace_add('write',lambda *_:self.refresh());self.query.trace_add('write',lambda *_:self.schedule());self.listing.bind('<<ListboxSelect>>',self.selection);self.bind('<Escape>',lambda e:self.destroy())
        previous=self.grab_current();self.grab_set();self.bind('<Destroy>',lambda e:self.cleanup(e,previous),add='+');entry.focus_set();center_dialog(self,self.owner)
        try:self.future=app.record_index_service.request(list(official_paths(self.source).values()));self.poll()
        except (ValueError,OSError,AttributeError) as e:self.status.set(str(e))
    def cleanup(self,event,previous):
        if event.widget is not self:return
        if self.job:self.after_cancel(self.job);self.job=None
        if previous and previous.winfo_exists():previous.grab_set()
    def poll(self):
        self.job=None
        if not self.future.done():self.job=self.after(60,self.poll);return
        try:self.index=self.future.result();self.refresh()
        except Exception as e:self.status.set('Could not load templates: '+str(e))
    def schedule(self):
        if self.index is None:return
        if self.job:self.after_cancel(self.job)
        self.job=self.after(180,self.refresh)
    def refresh(self):
        if self.index is None:return
        if self.job:self.after_cancel(self.job);self.job=None
        self.listing.delete(0,'end');self.rows=[];typ=self.type_labels.get(self.kind.get());query=self.query.get().strip()
        if typ is None:return
        if typ in PRESETS and not query:
            self.rows.append(row_for(typ));self.listing.insert('end','Blank preset — '+PRESETS[typ][0])
        rows=template_rows(self.index,typ,query)
        self.rows.extend(rows[:1000])
        for r in rows[:1000]:self.listing.insert('end',f'{r.name or r.edid}  |  {r.edid} · {r.source}')
        if self.rows:self.listing.selection_set(0)
        self.selection();self.status.set(f'{len(rows):,} templates'+(' — refine search to see more' if len(rows)>1000 else '')+'. Templates retain their original properties and dependencies.')
    def selection(self,event=None):
        self.submit.configure(state='normal' if self.listing.curselection() else 'disabled')
        if self.template_preview:self.template_preview.refresh()
    def commit(self):
        sel=self.listing.curselection()
        if not sel or self.index is None:return
        a=self.app
        try:
            if a.world is not self.world or source_master(a) is not self.source or self.world.record_registry!=self.baseline or getattr(a,'_publish_busy',False):raise ValueError('The project or game sources changed. Close and reopen this creator.')
            candidate,local=create_candidate(self.world,self.source,self.index,self.rows[sel[0]],self.name.get(),self.types)
            a.commit_record_registry(candidate)
        except (ValueError,OSError,TypeError,KeyError,UnicodeError) as e:self.status.set(str(e));return
        # Commit is independent of the caller's unsaved draft. Do not repeat it if UI refresh fails.
        self.submit.configure(state='disabled')
        try:
            a.sync();self.accept(local)
        finally:self.destroy()
