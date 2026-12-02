"""Record Studio management views. The inspector owns drafts; views never write binary data."""
import tkinter as tk
from tkinter import ttk
from ftt.records.record_usage import key_for_edit
import ftt.records.record_lists as lists

def comparison_rows(original, baseline, current, specs, changed_only=False):
    """Return field key, display label, source, saved, draft, state."""
    def display(k,v):
        p=specs[k]
        if p.kind=='flag':return 'Enabled' if v=='1' else 'Disabled'
        if p.kind=='enum':return dict((str(n),label) for n,label in p.choices).get(v,v)
        if p.kind=='reference_list':
            try:return f'{len(lists.parse(p,v))} entries — {v}'
            except (ValueError,TypeError):return v
        return v
    rows=[]
    for k,v in current.items():
        old=original[k];saved=baseline[k]
        if changed_only and old==saved==v:continue
        state='Unsaved' if v!=saved else 'Modified' if v!=old else 'Original'
        rows.append((k,specs[k].label,display(k,old),display(k,saved),display(k,v),state))
    return rows

class ManagementMixin:
    def build_record_tabs(self,parent):
        bar=ttk.Frame(parent);bar.pack(fill='x',pady=(0,3))
        self.button(bar,'Pin record',self.pin_current).pack(side='right')
        self.button(bar,'Close tab',self.close_pin).pack(side='right',padx=3)
        self.record_tabs=ttk.Notebook(bar,height=1);self.record_tabs.pack(side='left',fill='x',expand=True)
        self.pinned={}
        self.record_tabs.bind('<<NotebookTabChanged>>',self.select_pin)
        self.record_tabs.bind('<ButtonRelease-1>',lambda e:self.after_idle(self.select_pin))
    def current_identity(self):
        p=self.properties
        if not p.row or (p.duplicate and p.local is None):return None
        return ('project',p.local) if p.duplicate else p.row.identity
    def pin_current(self):
        key=self.current_identity()
        if key is None:
            self.status.set('Select a saved record before pinning it.');return
        if not self.properties.duplicate and self.index.winners.get(key)!=self.properties.row:
            self.status.set('Only the winning version can be pinned.');return
        self.add_pin(key)
    def add_pin(self,key,name=None,select=True):
        if key in self.pinned.values():
            self.record_tabs.select(next(t for t,k in self.pinned.items() if k==key));return
        p=self.properties
        name=name or p.current().get('EDID') or p.current().get('FULL') or p.row.edid or p.row.typ
        frame=ttk.Frame(self.record_tabs);self.record_tabs.add(frame,text=name[:30]);self.pinned[str(frame)]=key
        if select:self.record_tabs.select(frame)
        self.autosaves.request()
    def select_pin(self,event=None):
        key=self.pinned.get(self.record_tabs.select())
        if key is not None and key!=self.current_identity():self.open_identity(key)
    def close_pin(self):
        tab=self.record_tabs.select()
        if not tab:return
        self.pinned.pop(tab,None);self.record_tabs.forget(tab);self.nametowidget(tab).destroy();self.autosaves.request()
    def clear_pins(self):
        for tab in list(self.pinned):
            self.record_tabs.forget(tab);self.nametowidget(tab).destroy()
        self.pinned.clear()
    def pin_scope(self):
        path=getattr(self.app,'project',None)
        return str(path) if path else self.app.world.record_registry.get('patch',{}).get('identity')
    def remember_pins(self):
        scope=self.pin_scope()
        if scope:self.saved_pins[scope]=[[list(key),self.record_tabs.tab(tab,'text')] for tab,key in self.pinned.items()]
    def restore_pins(self):
        scope=self.pin_scope()
        if not scope:return
        available={key_for_edit(e) for e in self.patch.data['edits'] if e['kind']!='global'}
        for entry in self.saved_pins.get(scope,[]):
            try:
                raw,name=entry;key=tuple(raw)
                if len(key)==2 and (key in available or key in self.index.winners):self.add_pin(key,str(name),False)
            except (ValueError,TypeError,KeyError):continue
    def build_comparison(self):
        f=self.compare_tab=ttk.Frame(self.tabs,padding=5);self.tabs.add(f,text='Compare')
        ttk.Label(f,text='Source template / winning plugin, saved project, and current draft. Reverting changes only the draft; Save change applies it.',style='Hint.TLabel',wraplength=420).pack(anchor='w')
        bar=ttk.Frame(f);bar.pack(fill='x',pady=4)
        self.compare_only=tk.BooleanVar(value=True)
        ttk.Checkbutton(bar,text='Changed only',variable=self.compare_only,command=self.refresh_comparison).pack(side='left')
        self.button(bar,'Refresh',self.refresh_comparison).pack(side='right')
        footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=4)
        self.button(footer,'Revert to source',lambda:self.revert_selected(False)).pack(side='left')
        self.button(footer,'Revert to saved',lambda:self.revert_selected(True)).pack(side='left',padx=3)
        self.compare_detail=tk.StringVar()
        detail=tk.Text(f,height=6,wrap='word',bg='#10151b',fg='#dce4ed',state='disabled');detail.pack(side='bottom',fill='x',pady=3);self.compare_text=detail
        frame=ttk.Frame(f);frame.pack(fill='both',expand=True)
        t=self.compare_tree=ttk.Treeview(frame,columns=('source','saved','draft','state'),show='tree headings',selectmode='extended')
        for k,label,width in [('#0','Property',125),('source','Source',100),('saved','Saved',100),('draft','Draft',100),('state','State',75)]:
            t.heading(k,text=label);t.column(k,width=width,minwidth=65,stretch=False)
        y=ttk.Scrollbar(frame,command=t.yview);x=ttk.Scrollbar(frame,orient='horizontal',command=t.xview);t.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        y.pack(side='right',fill='y');x.pack(side='bottom',fill='x');t.pack(fill='both',expand=True)
        t.tag_configure('Unsaved',foreground='#e4b66e');t.tag_configure('Modified',foreground='#83cbb0')
        t.bind('<<TreeviewSelect>>',self.show_comparison_detail);self.compare_rows={}
    def refresh_comparison(self):
        t=self.compare_tree;t.delete(*t.get_children());self.compare_rows={}
        p=self.properties
        if p.row:
            for k,label,old,saved,now,state in comparison_rows(p.original,p.baseline,p.current(),p.specs,self.compare_only.get()):
                self.compare_rows[k]=(label,old,saved,now,state);t.insert('','end',iid=k,text=label,values=(old[:90],saved[:90],now[:90],state),tags=(state,))
        self.show_comparison_detail()
    def show_comparison_detail(self,event=None):
        selected=self.compare_tree.selection();text='Select a property to see its complete values.'
        if selected and selected[0] in self.compare_rows:
            label,old,saved,now,state=self.compare_rows[selected[0]]
            text=f'{label} — {state}\nSource: {old}\nSaved: {saved}\nDraft: {now}'
        self.compare_text.configure(state='normal');self.compare_text.delete('1.0','end');self.compare_text.insert('1.0',text);self.compare_text.configure(state='disabled')
    def revert_selected(self,saved):
        p=self.properties
        if not p.active:return
        for k in self.compare_tree.selection():
            if k not in p.vars or (k=='EDID' and p.duplicate and not saved):continue
            p.vars[k].set((p.baseline if saved else p.original)[k])
        self.refresh_comparison()
    def build_graph(self):
        f=self.graph_tab=ttk.Frame(self.tabs,padding=5);self.tabs.add(f,text='Graph')
        ttk.Label(f,text='Known project relationships. Double-click a node to open its record or editor.',style='Hint.TLabel',wraplength=420).pack(anchor='w')
        self.button(f,'Refresh graph',self.refresh_graph).pack(anchor='w',pady=4)
        frame=ttk.Frame(f);frame.pack(fill='both',expand=True)
        c=self.graph_canvas=tk.Canvas(frame,bg='#10151b',highlightthickness=0)
        y=ttk.Scrollbar(frame,command=c.yview);x=ttk.Scrollbar(frame,orient='horizontal',command=c.xview)
        c.configure(yscrollcommand=y.set,xscrollcommand=x.set);y.pack(side='right',fill='y');x.pack(side='bottom',fill='x');c.pack(fill='both',expand=True)
    def refresh_graph(self):
        self.refresh_usage();c=self.graph_canvas;c.delete('all')
        entries=[(self.usage_tree.item(i,'values')[0],self.usage_tree.item(i,'text'),self.usage_tree.item(i,'values')[1],target) for i,target in self.usage_targets.items()]
        left=[r for r in entries if r[0]=='Uses'];right=[r for r in entries if r[0]=='Used by']
        h=max(210, max(len(left),len(right))*76+58);mid=h/2
        p=self.properties
        if not p.row:return
        c.create_text(110,16,text='Uses',fill='#88b9df',font=('Segoe UI',11,'bold'))
        c.create_text(530,16,text='Used by',fill='#8bc7a5',font=('Segoe UI',11,'bold'))
        for items,x,color in [(left,10,'#88b9df'),(right,430,'#8bc7a5')]:
            for j,(direction,name,field,target) in enumerate(items):
                y0=38+j*76
                c.create_line(220 if x==10 else 430,y0+28,245 if x==10 else 395,mid,fill=color,width=1.4)
                tag=f'node{x}_{j}';c.create_rectangle(x,y0,x+200,y0+56,fill='#24323e',outline=color,tags=(tag,))
                c.create_text(x+100,y0+18,text=name[:48],width=188,fill='#e0e9f2',font=('Segoe UI',9,'bold'),tags=(tag,))
                c.create_text(x+100,y0+43,text=field[:50],width=188,fill=color,font=('Segoe UI',9),tags=(tag,))
                c.tag_bind(tag,'<Double-Button-1>',lambda event,target=target:self.open_usage_target(target))
        c.create_rectangle(245,mid-36,395,mid+36,fill='#30475d',outline='#8bb6d4')
        name=p.current().get('EDID') or p.row.edid or p.row.name or p.row.typ
        c.create_text(320,mid-8,text=name[:44],width=140,fill='#eef4fa',font=('Segoe UI',10,'bold'))
        c.create_text(320,mid+22,text=p.row.typ,fill='#a7c8df')
        if not entries:c.create_text(320,mid+65,text='No known relationships.',fill='#a4b2c0')
        c.configure(scrollregion=(0,0,640,h+20))
    def management_tab_changed(self,event=None):
        self.refresh_preview_models()
        selected=self.tabs.select()
        if selected==str(self.compare_tab):self.refresh_comparison()
        if selected==str(self.graph_tab):self.refresh_graph()

