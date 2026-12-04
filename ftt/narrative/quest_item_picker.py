"""Searchable official game item selector shared by guided quest fields."""
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow
from ftt.actors.npc_inventory import catalog,item_label,CATEGORIES
from ftt.gameplay.script_inventory import TYPES
from records import valid_name
from core import string

class QuestItemPicker(EditorWindow):
    def __init__(self,owner,master,apply,with_quantity=False,project=None,allowed_types=None,registry_items=None,app=None,registry_provider=None,creation_types=None,context=None):
        super().__init__(owner);self.owner=owner;self.apply=apply;self.app=app;self.world=app.world if app is not None else None;self.registry_provider=registry_provider;self.creation_types=creation_types;self.allowed_types=allowed_types;self.with_quantity=with_quantity;self.title(context or 'Choose an item');self.geometry('720x470');self.minsize(500,300)
        self.items={}
        for n,r in catalog(master).items():
            if r.typ not in TYPES or (allowed_types is not None and r.typ not in allowed_types):continue
            try:valid_name(string(r.fields().get('EDID',b'')))
            except ValueError:continue
            self.items[n]=(item_label(n,r),CATEGORIES.get(r.typ,r.typ))
        self.project=project or {};self.items.update({k:(f'{d["name"]} | {d["edid"]} · Project','Project quest items') for k,d in self.project.get('quest_items',{}).items() if allowed_types is None or 'MISC' in allowed_types})
        from ftt.actors.npc_inventory import is_project
        self.registry_items={n:(f'{name} · Project',CATEGORIES.get(typ,typ)) for n,(name,typ) in (registry_items or {}).items() if is_project(n) and (allowed_types is None or typ in allowed_types)}
        self.items.update(self.registry_items)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True);self.search=tk.StringVar(self);self.category=tk.StringVar(self,value='All items')
        ttk.Label(f,text=context or 'Choose an item',style='Title.TLabel').pack(anchor='w');ttk.Label(f,text='Search by item name, then select an item from the list. The selected item is used by the current action or objective.',style='Hint.TLabel',wraplength=650).pack(anchor='w',pady=(3,7))
        top=ttk.Frame(f);top.pack(fill='x',pady=(0,8));ttk.Label(top,text='Search').pack(side='left',padx=(0,6));e=ttk.Entry(top,textvariable=self.search);e.pack(side='left',fill='x',expand=True);c=ttk.Combobox(top,textvariable=self.category,values=['All items',*sorted({v[1] for v in self.items.values()})],state='readonly',width=23);c.pack(side='left',padx=(8,0));c.bind('<MouseWheel>',lambda e:'break')
        body=ttk.Frame(f);body.pack(fill='both',expand=True)
        from item_visuals import item_visual,preview_app
        visual_app=app or preview_app(owner);self.item_preview=None
        if visual_app is not None and hasattr(visual_app,'view'):
            from picker_visual import AssetInspector
            self.geometry('900x520');right=ttk.Frame(body,width=275);right.pack(side='right',fill='y',padx=(8,0));right.pack_propagate(False)
            def selected_visual():
                sel=self.tree.selection();key=sel[0] if sel else None
                if key is None:return None
                try:lookup=int(key)
                except ValueError:lookup=key
                return item_visual(visual_app,lookup,self.items.get(lookup,('',))[0])
            self.item_preview=AssetInspector(right,visual_app,selected_visual,compact=True);self.item_preview.pack(fill='both',expand=True)
        left=ttk.Frame(body);left.pack(side='left',fill='both',expand=True);self.tree=ttk.Treeview(left,show='tree',selectmode='browse');self.tree.pack(side='left',fill='both',expand=True);bar=ttk.Scrollbar(left,command=self.tree.yview);bar.pack(side='right',fill='y');self.tree.configure(yscrollcommand=bar.set);self.tree.bind('<Double-1>',lambda e:self.choose())
        if self.item_preview:self.tree.bind('<<TreeviewSelect>>',self.item_preview.refresh)
        bottom=ttk.Frame(f);bottom.pack(side='bottom',fill='x',pady=6,before=body);self.status=ttk.Label(f,wraplength=650);self.status.pack(side='bottom',fill='x',anchor='w',pady=(2,0),before=body);self.qty=tk.StringVar(self,value='1');
        if with_quantity:
            ttk.Label(bottom,text='Quantity').pack(side='left',padx=(12,4));ttk.Entry(bottom,textvariable=self.qty,width=7).pack(side='left')
        if app is not None and app.game_master is not None:ttk.Button(bottom,text='+ Create new…',command=self.create_item).pack(side='left',padx=5)
        self.category_widget=c
        ttk.Button(bottom,text='Cancel',command=self.destroy).pack(side='right');self.choose_button=ttk.Button(bottom,text='Choose item',command=self.choose,style='Accent.TButton');self.choose_button.pack(side='right',padx=6);self.tree.bind('<<TreeviewSelect>>',lambda e:self.selection_changed(),add='+');self.tree.bind('<Return>',lambda e:self.choose());self.bind('<Escape>',lambda e:self.destroy())
        self.search.trace_add('write',lambda *_:self.refresh());self.category.trace_add('write',lambda *_:self.refresh());self.refresh();self.grab_set();e.focus_set();self.bind('<Destroy>',lambda e:owner.grab_set() if e.widget is self and owner.winfo_exists() else None,add='+')
    def create_item(self):
        from contextual_creation import ContextCreation
        from ftt.actors.npc_inventory import project_options,PROJECT_BASE
        if self.app.world is not self.world:self.status.configure(text='Project changed; reopen this picker.');return
        types=set(self.creation_types) if self.creation_types is not None else (set(CATEGORIES)-{'LIGH'}) & set(self.allowed_types if self.allowed_types is not None else CATEGORIES)
        def selected(local):
            source=self.registry_provider(self.world) if self.registry_provider else project_options(self.world)
            for n in self.registry_items:self.items.pop(n,None)
            self.registry_items={n:(f'{name} · Project',CATEGORIES.get(typ,typ)) for n,(name,typ) in source.items() if self.allowed_types is None or typ in self.allowed_types}
            self.items.update(self.registry_items);self.category_widget.configure(values=['All items',*sorted({v[1] for v in self.items.values()})]);self.category.set('All items');self.search.set('');self.refresh();key=str(PROJECT_BASE+local)
            if self.tree.exists(key):self.tree.selection_set(key);self.tree.see(key)
        return ContextCreation(self,self.app,types,selected)
    def refresh(self):
        words=self.search.get().casefold().split();cat=self.category.get();self.tree.delete(*self.tree.get_children());n=0
        for key,(label,category) in sorted(self.items.items(),key=lambda kv:(kv[0] not in self.registry_items,kv[1][0].casefold())):
            if (cat=='All items' or cat==category) and all(w in label.casefold() for w in words):self.tree.insert('','end',iid=str(key),text=label);n+=1
        self.status.configure(text=f'{n} matching items — select one to continue.' if n else 'No matching items. Clear the search or select All items.' if words or cat!='All items' else 'No eligible items. Connect game data in Game setup or create a compatible project item if available.');self.selection_changed()
    def selection_changed(self):
        self.choose_button.state(['!disabled'] if self.tree.selection() else ['disabled'])
    def choose(self):
        if not self.tree.selection():self.status.configure(text='Select an item from the list first.');return
        try:
            key=self.tree.selection()[0];n=key if key in self.project.get('quest_items',{}) else int(key)
            if self.with_quantity:
                count=int(self.qty.get())
                if not 1<=count<=2147483647:raise ValueError('Enter a positive whole quantity')
                self.apply(n,count)
            else:self.apply(n)
        except ValueError as exc:self.status.configure(text=str(exc));return
        self.destroy()
