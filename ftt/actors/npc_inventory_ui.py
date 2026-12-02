"""Inventory tab for the project NPC editor."""
import tkinter as tk
from tkinter import ttk,messagebox
from ftt.actors.npc_inventory import CATEGORIES,catalog,item_label,rows_from_parts,conflicts,MAX_COUNT,project_options,is_project

class InventoryPanel(ttk.Frame):
    def __init__(self,parent,dialog,data):
        super().__init__(parent,padding=10);self.dialog=dialog;self.master_data=dialog.app.game_master
        self.project_items=project_options(dialog.app.world);self.project_labels={n:f"{name} · Project [{typ}]" for n,(name,typ) in self.project_items.items()};self.rows=[dict(r) for r in data.get('inventory',[])];self.mode=tk.StringVar(self,value='Custom inventory' if 'inventory' in data else 'Starting inventory / clothing');self.search=tk.StringVar(self);self.category=tk.StringVar(self,value='All items');self.qty=tk.StringVar(self,value='1');self.hint=tk.StringVar(self)
        self.columnconfigure(0,weight=1);self.columnconfigure(1,weight=1);self.rowconfigure(3,weight=1)
        top=ttk.Frame(self);top.grid(row=0,column=0,columnspan=2,sticky='ew');ttk.Label(top,text='Inventory source').pack(side='left');mode=ttk.Combobox(top,textvariable=self.mode,values=('Starting inventory / clothing','Custom inventory'),state='readonly',width=29);mode.pack(side='left',padx=8);mode.bind('<<ComboboxSelected>>',self.change_mode);mode.bind('<MouseWheel>',lambda e:'break')
        ttk.Label(self,text='Available items',style='Hint.TLabel').grid(row=1,column=0,sticky='w',pady=(8,2));ttk.Label(self,text='Carried items',style='Hint.TLabel').grid(row=1,column=1,sticky='w',pady=(8,2))
        filters=ttk.Frame(self);filters.grid(row=2,column=0,sticky='ew',padx=(0,5));filters.columnconfigure(0,weight=1);ttk.Entry(filters,textvariable=self.search).grid(row=0,column=0,sticky='ew');category=ttk.Combobox(filters,textvariable=self.category,values=('All items',*sorted(set(CATEGORIES.values()))),state='readonly',width=16);category.grid(row=0,column=1,padx=(4,0));category.bind('<MouseWheel>',lambda e:'break')
        controls=ttk.Frame(self);controls.grid(row=2,column=1,sticky='ew');ttk.Label(controls,text='Qty').pack(side='left');ttk.Entry(controls,textvariable=self.qty,width=6).pack(side='left',padx=4)
        self.add=ttk.Button(controls,text='Add',command=self.add_item);self.add.pack(side='left');self.setqty=ttk.Button(controls,text='Set qty',command=self.set_quantity);self.setqty.pack(side='left',padx=3)
        def tree(col,columns):
            f=ttk.Frame(self);f.grid(row=3,column=col,sticky='nsew',padx=(0,5) if col==0 else (0,0));f.rowconfigure(0,weight=1);f.columnconfigure(0,weight=1);t=ttk.Treeview(f,columns=columns,show='tree headings',selectmode='browse',height=9);t.heading('#0',text='Item');t.column('#0',width=390,minwidth=100,stretch=False);t.grid(row=0,column=0,sticky='nsew');bar=ttk.Scrollbar(f,orient='vertical',command=t.yview);bar.grid(row=0,column=1,sticky='ns');horizontal=ttk.Scrollbar(f,orient='horizontal',command=t.xview);horizontal.grid(row=1,column=0,sticky='ew');t.configure(yscrollcommand=bar.set,xscrollcommand=horizontal.set);return t
        self.available=tree(0,());self.carried=tree(1,('count',));self.carried.heading('count',text='Qty');self.carried.column('count',width=48,stretch=False,anchor='e');self.available.bind('<Double-1>',lambda e:self.add_item());self.carried.bind('<<TreeviewSelect>>',self.selected)
        from picker_visual import AssetInspector
        from item_visuals import item_visual
        self.preview_tree=self.available
        def preview_item():
            sel=self.preview_tree.selection()
            if not sel:return None
            n=int(sel[0]);return item_visual(self.dialog.app,n,self.project_labels.get(n,''))
        self.item_preview=None
        if hasattr(dialog.app,'view'):
            preview=ttk.Frame(self,width=220);preview.grid(row=1,column=2,rowspan=3,sticky='nsew',padx=(8,0));preview.grid_propagate(False);preview.columnconfigure(0,weight=1);preview.rowconfigure(0,weight=1)
            self.item_preview=AssetInspector(preview,dialog.app,preview_item,compact=True);self.item_preview.grid(row=0,column=0,sticky='nsew')
            def focus_preview(event):
                self.preview_tree=event.widget;self.item_preview.refresh()
            self.available.bind('<<TreeviewSelect>>',focus_preview,add='+');self.carried.bind('<<TreeviewSelect>>',focus_preview,add='+')

        buttons=ttk.Frame(self);buttons.grid(row=4,column=0,columnspan=2,sticky='ew',pady=5);self.copy=ttk.Button(buttons,text='Copy starting inventory',command=self.copy_starting);self.copy.pack(side='left');self.create=ttk.Button(buttons,text='+ Create item…',command=self.create_item);self.create.pack(side='left',padx=5);self.remove=ttk.Button(buttons,text='Remove',command=self.remove_item);self.remove.pack(side='right');self.clear=ttk.Button(buttons,text='Clear all',command=self.clear_items);self.clear.pack(side='right',padx=5)
        ttk.Label(self,textvariable=self.hint,wraplength=650,justify='left',style='Hint.TLabel').grid(row=5,column=0,columnspan=2,sticky='ew');self.search.trace_add('write',lambda *_:self.refresh_catalog());self.category.trace_add('write',lambda *_:self.refresh_catalog());self.labels={};self.catalog_ready=False;self.refresh()
    def custom(self):return self.mode.get()=='Custom inventory'
    def starting(self):
        from narrative import clone_parts
        d=self.dialog;rec=d.templates.get(d.current_base())
        if rec is None or d.current_origin()=='existing':return []
        config={'base':d.current_base(),'clone':d.current_origin()!='override','origin':d.current_origin(),'name':d.get('name') or 'NPC','edid':d.get('edid') or 'NPC','placement':None}
        if config['origin']=='generic':config.update(race=d.races.get(d.get('race')),female=d.get('gender')=='Female')
        if d.get('outfit_mode')=='Custom outfit':config['outfit']=list(d.outfit_ids)
        from original_npcs import parts as original_parts
        if d.current_origin()=='override':
            from core import string
            config['edid']=string(rec.fields()['EDID'])
        try:return rows_from_parts((original_parts if d.current_origin()=='override' else clone_parts)(rec,config,self.master_data))
        except ValueError:return []
    def change_mode(self,event=None):self.dialog.update_inventory_mode();self.refresh()
    def show_catalog(self):
        if not self.catalog_ready:self.refresh_catalog()
        self.refresh()
    def refresh_catalog(self):
        if not self.catalog_ready:
            from ftt.actors.npc_inventory import browse_labels
            self.labels={**browse_labels(self.master_data),**self.project_labels};self.catalog_ready=True
        words=self.search.get().casefold().split();category=self.category.get();items=catalog(self.master_data);self.available.delete(*self.available.get_children())
        for n in sorted(self.labels,key=lambda n:(not is_project(n),self.labels[n].casefold())):
            typ=self.project_items[n][1] if n in self.project_items else items[n].typ
            if (category=='All items' or CATEGORIES[typ]==category) and all(w in self.labels[n].casefold() for w in words):self.available.insert('','end',iid=str(n),text=self.labels[n])
    def refresh(self):
        self.carried.delete(*self.carried.get_children());rows=self.rows if self.custom() else self.starting();items=catalog(self.master_data)
        for r in rows:self.carried.insert('','end',iid=str(r['item']),text=self.project_labels.get(r['item']) or self.labels.get(r['item']) or item_label(r['item'],items.get(r['item'])),values=(r['count'],))
        for b in (self.add,self.setqty,self.remove,self.clear,self.copy,self.create):b.configure(state='normal' if self.custom() else 'disabled')
        warnings=conflicts(rows,self.master_data);missing=[r for r in rows if r['item'] not in items and r['item'] not in self.project_items];text='Custom inventory replaces all carried items. The game chooses what to equip.' if self.custom() else 'Read-only starting inventory, including the current Clothing tab choices.'
        if getattr(self.dialog,'guided',False) and hasattr(self.dialog,'gear_hint') and self.custom():text='These are all the items your character starts with, including their clothing. The game decides which compatible equipment they wear.'
        if any(is_project(r['item']) for r in rows):text+=' Project items are compiled at publish; custom armor fitting is not previewed here.'
        if warnings:text+=' Overlapping armor: '+'; '.join(warnings[:3])+(' …' if len(warnings)>3 else '')+'.'
        if missing:text+=f' {len(missing)} item(s) missing from loaded masters.'
        self.hint.set(text)
    def selected(self,event=None):
        sel=self.carried.selection()
        if sel:self.qty.set(str(self.carried.item(sel[0],'values')[0]))
    def quantity(self):
        try:q=int(self.qty.get());assert 1<=q<=MAX_COUNT;return q
        except (ValueError,AssertionError):messagebox.showerror('Quantity','Enter a positive whole number (maximum 2147483647).',parent=self.dialog);return None
    def add_item(self):
        sel=self.available.selection()
        if not self.custom():
            self.hint.set('Choose Custom inventory to edit carried items. Copy starting inventory to retain the starting equipment.');return
        if not sel:
            self.hint.set('Select an available item on the left before clicking Add.');return
        q=self.quantity()
        if q is None:return
        n=int(sel[0]);r=next((r for r in self.rows if r['item']==n),None)
        if r:
            if r['count']+q>MAX_COUNT:messagebox.showerror('Quantity','Combined quantity is too large.',parent=self.dialog);return
            r['count']+=q
        else:self.rows.append({'item':n,'count':q})
        self.refresh();self.carried.selection_set(str(n));self.carried.see(str(n));self.hint.set(f'Added {q} × {self.labels.get(n,self.project_labels.get(n,str(n)))}. '+self.hint.get())
    def create_item(self):
        if not self.custom():return
        from contextual_creation import ContextCreation
        from ftt.actors.npc_inventory import PROJECT_BASE
        def selected(local):
            self.project_items=project_options(self.dialog.app.world);self.project_labels={n:f"{name} · Project [{typ}]" for n,(name,typ) in self.project_items.items()};self.catalog_ready=False
            n=PROJECT_BASE+local;self.search.set('');self.category.set('All items');self.refresh_catalog();self.refresh()
            if self.available.exists(str(n)):self.available.selection_set(str(n));self.available.see(str(n))
        return ContextCreation(self.dialog,self.dialog.app,set(CATEGORIES)-{'LIGH'},selected)
    def set_quantity(self):
        sel=self.carried.selection()
        if not self.custom() or not sel:
            self.hint.set('Select a carried item in the right-hand list to change its quantity.');return
        q=self.quantity()
        if q is not None:
            for r in self.rows:
                if r['item']==int(sel[0]):r['count']=q
            self.refresh();self.carried.selection_set(sel[0])
    def remove_item(self):
        sel=self.carried.selection()
        if self.custom() and sel:self.rows=[r for r in self.rows if r['item']!=int(sel[0])];self.refresh()
    def clear_items(self):
        if self.custom() and self.rows and messagebox.askyesno('Clear inventory','Remove all carried items, including clothing and armor?',parent=self.dialog):self.rows=[];self.refresh()
    def copy_starting(self):
        if self.custom() and (not self.rows or messagebox.askyesno('Copy starting inventory','Replace current custom items with starting inventory?',parent=self.dialog)):self.rows=self.starting();self.refresh()