# Bulk editing is deliberately limited to the intersection of identical
# scalar schema fields in already-staged definitions. No raw writes.
def bulk_candidates(index, patch):
    from records import editable_fields
    from ftt.records.record_schema import COMMON, text_properties, typed_properties
    out={}
    for e in patch.data['edits']:
        if e['kind']=='global':continue
        row=__import__('ftt.records.record_defaults', fromlist=["*"]).edit_row(index,e)
        if row is None or not index.editable(row,e['kind'] in ('duplicate','new')):continue
        rec=index.read(row)
        specs={**COMMON,**text_properties(rec),**typed_properties(rec)}
        values=editable_fields(rec)
        eligible={k:p for k,p in specs.items() if k in values and p.kind in ('number','flag','enum','color','text') and k not in ('EDID','MODL') and not k.startswith(('MOD','menu.'))}
        out[key_for_edit(e)]=(e,row,eligible,values)
    return out

def common_fields(candidates, keys):
    if not keys:return {}
    first=candidates[keys[0]]
    if any(candidates[k][1].typ!=first[1].typ for k in keys):return {}
    return {k:v for k,v in first[2].items() if all(candidates[t][2].get(k)==v for t in keys)}

def bulk_patch(index,patch,keys,field,value):
    from copy import deepcopy
    from records import Patch
    candidates=bulk_candidates(index,patch)
    if len(set(keys))<2 or not all(k in candidates for k in keys) or field not in common_fields(candidates,keys):
        raise ValueError('Select two or more saved records of the same type with a shared property.')
    # Verify source digests before restaging; never silently rebase an override.
    patch.build(index)
    result=Patch(deepcopy(patch.data))
    for key in keys:
        e,row,_,original=candidates[key]
        changes=dict(e['changes'])
        if value==original[field]:changes.pop(field,None)
        else:changes[field]=value
        if not changes and e['kind']=='override':
            result.data['edits']=[x for x in result.data['edits'] if key_for_edit(x)!=key]
        else:result.stage(index,row,changes,e['kind'] in ('duplicate','new'),e.get('local'))
    if result.data['edits']:result.build(index)
    return result

