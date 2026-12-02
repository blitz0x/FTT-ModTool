"""Record Studio: browse sources and author records in the active project."""
from window_policy import EditorWindow
import tkinter as tk
from processing import processing, track_future
from tkinter import ttk
from dark_dialogs import filedialog
from dark_dialogs import messagebox, simpledialog
from pathlib import Path
import json, copy
from records import Index, Patch, game_paths, profile_paths, editable_fields
from ftt.records.record_index_service import default_paths
from session import atomic_text, encode, DeferredSave
from preferences import read_settings
from mo2 import Connection
from mo2_instance import discover
from core import fields
from ftt.records.record_properties_ui import Properties
from ftt.records.record_creation_ui import Chooser
from design_ui import workspace_heading
from asset_visuals import RowVisuals,model_entry,SelectionVisual

PAGE=100
DEFAULT_SCOPE='Objects & items'
ALL_SCOPE='All records (advanced)'
OBJECT_TYPES=set('STAT MSTT SCOL ACTI TACT TERM CONT FURN DOOR LIGH MISC WEAP ARMO AMMO ALCH BOOK KEYM NPC_ CREA GRAS TREE PROJ NOTE'.split())
SCOPES={DEFAULT_SCOPE:OBJECT_TYPES,'Paintable assets':None,'World objects':set('STAT MSTT SCOL ACTI TACT TERM CONT FURN DOOR LIGH GRAS TREE'.split()),'Items & equipment':set('MISC WEAP ARMO AMMO ALCH BOOK KEYM NOTE'.split()),'Characters & creatures':{'NPC_','CREA'},'Textures & materials':{'LTEX','TXST'},'Locations':{'CELL','WRLD'},ALL_SCOPE:None}

def browse_records(index,query='',scope=DEFAULT_SCOPE,source='',winning=True):
    from itertools import chain
    types=None if scope=='All types' else SCOPES.get(scope, {scope.split(' — ',1)[0]})
    words=[w[2:] if w.startswith('0x') and len(w)>2 and all(c in '0123456789abcdef' for c in w[2:]) else w for w in query.casefold().split()]
    source=source.casefold()
    rows=chain(index.winners.values() if winning else index.rows,index.quarantined)
    if scope=='Paintable assets':
        from asset_workshop import paintable_record
        rows=(r for r in rows if paintable_record(index,r))
    def search_text(r):
        parent=index.winners.get(r.parent) if r.parent else None
        return f'{r.edid} {r.name} {r.model} {r.id:08x} {r.owner} {r.source} {r.typ} {parent.edid if parent else ""} {parent.name if parent else ""}'.casefold()
    result=[r for r in rows if (types is None or r.typ in types) and (not source or r.source==source) and all(w in search_text(r) for w in words)]
    result.sort(key=lambda r:(not bool(r.edid or r.name),(r.name or r.edid).casefold(),r.edid.casefold(),r.typ,r.id,r.source))
    return result

