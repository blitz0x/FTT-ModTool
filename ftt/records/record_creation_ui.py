"""Searchable template and model choosers. Preview only real indexed game meshes."""
from window_policy import EditorWindow, hold_owner
import tkinter as tk
from tkinter import ttk
from ftt.records.record_creation import TEMPLATE_TYPES,template_rows
from mesh_view import Preview

class Chooser(EditorWindow):
    PAGE=60
    def __init__(self,studio,accept,models=False,initial='STAT'):
        super().__init__(studio);self.studio=studio;self.callback=accept;self.models=models;self.job=None;self.preview_job=None;self.results=[];self.page=0;self.rows=[];self.title('Choose a model' if models else 'Create new object — choose a template');self.geometry('960x620');self.minsize(690,450);self.protocol('WM_DELETE_WINDOW',self.destroy)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True);ttk.Label(f,text='VISUAL MODEL PICKER' if models else 'NEW OBJECT FROM TEMPLATE',foreground='#79b7d6',font=('Segoe UI',13,'bold')).pack(anchor='w');ttk.Label(f,text='Choose an existing game mesh. The template retains its bounds, alternate textures and other properties; check the result in-game.' if models else 'Choose a base object. The new record gets its own ID and inherits the template’s properties, references and scripts.',wraplength=850).pack(anchor='w',pady=(4,8))
        filters=ttk.Frame(f);filters.pack(fill='x');self.query=tk.StringVar();self.source=tk.StringVar(value='All sources');self.kind=tk.StringVar(value=initial if initial in TEMPLATE_TYPES else 'STAT');entry=ttk.Entry(filters,textvariable=self.query);entry.pack(side='left',fill='x',expand=True,padx=(0,5));entry.focus_set()
        if not models:
            self.labels={v:k for k,v in TEMPLATE_TYPES.items()};self.type_label=tk.StringVar(value=TEMPLATE_TYPES[self.kind.get()]);ttk.Combobox(filters,textvariable=self.type_label,values=list(self.labels),state='readonly',width=23).pack(side='left',padx=3);self.type_label.trace_add('write',lambda *_:self.kind.set(self.labels[self.type_label.get()]));ttk.Combobox(filters,textvariable=self.source,values=['All sources',*studio.index.sources],state='readonly',width=20).pack(side='left')
        body=ttk.Panedwindow(f,orient='horizontal');body.pack(fill='both',expand=True,pady=8);left=ttk.Frame(body);right=ttk.Frame(body,padding=6);body.add(left,weight=3);body.add(right,weight=2)
        self.table=ttk.Treeview(left,columns=('name','source'),show='headings',selectmode='browse');self.table.heading('name',text='Model / template');self.table.heading('source',text='Source');self.table.column('name',width=280);self.table.column('source',width=120);sb=ttk.Scrollbar(left,command=self.table.yview);self.table.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');self.table.pack(fill='both',expand=True);self.table.bind('<<TreeviewSelect>>',self.select);self.table.bind('<Double-Button-1>',self.accept);self.table.bind('<Return>',self.accept)
        self.detail=tk.StringVar(value='Select a result to inspect it.');ttk.Label(right,textvariable=self.detail,wraplength=300,justify='left').pack(anchor='w',fill='x');canvas=tk.Canvas(right,bg='#10151b',height=230,highlightthickness=0);canvas.pack(fill='both',expand=True,pady=5);self.preview=Preview(canvas,getattr(getattr(studio.app,'view',None),'renderer',None));self.preview.set(message='Select a model or template');self.preview_ids={};master=getattr(studio.app,'game_master',None)
        for a in getattr(master,'entries',{}).values():
            if a.model:self.preview_ids.setdefault(self.norm(a.model),a.id)
        # Model choices limited to known game assets, not arbitrary third-party files.
        self.model_rows=[a for a in getattr(master,'entries',{}).values() if a.model] if models else []
        footer=ttk.Frame(f);footer.pack(fill='x');studio.button(footer,'Previous',lambda:self.move(-1)).pack(side='left');self.count=tk.StringVar();ttk.Label(footer,textvariable=self.count).pack(side='left',padx=8);studio.button(footer,'Next',lambda:self.move(1)).pack(side='left');studio.button(footer,'Cancel',self.destroy).pack(side='right');self.use=studio.button(footer,'Use model' if models else 'Customize new object',self.accept);self.use.pack(side='right',padx=5);self.use.state(['disabled']);
        for v in (self.query,self.kind,self.source):v.trace_add('write',self.schedule)
        self.refresh();hold_owner(self,studio)
    @staticmethod
    def norm(s):return s.replace('/','\\').casefold()
    def schedule(self,*_):
        if self.job:self.after_cancel(self.job)
        self.job=self.after(180,self.refresh)
    def refresh(self):
        if self.job:self.after_cancel(self.job)
        self.job=None;self.page=0
        if self.models:
            words=self.query.get().casefold().split();seen=set();self.results=[]
            for a in self.model_rows:
                path=self.norm(a.model)
                if path not in seen and all(w in f'{a.edid} {a.name} {a.model}'.casefold() for w in words):seen.add(path);self.results.append(a)
            self.results.sort(key=lambda a:a.model.casefold())
        else:self.results=template_rows(self.studio.index,self.kind.get(),self.query.get(),'' if self.source.get()=='All sources' else self.source.get())
        self.draw()
    def move(self,n):self.page=max(0,min(max(0,(len(self.results)-1)//self.PAGE),self.page+n));self.draw()
    def draw(self):
        self.cancel_preview();self.table.delete(*self.table.get_children());self.rows=self.results[self.page*self.PAGE:(self.page+1)*self.PAGE];self.use.state(['disabled']);self.detail.set('Select a result to inspect it.');self.preview.set(message='Select a model or template')
        for i,r in enumerate(self.rows):self.table.insert('','end',iid=str(i),values=(r.model if self.models else (r.edid or r.name),r.typ if self.models else r.source))
        self.count.set(f'{len(self.results):,} results • {self.page+1}/{max(1,(len(self.results)+self.PAGE-1)//self.PAGE)}')
    def selected(self):
        s=self.table.selection();return self.rows[int(s[0])] if s and int(s[0])<len(self.rows) else None
    def cancel_preview(self):
        if self.preview_job:self.after_cancel(self.preview_job);self.preview_job=None
    def select(self,*_):
        self.cancel_preview();r=self.selected()
        if not r:return
        self.use.state(['!disabled']);self.detail.set(f'{r.edid}\n{r.name}\n{r.model or "No model path"}\n'+('Original game asset' if self.models else f'{r.source} • {r.id:08X}'))
        base=self.preview_ids.get(self.norm(r.model));self.preview.set(message='Loading model…' if base is not None else 'No preview available from installed game assets');
        if base is not None:self.poll_preview(base,0)
    def poll_preview(self,base,tries):
        self.preview_job=None;app=self.studio.app
        try:
            mesh=app.mesh_for(base,True)
            if base in app.mesh_cache:self.preview.set(mesh,app.mesh_cache[base][1] or 'Model unavailable');return
        except Exception as e:self.preview.set(message=str(e));return
        if tries<60:self.preview_job=self.after(100,lambda:self.poll_preview(base,tries+1))
        else:self.preview.set(message='Model preview timed out')
    def accept(self,*_):
        r=self.selected()
        if r is not None and not self.studio.busy:self.callback(r.model if self.models else r);self.destroy()
    def destroy(self):
        if self.job:self.after_cancel(self.job);self.job=None
        self.cancel_preview();super().destroy()

class CreationWizard(EditorWindow):
    """One capability-driven entry point for new definitions and templates."""
    def __init__(self,studio):
        from ftt.records.record_defaults import PRESETS,capabilities
        from ftt.records.record_types import TYPES
        super().__init__(studio);self.studio=studio;self.title('Create a project record');self.geometry('790x520');self.minsize(620,400)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='CREATE A PROJECT RECORD',foreground='#79b7d6',font=('Segoe UI',13,'bold')).pack(anchor='w')
        ttk.Label(f,text='Start with safe built-in defaults or copy a game record. Capability counts describe schema definitions, not complete GECK parity.',wraplength=720).pack(anchor='w',pady=5)
        self.query=tk.StringVar();ttk.Entry(f,textvariable=self.query).pack(fill='x',pady=4)
        self.tree=ttk.Treeview(f,columns=('category','new','copy','edit','fields'),show='tree headings',selectmode='browse');self.tree.heading('#0',text='Record type');self.tree.column('#0',width=210)
        for k,t,w in [('category','Category',140),('new','Blank',55),('copy','Template',65),('edit','Override',65),('fields','Fields / lists',85)]:self.tree.heading(k,text=t);self.tree.column(k,width=w,stretch=k=='category')
        scroll=ttk.Scrollbar(f,command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True)
        self.detail=tk.StringVar();ttk.Label(f,textvariable=self.detail,wraplength=700).pack(anchor='w',pady=5)
        bar=ttk.Frame(f);bar.pack(fill='x');self.blank=studio.button(bar,'Create from defaults',self.create);self.blank.pack(side='right');self.copy=studio.button(bar,'Choose template…',self.template);self.copy.pack(side='right',padx=5);studio.button(bar,'Cancel',self.destroy).pack(side='left')
        self.query.trace_add('write',lambda *_:self.refresh());self.tree.bind('<<TreeviewSelect>>',lambda _:self.selection());self.refresh();hold_owner(self,studio)
    def refresh(self):
        from ftt.records.record_defaults import capabilities,PRESETS
        from ftt.records.record_types import TYPES
        old=self.tree.selection();self.tree.delete(*self.tree.get_children());q=self.query.get().casefold().split()
        for typ,t in sorted(TYPES.items(),key=lambda kv:(kv[0] not in PRESETS,kv[1].category,kv[1].label)):
            if not all(w in f'{typ} {t.label} {t.category}'.casefold() for w in q):continue
            new,copy,edit,fields,lists=capabilities(typ);self.tree.insert('','end',iid=typ,text=f'{t.label} ({typ})',values=(t.category,new,copy,edit,f'{fields} / {lists}'))
        children=self.tree.get_children();chosen=old[0] if old and old[0] in children else self.studio.typ.get().split(' — ',1)[0];chosen=chosen if chosen in children else (children[0] if children else None)
        if chosen:self.tree.selection_set(chosen);self.tree.see(chosen)
        self.selection()
    def selected(self):
        sel=self.tree.selection();return sel[0] if sel else None
    def selection(self):
        from ftt.records.record_defaults import PRESETS
        typ=self.selected();self.blank.state(['!disabled'] if typ in PRESETS else ['disabled']);self.copy.state(['!disabled'] if typ in TEMPLATE_TYPES else ['disabled']);self.detail.set(PRESETS[typ][1] if typ in PRESETS else 'Choose a template if supported. Inspection-only types cannot yet be authored.')
    def create(self):
        from ftt.records.record_defaults import PRESETS
        typ=self.selected()
        if typ in PRESETS and not self.studio.busy:self.destroy();self.studio.new_from_defaults(typ)
    def template(self):
        typ=self.selected()
        if typ not in TEMPLATE_TYPES or self.studio.busy:return
        studio=self.studio;self.destroy()
        def chosen(row):
            studio.workspace.select(0);studio.selected=row;studio.tabs.select(studio.properties);studio.properties.clear();studio.properties.show(row,True);studio.detail.set(f'NEW {row.typ} from {row.edid}\n{row.source} • inherits template data; review before saving.')
        Chooser(studio,chosen,initial=typ)
