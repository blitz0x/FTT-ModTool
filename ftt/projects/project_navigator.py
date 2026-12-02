"""Modeless, project-scoped navigation. UI preferences never enter the mod payload."""
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from preferences import read_settings, update_settings
from window_policy import EditorWindow
from workspace_navigation import targets, open_target, related_targets

LIMIT=40


def route_list(value):
    if not isinstance(value,list):return []
    return list(dict.fromkeys(tuple(r) for r in value if isinstance(r,list) and 1<=len(r)<=4 and all(type(x) in (str,int) for x in r)))[:LIMIT]


class NavigationHistory:
    def __init__(self,app):
        self.app=app;self.scope=None;self.favorites=[];self.recent=[];self.load()
    def load(self):
        scope=str(Path(self.app.project).resolve()) if self.app.project else None
        if scope==self.scope:return
        self.scope=scope;data=read_settings(self.app.preferences_path).get('project_navigation',{})
        saved=data.get(scope,{}) if scope and isinstance(data,dict) else {}
        if not isinstance(saved,dict):saved={}
        self.favorites=route_list(saved.get('favorites'));self.recent=route_list(saved.get('recent'))
    def save(self):
        if not self.scope:return
        data=read_settings(self.app.preferences_path).get('project_navigation',{})
        if not isinstance(data,dict):data={}
        data.pop(self.scope,None);data[self.scope]={'favorites':self.favorites,'recent':self.recent}
        try:update_settings(self.app.preferences_path,project_navigation=dict(list(data.items())[-50:]))
        except OSError as e:self.app.status.set('Could not save navigation preferences: '+str(e))
    def toggle(self,route):
        self.load()
        if route in self.favorites:self.favorites.remove(route)
        else:self.favorites=[route,*self.favorites][:LIMIT]
        self.save()
    def visit(self,route):
        self.load();self.recent=[route,*[r for r in self.recent if r!=route]][:LIMIT];self.save()
    def reset(self):
        # Unnamed sessions do not share navigation history.
        self.scope=None;self.favorites=[];self.recent=[]


def history(app):
    h=getattr(app,'navigation_history',None)
    if h is None:h=app.navigation_history=NavigationHistory(app)
    h.load();return h


