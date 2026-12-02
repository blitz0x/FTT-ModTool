"""Choose actual doors on either side, and inspect the project location graph."""
from window_policy import EditorWindow
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from collections import defaultdict
from ftt.travel.door_network import EXTERIOR,VANILLA,resolve,name,door_name,rows,pairs,connect,disconnect,graph,is_door,arrival
from design_ui import BG,FG,ACC,ScrollPanel
from asset_visuals import RowVisuals,entry_for
from ftt.projects.project_landing_ui import InlineArrivalPane
from ftt.travel.travel_endpoints import special,endpoints,project_endpoint,home_name,save_special
from copy import deepcopy

class DoorNetwork(ttk.Frame):
    def __init__(self,app,source=None,parent=None):
        super().__init__(app.workflows.travel_panel);self.app=app;self.owner=app
        self.keys=[source,None];self.loading=False;self.status=tk.StringVar(self);self.label=tk.StringVar(self);self.distance=tk.StringVar(self,value='160');self.reverse=[tk.BooleanVar(self),tk.BooleanVar(self)];self.turn=[tk.BooleanVar(self),tk.BooleanVar(self)];self.previews=[];self.arrival_editors=[];self.special_context=None;self.manual=[None,None];self.auto_controls=[];self.details=[];self.endpoint_titles=[];self.endpoint_buttons=[];self.endpoint_labels=[];self.compact_travel=False
        head=ttk.Frame(self,padding=(10,3));head.pack(fill='x');scope=ttk.Frame(head);scope.pack(fill='x');ttk.Label(scope,text='Travel details',style='Title.TLabel').pack(side='left');self.world_slots={('Independent interiors' if v.draft_anchor else f'{v.name} · #{slot+1}'):slot for slot,v in sorted(__import__('multiworld').worlds(app.world).items())};self.scope=tk.StringVar(self,value=next(k for k,v in self.world_slots.items() if v==app.world.world_slot));ttk.Label(scope,text='Location group:').pack(side='left',padx=(16,4));picker=ttk.Combobox(scope,textvariable=self.scope,values=list(self.world_slots),state='readonly',width=24);picker.pack(side='left',fill='x',expand=True);picker.bind('<MouseWheel>',lambda e:'break');picker.bind('<<ComboboxSelected>>',lambda e:self.change_world());self.tab_hint=tk.StringVar(self,value='Manage where your doors take the player.');ttk.Button(scope,text='Map markers…',command=self.open_map_markers).pack(side='right',padx=(6,0))
        self.tabs=ttk.Notebook(self);self.tabs.pack(fill='both',expand=True,padx=10,pady=4);editor=ttk.Frame(self.tabs,padding=8);map_tab=ttk.Frame(self.tabs,padding=8);self.tabs.add(editor,text='Connections');self.tabs.add(map_tab,text='Location map');self.generated_tab=ttk.Frame(self.tabs);self.vanilla_tab=ttk.Frame(self.tabs);self.tabs.add(self.generated_tab,text='Create exterior door');self.tabs.add(self.vanilla_tab,text='World entry & exit');self.generated=None;self.vanilla=None;self.tabs.bind('<<NotebookTabChanged>>',self.tab_changed)
        body=ttk.Frame(editor);body.pack(fill='both',expand=True);self.body=body;body.columnconfigure(0,weight=1,uniform='travel');body.columnconfigure(1,weight=3,uniform='travel');body.rowconfigure(0,weight=1)
        left=ttk.Frame(body,padding=(0,0,8,0));left.grid(row=0,column=0,sticky='nsew');ttk.Label(left,text='Doors & connections in this group',style='Section.TLabel').pack(anchor='w');self.summary=tk.StringVar(self);ttk.Label(left,textvariable=self.summary,style='Hint.TLabel').pack(anchor='w',pady=(2,6))
        self.query=tk.StringVar(self);ttk.Label(left,text='Search locations or doors',style='Hint.TLabel').pack(anchor='w');ttk.Entry(left,textvariable=self.query).pack(fill='x',pady=(0,4));self.filter=tk.StringVar(self,value='All');ttk.Combobox(left,textvariable=self.filter,state='readonly',values=('All','Connected','Unconnected')).pack(fill='x',pady=(0,6))
        self.new_btn=ttk.Button(left,text='New connection…',command=lambda:self.open_cross_exteriors(new=True),style='Accent.TButton');self.new_btn.pack(side='bottom',fill='x',pady=(6,0));
        ttk.Button(left,text='Connect anywhere…',command=self.open_cross_exteriors).pack(side='bottom',fill='x',pady=(4,0))
        listing=ttk.Frame(left);listing.pack(fill='both',expand=True);self.overview=ttk.Treeview(listing,show='tree headings',columns=('status',),selectmode='browse');self.overview.heading('#0',text='Connection / door');self.overview.heading('status',text='Status');self.overview.column('#0',width=200,minwidth=130);self.overview.column('status',width=82,minwidth=75,stretch=False);scroll=ttk.Scrollbar(listing,command=self.overview.yview);self.overview.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.overview.pack(fill='both',expand=True);self.overview.tag_configure('linked',foreground='#92d9ad');self.overview.tag_configure('free',foreground='#e4c18a');self.overview.visuals=RowVisuals(self.overview,app,self.overview_asset)
        self.overview.bind('<<TreeviewSelect>>',self.choose_overview);self.query.trace_add('write',lambda *_:self.refresh_overview());self.filter.trace_add('write',lambda *_:self.refresh_overview())
        right=ttk.Frame(body,padding=(8,0,0,0));right.grid(row=0,column=1,sticky='nsew');self.heading=tk.StringVar(self);self.explanation=tk.StringVar(self);self.heading_label=ttk.Label(right,textvariable=self.heading,style='Section.TLabel',wraplength=490);self.heading_label.pack(anchor='w');hint=self.hint=ttk.Label(right,textvariable=self.explanation,style='Hint.TLabel',wraplength=800);hint.pack(anchor='w',fill='x',pady=(0,3));hint.bind('<Configure>',lambda e:hint.configure(wraplength=max(200,e.width-4)))
        actions=ttk.Frame(right);actions.pack(side='bottom',fill='x',pady=(5,0));self.link_btn=ttk.Button(actions,text='Connect doors',style='Accent.TButton',command=self.save_pair);self.link_btn.pack(side='left');self.advanced_btn=ttk.Button(actions,text='More settings…',command=self.toggle_advanced);self.advanced_btn.pack(side='left',padx=5);self.unlink_btn=ttk.Button(actions,text='Disconnect',command=lambda:self.unlink(0));self.unlink_btn.pack(side='right');self.actions=actions
        legend=self.legend=ttk.Label(right,text='Green = landing · Right drag orbit · Middle drag pan · Wheel zoom',style='Hint.TLabel',wraplength=470);legend.pack(side='bottom',fill='x');legend.bind('<Configure>',lambda e:legend.configure(wraplength=max(200,e.width-4)))
        self.card_panel=ttk.Frame(right);self.card_panel.pack(fill='both',expand=True);cards=self.card_panel;cards.columnconfigure(0,weight=1,uniform='ends');cards.columnconfigure(1,weight=1,uniform='ends');cards.rowconfigure(0,weight=1)
        for i in range(2):
            f=ttk.Frame(cards,padding=5,relief='solid',borderwidth=1);f.grid(row=0,column=i,sticky='nsew',padx=(0,4) if i==0 else (0,0));f.columnconfigure(0,weight=1);f.columnconfigure(1,weight=1);f.rowconfigure(1,weight=1)
            title=tk.StringVar(self);self.endpoint_titles.append(title);tl=ttk.Label(f,textvariable=title,style='Section.TLabel');tl.grid(row=0,column=0,columnspan=2,sticky='ew');tl.bind('<Configure>',lambda e,w=tl:w.configure(wraplength=max(150,e.width-4)) if int(w.cget('wraplength') or 0)!=max(150,e.width-4) else None)
            detail=tk.StringVar(self);self.details.append(detail);detail_label=ttk.Label(f,textvariable=detail,style='Hint.TLabel');detail_label.grid(row=1,column=0,columnspan=2,sticky='ew',pady=(2,3));self.endpoint_labels.append(detail_label)
            f.rowconfigure(1,weight=0);f.rowconfigure(2,weight=1)
            controls=InlineArrivalPane(f,app,lambda p,j=i:self.set_landing(j,p));controls.grid(row=2,column=0,columnspan=2,sticky='nsew');self.arrival_editors.append(controls);self.previews.append(controls)
            from scene_toolbar import FlowBar
            btn=FlowBar(f);btn.grid(row=3,column=0,columnspan=2,sticky='ew',pady=(4,0));pick=ttk.Button(btn.group(),text='Choose door…',command=lambda j=i:self.choose_project_door(j),style='Compact.TButton');pick.pack();view=ttk.Button(btn.group(),text='Show in editor',command=lambda j=i:self.show_door(j),style='Compact.TButton');view.pack();edit=ttk.Button(btn.group(),text='Focus arrival',command=lambda j=i:self.edit_landing(j),style='Compact.TButton');edit.pack();self.endpoint_buttons.append((pick,view,edit))
        ttk.Label(map_tab,text='Travel chains · distance from the exterior',style='Section.TLabel').pack(anchor='w');self.map_summary=tk.StringVar(self);ttk.Label(map_tab,textvariable=self.map_summary,style='Hint.TLabel',wraplength=800).pack(anchor='w',pady=4)
        frame=ttk.Frame(map_tab);frame.pack(fill='both',expand=True);self.map=tk.Canvas(frame,bg='#151b22',highlightthickness=0);xs=ttk.Scrollbar(frame,orient='horizontal',command=self.map.xview);ys=ttk.Scrollbar(frame,command=self.map.yview);self.map.configure(xscrollcommand=xs.set,yscrollcommand=ys.set);xs.pack(side='bottom',fill='x');ys.pack(side='right',fill='y');self.map.pack(fill='both',expand=True);self.map.bind('<MouseWheel>',lambda e:self.map.yview_scroll(-1 if e.delta>0 else 1,'units'));self.map.bind('<Button-2>',lambda e:self.map.scan_mark(e.x,e.y));self.map.bind('<B2-Motion>',lambda e:self.map.scan_dragto(e.x,e.y,gain=1));self.map.bind('<Configure>',lambda e:self.draw_graph());ttk.Label(map_tab,text='Click a location to browse its doors. Green = reachable from project or original exterior; amber = disconnected. Lines are two-way links.',style='Hint.TLabel',wraplength=800).pack(anchor='w',pady=3)
        footer=ttk.Frame(self,padding=8);footer.pack(side='bottom',fill='x',before=self.tabs);self.close_btn=ttk.Button(footer,text='Back to connections',command=self.close);self.close_btn.pack(side='right',padx=2);ttk.Button(footer,text='Redo',command=lambda:self.history(True)).pack(side='right',padx=2);ttk.Button(footer,text='Undo',command=lambda:self.history(False)).pack(side='right',padx=2);self.footer_status=ttk.Label(footer,textvariable=self.status,foreground=ACC,wraplength=540);self.footer_status.pack(side='left',fill='x',expand=True)
        for v in (self.label,self.distance,*self.reverse,*self.turn):v.trace_add('write',self.settings_changed)
        if source is None:
            links=app.world.door_links
            if len(links)==1:self.keys[0]=tuple(links[0]['a'])
            elif not links:
                available=rows(app.world,app.game_master)
                preferred=getattr(parent,'cell_slot',None)
                if preferred is not None:available.sort(key=lambda r:r[0][0]!=preferred)
                if len(available)==2 or preferred is not None and available:self.keys[0]=available[0][0]
        self.bind('<Configure>',self.resize_travel,add='+')
        self.load_existing();self.saved_pair_settings=self.pair_settings();self.remember_pair_context()
        self.refresh();self.status.set('Edit either arrival to change where the player lands.' if self.keys[1] or self.special_context else 'Select a connection or an unconnected door.')
        if self.keys[0] and (resolve(app.world,self.keys[0]) or {}).get('link'):self.show_generated(*self.keys[0])
        from window_policy import refresh_on_focus
        refresh_on_focus(self,app,self.reconcile_workspace)
    def resize_travel(self,event):
        if event.widget is not self:return
        compact=event.height<650
        if compact==self.compact_travel:return
        self.compact_travel=compact
        if compact:
            for widget in (self.heading_label,self.hint,self.legend):widget.pack_forget()
            for widget in self.endpoint_labels:widget.grid_remove()
        else:
            self.heading_label.pack(anchor='w',before=self.actions)
            self.hint.pack(anchor='w',fill='x',pady=(0,3),before=self.actions)
            self.legend.pack(side='bottom',fill='x',before=self.card_panel)
            for widget in self.endpoint_labels:widget.grid()
    def reconcile_workspace(self):
        # Preserve a pending pair draft while other tools edit the project.
        if not self.pair_dirty():
            self.keys[1]=None;self.reset_pair_settings()
        self.refresh()
        if self.generated and not self.generated.drafts:self.generated.refresh_locations()
        if self.vanilla and not self.vanilla.dirty():self.vanilla.load()
    def toggle_advanced(self):
        if getattr(self,'advanced_dialog',None) and self.advanced_dialog.winfo_exists():self.advanced_dialog.lift();return
        d=EditorWindow(self);self.advanced_dialog=d;d.title('Connection settings');d.configure(bg=BG);f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Optional connection name').pack(anchor='w');ttk.Entry(f,textvariable=self.label,width=38).pack(fill='x',pady=(0,8));ttk.Label(f,text='Automatic landing distance (game units)').pack(anchor='w');ttk.Entry(f,textvariable=self.distance).pack(fill='x',pady=(0,8));self.auto_controls=[]
        for i,k in enumerate(self.keys):
            ttk.Label(f,text='Arrival in '+(name(self.app.world,k[0]) if k else 'unselected location'),style='Section.TLabel').pack(anchor='w',pady=(4,0));r=ttk.Checkbutton(f,text='Land on other side of door',variable=self.reverse[i]);r.pack(anchor='w');t=ttk.Checkbutton(f,text='Turn player 180°',variable=self.turn[i]);t.pack(anchor='w');self.auto_controls.append((r,t))
        def close():
            self.auto_controls=[];d.destroy()
        ttk.Label(f,text='Manual arrival positions ignore automatic offsets.\nSave the connection to apply changes.',style='Hint.TLabel').pack(anchor='w',pady=8);ttk.Button(f,text='Done',command=close).pack(anchor='e');d.protocol('WM_DELETE_WINDOW',close);d.bind('<Escape>',lambda e:close());d.grab_set();self.update_previews()
    @staticmethod
    def iid(k):return f'{k[0]}:{k[1]}'
    def overview_asset(self,iid):
        if iid in getattr(self,'overview_gates',{}):
            from world_gates import get
            q,_=get(self.app.world,self.overview_gates[iid]);return entry_for(self.app,q['door']) if q else None
        k=self.overview_keys.get(iid);o=resolve(self.app.world,k) if k else None
        return entry_for(self.app,o['base']) if o else None
    def load_existing(self):
        p=pairs(self.app.world);a=self.keys[0];self.manual=[None,None];self.special_context=deepcopy(special(self.app.world,a))
        if self.special_context:
            es=endpoints(self.app.world,self.app.game_master,a,self.special_context);l=self.special_context[1] if self.special_context[0]=='home' else self.special_context[2]
            self.manual=[deepcopy(l.get(e['field'])) if e else None for e in es];return
        if a in p:
            b,l=p[a];self.keys[1]=b;self.label.set(l.get('label',''));self.distance.set(str(l['distance']));flip=tuple(l['a'])!=a;self.reverse[0].set(l.get('reverse_b' if flip else 'reverse_a',False));self.reverse[1].set(l.get('reverse_a' if flip else 'reverse_b',False));self.turn[0].set(bool(l.get('turn_b' if flip else 'turn_a',0)));self.turn[1].set(bool(l.get('turn_a' if flip else 'turn_b',0)));self.manual=[l.get('landing_b' if flip else 'landing_a'),l.get('landing_a' if flip else 'landing_b')]
    def settings_changed(self,*_):
        self.update_previews()
        if self.pair_dirty():
            self.status.set('Unsaved changes — save to apply.')
            if self.special_context or (all(self.keys) and self.keys[0][0]!=self.keys[1][0]):self.link_btn.state(['!disabled'])
        elif hasattr(self,'saved_pair_settings') and (self.keys[1] or self.special_context):
            self.status.set('Connection saved.');self.link_btn.state(['disabled'])
    def pair_settings(self):
        return (tuple(self.keys),self.label.get(),self.distance.get(),*(v.get() for v in (*self.reverse,*self.turn)),*(tuple(sorted(v.items())) if v else None for v in self.manual))
    def pair_dirty(self):
        return hasattr(self,'saved_pair_settings') and self.pair_settings()!=self.saved_pair_settings
    def confirm_pair_discard(self):
        return not self.pair_dirty() or messagebox.askyesno('Unsaved door settings','Discard unsaved project door settings?',parent=self)
    def reset_pair_settings(self):
        self.special_context=None
        self.label.set('');self.distance.set('160')
        for v in (*self.reverse,*self.turn):v.set(False)
        self.load_existing();self.saved_pair_settings=self.pair_settings();self.remember_pair_context()
    def pair_context(self,k):
        import copy
        w=self.app.world;o=resolve(w,k) if k else None
        if o is None:return None
        return (o['base'],copy.deepcopy(o.get('link')),copy.deepcopy(pairs(w).get(k)),deepcopy(special(w,k)))
    def remember_pair_context(self):
        self.pair_contexts={k:self.pair_context(k) for k in self.keys if k is not None}
    def refresh(self):
        w=self.app.world
        if self.keys[0] and resolve(w,self.keys[0]) is None:self.keys=[None,None];self.reset_pair_settings()
        elif self.keys[1] and resolve(w,self.keys[1]) is None:self.keys[1]=None;self.reset_pair_settings()
        self.refresh_overview();self.update_details();self.draw_graph()
    def refresh_overview(self):
        if self.loading or not hasattr(self,'overview'):return
        self.loading=True;w=self.app.world;m=self.app.game_master;p=pairs(w);t=self.overview;self.overview_keys={};self.overview_alias={};self.overview_gates={};self.overview_cross={};t.delete(*t.get_children());words=self.query.get().casefold().split();mode=self.filter.get();free=0;generated=0
        def searchable(k):
            o=resolve(w,k);e=m.entries.get(o['base']) if o else None
            return f'{name(w,k[0])} {door_name(m,o)} {k[1]:03} {e.edid if e else ""} {e.id:08X}' if e else name(w,k[0])
        def add(k,title,search,linked,other=None):
            if (mode=='Connected' and not linked) or (mode=='Unconnected' and linked) or not all(q in search.casefold() for q in words):return
            iid=self.iid(k);self.overview_keys[iid]=k;self.overview_alias[k]=iid
            if other:self.overview_alias[other]=iid
            t.insert('','end',iid=iid,text=title,values=('Linked' if linked else 'Available',),tags=('linked' if linked else 'free',))
        from collections import Counter
        parallel=Counter(tuple(sorted((link['a'][0],link['b'][0]))) for link in w.door_links)
        def short(k):return w.name if k[0]==EXTERIOR else name(w,k[0])
        for link in w.door_links:
            a,b=tuple(link['a']),tuple(link['b']);multiple=parallel[tuple(sorted((a[0],b[0])))]>1;title=link.get('label') or (f'{short(a)} #{a[1]:03} ↔ {short(b)} #{b[1]:03}' if multiple else f'{short(a)} ↔ {short(b)}');add(a,title, title+' '+searchable(a)+' '+searchable(b),True,b)
        from multiworld import endpoint
        cross_count=0
        for k,o in sorted(rows(w,m),key=lambda r:(name(w,r[0][0]).casefold(),r[0][1])):
            if k in p:continue
            ctx=special(w,k)
            if ctx and ctx[0]=='home':
                cross_count+=1;title=f'{short(k)} ↔ {home_name(w,m,ctx[1])} · Home';add(k,title,title+' '+searchable(k),True);continue
            cross=endpoint(w,k)
            if cross:
                cross_count+=1;title=f'{short(k)} ↔ {cross[0]}';iid='cross:'+self.iid(k)
                if mode!='Unconnected' and all(q in (title+' '+searchable(k)).casefold() for q in words):
                    self.overview_cross[iid]=k;self.overview_keys[iid]=k;self.overview_alias[k]=iid;t.insert('','end',iid=iid,text=title,values=('Linked',),tags=('linked',))
                continue
            if o.get('link'):
                generated+=1;add(k,f'{name(w,k[0])} ↔ generated exterior',searchable(k)+' generated exterior',True)
            else:
                free+=1;add(k,f'{name(w,k[0])} · {door_name(m,o)} #{k[1]:03}',searchable(k),False)
        from world_gates import gates,gate_view
        from ftt.travel.door_network import vanilla_name
        world_count=0
        for slot,q,arr in gates(w):
            world_count+=1;title=f'Gate {slot+1} · {vanilla_name(gate_view(w,q,arr),m)} ↔ {w.name}';e=m.entries.get(q['door']);search=title+' '+(e.label() if e else '')
            if mode=='Unconnected' or not all(word in search.casefold() for word in words):continue
            iid=f'gate:{slot}';self.overview_gates[iid]=slot;t.insert('','end',iid=iid,text=title,values=('Linked',),tags=('linked',))
        count=len(w.door_links)+generated+world_count+cross_count;self.summary.set(f'{count} connection'+('' if count==1 else 's')+f' · {free} unconnected door'+('' if free==1 else 's'))
        iid=self.overview_alias.get(self.keys[0]);
        if iid:t.selection_set(iid);t.see(iid)
        self.loading=False
    def choose_overview(self,event=None):
        if self.loading:return
        selection=self.overview.selection()
        if not selection:return
        if selection[0] in getattr(self,'overview_gates',{}):
            if self.confirm_pair_discard():self.show_vanilla();self.vanilla.choose_slot(self.overview_gates[selection[0]])
            return
        k=self.overview_keys.get(selection[0]);current=self.overview_alias.get(self.keys[0])
        if k is None or selection[0]==current:return
        if self.select_source(k):
            if (resolve(self.app.world,k) or {}).get('link'):self.show_generated(*k)
        else:self.refresh_overview()
    def open_cross_exteriors(self,new=False):
        if not self.confirm_pair_discard():return
        from ftt.projects.project_explorer import CrossPicker,CrossSettings
        owner=self.app.workflows.travel_connections;sel=self.overview.selection();key=self.overview_cross.get(sel[0]) if sel else None
        if not new and key is not None:return self.select_source(key)
        source=None if new else self.keys[0]
        if source and (source in pairs(self.app.world) or (resolve(self.app.world,source) or {}).get('link') or special(self.app.world,source)):source=None
        return CrossPicker(owner, None if source is None else (self.app.world.world_slot,*source))
    def choose_project_door(self,i):
        if self.special_context:return
        return self.pick_door(i)
    def pick_door(self,i):
        from ftt.travel.travel_door_picker import DoorPicker
        if i==1 and not self.keys[0]:self.pick_door(0);return
        current=getattr(self,'door_picker',None)
        if current and current.winfo_exists():
            if current.side==i:current.refresh();current.lift();return current
            current.close()
        self.door_picker=DoorPicker(self,i,self.apply_picked_door);return self.door_picker
    def apply_picked_door(self,i,k):
        k=tuple(k)
        if i==0:
            if not self.select_source(k):return False
            if (resolve(self.app.world,k) or {}).get('link'):self.show_generated(*k)
            return True
        if k==self.keys[1]:return True
        if not self.keys[0] or k[0]==self.keys[0][0]:return False
        # Replacing only the destination preserves the source landing, not the old destination's landing.
        self.keys[1]=k;self.pair_contexts[k]=self.pair_context(k);self.manual[1]=None;self.reverse[1].set(False);self.turn[1].set(False);self.update_details();self.settings_changed();return True
    def endpoint_data(self,i):
        w=self.app.world;m=self.app.game_master
        if self.special_context:return endpoints(w,m,self.keys[0],self.special_context)[i]
        k=self.keys[i]
        if not k:return None
        e=project_endpoint(w,m,k)
        if e:
            d=float(self.distance.get())
            if not 16<=d<=2048:raise ValueError('Arrival distance must be 16–2048 units.')
            e['automatic']=arrival(w,k,-d if self.reverse[i].get() else d,180 if self.turn[i].get() else 0)
        return e
    def update_details(self):
        if len(self.details)<2 or not hasattr(self,'link_btn'):return
        w=self.app.world;p=pairs(w);a,b=self.keys;existing=a in p and p[a][0]==b;generated=bool(a and (resolve(w,a) or {}).get('link'));ctx=self.special_context
        if ctx:self.heading.set('Player home connection' if ctx[0]=='home' else 'Project-wide connection');self.explanation.set('Place on a floor, then Face to aim. Save both arrivals together.')
        elif generated:self.heading.set('Generated exterior entrance');self.explanation.set('This connection uses an automatically created door. Edit it in Create exterior door.')
        elif a and b:self.heading.set('Two-way connection');self.explanation.set('Place on a floor, then Face to aim. Save both arrivals together.')
        elif a:self.heading.set('Connect this door');self.explanation.set('Choose a destination door. For a different location group, use Connect anywhere.')
        else:self.heading.set('Start with a door');self.explanation.set('Select a connection or unconnected door on the left.')
        for i in range(2):
            try:e=self.endpoint_data(i)
            except (ValueError,TypeError,KeyError,AttributeError,StopIteration):e=None
            pick,view,edit=self.endpoint_buttons[i]
            self.endpoint_titles[i].set(('1  ' if i==0 else '2  ')+('Player arrives in '+e['title'] if e else 'Choose first door' if i==0 else 'Choose destination'))
            self.details[i].set(e['label']+(' · Original game' if e.get('original') else ' · Project location') if e else 'No door selected')
            pick.configure(text='Connected door' if ctx else 'Change door…' if e else 'Choose door…' if i==0 else 'Choose destination…');pick.state(['!disabled'] if not ctx and (i==0 or a) else ['disabled']);view.state(['!disabled'] if e else ['disabled']);edit.state(['!disabled'] if e and not generated else ['disabled'])
        self.link_btn.configure(text='Save arrivals' if ctx else 'Save changes' if existing else 'Connect doors');self.link_btn.state(['!disabled'] if (ctx and self.pair_dirty()) or (a and b and a[0]!=b[0] and (not existing or self.pair_dirty())) else ['disabled']);self.advanced_btn.state(['!disabled'] if a and b and not ctx else ['disabled']);self.unlink_btn.state(['!disabled'] if ctx or a in p or generated else ['disabled']);self.update_previews()
    def update_previews(self):
        if not hasattr(self,'arrival_editors'):return
        generated=bool(self.keys[0] and (resolve(self.app.world,self.keys[0]) or {}).get('link'))
        for i,c in enumerate(self.arrival_editors):
            for widget in (self.auto_controls[i] if i<len(self.auto_controls) else ()):widget.state(['disabled'] if self.manual[i] else ['!disabled'])
            try:
                e=self.endpoint_data(i)
                c.set_endpoint(e,self.preview_pose(i),self.manual[i]) if e and not generated else c.set_endpoint(None)
            except (ValueError,TypeError,KeyError,StopIteration,AttributeError):c.set_endpoint(None)
    def preview_pose(self,i):
        from ftt.travel.arrival import explicit_landing
        e=self.endpoint_data(i)
        return explicit_landing({'landing':self.manual[i]}) or e['automatic']
    def set_landing(self,i,p):
        self.manual[i]=deepcopy(p);self.settings_changed()
    def edit_landing(self,i):
        return self.arrival_editors[i].focus_view()
    def save_pair(self):
        for pane in self.arrival_editors:
            if pane.view:
                pane.view.commit_fields()
                if pane.view.fields_dirty:self.status.set("Correct the invalid arrival coordinates before saving.");return
        if self.special_context:
            try:
                self.app.snapshot_scene('Edit connected door arrivals')
                save_special(self.app.world,self.app.game_master,self.keys[0],self.special_context,self.manual)
            except (ValueError,TypeError,KeyError) as exc:self.app.history_pending=None;self.status.set(str(exc));return
            self.saved_pair_settings=self.pair_settings();self.changed('Both arrivals saved. Doors remain unchanged.');return
        a,b=self.keys
        if not a or not b:return
        w=self.app.world
        if not all(is_door(self.app.game_master,resolve(w,k)) for k in (a,b)):
            self.status.set('A selected door no longer exists. Choose the doors again.');self.refresh();return
        if any(self.pair_contexts.get(k)!=self.pair_context(k) for k in (a,b)):
            if not messagebox.askyesno('Connection changed','A selected door or its existing connection changed in another editor. Apply your current settings to the current doors?',parent=self):return
        p=pairs(w);occupied=any(k in p or resolve(w,k).get('link') for k in (a,b));same=a in p and p[a][0]==b
        if occupied and not same and not messagebox.askyesno('Replace connection','One or both doors already have a connection. Replace those links? Any legacy generated entrance will be removed; placed doors remain.',parent=self):return
        self.app.snapshot_scene('Link placed doors')
        try:connect(w,self.app.game_master,a,b,self.label.get(),float(self.distance.get()),self.reverse[0].get(),self.reverse[1].get(),replace=occupied,turn_a=180 if self.turn[0].get() else 0,turn_b=180 if self.turn[1].get() else 0,landing_a=self.manual[0],landing_b=self.manual[1])
        except (ValueError,TypeError,KeyError) as e:self.app.history_pending=None;self.status.set(str(e));return
        self.saved_pair_settings=self.pair_settings();self.changed('Two-way connection saved. No additional door was created.')
    def unlink(self,i):
        k=self.keys[i];w=self.app.world
        if not k or not (self.special_context or k in pairs(w) or (resolve(w,k) or {}).get('link')):self.status.set('Select a connected door first.');return
        if not self.confirm_pair_discard():return
        if not messagebox.askyesno('Unlink door','Remove the connection? Both placed doors will remain. A legacy generated entrance, if present, is removed.',parent=self):return
        self.app.snapshot_scene('Unlink doors');ctx=special(w,k)
        if ctx and ctx[0]=='home':resolve(w,k).pop('original_home_link',None)
        elif ctx:w.cross_links.pop(ctx[1])
        else:disconnect(w,k)
        self.manual=[None,None];self.keys[1]=None;self.reset_pair_settings();self.changed('Connection removed. Both doors remain in your project.')
    def changed(self,text):
        self.app.finish_edit();self.app.refresh_travel_summary();self.app.dirty=True;self.app.queue_project_autosave();self.app.refresh_objects();win=self.app.interior_window
        if win and win.winfo_exists():win.refresh()
        self.app.redraw();
        if not self.pair_dirty():
            self.keys[1]=None;self.reset_pair_settings()
        self.refresh();self.status.set(text)
    def history(self,redo):
        if not self.discard_ok():return
        if self.generated:self.generated.drafts.clear()
        (self.app.redo_action if redo else self.app.undo_action)();self.app.queue_project_autosave()
        if not self.winfo_exists():return
        self.keys[1]=None;self.reset_pair_settings();self.refresh();
        if self.generated:self.generated.refresh_locations()
        if self.vanilla:self.vanilla.load()
        self.status.set('Redo' if redo else 'Undo')
        win=self.app.interior_window
        if win and win.winfo_exists():win.refresh()
    def discard_ok(self):
        if not self.confirm_pair_discard():return False
        if self.generated and not self.generated.discard_ok():return False
        return not self.vanilla or not self.vanilla.dirty() or messagebox.askyesno('Unsaved vanilla connection','Discard unsaved vanilla route changes?',parent=self)
    def close(self,force=False):
        if not force and not self.discard_ok():return False
        if self.generated:self.generated.cancel_render()
        self.app.travel_window=None;self.destroy()
        if not force:self.app.workflows.restore_travel_connections()
        return True
    def change_world(self):
        slot=self.world_slots[self.scope.get()]
        if slot==self.app.world.world_slot:return
        app=self.app
        if not self.close():
            self.scope.set(next(k for k,v in self.world_slots.items() if v==app.world.world_slot));return
        if app.switch_exterior(slot):app.open_door_network(use_selection=False)
    def start_new(self):
        if not self.confirm_pair_discard():return
        self.keys=[None,None];self.reset_pair_settings();self.tabs.select(0);self.refresh();self.status.set('Choose two placed doors, create an exterior door, or set up a world gate.')
    def show_door(self,i):
        try:e=self.endpoint_data(i)
        except (ValueError,TypeError,KeyError):return
        if not e:return
        if e.get('original'):
            self.app.locations.open((-1,e['original'][0]));return
        if e['world'].world_slot!=self.app.world.world_slot:
            if not self.confirm_pair_discard():return
            if not self.app.switch_exterior(e['world'].world_slot):return
        self.app.focus_door(e['key'])
    def select_source(self,key):
        if tuple(key)==self.keys[0]:self.tabs.select(0);return True
        if not self.confirm_pair_discard():return False
        self.tabs.select(0);self.keys=[tuple(key),None];self.reset_pair_settings();self.refresh();self.status.set('Choose a destination.' if self.keys[1] is None and not self.special_context else 'Edit either player arrival or save changes.');return True
    def show_generated(self,cell=None,door=None):
        if not self.generated:
            from ftt.travel.travel_ui import GeneratedEntrances
            self.generated=GeneratedEntrances(self.app,self,self.generated_tab);self.generated.pack(fill='both',expand=True)
        if cell is not None:
            g=self.generated;g.loading=True;g.query.set('');g.filter.set('All locations');g.loading=False;g.cell_slot=cell;g.door_slot=door
        self.generated.refresh_locations();self.tabs.select(self.generated_tab)
    def show_vanilla(self):
        if not self.vanilla:
            from ftt.travel.vanilla_travel_ui import VanillaRoute
            self.vanilla=VanillaRoute(self.vanilla_tab,self);self.vanilla.pack(fill='both',expand=True)
        self.tabs.select(self.vanilla_tab)
    def open_map_markers(self):
        from ftt.travel.map_marker_ui import open_manager
        return open_manager(self.app)
    def tab_changed(self,event=None):
        selected=self.tabs.select()
        index=self.tabs.index(selected)
        self.tab_hint.set(('Manage where your doors take the player.','Explore connected and unreachable locations.','Create an exterior entrance for an existing interior door.','Manage entrances and exits to the original game.')[index])
        self.footer_status.configure(textvariable=self.status if index==0 else self.map_summary if index==1 else '',text='')
        if selected==str(self.generated_tab):
            if not self.generated:
                k=self.keys[0] or self.keys[1];self.show_generated(*(k if k and k[0]!=EXTERIOR else (None,None)))
            else:self.generated.refresh_locations()
        elif selected==str(self.vanilla_tab):
            if not self.vanilla:self.show_vanilla()
        else:self.refresh()
    def browse_node(self,c):
        slot,loc=getattr(self,'project_graph_keys',{}).get(c,(self.app.world.world_slot,c))
        if slot==-1:
            from ftt.travel.original_home_links import links
            matches=[(ws,c['slot'],o['slot']) for ws,_,c,o,l in links(self.app.world) if l['cell']==loc]
            if not matches:return
            current=next((k for k in matches if k[0]==self.app.world.world_slot),None)
            if current:self.select_source(current[1:]);self.filter.set('All');self.query.set(self.app.world.original_areas.get(str(loc),{}).get('name',''));return
            app=self.app;ws,c,o=matches[0]
            if self.close() and app.switch_exterior(ws):app.open_door_network((c,o),use_selection=False)
            return
        if slot!=self.app.world.world_slot:
            if self.owner is not self.app:self.status.set('Open World Builder → Travel to visit this exterior.');return
            if self.close() and self.app.switch_exterior(slot):
                win=self.app.open_door_network(use_selection=False)
                if win:win.browse_node(loc)
            return
        if c<=VANILLA:self.show_vanilla();self.vanilla.choose_slot(VANILLA-c);return
        self.tabs.select(0);self.filter.set('All');self.query.set(name(self.app.world,c));self.status.set('Showing connections and doors in '+name(self.app.world,c))
    def draw_graph(self):
        if not hasattr(self,'map'):return
        m=self.map;m.delete('all');w=self.app.world
        from multiworld import combined_graph
        nodes,edges,dist,self.project_graph_keys=combined_graph(w,self.app.game_master);levels=defaultdict(list)
        far=max(dist.values())+1
        for c in sorted(nodes,key=lambda c:(dist.get(c,far),nodes[c].casefold())):levels[dist.get(c,far)].append(c)
        pos={};width=0;height=0
        for col,ids in sorted(levels.items()):
            x=30+col*245;m.create_text(x,20,anchor='nw',fill=ACC,text='Exterior' if col==0 else 'Disconnected' if col==far else f'{col} transition'+('s' if col!=1 else ''))
            for r,c in enumerate(ids):pos[c]=(x,50+r*78);width=max(width,x+220);height=max(height,50+r*78+60)
        for (a,b),labels in edges.items():
            x,y=pos[a];xx,yy=pos[b];col='#86cba1' if a in dist and b in dist else '#d2ab70';
            if x<xx:p=(x+190,y+25,xx,yy+25)
            elif x>xx:p=(x,y+25,xx+190,yy+25)
            else:p=(x+95,y+(50 if y<yy else 0),xx+95,yy+(0 if y<yy else 50))
            m.create_line(*p,fill=col,width=2,arrow='both',arrowshape=(6,8,3));label=(labels[0][:22] if len(labels)==1 and labels[0]!='Placed doors' else str(len(labels))+' link'+('s' if len(labels)>1 else ''));m.create_text((p[0]+p[2])/2,(p[1]+p[3])/2-10,text=label,fill=col,font=('Segoe UI',9))
        for c,(x,y) in pos.items():
            tag='location'+str(c);col='#86cba1' if c in dist else '#d2ab70';m.create_rectangle(x,y,x+190,y+50,fill='#25313b',outline=col,width=2,tags=tag);m.create_text(x+10,y+9,text=nodes[c][:42],width=170,anchor='nw',fill=FG,font=('Segoe UI',10),tags=tag);m.tag_bind(tag,'<Button-1>',lambda e,k=c:self.browse_node(k))
        m.configure(scrollregion=(0,0,max(width,m.winfo_width()),max(height+20,m.winfo_height())));self.map_summary.set(f'{sum(len(v.interiors) for v in __import__("multiworld").worlds(self.app.world).values())} project interiors · {sum(map(len,edges.values()))} connections · {len(nodes)-len(dist)} unreachable from exterior')
