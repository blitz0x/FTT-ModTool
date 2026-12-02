"""Searchable one-door chooser. The main Travel window only displays the selected pair."""
from window_policy import EditorWindow
import tkinter as tk
from tkinter import ttk
from asset_visuals import RowVisuals,SelectionVisual,entry_for
from ftt.travel.door_network import rows,pairs,name,door_name,resolve,EXTERIOR
from design_ui import BG

class DoorPicker(EditorWindow):
    def __init__(self,parent,side,commit):
        super().__init__(parent);self.parent=parent;self.app=parent.app;self.side=side;self.commit=commit;self.title('Choose first door' if side==0 else 'Choose destination door');self.geometry('810x530');self.minsize(620,420);self.configure(bg=BG);self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Escape>',lambda e:self.close())
        f=ttk.Frame(self,padding=10);f.pack(fill='both',expand=True);ttk.Label(f,text='Choose a placed door' if side==0 else 'Choose a door in another location',style='Title.TLabel').pack(anchor='w');ttk.Label(f,text='Unconnected doors are shown first. Connected doors can be included if you want to replace a link.',style='Hint.TLabel',wraplength=590).pack(anchor='w',pady=4)
        bar=ttk.Frame(f);bar.pack(fill='x',pady=4);self.query=tk.StringVar(self);self.scope=tk.StringVar(self,value='All locations');self.include=tk.BooleanVar(self,value=False);self.scopes={'All locations':None,'Exterior':EXTERIOR,**{f'{c["name"]} · {c["edid"]}':c['slot'] for c in self.app.world.interiors}};ttk.Label(bar,text='Search').pack(side='left');search=ttk.Entry(bar,textvariable=self.query);search.pack(side='left',fill='x',expand=True,padx=5);self.scope_box=ttk.Combobox(bar,textvariable=self.scope,values=list(self.scopes),state='readonly',width=22);self.scope_box.pack(side='right');ttk.Checkbutton(f,text='Include already connected doors',variable=self.include).pack(anchor='w',pady=3)
        footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=(7,0));self.status=tk.StringVar(self);ttk.Label(footer,textvariable=self.status,style='Hint.TLabel',wraplength=300).pack(side='left');ttk.Button(footer,text='Cancel',command=self.close).pack(side='right');self.use=ttk.Button(footer,text='Use selected door',style='Accent.TButton',command=self.accept);self.use.pack(side='right',padx=5)
        content=ttk.Frame(f);content.pack(fill='both',expand=True);left=ttk.Frame(content);left.pack(side='left',fill='both',expand=True);self.tree=ttk.Treeview(left,columns=('location','state'),show='tree headings',selectmode='browse');self.tree.heading('#0',text='Door');self.tree.heading('location',text='Location');self.tree.heading('state',text='Status');self.tree.column('#0',width=200,minwidth=100);self.tree.column('location',width=125,minwidth=75);self.tree.column('state',width=90,minwidth=60);sc=ttk.Scrollbar(left,command=self.tree.yview);self.tree.configure(yscrollcommand=sc.set);sc.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True);self.items={};self.tree.visuals=RowVisuals(self.tree,self.app,self.asset)
        right=ttk.Frame(content,width=205);right.pack(side='right',fill='y',padx=(8,0));right.pack_propagate(False);ttk.Label(right,text='Selected model',style='Section.TLabel').pack(anchor='w');self.visual=SelectionVisual(right,self.app,lambda:self.asset(self.selected()),height=180);self.visual.pack(fill='both',expand=True);ttk.Label(right,text='Drag to rotate · wheel to zoom',style='Hint.TLabel',wraplength=190).pack(anchor='w')
        for var in (self.query,self.scope,self.include):var.trace_add('write',lambda *_:self.refresh())
        self.tree.bind('<<TreeviewSelect>>',lambda e:self.update_button());self.tree.bind('<Double-Button-1>',lambda e:self.accept());self.tree.bind('<Return>',lambda e:self.accept());self.refresh();search.focus_set();from window_policy import refresh_on_focus;refresh_on_focus(self,self.app,self.refresh)
    def selected(self):
        selected=self.tree.selection();return selected[0] if selected else None
    def asset(self,iid):
        k=self.items.get(iid);o=resolve(self.app.world,k) if k else None;return entry_for(self.app,o['base']) if o else None
    def refresh(self):
        w=self.app.world;self.scopes={'All locations':None,'Exterior':EXTERIOR,**{f'{c["name"]} · {c["edid"]}':c['slot'] for c in w.interiors}};self.scope_box.configure(values=list(self.scopes));m=self.app.game_master;p=pairs(w);source=self.parent.keys[0];current=self.parent.keys[self.side];scope=self.scopes.get(self.scope.get());q=self.query.get().casefold().split();sel=self.selected();self.items={};self.tree.delete(*self.tree.get_children());eligible=[]
        cross={tuple(l[s][1:]) for l in getattr(w,'cross_links',[]) for s in ('a','b') if l[s][0]==getattr(w,'world_slot',0)}
        for k,o in rows(w,m):
            if k in cross or o.get("original_home_link"):continue
            if self.side==1 and source and k[0]==source[0]:continue
            if scope is not None and k[0]!=scope:continue
            linked=k in p or bool(o.get('link'))
            if linked and k!=current and not self.include.get():continue
            e=m.entries[o['base']];loc=name(w,k[0]);title=door_name(m,o);text=f'{title} {loc} {k[1]:03} {e.edid} {e.id:08X}'.casefold()
            if not all(t in text for t in q):continue
            eligible.append((linked,loc.casefold(),k,title,loc))
        for linked,_,k,title,loc in sorted(eligible):
            iid=f'{k[0]}:{k[1]}';self.items[iid]=k;self.tree.insert('','end',iid=iid,text=f'{title} #{k[1]:03}',values=(loc,'Connected' if linked else 'Available'))
        if sel in self.items:self.tree.selection_set(sel)
        elif len(self.items)==1:self.tree.selection_set(next(iter(self.items)))
        self.status.set(f'{len(self.items)} eligible doors' if self.items else 'No matching doors. Change the filter or place another door.');self.update_button()
    def update_button(self):self.use.state(['!disabled'] if self.selected() in self.items else ['disabled'])
    def accept(self):
        k=self.items.get(self.selected())
        if k is None:return
        from ftt.travel.door_network import is_door
        if not is_door(self.app.game_master,resolve(self.app.world,k)):
            self.refresh();self.status.set('Door no longer exists; select another.');return
        # Parent may ask whether an existing draft can be discarded.
        if self.commit(self.side,k):self.close()
    def close(self):
        self.destroy()