class Navigator(EditorWindow):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.title('Project navigator');self.geometry('610x650');self.minsize(400,430)
        self.timer=None;self.signature=None;self.catalog={};self.items={};self.related={};self.history=history(app)
        self.protocol('WM_DELETE_WINDOW',self.destroy);self.bind('<Destroy>',self.cleanup,add='+')
        frame=ttk.Frame(self,padding=12);frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='Project navigator',style='Title.TLabel').pack(anchor='w')
        self.project_label=tk.StringVar(self);ttk.Label(frame,textvariable=self.project_label,style='Hint.TLabel').pack(anchor='w',pady=(0,8))
        top=ttk.Frame(frame);top.pack(fill='x');self.query=tk.StringVar(self);entry=ttk.Entry(top,textvariable=self.query);entry.pack(side='left',fill='x',expand=True);ttk.Button(top,text='Refresh',command=lambda:self.refresh(force=True)).pack(side='left',padx=(6,0))
        from workflow_wizards import TASKS,open_task
        menu=tk.Menu(top,tearoff=False)
        for task in TASKS:menu.add_command(label=task.title,command=lambda k=task.key:open_task(app,k))
        ttk.Menubutton(top,text='+ Create',menu=menu).pack(side='right',padx=(6,0))
        self.scope=tk.StringVar(self,value='All content');scope=ttk.Combobox(frame,textvariable=self.scope,values=('All content','Favorites','Recent'),state='readonly');scope.pack(fill='x',pady=6)
        self.tree=self.make_tree(frame,'Project item',12);self.tree.bind('<<TreeviewSelect>>',self.selection);self.tree.bind('<Double-Button-1>',self.activate);self.tree.bind('<Return>',self.activate)
        bar=ttk.Frame(frame);bar.pack(fill='x',pady=6);self.favorite=ttk.Button(bar,text='Add to favorites',command=self.toggle);self.favorite.pack(side='left');self.open_btn=ttk.Button(bar,text='Open selected',style='Accent.TButton',command=self.activate);self.open_btn.pack(side='right')
        ttk.Label(frame,text='Related content',style='Section.TLabel').pack(anchor='w',pady=(4,0));self.hint=tk.StringVar(self);ttk.Label(frame,textvariable=self.hint,style='Hint.TLabel',wraplength=480).pack(anchor='w')
        self.links=self.make_tree(frame,'Relationship',5);self.links.bind('<Double-Button-1>',self.activate_related);self.links.bind('<Return>',self.activate_related)
        self.query.trace_add('write',self.draw);self.scope.trace_add('write',self.draw);self.refresh(force=True);self.tick();entry.focus_set()
    def make_tree(self,parent,heading,height):
        f=ttk.Frame(parent);f.pack(fill='both',expand=True);tree=ttk.Treeview(f,columns=('kind',),show='tree headings',selectmode='browse',height=height);tree.heading('#0',text=heading);tree.heading('kind',text='Type');tree.column('#0',width=300);tree.column('kind',width=110,stretch=False);scroll=ttk.Scrollbar(f,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');tree.pack(fill='both',expand=True);return tree
    def tick(self):
        self.timer=None
        if not self.winfo_exists():return
        self.refresh();self.timer=self.after(700,self.tick)
    def cleanup(self,event):
        if event.widget is self and self.timer is not None:self.after_cancel(self.timer);self.timer=None
    def refresh(self,force=False):
        a=self.app;self.history.load();sig=(self.history.scope,id(a.world),getattr(a,'workspace_revision',0),id(a.game_master),tuple(self.history.favorites),tuple(self.history.recent))
        if not force and sig==self.signature:return
        self.signature=sig;self.catalog={t.route:t for t in targets(a)};self.project_label.set((a.project.stem if a.project else 'Unnamed project')+' · '+str(len(self.catalog))+' items · stays open across editors');self.draw()
    def selected(self):
        sel=self.tree.selection();return self.items.get(sel[0]) if sel else None
    def draw(self,*_):
        selected=self.selected();opened={self.tree.item(i,'text') for i in self.tree.get_children() if self.tree.item(i,'open')};had_groups=any(i not in self.items for i in self.tree.get_children());self.tree.delete(*self.tree.get_children());self.items={}
        scope=self.scope.get();routes=self.history.favorites if scope=='Favorites' else self.history.recent if scope=='Recent' else self.catalog
        groups={}
        for route in routes:
            t=self.catalog.get(route)
            if not t or not t.matches(self.query.get()):continue
            kind='Locations' if route[0]=='location' else 'Characters' if t.kind in ('NPC','Appearance') else 'Quests & dialogue' if t.kind in ('Quest','Dialogue','Faction') else 'Gameplay' if t.kind=='Gameplay script' else 'Records' if t.kind=='Record' else 'Assets & materials'
            parent=''
            if scope=='All content':
                if kind not in groups:groups[kind]=self.tree.insert('','end',text=kind,open=not had_groups or kind in opened or bool(self.query.get()))
                parent=groups[kind]
            iid=self.tree.insert(parent,'end',text=('★ ' if route in self.history.favorites else '')+t.title,values=(t.kind,));self.items[iid]=route
            if route==selected:self.tree.selection_set(iid);self.tree.see(iid)
        self.selection()
    def selection(self,event=None):
        route=self.selected();self.favorite.state(['!disabled'] if route else ['disabled']);self.open_btn.state(['!disabled'] if route else ['disabled']);self.favorite.configure(text='Remove favorite' if route in self.history.favorites else 'Add to favorites');self.links.delete(*self.links.get_children());self.related={}
        if route:
            for target,reason in related_targets(self.app,route,self.catalog):
                iid=self.links.insert('','end',text=reason+' · '+target.title,values=(target.kind,));self.related[iid]=target.route
        self.hint.set('Double-click a relationship to open it.' if self.related else 'No known direct relationships.' if route else 'Select an item to see its connected project content.')
    def toggle(self):
        route=self.selected()
        if route:self.history.toggle(route);self.draw()
    def navigate(self,route):
        if route is None:return
        if route not in {t.route for t in targets(self.app)}:
            self.app.status.set('That item no longer exists.');self.refresh(force=True);return
        result=open_target(self.app,route)
        if result is not False:self.history.visit(route)
        if self.winfo_exists():self.refresh(force=True)
    def activate(self,event=None):
        self.navigate(self.selected());return 'break'
    def activate_related(self,event=None):
        sel=self.links.selection()
        if sel:self.navigate(self.related.get(sel[0]))
        return 'break'


def open_window(app):
    win=getattr(app,'project_navigator',None)
    if win is not None and win.winfo_exists():win.refresh(force=True);win.deiconify();win.lift();return win
    app.project_navigator=Navigator(app);return app.project_navigator