from ftt.records.record_types import TYPES,CATEGORIES
TYPE_NAMES={k:v.label for k,v in TYPES.items()}
for category,types in CATEGORIES.items():SCOPES[category]=(SCOPES.get(category) or set())|types
# Keep the catch-all last, with all existing individual type filters available.
SCOPES.pop(ALL_SCOPE,None);SCOPES[ALL_SCOPE]=None
def type_name(t):return t+' — '+TYPE_NAMES[t] if t in TYPE_NAMES else t
from ftt.records.record_management_ui import ManagementMixin
class RecordStudio(ManagementMixin,EditorWindow):
    def __init__(self,app,autoload=True):
        super().__init__(app);self.app=app;self.title('Record Studio | FTT ModTool');self.geometry('1360x850');self.minsize(890,580);self.configure(bg='#171b22');self.protocol('WM_DELETE_WINDOW',self.close)
        self.path=app.preferences_path.with_name('record_session.json');from ftt.projects.project_records import draft;self.patch=draft(app.world.record_registry);self.registry_baseline=copy.deepcopy(app.world.record_registry);self.legacy_patch=None;self.index=None;self.paths=[];self.results=[];self.page=0;self.index_future=None;self.pending_paths=[];self.busy=False;self.job=None;self.filter_job=None;self.row_map={};self.history=[];self.future=[];self.selected=None
        self.autosaves=DeferredSave(self,self.save);self.last_saved=None
        self.root=Path(app.game_master.path).parent
        saved={}
        if self.path.exists():
            try:saved=json.loads(self.path.read_text(encoding='utf8'));self.paths=[Path(p) for p in saved.get('paths',[])];self.legacy_patch=saved.get('patch')
            except Exception as e:messagebox.showerror('Record recovery',str(e),parent=self);saved={};self.legacy_patch=None
        self.saved_pins=saved.get('pins',{}) if isinstance(saved.get('pins'),dict) else {};self.name=tk.StringVar(value=self.patch.data['name']);self.query=tk.StringVar();self.typ=tk.StringVar(value=DEFAULT_SCOPE);self.source=tk.StringVar(value='All sources');self.winning=tk.BooleanVar(value=True);self.status=tk.StringVar(value='Choose sources to index.');self.page_label=tk.StringVar();self.detail=tk.StringVar(value='Select a record to inspect its properties.');self.build_ui();self.refresh_staged();self.bind('<Control-f>',self.focus_search);self.bind('<Control-s>',lambda e:self.properties.commit() if self.properties.active else None)
        if autoload:self.load(default_paths(self.root,app.preferences_path),force=False)
    def focus_search(self,event=None):
        self.workspace.select(0);self.search_entry.focus_set();return 'break'
    def button(self,p,t,fn):return self.app.button(p,t,fn,width=0)
    def build_ui(self):
        root=ttk.Frame(self,padding=10);root.pack(fill='both',expand=True)
        workspace_heading(root,'Record Studio','Browse game records, create project definitions, or override existing records. Changes publish with your project.')
        bar=ttk.Frame(root);bar.pack(fill='x',pady=(0,3));self.load_buttons=[]
        source_menu=tk.Menu(bar,tearoff=False)
        for text,fn in [('Load base game + DLC',self.load_game),('Load MO2 profile',self.load_mo2),('Add plugin (ESP / ESM)…',self.add_source),('Reload sources',self.reload)]:source_menu.add_command(label=text,command=fn)
        sources=ttk.Menubutton(bar,text='Load game data',menu=source_menu);sources.pack(side='left');self.load_buttons.append(sources)
        self.button(bar,'Sources & warnings',self.show_sources).pack(side='left',padx=4)
        self.button(bar,'Import 3D model…',self.import_model).pack(side='left',padx=4);self.button(bar,'+ Create record…',self.create_record).pack(side='right');self.button(bar,'Character Studio…',self.browse_characters).pack(side='right',padx=4)
        ttk.Label(root,textvariable=self.status,foreground='#79b7d6',wraplength=1050).pack(anchor='w',pady=(1,5))
        self.workspace=ttk.Notebook(root);self.workspace.pack(fill='both',expand=True)
        browse=ttk.Frame(self.workspace,padding=4);self.changes_tab=ttk.Frame(self.workspace,padding=10);self.workspace.add(browse,text='Browse records');self.workspace.add(self.changes_tab,text='Project records (0)')
        pan=ttk.Panedwindow(browse,orient='horizontal');pan.pack(fill='both',expand=True);left=ttk.Frame(pan,padding=4);right=ttk.Frame(pan,padding=6);pan.add(left,weight=3);pan.add(right,weight=2)
        ttk.Label(left,text='Find a record',style='Section.TLabel').pack(anchor='w')
        ttk.Label(left,text='Search name, Editor ID, FormID or model path',style='Hint.TLabel').pack(anchor='w')
        self.search_entry=ttk.Entry(left,textvariable=self.query);self.search_entry.pack(fill='x',pady=(2,5))
        filt=ttk.Frame(left);filt.pack(fill='x');filt.columnconfigure(1,weight=1);ttk.Label(filt,text='Category').grid(row=0,column=0,sticky='w',padx=(0,6));self.type_box=ttk.Combobox(filt,textvariable=self.typ,values=list(SCOPES),state='readonly');self.type_box.grid(row=0,column=1,sticky='ew');ttk.Label(filt,text='Source plugin').grid(row=1,column=0,sticky='w',padx=(0,6));self.source_box=ttk.Combobox(filt,textvariable=self.source,values=['All sources'],state='readonly');self.source_box.grid(row=1,column=1,sticky='ew',pady=3)
        filters=ttk.Frame(left);filters.pack(fill='x');ttk.Checkbutton(filters,text='Latest version only',variable=self.winning,command=self.schedule_filter).pack(side='left');self.button(filters,'Reset filters',self.clear_filters).pack(side='right')
        for v in (self.query,self.typ,self.source):v.trace_add('write',self.schedule_filter)
        nav=ttk.Frame(left);nav.pack(side='bottom',fill='x',pady=(4,0));self.prev_btn=self.button(nav,'Previous',lambda:self.change_page(-1));self.prev_btn.pack(side='left');self.next_btn=self.button(nav,'Next',lambda:self.change_page(1));self.next_btn.pack(side='right');ttk.Label(nav,textvariable=self.page_label).pack(side='left',padx=6)
        f=ttk.Frame(left);f.pack(fill='both',expand=True,pady=4);self.table=ttk.Treeview(f,columns=('edid','type','id','source'),show='tree headings',selectmode='browse');scroll=ttk.Scrollbar(f,orient='vertical',command=self.table.yview);self.table.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.table.pack(fill='both',expand=True)
        for k,t,w in [('edid','Name / Editor ID',205),('type','Type',65),('id','FormID',85),('source','Source',115)]:self.table.heading(k,text=t);self.table.column(k,width=w,minwidth=40,stretch=k in ('edid','source'))
        self.table.heading('#0',text='Model');self.table.column('#0',width=72,minwidth=72,stretch=False);self.table.visuals=RowVisuals(self.table,self.app,lambda iid:model_entry(self.app,self.row_map.get(iid)));self.table.bind('<<TreeviewSelect>>',self.inspect);self.app.tooltips.attach(self.source_box,'Filter by the plugin that supplies the displayed record. Uncheck Latest version only to see older versions.')
        ttk.Label(right,text='Selected record',style='Section.TLabel').pack(anchor='w');ttk.Label(right,textvariable=self.detail,wraplength=480,justify='left').pack(fill='x',pady=4)
        actions=ttk.Frame(right);actions.pack(fill='x');self.duplicate_btn=self.button(actions,'Create a copy',lambda:self.edit(True));self.duplicate_btn.pack(side='left');self.retexture_btn=self.button(actions,'Asset Studio…',self.asset_workshop);self.retexture_btn.pack(side='left',padx=4);self.button(actions,'Project variants…',self.open_variants).pack(side='left',padx=4)
        more=ttk.Frame(right);more.pack(fill='x',pady=3);self.override_btn=self.button(more,'Edit existing',lambda:self.edit(False));self.override_btn.pack(side='left');self.button(more,'Record history',self.chain).pack(side='left',padx=4);self.button(more,'New global',self.new_global).pack(side='left')
        for btn in (self.override_btn,self.duplicate_btn,self.retexture_btn):btn.state(['disabled'])
        self.build_record_tabs(right);self.tabs=ttk.Notebook(right);self.tabs.pack(fill='both',expand=True,pady=4);visual_tab=ttk.Frame(self.tabs);self.tabs.add(visual_tab,text='Preview');from picker_visual import AssetInspector;self.preview_choice=tk.StringVar(value="Primary model");self.preview_models=ttk.Combobox(visual_tab,textvariable=self.preview_choice,values=("Primary model",),state="readonly");self.preview_models.pack(fill="x",pady=(3,1));self.preview_models.bind("<<ComboboxSelected>>",lambda _:self.model_visual.refresh());self.tabs.bind("<<NotebookTabChanged>>",self.management_tab_changed);self.model_visual=AssetInspector(visual_tab,self.app,self.preview_row,index=lambda:self.index);self.model_visual.pack(fill='both',expand=True)
        self.properties=Properties(self.tabs,self);self.tabs.add(self.properties,text='Properties');self.build_usage_tab();self.build_comparison();self.build_graph();rawframe=ttk.Frame(self.tabs);self.tabs.add(rawframe,text='Raw record');self.raw=tk.Text(rawframe,height=9,bg='#10151b',fg='#dce4ed',insertbackground='white',font=('Consolas',9),wrap='none',state='disabled');self.raw.pack(fill='both',expand=True,pady=4)
        bottom=self.changes_tab;ttk.Label(bottom,text='Project records',style='Section.TLabel').pack(anchor='w');ttk.Label(bottom,text='Saved in the active project. Custom placeable objects appear automatically in World Builder. Full project publishing includes these changes.',style='Hint.TLabel',wraplength=760).pack(anchor='w',pady=4)
        n=ttk.Frame(bottom);n.pack(fill='x');self.project_label=tk.StringVar();ttk.Label(n,textvariable=self.project_label,style='Hint.TLabel').pack(side='left');self.button(n,'Import legacy changes…',self.import_legacy).pack(side='right');self.button(n,'Refresh project catalog',self.refresh_catalog).pack(side='right',padx=4)
        footer=ttk.Frame(bottom);footer.pack(side='bottom',fill='x');b=ttk.Frame(footer);b.pack(fill='x');self.button(b,'Remove change',self.remove).pack(side='left');self.button(b,'Bulk edit…',self.bulk_edit).pack(side='left',padx=3);self.button(b,'Undo',self.undo).pack(side='left',padx=3);self.button(b,'Redo',self.redo).pack(side='left');self.button(b,'Dependencies & conflicts',self.inspect_conflicts).pack(side='right');self.button(b,'Export records only…',self.export).pack(side='right',padx=3)
        transfer=ttk.Frame(footer);transfer.pack(fill='x',pady=(4,0));self.button(transfer,'+ Float global',self.new_global).pack(side='left')
        self.master_summary=tk.StringVar(value='Masters: no staged edits');ttk.Label(footer,textvariable=self.master_summary,foreground='#79b7d6',wraplength=760).pack(anchor='w',fill='x',pady=6)
        self.staged=tk.Listbox(bottom,bg='#10151b',fg='#e3e8ef',selectbackground='#385b74',height=6,exportselection=False);self.staged.pack(fill='both',expand=True,pady=6);self.staged.bind('<Double-Button-1>',self.reopen_staged);self.staged.bind('<Return>',self.reopen_staged)
        self.button(footer,'Open selected change',self.reopen_staged).pack(anchor='w')
    def build_usage_tab(self):
        f=self.usage_tab=ttk.Frame(self.tabs,padding=5);self.tabs.add(f,text='Uses / Used by')
        ttk.Label(f,text='Known references in saved project records and supported locations. Not a complete game-wide use report.',wraplength=420,style='Hint.TLabel').pack(anchor='w',pady=4)
        self.usage_hint=tk.StringVar(value='Select a record, then refresh its relationships.');ttk.Label(f,textvariable=self.usage_hint,wraplength=420).pack(anchor='w',pady=4)
        bar=ttk.Frame(f);bar.pack(side='bottom',fill='x');self.button(bar,'Refresh relationships',self.refresh_usage).pack(side='left');self.button(bar,'Open selected',self.open_usage).pack(side='right')
        self.usage_tree=ttk.Treeview(f,columns=('direction','field'),show='tree headings',selectmode='browse');self.usage_tree.heading('#0',text='Record / location');self.usage_tree.heading('direction',text='Relationship');self.usage_tree.heading('field',text='Field');self.usage_tree.column('#0',width=180);self.usage_tree.column('direction',width=75,stretch=False);self.usage_tree.column('field',width=100);self.usage_tree.pack(fill='both',expand=True);self.usage_tree.bind('<Double-1>',lambda e:self.open_usage());self.usage_tree.bind('<Return>',lambda e:self.open_usage());self.usage_targets={}
    def invalidate_usage(self):
        self.usage_tree.delete(*self.usage_tree.get_children());self.usage_targets={};self.usage_hint.set('Refresh to inspect saved project relationships.');
        if hasattr(self,'graph_canvas'):self.graph_canvas.delete('all')
        if hasattr(self,'compare_tree'):self.refresh_comparison()
    def refresh_usage(self):
        self.invalidate_usage()
        if self.busy or not self.index or not self.properties.row:return
        from ftt.records.record_usage import report
        key=('project',self.properties.local) if self.properties.duplicate and self.properties.local is not None else self.properties.row.identity
        if self.properties.duplicate and self.properties.local is None:self.usage_hint.set('Save the new record before inspecting its usage.');return
        try:rows,opaque=report(self.app.world,self.app.game_master,self.index,key)
        except Exception as e:self.usage_hint.set('Relationships unavailable: '+str(e));return
        for i,(direction,name,field,target) in enumerate(rows):
            iid=str(i);self.usage_tree.insert('','end',iid=iid,text=name,values=(direction,field));self.usage_targets[iid]=target
        self.usage_hint.set(f'{len(rows)} known relationships · {opaque} project records contain opaque fields. Dynamic script references are not scanned.')
    def open_usage(self):
        sel=self.usage_tree.selection();target=self.usage_targets.get(sel[0]) if sel else None
        if not target:return
        self.open_usage_target(target)
    def open_usage_target(self,target):
        from workspace_navigation import open_target
        if target[0]=='npc':return open_target(self.app,('narrative','npcs',target[1]))
        if target[0] in ('location','object_event','script'):return open_target(self.app,target)
        return self.open_identity(target)
    def open_identity(self,key):
        if not self.index or self.busy:return
        from ftt.records.record_usage import key_for_edit
        self.reconcile_project()
        for i,e in enumerate(self.patch.data['edits']):
            if key_for_edit(e)==key:
                self.staged.selection_clear(0,'end');self.staged.selection_set(i);self.reopen_staged();self.invalidate_usage();self.lift();return
        row=self.index.winners.get(key)
        if row is None:self.status.set('Record no longer available.');return
        self.selected=row;self.properties.clear();self.properties.show(row);self.workspace.select(0);self.tabs.select(self.properties);self.detail.set(f'{row.edid or row.name or row.typ} · {row.typ}\n{row.source} · {row.id:08X}');self.override_btn.state(['!disabled'] if self.index.editable(row) else ['disabled']);self.duplicate_btn.state(['!disabled'] if self.index.editable(row,True) else ['disabled']);self.retexture_btn.state(['disabled']);self.set_raw('Select this record in the browser to inspect its raw fields.');self.invalidate_usage();self.refresh_preview_models();self.lift()
    def preview_options(self):
        props=getattr(self,'properties',None)
        if not props or not props.row or props.row!=self.selected:return {'Primary model':'MODL'}
        from ftt.records.record_schema import MODEL_FIELDS
        return {'Primary model':'MODL',**{label:k for k,label in MODEL_FIELDS.get(props.row.typ,{}).items() if k!='MODL' and k in props.vars}}
    def refresh_preview_models(self,event=None):
        if not hasattr(self,'preview_models'):return
        opts=self.preview_options();self.preview_models.configure(values=list(opts))
        if self.preview_choice.get() not in opts:self.preview_choice.set('Primary model')
    def preview_row(self):
        # Use the same live draft that the Properties tab displays, not the source model.
        row=self.selected;props=getattr(self,'properties',None)
        if not row or not props or props.row!=row:return row
        from dataclasses import replace
        key=self.preview_options().get(self.preview_choice.get(),'MODL')
        values=props.current();return replace(row,model=values.get(key,row.model),name=values.get('FULL',row.name),edid=values.get('EDID',row.edid))
    def err(self,e):messagebox.showerror('Game Assets',str(e),parent=self)
    def load_game(self):
        try:self.load(game_paths(self.root))
        except Exception as e:self.err(e)
    def add_source(self):
        p=filedialog.askopenfilename(parent=self,title='Add plugin (load dependencies first)',filetypes=[('Fallout plugins','*.esp *.esm')]);
        if p:self.load([*self.paths,Path(p)])
    def load_mo2(self):
        try:
            prefs=read_settings(self.app.preferences_path).get('mo2',{});c,_=discover(Connection(**prefs));self.load(profile_paths(self.root,c))
        except Exception as e:self.err(e)
    def reload(self):self.load(self.paths or game_paths(self.root))
    def show_sources(self):
        messagebox.showinfo('Source order & warnings',('\n'.join(f'{i+1}. {p}' for i,p in enumerate(self.paths)) or 'No sources indexed.')+('\n\nIndex warnings (first 100):\n'+'\n'.join(self.index.warnings[:100]) if self.index and self.index.warnings else ''),parent=self)
    def load(self,paths,force=True):
        if self.busy or not self.app.character_save_ready():return
        self.properties.stash()
        if self.properties.drafts and not messagebox.askyesno('Unstaged properties','Reloading sources will discard unstaged property drafts. Continue?',parent=self):return
        paths=list(paths);self.busy=True;self.status.set('Indexing plugin records in the background…');[b.state(['disabled']) for b in self.load_buttons]
        self.pending_paths=paths;self.index_future=track_future(self,'Indexing plugin records…',self.app.record_index_service.request(paths,force=force));self.job=self.after(0,self.poll)
    def poll(self):
        self.job=None
        if not self.index_future.done():self.job=self.after(70,self.poll);return
        paths=self.pending_paths;error=None;idx=None
        try:idx=self.index_future.result()
        except Exception as exc:error=str(exc)
        self.index_future=None;self.pending_paths=[]
        self.busy=False;[b.state(['!disabled']) for b in self.load_buttons]
        if error:self.guided_create_pending=False;self.status.set('Index failed; previous sources retained. '+error);return
        self.remember_pins() if self.index else None;self.properties.active=False;self.properties.clear();self.properties.drafts.clear();self.clear_pins();self.index=idx;self.paths=paths;self.selected=None;self.status.set(f'{len(idx.rows):,} records • {len(idx.winners):,} unique forms • {len(idx.sources)} plugins'+(f' • {len(idx.warnings)} FormID warnings — see Sources' if idx.warnings else ''));self.type_box.configure(values=[*SCOPES]+[type_name(t) for t in sorted({r.typ for r in idx.rows}|{r.typ for r in idx.quarantined})]);self.source_box.configure(values=['All sources']+list(idx.sources));self.typ.set(self.typ.get() if self.typ.get() in SCOPES else DEFAULT_SCOPE);self.source.set('All sources');self.filter();self.refresh_staged();self.restore_pins();self.autosaves.request()
        if getattr(self,'guided_create_pending',False):
            self.guided_create_pending=False;self.create_record()
    def clear_filters(self):
        self.query.set('');self.typ.set(DEFAULT_SCOPE);self.source.set('All sources');self.winning.set(True);self.filter()
    def schedule_filter(self,*_):
        if self.filter_job:self.after_cancel(self.filter_job)
        self.filter_job=self.after(180,self.filter)
    def filter(self):
        if self.filter_job:self.after_cancel(self.filter_job);self.filter_job=None
        self.page=0;self.results=[]
        if self.index:
            self.results=browse_records(self.index,self.query.get(),self.typ.get(),'' if self.source.get()=='All sources' else self.source.get(),self.winning.get())
        self.draw_page()
    def change_page(self,n):self.page=max(0,min(max(0,(len(self.results)-1)//PAGE),self.page+n));self.draw_page()
    def draw_page(self):
        self.table.delete(*self.table.get_children());self.row_map={};self.selected=None;self.override_btn.state(['disabled']);self.duplicate_btn.state(['disabled']);self.retexture_btn.state(['disabled']);self.detail.set('Select a record to inspect its properties.');self.set_raw('');self.properties.clear();self.invalidate_usage()
        for i,r in enumerate(self.results[self.page*PAGE:(self.page+1)*PAGE]):
            k=str(i);self.row_map[k]=r;self.table.insert('', 'end',iid=k,values=(r.name or r.edid or '(unnamed)',r.typ,f'{r.id:08X}',r.source))
        self.page_label.set(f'{self.page+1}/{max(1,(len(self.results)+PAGE-1)//PAGE)} • {len(self.results):,} results' if self.results else 'No matching results' if self.index else 'Load game data')
        self.prev_btn.state(['!disabled'] if self.page else ['disabled']);self.next_btn.state(['!disabled'] if (self.page+1)*PAGE<len(self.results) else ['disabled'])
    def set_raw(self,t):self.raw.configure(state='normal');self.raw.delete('1.0','end');self.raw.insert('1.0',t);self.raw.configure(state='disabled')
    def inspect(self,event=None):
        sel=self.table.selection();r=self.row_map.get(sel[0]) if sel else None;self.selected=r
        if not r:
            for btn in (self.override_btn,self.duplicate_btn,self.retexture_btn):btn.state(['disabled'])
            return
        try:
            rec=self.index.read(r);win=self.index.winners.get(r.identity)==r;self.detail.set(f'{r.name or r.edid or "Unnamed"} · {TYPE_NAMES.get(r.typ,r.typ)}\nEditor ID: {r.edid or "(none)"} · FormID: {r.id:08X}\nSource: {r.source} • {"inspection only — invalid FormID" if r.key not in self.index.by_key else "latest version" if win else "older version"}\nOrigin: {r.owner}:{r.object_id:06X} · {len(self.index.chains.get(r.identity,[]))} version(s)');self.override_btn.state(['!disabled'] if self.index.editable(r) and win else ['disabled']);self.duplicate_btn.state(['!disabled'] if self.index.editable(r,True) else ['disabled']);from asset_workshop import paintable_record;self.retexture_btn.configure(text='Character Studio…' if r.typ=='NPC_' else 'Asset Studio…');self.retexture_btn.state(['!disabled'] if (r.typ=='NPC_' and win and self.index.editable(r)) or paintable_record(self.index,r) else ['disabled'])
            lines=[]
            for k,b in fields(rec.data()):
                preview=b[:32].hex(' ')
                if k in ('EDID','FULL','MODL') and b.endswith(b'\0'):preview=b[:-1].decode('cp1252','replace')[:100]
                lines.append(f'{k}  {len(b):>6} bytes  {preview}'+(' …' if len(b)>32 and k not in ('EDID','FULL','MODL') else ''))
                if len(lines)>=500:lines.append('… additional fields omitted');break
            self.set_raw('\n'.join(lines));self.properties.show(r);self.invalidate_usage();self.refresh_preview_models()
        except Exception as e:self.err(e)
    def chain(self):
        if self.selected and self.selected.offset<0:
            self.status.set('Created from schema defaults; no source override chain.');return
        if self.selected:messagebox.showinfo('Override chain','\n'.join(f'{r.source}  {r.id:08X}  {r.edid}' for r in self.index.chains.get(self.selected.identity,[])),parent=self)
    def edit(self,duplicate):
        if self.busy:return
        row=self.selected
        if not row or not self.index:return
        try:
            if not self.index.editable(row,duplicate):raise ValueError('Read-only record')
            self.tabs.select(self.properties);self.properties.show(row,duplicate)
        except Exception as e:self.err(e)
    def browse_characters(self):
        if self.busy or not self.index:self.err('Load game data first.');return
        from ftt.characters.character_browser import CharacterBrowser
        return CharacterBrowser(self,open_character=self.app.workflows.open_character)
    def import_model(self):
        from model_import_ui import open_import
        return open_import(self)
    def open_variants(self):
        try:
            if self.busy or not self.index:raise ValueError('Wait for game assets to finish loading.')
            from asset_variants import items
            from world_records import decode
            from core import string
            from asset_workshop_ui import AssetWorkshop
            from window_policy import EditorWindow
            variants=items(self.app.world)
            if not variants:raise ValueError('No project variants yet. Open a game model in Asset Studio and choose Create project variant.')
            d=EditorWindow(self);d.title('Project asset variants');d.geometry('550x430');f=ttk.Frame(d,padding=10);f.pack(fill='both',expand=True)
            tree=ttk.Treeview(f,show='tree',selectmode='browse');tree.pack(fill='both',expand=True)
            for k,item in variants.items():tree.insert('','end',iid=k,text=string(decode(k,item)[2]['EDID']))
            def select():
                sel=tree.selection()
                if not sel:return
                try:
                    k=sel[0];item=self.app.world.custom_records[k]
                    from model_import import variant_row
                    row=variant_row(self.index,item,int(k))
                    if row is None:raise ValueError('Reload the source game master before editing this variant.')
                    with processing(self,'Opening project asset variant…'):win=AssetWorkshop(self,row,int(k))
                    d.destroy();return win
                except Exception as e:self.err(e)
            def remove():
                sel=tree.selection()
                if not sel:return
                try:
                    from asset_variants import remove as remove_variant
                    app=self.app
                    if getattr(app,'_publish_busy',False):raise ValueError('Wait for publishing to finish.')
                    if not messagebox.askyesno('Remove unused variant','Remove the selected variant and its embedded resources from this project? Undo can restore it.',parent=d):return
                    app.finish_edit();app.settings();candidate=remove_variant(app.world,int(sel[0]));app.commit_scoped_world('Remove project asset variant',candidate);app.sync();tree.delete(sel[0])
                except Exception as e:messagebox.showerror('Remove variant',str(e),parent=d)
            ttk.Button(f,text='Open in Asset Studio',command=select,style='Accent.TButton').pack(fill='x',pady=5);ttk.Button(f,text='Remove unused variant…',command=remove).pack(fill='x');tree.bind('<Double-Button-1>',lambda e:select());return d
        except Exception as e:self.err(e)
    def asset_workshop(self):
        if self.busy or not self.index or not self.selected:self.err('Select a character or model-backed record first.');return
        try:
            if self.selected.typ=='NPC_':
                with processing(self,'Opening Character Studio…'):return self.app.workflows.open_character(self,self.selected)
            from asset_workshop_ui import AssetWorkshop
            with processing(self,'Opening Asset Studio…'):return AssetWorkshop(self,self.selected)
        except Exception as e:self.err(e)
    def create_record(self):
        if self.busy or not self.index:self.err('Load sources first.');return
        from ftt.records.record_creation_ui import CreationWizard
        CreationWizard(self)
    def new_from_defaults(self,typ):
        from ftt.records.record_defaults import row_for
        self.reconcile_project();row=row_for(typ);self.workspace.select(0);self.selected=row;self.tabs.select(self.properties);self.properties.clear();self.properties.show(row,True);self.detail.set(f'NEW {typ} • schema defaults (no source template)\nReview properties before saving to the project.');self.override_btn.state(['disabled']);self.duplicate_btn.state(['disabled']);self.retexture_btn.state(['disabled']);self.set_raw('New record: generated from versioned defaults.');self.invalidate_usage()
    def new_object(self):
        if self.busy or not self.index:self.err('Load sources first.');return
        def chosen(row):
            self.workspace.select(0);self.selected=row;self.tabs.select(self.properties);self.properties.clear();self.properties.show(row,True);self.detail.set(f'NEW {row.typ} from {row.edid}\n{row.source} • inherits template data; review before staging.')
        Chooser(self,chosen,initial=self.typ.get().split(' — ',1)[0])
    def new_global(self):
        name=simpledialog.askstring('New float global','Editor ID',parent=self)
        if not name:return
        value=simpledialog.askstring('New float global','Initial float value',initialvalue='0',parent=self)
        if value is None:return
        before=copy.deepcopy(self.patch.data)
        try:self.patch.new_global(name,value);self.changed(before)
        except Exception as e:self.patch.data=before;self.err(e)
    def changed(self,before):
        from ftt.projects.project_records import prepare
        if self.busy or not self.index:raise ValueError('Load sources before saving records.')
        if getattr(self.app,'_publish_busy',False):raise ValueError('Wait for publishing to finish.')
        if self.app.world.record_registry!=self.registry_baseline:raise ValueError('The project registry changed. Reopen the record before editing.')
        self.app.finish_edit();self.app.settings()
        candidate=prepare(self.app.world,self.app.game_master,self.index,self.patch)
        self.app.commit_record_registry(candidate)
        self.registry_baseline=copy.deepcopy(candidate.record_registry)
        self.app.sync();self.refresh_staged()
        self.status.set('Saved to project. Included in full-project publishing.')
    def refresh_catalog(self):
        if not self.app.world.record_registry:self.status.set('No saved project records to index.');return
        try:self.changed(copy.deepcopy(self.patch.data))
        except Exception as e:self.err(e)

    def reconcile_project(self):
        if self.app.world.record_registry==self.registry_baseline:return
        from ftt.projects.project_records import draft
        self.registry_baseline=copy.deepcopy(self.app.world.record_registry);self.patch=draft(self.registry_baseline)
        row=self.properties.row;duplicate=self.properties.duplicate;local=self.properties.local
        self.properties.active=False;self.properties.clear();self.properties.drafts.clear();self.refresh_staged()
        if row and self.index:
            if duplicate and local is not None and not any(e.get('local')==local for e in self.patch.data['edits']):
                if row.offset>=0:self.properties.show(row)
                else:self.selected=None
            else:self.properties.show(row,duplicate,local)
    def import_legacy(self):
        if not self.legacy_patch or not self.legacy_patch.get('edits'):self.err('No legacy standalone record changes were found.');return
        if self.app.world.record_registry:self.err('Import legacy changes into an empty project record registry. Existing project records will not be overwritten.');return
        if not messagebox.askyesno('Import legacy record changes','Copy the old standalone record session into this project? The legacy file is retained.',parent=self):return
        before=copy.deepcopy(self.patch.data)
        try:self.patch=Patch(copy.deepcopy(self.legacy_patch));self.changed(before)
        except Exception as e:self.patch=Patch(before);self.err(e)

    def refresh_staged(self):
        self.workspace.tab(self.changes_tab,text=f'Project records ({len(self.patch.data["edits"])})');self.project_label.set('Active project: '+self.app.world.name);self.staged.delete(0,'end')
        for e in self.patch.data['edits']:
            row=self.index.by_key.get((e.get('source'),e.get('id'))) if self.index else None
            label=e.get('edid') or e.get('changes',{}).get('EDID') or (row.edid or row.name if row else '') or f"{e.get('source','')}:{e.get('id',0):08X}"
            self.staged.insert('end',f"{e['kind'].title()} • {label}")
        self.refresh_master_summary();self.invalidate_usage()
    def selected_custom_edit(self):
        selected=self.staged.curselection()
        if selected:return self.patch.data['edits'][selected[0]]
        local=self.properties.local
        if local is not None:
            e=next((e for e in self.patch.data['edits'] if e.get('local')==local),None)
            if e:return e
        raise ValueError('Select a staged custom object, or stage a newly created object first.')
    def add_to_world(self):
        try:
            if self.busy or not self.index:raise ValueError('Wait for sources to finish indexing.')
            edit=self.selected_custom_edit();base=self.app.import_custom_object(self.patch,self.index,edit)
            self.status.set(f'Added / updated in {self.app.world.name} • {base:08X}. Available in Custom objects in both asset libraries.')
        except Exception as e:self.err(e)
    def remove_from_world(self):
        try:
            from world_records import origin_key
            edit=self.selected_custom_edit()
            if edit.get('kind')!='duplicate':raise ValueError('Select a staged custom object.')
            key=origin_key(self.patch,edit);base=next((int(k) for k,v in self.app.world.custom_records.items() if v['origin']==key),None)
            if base is None:raise ValueError('This object is not in the active world.')
            if self.app.remove_custom_object(base):self.status.set('Custom object removed from the active world. The staged record is unchanged.')
        except Exception as e:self.err(e)
    def refresh_master_summary(self):
        if not self.patch.data['edits']:self.master_summary.set('Masters: no staged edits');return
        if not self.index:self.master_summary.set('Masters: waiting for sources');return
        try:
            _,_,ctx=self.patch.build(self.index)
            self.master_summary.set(f'Masters ({len(ctx)}): '+', '.join(self.index.sources[n].name for n in ctx))
        except Exception as e:self.master_summary.set('Patch needs attention: '+str(e)[:180])
    def reopen_staged(self,event=None):
        sel=self.staged.curselection()
        if not sel or not self.index:return
        e=self.patch.data['edits'][sel[0]]
        if e['kind']=='global':self.edit_global(e);return
        row=__import__('ftt.records.record_defaults', fromlist=["*"]).edit_row(self.index,e)
        if not row:return
        self.selected=row;self.properties.clear();self.properties.show(row,e['kind'] in ('duplicate','new'),e.get('local'));self.workspace.select(0);self.tabs.select(self.properties);self.detail.set(f'Saved change • {e.get("changes",{}).get("EDID",row.edid or row.name or row.typ)}\n{"Schema defaults" if row.offset<0 else row.source+" · "+format(row.id,"08X")}');self.invalidate_usage()
        if row.offset<0:
            self.override_btn.state(['disabled']);self.duplicate_btn.state(['disabled']);self.retexture_btn.state(['disabled']);self.set_raw('New record: generated from versioned defaults. See Compare for current property values.')
    def bulk_edit(self):
        from ftt.records.record_management_ui import open_bulk
        return open_bulk(self)
    def edit_global(self,e):
        value=simpledialog.askstring('Edit global',e['edid']+' — float value',initialvalue=str(e['value']),parent=self)
        if value is None:return
        before=copy.deepcopy(self.patch.data)
        try:e['value']=float(value);self.changed(before)
        except Exception as exc:self.patch.data=before;self.err(exc)
    def remove(self):
        sel=self.staged.curselection()
        if sel:
            before=copy.deepcopy(self.patch.data)
            try:self.patch.data['edits'].pop(sel[0]);self.changed(before);self.refresh_properties()
            except Exception as e:self.patch.data=before;self.err(e)
    def restore_history(self,src,dst):
        if not src:return
        current=copy.deepcopy(self.patch.data);dst.append(current);restored=src.pop();restored['next_id']=max(current['next_id'],restored['next_id']);restored['name']=self.name.get();self.patch.data=restored;self.refresh_staged();self.autosaves.request();self.refresh_properties()
    def refresh_properties(self):
        row=self.properties.row;local=self.properties.local;duplicate=self.properties.duplicate;key=self.properties.key()
        self.properties.clear();self.properties.drafts.pop(key,None)
        if row and self.index:
            if duplicate and local is not None and not any(e.get('local')==local for e in self.patch.data['edits']):
                if row.offset>=0:self.properties.show(row)
                else:self.selected=None
            else:self.properties.show(row,duplicate,local)
    def undo(self):self.app.undo_action();self.reconcile_project()
    def redo(self):self.app.redo_action();self.reconcile_project()
    def save_name(self,*_):self.patch.data['name']=self.name.get();self.autosaves.request()
    def save(self):
        try:
            if self.index:self.remember_pins()
            data={'paths':[str(p) for p in self.paths],'pins':self.saved_pins}
            if self.legacy_patch is not None:data['patch']=self.legacy_patch
            text=encode(data)
            if text!=self.last_saved:atomic_text(self.path,text);self.last_saved=text
            self.autosaves.flushed();return True
        except Exception as e:self.status.set('Record autosave failed: '+str(e));return False
    def inspect_conflicts(self):
        from ftt.records.record_management_ui import open_conflicts
        return open_conflicts(self)
    def validate(self):
        try:
            if self.busy or not self.index:raise ValueError('Wait for sources to finish indexing.')
            with processing(self,'Validating record patch…'):name,blob,ctx=self.patch.build(self.index)
            messagebox.showinfo('Patch validated',f'{name}\n{len(self.patch.data["edits"])} records\nMasters: '+', '.join(ctx),parent=self)
        except Exception as e:self.err(e)
    def export(self):
        try:
            if self.busy or not self.index:raise ValueError('Wait for sources to finish indexing.')
            with processing(self,'Preparing record patch…'):name,_,ctx=self.patch.build(self.index)
            p=filedialog.asksaveasfilename(parent=self,defaultextension='.zip',initialfile=Path(name).stem+'.zip',filetypes=[('Mod archive','*.zip')]);
            if p:
                with processing(self,'Exporting record patch…'):self.patch.export(self.index,p)
                messagebox.showinfo('Exported',f'{p}\nRequired masters: '+', '.join(ctx)+'\nInstall this independent patch and load it after its masters.',parent=self)
        except Exception as e:self.err(e)
    def close(self):
        if not self.app.character_save_ready():return False
        self.properties.stash()
        if self.properties.drafts and not messagebox.askyesno('Unstaged properties','Some property changes are not staged. Close and discard these drafts?',parent=self):return False
        if not self.save() and not messagebox.askyesno('Autosave failed','Close anyway?',parent=self):return False
        for job in (self.job,self.filter_job):
            if job:self.after_cancel(job)
        self.autosaves.cancel();self.properties.close_picker();self.destroy();return True
