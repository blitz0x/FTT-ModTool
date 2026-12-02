"""Read-only reference scene selector, sharing the existing Mojave map widget."""
import tkinter as tk
from tkinter import ttk
from mojave_map_ui import MojaveMapPanel
from original_locations import catalog, landmarks, search_text


class ReferencePicker(tk.Toplevel):
    FILTERS = ('Places & interiors','Project scenes','Original interiors','Named exterior places','All exterior cells','All scenes')

    def __init__(self, dock):
        super().__init__(dock)
        from reference_scene import locations, BG
        self.dock=dock; self.app=dock.app; self.master_data=self.app.game_master
        self.labels=locations(self.app); self.original=catalog(self.master_data); self.places=landmarks(self.master_data)
        self.title('Choose read-only reference scene');self.geometry('1100x680');self.minsize(760,460);self.transient(self.app);self.configure(bg=BG)
        outer=ttk.Frame(self,padding=12);outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='Choose a reference scene',style='Title.TLabel').pack(anchor='w')
        ttk.Label(outer,text='Browse existing project scenes, named places and interiors, or click any Mojave cell. No location is added to your project.',style='Hint.TLabel',wraplength=700).pack(anchor='w',pady=(0,8))
        bar=ttk.Frame(outer);bar.pack(fill='x');self.query=tk.StringVar(self);self.filter=tk.StringVar(self,value=self.FILTERS[0]);self.forced=None;self.updating=False
        ttk.Label(bar,text='Find location').pack(side='left');self.entry=ttk.Entry(bar,textvariable=self.query);self.entry.pack(side='left',fill='x',expand=True,padx=6)
        choice=ttk.Combobox(bar,textvariable=self.filter,values=self.FILTERS,state='readonly',width=23);choice.pack(side='right');choice.bind('<MouseWheel>',lambda e:'break')
        ttk.Button(bar,text='Clear',command=lambda:self.query.set('')).pack(side='right',padx=4)
        self.count=tk.StringVar(self);ttk.Label(outer,textvariable=self.count,style='Hint.TLabel').pack(anchor='w',pady=4)
        footer=ttk.Frame(outer);footer.pack(side='bottom',fill='x',pady=(8,0))
        self.use_button=ttk.Button(footer,text='Open reference',style='Accent.TButton',command=self.use);self.use_button.pack(side='right');ttk.Button(footer,text='Cancel',command=self.destroy).pack(side='right',padx=6)
        panes=ttk.Panedwindow(outer,orient='horizontal');panes.pack(fill='both',expand=True)
        left=ttk.Frame(panes);right=ttk.Frame(panes,padding=(8,0,0,0));panes.add(left,weight=5);panes.add(right,weight=4)
        self.listing=tk.Listbox(left,bg='#241d30',fg='#eae0f3',selectbackground='#75558e',exportselection=False);scroll=ttk.Scrollbar(left,command=self.listing.yview);self.listing.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.listing.pack(side='left',fill='both',expand=True)
        ttk.Label(right,text='Mojave map',style='Section.TLabel').pack(anchor='w');self.map=MojaveMapPanel(right,self.master_data,self.choose_map);self.map.pack(fill='both',expand=True)
        self.app.tooltips.attach(self.map.canvas,'Click a named place or cell. Scroll to zoom; middle/right drag to pan. Arrow keys select adjacent cells.')
        self.rows=[];self.tokens={k:(search_text(self.master_data,k[1],self.original[k[1]])+' '+v.casefold() if k[0]==-1 else v.casefold()) for k,v in self.labels.items()}
        self.query.trace_add('write',self.changed);self.filter.trace_add('write',self.changed)
        self.listing.bind('<<ListboxSelect>>',self.selection_changed);self.listing.bind('<Double-Button-1>',self.use);self.listing.bind('<Return>',self.use);self.map.canvas.bind('<Double-Button-1>',self.use);self.bind('<Escape>',lambda e:self.destroy())
        self.refresh(dock.source);self.entry.focus_set()

    def selected(self):
        s=self.listing.curselection();return self.rows[s[0]] if s and s[0]<len(self.rows) else None

    def changed(self,*_):
        if not self.updating:self.forced=None;self.refresh(self.selected())

    def visible(self,key,words):
        if not all(t in self.tokens[key] for t in words):return False
        f=self.filter.get();project=key[0]!=-1
        xy=None if project else self.original[key[1]][2]
        if f=='Project scenes':return project
        if f=='Original interiors':return not project and xy is None
        if f=='Named exterior places':return not project and xy in self.places
        if f=='All exterior cells':return not project and xy is not None
        if f=='All scenes':return True
        return project or xy is None or xy in self.places or bool(words) or key==self.forced

    def sort_key(self,key):
        if key[0]!=-1:return (0,self.labels[key].casefold(),(0,0))
        xy=self.original[key[1]][2]
        return (1 if xy in self.places else 2 if xy is None else 3,self.labels[key].casefold() if xy is None or xy in self.places else '',xy or (0,0))

    def refresh(self,selected=None):
        if selected in self.labels and selected[0]==-1 and self.filter.get()==self.FILTERS[0] and not self.query.get():self.forced=selected
        words=self.query.get().casefold().split();self.rows=sorted((k for k in self.labels if self.visible(k,words)),key=self.sort_key)
        self.listing.delete(0,'end')
        if self.rows:self.listing.insert('end',*(self.labels[k] for k in self.rows))
        if selected in self.rows:
            i=self.rows.index(selected);self.listing.selection_set(i);self.listing.activate(i);self.listing.see(i)
        self.count.set(f'{len(self.rows):,} scenes shown • {len(self.places):,} named exterior cells')
        self.selection_changed()

    def choose_map(self,xy):
        r=self.map.cells.get(xy)
        if r is None:return
        key=(-1,r.id)
        if key not in self.labels:return
        self.updating=True
        try:
            self.forced=key
            if key not in self.rows:self.query.set('');self.filter.set(self.FILTERS[0]);self.refresh(key)
            else:
                i=self.rows.index(key);self.listing.selection_clear(0,'end');self.listing.selection_set(i);self.listing.activate(i);self.listing.see(i);self.selection_changed()
        finally:self.updating=False

    def selection_changed(self,event=None):
        key=self.selected();xy=self.original[key[1]][2] if key and key[0]==-1 else None
        if xy!=self.map.selected:self.map.select(xy,focus=not self.updating)
        self.use_button.state(['!disabled'] if key else ['disabled'])

    def use(self,event=None):
        key=self.selected()
        if key is not None and self.dock.load(key):self.destroy()
