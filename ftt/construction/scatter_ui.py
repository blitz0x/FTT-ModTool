"""Transactional visual prop palette for the exterior scatter brush."""
import tkinter as tk
from tkinter import ttk
from asset_browser import classify, helper
from asset_visuals import RowVisuals, SelectionVisual
from design_ui import ACC, MUTED, WARNING
from scatter import SCATTER_TYPES, ScatterSettings
from window_policy import EditorWindow, center_dialog

CATEGORIES=('Rocks & terrain','Trees & plants','Clutter & props','All props','Favorites')


def catalog_entries(master, category, query='', favorites=()):
    words=query.casefold().split()
    entries=[]
    for e in getattr(master,'entries',{}).values():
        if e.typ not in SCATTER_TYPES or not e.model or helper(e):continue
        if category=='Favorites' and e.id not in favorites:continue
        if category not in ('All props','Favorites') and classify(e)!=category:continue
        if all(w in f'{e.name} {e.edid} {e.model} {e.id:08X}'.casefold() for w in words):entries.append(e)
    return sorted(entries,key=lambda e:(e.name or e.edid).casefold())


class ScatterWindow(EditorWindow):
    def __init__(self, app):
        super().__init__(app);self.app=app;self.source=app.game_master;self.ids=list(dict.fromkeys(app.scatter_ids));self.title('Scatter Studio · Paint props');self.geometry('1120x720');self.minsize(860,620)
        self.category=tk.StringVar(self,value='Rocks & terrain');self.query=tk.StringVar(self);self.notice=tk.StringVar(self);self.count=tk.StringVar(self);self.palette_count=tk.StringVar(self);self.active_tree=None
        root=ttk.Frame(self,padding=14);root.pack(fill='both',expand=True)
        ttk.Label(root,text='Scatter Studio',style='Title.TLabel').pack(anchor='w')
        ttk.Label(root,text='Paint natural scenery in seconds. Choose a mixture of props, tune the brush, then drag across your landscape.',style='Hint.TLabel',wraplength=780).pack(anchor='w',pady=(2,10))
        footer=ttk.Frame(root);footer.pack(side='bottom',fill='x',pady=(10,0));ttk.Label(footer,textvariable=self.notice,foreground=WARNING,wraplength=520).pack(side='left',fill='x',expand=True)
        self.apply_button=ttk.Button(footer,text='Start painting',style='Accent.TButton',command=self.apply);self.apply_button.pack(side='right');ttk.Button(footer,text='Cancel',command=self.close).pack(side='right',padx=6)
        body=ttk.Panedwindow(root,orient='horizontal');body.pack(fill='both',expand=True)
        left=ttk.Frame(body,padding=(0,0,7,0));right=ttk.Frame(body,padding=(7,0,0,0));body.add(left,weight=3);body.add(right,weight=2)
        ttk.Label(left,text='1   Choose props',style='Section.TLabel').pack(anchor='w')
        filters=ttk.Frame(left);filters.pack(fill='x',pady=5)
        ttk.Combobox(filters,textvariable=self.category,values=CATEGORIES,state='readonly',width=18).pack(side='left',padx=(0,5));self.search=ttk.Entry(filters,textvariable=self.query);self.search.pack(side='left',fill='x',expand=True);ttk.Button(filters,text='Clear',command=lambda:self.query.set('')).pack(side='right',padx=(5,0))
        ttk.Label(left,textvariable=self.count,foreground=MUTED).pack(anchor='w')
        preview_panel=ttk.Frame(left);preview_panel.pack(side='bottom',fill='x')
        ttk.Label(preview_panel,text='Model preview · drag to orbit, wheel to zoom',style='Hint.TLabel').pack(anchor='w')
        self.visual=SelectionVisual(preview_panel,app,self.selected,height=112);self.visual.pack(fill='x')
        actions=ttk.Frame(left);actions.pack(side='bottom',fill='x',pady=5);ttk.Button(actions,text='Add selected →',style='Accent.TButton',command=self.add).pack(side='right');ttk.Label(actions,text='Double-click to add · Ctrl/Shift to select several',style='Hint.TLabel',wraplength=240).pack(side='left',fill='x',expand=True)
        self.catalog=self.tree(left);self.catalog.visuals=RowVisuals(self.catalog,app,self.entry)
        ttk.Label(right,text='2   Your scatter palette',style='Section.TLabel').pack(anchor='w');ttk.Label(right,textvariable=self.palette_count,style='Hint.TLabel').pack(anchor='w',pady=3)
        controls=ttk.Frame(right);controls.pack(side='bottom',fill='x')
        row=ttk.Frame(controls);row.pack(fill='x',pady=3);ttk.Button(row,text='Remove selected',command=self.remove).pack(side='left');ttk.Button(row,text='Clear palette',command=self.clear).pack(side='right')
        ttk.Separator(controls).pack(fill='x',pady=4);ttk.Label(controls,text='3   Configure the brush',style='Section.TLabel').pack(anchor='w')
        presets=ttk.Frame(controls);presets.pack(fill='x',pady=3)
        for name,values in [('Sparse',(12,3,512)),('Balanced',(8,6,256)),('Dense',(5,12,128))]:ttk.Button(presets,text=name,style='Compact.TButton',command=lambda v=values:self.preset(v)).pack(side='left',padx=(0,4),fill='x',expand=True)
        form=ttk.Frame(controls);form.pack(fill='x');form.columnconfigure(1,weight=1)
        cfg=app.scatter_settings;self.vars={k:tk.StringVar(self,value=str(v)) for k,v in [('radius',app.scatter_radius.get()),('power',app.scatter_power.get()),('spacing',cfg.spacing),('min_scale',cfg.min_scale),('max_scale',cfg.max_scale),('slope',cfg.slope),('seed',cfg.seed)]}
        for i,(key,label,lo,hi,step,tip) in enumerate([('radius','Brush radius',1,64,1,'Each step is 128 game units.'),('power','Props per dab',1,20,1,'Maximum number of placements attempted per brush dab.'),('spacing','Minimum gap',16,8192,32,'Minimum center-to-center distance in game units.'),('min_scale','Smallest size',.01,10,.1,'1.0 is the original asset size.'),('max_scale','Largest size',.01,10,.1,'Random size between the two limits.'),('slope','Max slope (°)',0,90,5,'Avoid placing props on steep terrain.'),('seed','Random seed',0,999999,1,'Change the repeatable distribution.')]):
            ttk.Label(form,text=label).grid(row=i,column=0,sticky='w',pady=1);field=ttk.Spinbox(form,textvariable=self.vars[key],from_=lo,to=hi,increment=step,width=11);field.grid(row=i,column=1,sticky='ew',padx=(6,0),pady=1);app.tooltips.attach(field,tip)
        self.yaw=tk.BooleanVar(self,value=cfg.random_yaw);self.protect=tk.BooleanVar(self,value=cfg.protect_arrival)
        ttk.Checkbutton(controls,text='Randomize facing',variable=self.yaw).pack(anchor='w',pady=(3,0));ttk.Checkbutton(controls,text='Keep world arrival clear',variable=self.protect).pack(anchor='w')
        self.summary=tk.StringVar(self);ttk.Label(controls,textvariable=self.summary,foreground=ACC,wraplength=330).pack(anchor='w',pady=(3,0))
        self.palette=self.tree(right,height=2);self.palette.visuals=RowVisuals(self.palette,app,self.entry)
        for v in (self.category,self.query):v.trace_add('write',self.refresh_catalog)
        for v in self.vars.values():v.trace_add('write',self.update_summary)
        for tree in (self.catalog,self.palette):tree.bind('<<TreeviewSelect>>',lambda e:self.select_tree(e.widget))
        self.catalog.bind('<Double-Button-1>',lambda e:self.add() if self.catalog.identify_row(e.y) else None);self.catalog.bind('<Return>',lambda e:self.add());self.palette.bind('<Delete>',lambda e:self.remove())
        self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Escape>',lambda e:self.close());self.refresh_catalog();self.refresh_palette();self.update_summary();center_dialog(self,app);self.grab_set();self.search.focus_set()
    def tree(self,parent,height=5):
        row=ttk.Frame(parent);row.pack(fill='both',expand=True);t=ttk.Treeview(row,show='tree',selectmode='extended',height=height);t.column('#0',width=240,minwidth=100);v=ttk.Scrollbar(row,command=t.yview);h=ttk.Scrollbar(row,orient='horizontal',command=t.xview);t.configure(yscrollcommand=v.set,xscrollcommand=h.set);h.pack(side='bottom',fill='x');v.pack(side='right',fill='y');t.pack(fill='both',expand=True);return t
    def entry(self,iid):return getattr(self.source,'entries',{}).get(int(iid))
    def select_tree(self,tree):
        if tree.selection():self.active_tree=tree
    def selected(self):
        s=self.active_tree.selection() if self.active_tree is not None else ();return self.entry(s[0]) if s else None
    def refresh_catalog(self,*_):
        rows=catalog_entries(self.source,self.category.get(),self.query.get(),self.app.favorites);self.catalog.delete(*self.catalog.get_children());self.count.set(f'{len(rows):,} matching props' if self.source else 'Load game data to browse props.')
        for e in rows:self.catalog.insert('','end',iid=str(e.id),text=(e.name or e.edid)+('  ✓' if e.id in self.ids else ''))
    def refresh_palette(self):
        self.palette.delete(*self.palette.get_children());valid=0
        for i in self.ids:
            e=self.entry(str(i));valid+=bool(e and e.typ in SCATTER_TYPES);self.palette.insert('','end',iid=str(i),text=(e.name or e.edid) if e else f'{i:08X} · unavailable')
        for iid in self.catalog.get_children():
            e=self.entry(iid);self.catalog.item(iid,text=(e.name or e.edid)+('  ✓' if e.id in self.ids else ''))
        self.palette_count.set(f'{valid} usable props · equal chance per prop');self.apply_button.state(['!disabled'] if valid else ['disabled']);self.notice.set('Click or drag on the landscape. Undo removes a complete stroke.' if valid else 'Add at least one prop to start painting.')
    def add(self):
        for iid in self.catalog.selection():
            i=int(iid)
            if i not in self.ids:self.ids.append(i)
        self.refresh_palette()
    def remove(self):
        selected={int(i) for i in self.palette.selection()};self.ids=[i for i in self.ids if i not in selected];self.refresh_palette()
    def clear(self):self.ids=[];self.refresh_palette()
    def preset(self,values):
        for key,value in zip(('radius','power','spacing'),values):self.vars[key].set(str(value))
    def update_summary(self,*_):
        try:self.summary.set(f'Radius: {int(self.vars["radius"].get())*128:,} units · up to {int(self.vars["power"].get())} props per dab')
        except ValueError:self.summary.set('Enter whole numbers for radius and props per dab.')
    def close(self):
        self.grab_release();self.destroy()
    def apply(self):
        try:
            if self.source is not self.app.game_master:raise ValueError('Game assets changed. Reopen Scatter Studio.')
            if not any((e:=self.entry(str(i))) and e.typ in SCATTER_TYPES for i in self.ids):raise ValueError('Choose at least one available prop.')
            radius=int(self.vars['radius'].get());power=int(self.vars['power'].get())
            if not 1<=radius<=64 or not 1<=power<=20:raise ValueError('Brush radius must be 1–64 and props per dab 1–20.')
            cfg=ScatterSettings(**{k:int(self.vars[k].get()) if k=='seed' else float(self.vars[k].get()) for k in ('spacing','min_scale','max_scale','slope','seed')},random_yaw=self.yaw.get(),protect_arrival=self.protect.get());cfg.validate()
        except (ValueError,TypeError) as exc:self.notice.set(str(exc));return
        a=self.app;a.scatter_ids=list(self.ids);a.scatter_settings=cfg;a.scatter_radius.set(radius);a.scatter_power.set(power);a.save_scatter_prefs();a.tool.set('Scatter');self.close();a.canvas.focus_set();a.status.set('Scatter brush active · click or drag to paint · Scatter (0) to edit brush · Undo removes a stroke')


def open_scatter(app):
    d=getattr(app,'scatter_window',None)
    if d and d.winfo_exists():d.lift();return d
    if getattr(app,'stroke',False):return None
    app.scatter_window=ScatterWindow(app);return app.scatter_window