def open_bulk(studio):
    from window_policy import EditorWindow
    from dark_dialogs import messagebox
    from ftt.records.record_usage import labels
    if not studio.index or studio.busy:return
    studio.properties.stash()
    if studio.properties.drafts:
        studio.status.set('Save or reset unsaved property drafts before bulk editing.');return
    studio.reconcile_project()
    candidates=bulk_candidates(studio.index,studio.patch)
    if len(candidates)<2:
        studio.status.set('Create or modify at least two compatible project records first.');return
    from copy import deepcopy
    snapshot=deepcopy(studio.patch.data);source_index=studio.index
    d=EditorWindow(studio);d.title('Bulk edit project records');d.geometry('720x510')
    f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
    ttk.Label(f,text='Select two or more saved records of the same type. One property is applied to all in a single undoable transaction.',wraplength=650).pack(anchor='w')
    names={key:name for key,name,typ,kind in labels(studio.app.world.record_registry,studio.index)}
    keys=list(candidates)
    tree=ttk.Treeview(f,columns=('type','kind'),show='tree headings',selectmode='extended',height=10)
    tree.heading('#0',text='Record');tree.heading('type',text='Type');tree.heading('kind',text='Kind')
    for i,key in enumerate(keys):
        e,row,_,_=candidates[key];tree.insert('','end',iid=str(i),text=names.get(key,row.edid),values=(row.typ,e['kind']))
    tree.pack(fill='both',expand=True,pady=8)
    prop=tk.StringVar();val=tk.StringVar();hint=tk.StringVar()
    combo=ttk.Combobox(f,textvariable=prop,state='readonly');combo.pack(fill='x',pady=3)
    entry=ttk.Entry(f,textvariable=val);entry.pack(fill='x',pady=3)
    ttk.Label(f,textvariable=hint,wraplength=650).pack(anchor='w',pady=3)
    options={}
    def selected():return [keys[int(i)] for i in tree.selection()]
    def update(*_):
        options.clear()
        for k,p in common_fields(candidates,selected()).items():options[f'{p.label} ({k})']=k
        combo.configure(values=list(options));prop.set(next(iter(options),''))
    def field_changed(*_):
        k=options.get(prop.get());ks=selected()
        if not k or not ks:hint.set('Select compatible records.');return
        p=candidates[ks[0]][2][k]
        vals={candidates[t][0]['changes'].get(k,candidates[t][3][k]) for t in ks}
        val.set(next(iter(vals)) if len(vals)==1 else '')
        detail=' | '.join(f'{n}: {label}' for n,label in p.choices) if p.kind=='enum' else '0 = Disabled, 1 = Enabled' if p.kind=='flag' else p.help
        hint.set(detail)
    tree.bind('<<TreeviewSelect>>',update);prop.trace_add('write',field_changed)
    def apply():
        from copy import deepcopy
        try:
            if studio.index is not source_index or studio.patch.data!=snapshot or studio.app.world.record_registry!=studio.registry_baseline:raise ValueError('Project changed. Reopen the bulk editor.')
            studio.properties.stash()
            if studio.properties.drafts:raise ValueError('Save or reset unsaved property drafts first.')
            result=bulk_patch(studio.index,studio.patch,selected(),options.get(prop.get()),val.get())
            if not messagebox.askyesno('Apply bulk edit',f'Apply this property to {len(selected())} records?',parent=d):return
            before=deepcopy(studio.patch.data)
            try:
                studio.patch.data=result.data;studio.changed(before)
            except Exception:
                studio.patch.data=before;raise
            studio.refresh_properties();d.destroy()
        except Exception as e:messagebox.showerror('Bulk edit',str(e),parent=d)
    studio.button(f,'Apply to selected records',apply).pack(anchor='e',pady=4)
    return d

