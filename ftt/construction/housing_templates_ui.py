"""Direct visual interior creation using reusable original-game layouts."""
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
from collections import Counter
from window_policy import EditorWindow,center_dialog
from guided_workflows import scope
from ftt.construction.housing_templates import catalog,copy_layout,STYLES

class HousingDialog(EditorWindow):
    def __init__(self,app,task=None,route=None,*,on_choose=None,owner=None):
        super().__init__(owner or app);self.app=app;self.on_choose=on_choose;self.owner=owner;self.creation_task=task;self.new_room=route is None;self.route=route;self.project_scope=scope(app);self.world_slot=app.world.world_slot;self.master_data=app.game_master;self.rows=catalog(self.master_data);self.visible=[];self.scene=None;self.layout=None;self.selected_id=None;self.job=None
        title='Choose the inside of your home' if on_choose else 'Create a player home' if task=='home' else 'Create an indoor area' if self.new_room else 'Copy an original layout'
        self.title(title);self.geometry('1100x720');self.minsize(850,580)
        f=ttk.Frame(self,padding=14);f.pack(fill='both',expand=True)
        ttk.Label(f,text=title,style='Title.TLabel').pack(anchor='w')
        ttk.Label(f,text='Choose a ready-built location from the game. Your copy is independent and every object stays editable.',style='Hint.TLabel',wraplength=1000).pack(fill='x',pady=(3,10))
        self.name=tk.StringVar(self,value='My home' if task=='home' else '');self.blank=tk.BooleanVar(self,value=False)
        if self.new_room and not on_choose:
            ttk.Label(f,text='Name shown in the game').pack(anchor='w');ttk.Entry(f,textvariable=self.name).pack(fill='x',pady=(2,4));ttk.Checkbutton(f,text='Start with an empty area instead',variable=self.blank,command=self.toggle_blank).pack(anchor='w',pady=(0,5))
        bar=ttk.Frame(f);bar.pack(side='bottom',fill='x',pady=(8,0));ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');self.submit_button=ttk.Button(bar,text='Use this layout' if on_choose else 'Create & open in World Builder' if self.new_room else 'Copy into empty area',style='Accent.TButton',command=self.submit);self.submit_button.pack(side='right',padx=6)
        self.status=tk.StringVar(self,value='Choose a layout to see its actual 3D preview.');ttk.Label(f,textvariable=self.status,style='Hint.TLabel',wraplength=1000).pack(side='bottom',fill='x',pady=4)
        body=ttk.Panedwindow(f,orient='horizontal');body.pack(fill='both',expand=True);left=ttk.Frame(body,padding=(0,0,8,0));right=ttk.Frame(body);body.add(left,weight=1);body.add(right,weight=3)
        ttk.Label(left,text='Original game layouts',style='Section.TLabel').pack(anchor='w');self.category=tk.StringVar(self,value='Suggested housing' if any(r[2]!='Other interiors' for r in self.rows) else 'All original interiors');self.categories=['Suggested housing',*[s for s,_ in STYLES],'All original interiors'];self.filter=ttk.Combobox(left,textvariable=self.category,values=self.categories,state='readonly');self.filter.pack(fill='x',pady=(4,5));self.filter.bind('<<ComboboxSelected>>',lambda e:self.refresh())
        self.query=tk.StringVar(self);ttk.Label(left,text='Search by name').pack(anchor='w');self.search=ttk.Entry(left,textvariable=self.query);self.search.pack(fill='x',pady=(2,5));self.query.trace_add('write',lambda *_:self.refresh())
        lf=ttk.Frame(left);lf.pack(fill='both',expand=True);self.list=tk.Listbox(lf,exportselection=False,width=34,bg='#171b22',fg='#dce4ed',selectbackground='#345970',selectforeground='#ffffff',highlightthickness=0);scroll=ttk.Scrollbar(lf,orient='vertical',command=self.list.yview);self.list.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.list.pack(side='left',fill='both',expand=True);self.list.bind('<<ListboxSelect>>',self.selection_changed);self.result_count=tk.StringVar(self);ttk.Label(left,textvariable=self.result_count,style='Hint.TLabel').pack(anchor='w',pady=(4,0))
        ttk.Label(right,text='Layout preview',style='Section.TLabel').pack(anchor='w');self.detail=tk.StringVar(self);ttk.Label(right,textvariable=self.detail,style='Hint.TLabel',wraplength=650).pack(fill='x',pady=(4,5));self.preview_host=ttk.Frame(right);self.preview_host.pack(fill='both',expand=True);self.placeholder=ttk.Label(self.preview_host,text='Choose a location on the left.',style='Hint.TLabel');self.placeholder.pack(expand=True)
        self.refresh();center_dialog(self,owner or app);self.transient(owner or app);self.grab_set();self.bind('<Escape>',lambda e:self.destroy());self.protocol('WM_DELETE_WINDOW',self.destroy)
    def current(self):return scope(self.app)==self.project_scope and self.app.game_master is self.master_data and self.app.world.world_slot==self.world_slot
    def clear_preview(self):
        if self.scene is not None:self.scene.destroy();self.scene=None
        self.layout=None;self.selected_id=None;self.detail.set('');self.placeholder.pack(expand=True)
    def refresh(self):
        if self.job is not None:self.after_cancel(self.job);self.job=None
        old=self.selected_id;self.clear_preview();self.list.delete(0,'end');words=self.query.get().casefold().split();cat=self.category.get();self.visible=[r for r in self.rows if (cat=='All original interiors' or (cat=='Suggested housing' and r[2]!='Other interiors') or r[2]==cat) and all(w in (' '.join(r[1:])).casefold() for w in words)]
        if cat=='Suggested housing' and not words:
            # A manageable starter selection, with full lists in the category filters.
            self.visible=[r for title,_ in STYLES for r in [v for v in self.visible if v[2]==title][:4]]
        self.result_count.set(f'{len(self.visible):,} matching layouts');counts=Counter(r[1] for r in self.visible)
        for cid,name,style,edid in self.visible:self.list.insert('end',name if counts[name]==1 else f'{name} · {edid}')
        if self.visible and not self.blank.get():
            i=next((i for i,r in enumerate(self.visible) if r[0]==old),0);self.list.selection_set(i);self.list.see(i);self.selection_changed()
        else:self.status.set('No original layouts available. Check Game setup and reload game data.' if not self.rows else 'No matching layouts. Try All original interiors or clear the search.');self.update_button()
    def selection_changed(self,*_):
        if self.blank.get():return
        sel=self.list.curselection()
        if not sel:return
        cid=self.visible[sel[0]][0]
        if self.selected_id==cid and self.layout is not None:return
        if self.job is not None:self.after_cancel(self.job)
        self.clear_preview();self.update_button();self.status.set('Loading the selected original layout…');self.job=self.after(120,lambda:self.load(cid))
    def load(self,cid):
        self.job=None
        if not self.current() or self.blank.get():return
        try:
            plan=copy_layout(self.master_data,cid);row=next(r for r in self.visible if r[0]==cid)
            from vanilla_interior_ui import EmbeddedOriginalScene
            refs=[dict(o,ref=o['slot'],disabled=False,movable=False) for o in plan.objects]
            vals={k:tk.StringVar(self.preview_host,value='160' if k=='distance' else '0') for k in ('x','y','z','angle','distance','turn')}
            route=SimpleNamespace(manager=self.preview_host,app=self.app,embedded=True,npc_mode=True,preview_mode=True,npc_name='',values=vals,labels={'cell':tk.StringVar(self.preview_host,value=row[1])},moves={},manual_landing=None)
            self.scene=EmbeddedOriginalScene(route,cid,None,project_scene=(refs,None));self.placeholder.pack_forget();self.scene.pack(fill='both',expand=True);self.scene.cut.set(True);self.scene.plane.set(str(plan.spawn[2]-8));self.scene.cut_height.set('180');self.scene.bind('<Map>',lambda e:self.scene.schedule() if self.scene and e.widget is self.scene else None,add='+');self.scene.schedule()
            self.layout=plan;self.selected_id=cid;self.detail.set(f'{row[1]} · {len(plan.objects)} editable objects · approx. {round(plan.span[0])} × {round(plan.span[1])} game units (object origins)');self.status.set('Use this layout, then choose the indoor entrance in the home wizard.' if self.on_choose else 'Original layout preserved. Review arrivals and navigation after creation.')
        except (ValueError,OSError,KeyError,TypeError,tk.TclError) as exc:self.clear_preview();self.status.set(str(exc))
        self.update_button()
    def update_button(self):self.submit_button.state(['!disabled'] if self.blank.get() or self.layout is not None else ['disabled'])
    def toggle_blank(self):
        if self.blank.get():
            if self.job is not None:self.after_cancel(self.job);self.job=None
            self.clear_preview();self.status.set('An empty location will be created.');self.list.configure(state='disabled');self.filter.configure(state='disabled');self.search.configure(state='disabled')
        else:self.list.configure(state='normal');self.filter.configure(state='readonly');self.search.configure(state='normal');self.refresh()
        self.update_button()
    def submit(self):
        if not self.current():self.status.set('The project or game data changed. Reopen this window.');return False
        a=self.app;p=self.layout
        if self.on_choose:
            if p is None:return False
            callback=self.on_choose;self.destroy();callback(p);return True
        if not self.blank.get() and p is None:self.status.set('Choose a layout first.');return False
        try:
            if self.new_room:
                if not self.name.get().strip():raise ValueError('Give your location a name first.')
                if not a.locations.create_interior(self.name.get(),None if self.blank.get() else p.objects,spawn=None if self.blank.get() else p.spawn,ambient=None if self.blank.get() else p.ambient):raise ValueError('Finish any active edit before creating the location.')
            else:
                if not a.locations.open(self.route[1:]):raise ValueError('Could not open this location.')
                ed=a.interior_window;c=ed.cell()
                if not c or c['objects']:raise ValueError('Only empty interiors can receive a layout.')
                from ftt.navigation.auto_interior_nav import seed
                from processing import processing
                draft=dict(c,objects=p.objects,spawn=p.spawn,ambient=p.ambient)
                from interiors import expand,extent,required_extent
                expand(draft,max(extent(c),required_extent(p.objects,p.spawn)))
                with processing(self,'Generating editable navigation…'):nav_note=seed(draft,self.master_data,a.world)
                def apply():c.update(draft)
                if not ed.commit('Copy original layout',apply):return False
                ed.fit();a.queue_project_autosave()
            ed=a.interior_window
            if p is not None and not self.blank.get() and ed and ed.cell():ed.plane.set(str(p.spawn[2]-8));ed.cut_height.set('180');ed.cut.set(True);ed.schedule()
        except (ValueError,KeyError,TypeError) as exc:self.status.set(str(exc));return False
        self.destroy();a.queue_project_autosave()
        if not self.new_room:a.status.set('Layout copied. '+nav_note+' Connect a door before playtesting.')
        return True
    def destroy(self):
        if self.job is not None:self.after_cancel(self.job);self.job=None
        if self.scene is not None:self.scene.destroy();self.scene=None
        super().destroy()
        if self.owner and self.owner.winfo_exists():self.owner.grab_set()
