"""Browse and include original areas, and edit their supported project changes."""
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow
from original_locations import catalog,modified,checked,landmarks,search_text,browse_status,has_changes,scenery_ready_hint
from mojave_map_ui import MojaveMapPanel
from narrative import state

class OriginalLocationBrowser(EditorWindow):
    def __init__(self,app,cell=None,npc=None,area=None):
        super().__init__(app);self.app=app;self.title('Original-game locations');self.geometry('1180x740');self.minsize(900,600);self.cat=catalog(app.game_master);self.world=app.world;self.places=landmarks(app.game_master);self.map_cell=None;self.map_selecting=False
        outer=ttk.Frame(self,padding=12);outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='Original-game locations',style='Title.TLabel').pack(anchor='w');ttk.Label(outer,text='Find a place by name, or choose a cell on the Mojave map. Add a location to keep it on Home; browsing alone does not change your project.',style='Hint.TLabel',wraplength=730).pack(anchor='w',pady=(0,8))
        self.search=tk.StringVar(self);self.filter=tk.StringVar(self,value='Places & interiors');bar=ttk.Frame(outer);bar.pack(fill='x');ttk.Label(bar,text='Find location').pack(side='left');self.search_entry=ttk.Entry(bar,textvariable=self.search);self.search_entry.pack(side='left',fill='x',expand=True,padx=6);c=ttk.Combobox(bar,textvariable=self.filter,values=('Places & interiors','Project locations','Modified only','Interiors','Named exterior places','All exterior cells','All locations'),state='readonly',width=23);c.pack(side='right');c.bind('<MouseWheel>',lambda e:'break');self.ready_only=tk.BooleanVar(self,value=False);ttk.Checkbutton(bar,text='NPC-ready only',variable=self.ready_only,command=self.refresh).pack(side='right',padx=5);ttk.Button(bar,text='Clear',command=lambda:self.search.set('')).pack(side='right',padx=5)
        self.count=tk.StringVar(self);ttk.Label(outer,textvariable=self.count,style='Hint.TLabel').pack(anchor='w',pady=(5,0))
        panes=ttk.Panedwindow(outer,orient='horizontal');panes.pack(fill='both',expand=True,pady=6);listbox=ttk.Frame(panes);panes.add(listbox,weight=5);mapbox=ttk.Frame(panes,padding=(8,0,0,0));panes.add(mapbox,weight=4);ttk.Label(mapbox,text='Mojave map',style='Section.TLabel').pack(anchor='w',pady=(0,3));self.map=MojaveMapPanel(mapbox,app.game_master,self.choose_map);self.map.pack(fill='both',expand=True);app.tooltips.attach(self.map.canvas,'Click a place or cell. Scroll to zoom; middle/right drag to pan. Arrow keys select adjacent cells.');self.tree=ttk.Treeview(listbox,columns=('kind','status'),show='tree headings',height=10,selectmode='browse');self.tree.heading('#0',text='Location');self.tree.heading('kind',text='Type');self.tree.heading('status',text='Project / editing status');self.tree.column('#0',width=250,minwidth=100);self.tree.column('kind',width=72,stretch=False);self.tree.column('status',width=150,minwidth=100,stretch=False);scroll=ttk.Scrollbar(listbox,command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True);self.tree.bind('<<TreeviewSelect>>',lambda e:self.details());self.tree.bind('<Return>',lambda e:self.open_world());self.tree.bind('<Double-Button-1>',lambda e:self.open_world() if self.tree.identify_row(e.y) else None)
        self.info=tk.StringVar(self);ttk.Label(outer,textvariable=self.info,style='Hint.TLabel',wraplength=720).pack(anchor='w')
        self.changes=ttk.Treeview(outer,columns=('kind',),show='tree headings',height=3,selectmode='browse');self.changes.heading('#0',text='Saved change');self.changes.heading('kind',text='Type');self.changes.pack(fill='x',pady=6);self.changes.bind('<Double-Button-1>',lambda e:self.open_change());self.changes.bind('<Return>',lambda e:self.open_change())
        from scene_toolbar import FlowBar
        flow=FlowBar(outer);flow.pack(side='bottom',fill='x',before=panes);buttons=flow.group();self.add_btn=ttk.Button(buttons,text='+ Add to project',style='Accent.TButton',command=self.toggle_include);self.add_btn.pack(side='left',padx=(0,6));app.tooltips.attach(self.add_btn,'Keep this original location in your project even before editing. Removing it from the list does not delete saved edits.');self.preview_btn=ttk.Button(buttons,text='Preview in 3D',command=self.preview);self.preview_btn.pack(side='left',padx=(0,6));self.open_location=ttk.Button(buttons,text='Open in World Builder',command=self.open_world,style='Accent.TButton');self.open_location.pack(side='left',padx=4);buttons=flow.group();self.new=ttk.Button(buttons,text='+ New NPC here',command=self.new_npc);self.new.pack(side='left');self.move=ttk.Button(buttons,text='Assign project NPC…',command=self.assign);self.move.pack(side='left',padx=5);self.open_btn=ttk.Button(buttons,text='Open saved change',command=self.open_change);self.open_btn.pack(side='left',padx=5);self.changes.bind('<<TreeviewSelect>>',lambda e:self.change_actions());ttk.Button(buttons,text='Close',command=self.destroy).pack(side='left',padx=4)
        self.search.trace_add('write',lambda *_:self.query_changed());self.filter.trace_add('write',lambda *_:self.query_changed());self.bind('<FocusIn>',lambda e:self.refresh() if e.widget is self else None,add='+');self.refresh(cell,area);self.search_entry.focus_set()
        if npc and self.changes.exists('npc:'+npc):self.changes.selection_set('npc:'+npc)
    def selected(self):
        s=self.tree.selection();return int(s[0]) if s and s[0].isdigit() else None
    def query_changed(self):
        if not self.map_selecting:self.map_cell=None;self.refresh()
    def choose_map(self,xy):
        r=self.app.game_master.mojave_cells.get(xy)
        if r is None:return
        self.map_selecting=True
        try:
            self.map_cell=r.id
            if not self.tree.exists(str(r.id)):
                self.search.set('');self.filter.set('Places & interiors');self.ready_only.set(False);self.refresh(r.id)
            else:self.tree.selection_set(str(r.id));self.tree.focus(str(r.id));self.tree.see(str(r.id));self.details()
        finally:self.map_selecting=False
    def refresh(self,cell=None,area=None):
        if self.app.world is not self.world:self.destroy();return
        selected=cell if cell is not None else self.selected();self.rows=modified(self.world,self.app.game_master);self.by_cell={v['cell']:v for v in self.rows.values() if v['cell'] is not None};q=self.search.get().casefold().split();f=self.filter.get();m=self.app.game_master
        if area and selected is None:selected=self.rows.get(area,{}).get('cell')
        if cell is not None or area:self.map_cell=selected
        result=[]
        for cid,v in self.cat.items():
            name,kind,xy,r=v;d=self.by_cell.get(cid);named=xy in self.places
            if f=='Project locations' and not d or f=='Modified only' and not has_changes(d or {}) or f=='Interiors' and kind!='Interior' or f=='Named exterior places' and not named or f in ('Exteriors','All exterior cells') and kind!='Exterior':continue
            if f=='Places & interiors' and xy is not None and not named and not d and cid!=self.map_cell:continue
            status=browse_status(m,cid,v)
            if self.ready_only.get() and status!='NPC placement ready':continue
            if status=='Preview only' and scenery_ready_hint(m,cid,v):status='Object editing ready'
            if not all(word in search_text(m,cid,v) for word in q):continue
            result.append((cid,name,kind,xy,d,status))
        result.sort(key=lambda v:(not bool(v[4]),0 if v[2]=='Exterior' and v[3] in self.places else 1 if v[2]=='Interior' else 2,v[1].casefold() if v[3] in self.places or v[3] is None else '',v[3] or (0,0),v[0]))
        self.tree.tag_configure('edited',foreground='#93c7a5');self.tree.tag_configure('blocked',foreground='#a5aeb8')
        desired={}
        for cid,name,kind,xy,d,status in result:
            if d:status=(f"{len(d['gates'])} links · {len(d['npcs'])} NPCs"+(f" · {d.get('objects',0)} objects" if d.get('objects') else '')+(f" · {d['moves']} edited" if d['moves'] else '') if has_changes(d) else 'In project · no edits')+(' · '+status if status!='NPC placement ready' else '')
            desired[str(cid)]=(name,(kind,status),('edited',) if d else ('blocked',) if status=='Preview only' else ())
        previous=getattr(self,'_rendered_rows',{})
        removed=previous.keys()-desired.keys()
        if removed:self.tree.delete(*removed)
        for iid,(name,values,tags) in desired.items():
            if iid not in previous:self.tree.insert('','end',iid=iid,text=name,values=values,tags=tags)
            elif previous[iid]!=(name,values,tags):self.tree.item(iid,text=name,values=values,tags=tags)
        if tuple(previous)!=tuple(desired):
            # Reorder only items that are out of position (usually one changed row).
            order=list(self.tree.get_children())
            if order!=list(desired):
                # A long search/filter change is better served by one Tcl command.
                self.tree.set_children('',*desired)
        self._rendered_rows=desired
        self.count.set(f'{len(result):,} locations shown · {sum(len(v) for v in self.places.values()):,} map landmarks · {len(self.by_cell):,} project areas' if result else 'No matching locations. Clear search, change the filter, or choose a cell on the map.')
        if selected is not None and self.tree.exists(str(selected)) and self.selected()!=selected:self.tree.selection_set(str(selected));self.tree.focus(str(selected));self.tree.see(str(selected))
        changed={self.cat[cid][2] for cid,row in self.by_cell.items() if cid in self.cat and self.cat[cid][2] is not None and has_changes(row)}
        included={self.cat[cid][2] for cid,row in self.by_cell.items() if cid in self.cat and self.cat[cid][2] is not None and row.get('included')}
        redraw=changed!=self.map.changed or included!=self.map.included
        self.map.changed=changed;self.map.included=included;old_selection=self.map.selected;self.details()
        if redraw and old_selection==self.map.selected:self.map.draw()
    def toggle_include(self):
        cid=self.selected();a=self.app
        if cid is None or a.world is not self.world:return
        removing=str(cid) in self.world.original_areas
        if a.set_original_area_included(cid,not removing):self.refresh(cid)
    def open_world(self):
        cid=self.selected();a=self.app
        if cid is None:return
        if cid not in self.by_cell:a.set_original_area_included(cid,True)
        if a.locations.open((-1,cid)):self.destroy();a.lift()
    def change_actions(self):self.open_btn.state(['!disabled'] if self.changes.selection() else ['disabled'])
    def details(self):
        cid=self.selected();old=self.changes.selection();self.changes.delete(*self.changes.get_children());ready=False
        if cid is not None:
            xy=self.cat[cid][2]
            if xy is not None and self.map.selected!=xy:self.map.select(xy,focus=not self.map_selecting)
            elif xy is None and self.map.selected is not None:self.map.select(None)
            d=self.by_cell.get(cid,{})
            for slot,g in d.get('gates',[]):self.changes.insert('','end',iid=f'gate:{slot}:{g}',text=f'World entrance · project exterior {slot}',values=('Connection',))
            for k in d.get('npcs',[]):self.changes.insert('','end',iid='npc:'+k,text=state(self.world)['npcs'][k]['name'],values=('NPC',))
            if d.get('objects') or d.get('scenery_overrides'):self.changes.insert('','end',iid='scenery:'+str(cid),text=f"{d.get('objects',0)} added · {d.get('scenery_overrides',0)} modified",values=('Scenery',))
            from original_scenery import sources
            try:sources(self.app.game_master,cid);hint='Open in World Builder to place and edit objects. '
            except ValueError as exc:hint='Scenery preview only: '+str(exc)+' '
            try:checked(self.app.game_master,cid);ready=True;hint+='NPC placement ready.'
            except ValueError as exc:hint+='NPC placement restricted: '+str(exc)
            self.info.set(self.cat[cid][0]+' — '+('In project. ' if d else '')+hint)
        else:
            self.info.set('Select a named location or use the map. Choose All exterior cells for raw coordinates.')
            if self.map.selected is not None:self.map.select(None)
        self.new.state(['!disabled'] if ready else ['disabled']);self.move.state(['!disabled'] if ready and any(d['clone'] for d in state(self.world)['npcs'].values()) else ['disabled'])
        if old and self.changes.exists(old[0]):self.changes.selection_set(old[0])
        protected=cid is not None and (self.by_cell.get(cid,{}).get('objects') or self.by_cell.get(cid,{}).get('scenery_overrides'));self.add_btn.configure(text='Has saved scenery' if protected else 'Remove from project list' if cid is not None and str(cid) in self.world.original_areas else '+ Add to project');self.add_btn.state(['!disabled'] if cid is not None and not protected else ['disabled']);self.change_actions();self.preview_btn.state(['!disabled'] if cid is not None else ['disabled']);self.open_location.configure(text='Open in World Builder' if cid in self.by_cell else 'Add & open in World Builder');self.open_location.state(['!disabled'] if cid is not None else ['disabled'])
    def preview(self):
        from types import SimpleNamespace
        from vanilla_interior_ui import VanillaInteriorPicker
        from multiworld import worlds
        from world_gates import gates
        cid=self.selected()
        if cid is None:return
        v=self.cat[cid];moves={}
        for w in worlds(self.world).values():
            for _,q,_ in gates(w):
                if q.get('kind')!='mojave' and q['cell']==cid:moves.update(q.get('moves',{}))
        values={k:tk.StringVar(self,value='160' if k=='distance' else '0') for k in ('x','y','z','angle','distance','turn')}
        route=SimpleNamespace(manager=self,app=self.app,npc_mode=True,preview_mode=True,npc_name='',values=values,labels={'cell':tk.StringVar(self,value=v[0])},moves=moves,manual_landing=None)
        try:return VanillaInteriorPicker(route,cid,None,mojave=v[2])
        except (ValueError,OSError,TypeError) as exc:self.app.error(exc)
    def edit_npc(self,key=None,assign=False):
        cid=self.selected();a=self.app
        if cid is None or not a.select_workflow('NPCs & Quests'):return
        from narrative_ui import EditDialog
        self.destroy();dlg=EditDialog(a.workflows.narrative_panel,'npcs',key,location=(-1,cid) if assign or key is None else None)
        if assign or key is not None:dlg.npc_tabs.select(2)
    def new_npc(self):self.edit_npc()
    def assign(self):
        d=EditorWindow(self);d.title('Assign project NPC');p=ttk.Frame(d,padding=12);p.pack(fill='both',expand=True);items={f"{v['name']} [{v['edid']}]":k for k,v in state(self.world)['npcs'].items() if v['clone']};c=ttk.Combobox(p,state='readonly',values=list(items),width=42);c.pack(fill='x');c.current(0)
        def use():
            k=items[c.get()];d.destroy();self.edit_npc(k,True)
        ttk.Button(p,text='Continue to placement',command=use).pack(anchor='e',pady=8)
    def open_change(self):
        s=self.changes.selection()
        if not s:return
        key=s[0]
        if key.startswith('npc:'):return self.edit_npc(key[4:])
        if key.startswith('scenery:'):return self.open_world()
        a=self.app;e=a.workflows.explorer('Connections')
        if e and e.link_tree.exists(key):e.link_tree.selection_set(key);self.destroy();return e.edit_link()