def source_conflicts(index,patch):
    """Inspect provenance without changing any saved record."""
    from records import digest
    issues=[]
    for e in patch.data['edits']:
        if e['kind'] in ('global','new'):continue
        key=key_for_edit(e)
        row=__import__('ftt.records.record_defaults', fromlist=["*"]).edit_row(index,e)
        name=e.get('changes',{}).get('EDID') or (row.edid if row else None) or f"{e['source']}:{e['id']:08X}"
        if row is None:
            issues.append((key,name,'Source record is missing'));continue
        if e['kind']=='override' and index.winners.get(row.identity)!=row:issues.append((key,name,'Winning plugin changed'))
        if not index.editable(row,e['kind'] in ('duplicate','new')):issues.append((key,name,'Record is no longer editable'))
        try:
            if list(index.sources[row.source].context)!=e['context']:issues.append((key,name,'Source master table changed'))
            if digest(index.read(row))!=e['digest']:issues.append((key,name,'Source record data changed'))
        except Exception as exc:issues.append((key,name,'Cannot verify source: '+str(exc)))
    return issues

def open_conflicts(studio):
    from window_policy import EditorWindow
    from ftt.projects.project_records import compile_draft
    if not studio.index or studio.busy:return
    studio.reconcile_project()
    d=EditorWindow(studio);d.title('Project record dependencies and conflicts');d.geometry('760x470')
    f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
    ttk.Label(f,text='Checks saved source provenance and whether the project record registry compiles. This is not a full load-order conflict scan.',wraplength=690).pack(anchor='w')
    t=ttk.Treeview(f,columns=('issue',),show='tree headings');t.heading('#0',text='Record');t.heading('issue',text='Issue');t.column('#0',width=220);t.column('issue',width=430)
    t.pack(fill='both',expand=True,pady=6)
    result=tk.StringVar()
    ttk.Label(f,textvariable=result,wraplength=680).pack(anchor='w',pady=5)
    def refresh():
        t.delete(*t.get_children())
        if studio.busy or not studio.index:result.set('Wait for sources to load.');return
        studio.reconcile_project()
        issues=source_conflicts(studio.index,studio.patch)
        for key,name,msg in issues:t.insert('','end',text=name,values=(msg,))
        try:
            records,ctx=compile_draft(studio.patch,studio.index,studio.app.game_master)
            result.set(f'{len(issues)} source issue(s) • {len(records)} records compiled • Masters: '+(', '.join(ctx) or 'None'))
        except Exception as exc:result.set(f'{len(issues)} source issue(s) • Registry validation failed: '+str(exc))
    studio.button(f,'Refresh inspection',refresh).pack(anchor='e');refresh();return d
