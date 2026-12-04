"""Modeless cell overview, selection and navigation for custom worldspaces."""
import math
import tkinter as tk
from tkinter import ttk
from design_ui import BG,FG,ACC,MUTED
from window_policy import EditorWindow
from cell_planner import CellIndex,bounds,focus_region


def open_planner(app):
    existing=getattr(app,'cell_planner_window',None)
    if existing is not None and existing.winfo_exists():
        existing.refresh();existing.lift();existing.focus_set();return existing
    app.cell_planner_window=CellPlanner(app)
    return app.cell_planner_window


class CellPlanner(EditorWindow):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.title('World Builder · Cell planner');self.geometry('1000x730');self.minsize(690,480)
        self.area=(0,0,0,0);self.anchor=None;self.gridbox=None;self.slot=None;self.signature=None;self.choices={};self.index=None;self.data=None
        outer=ttk.Frame(self,padding=12);outer.pack(fill='both',expand=True)
        bar=ttk.Frame(outer);bar.pack(fill='x');ttk.Label(bar,text='Worldspace',style='Section.TLabel').pack(side='left',padx=(0,8))
        self.world_choice=tk.StringVar(self);self.selector=ttk.Combobox(bar,textvariable=self.world_choice,state='readonly',width=35);self.selector.pack(side='left',fill='x',expand=True);self.selector.bind('<<ComboboxSelected>>',self.choose)
        self.mode=tk.StringVar(self,value='Object density');m=ttk.Combobox(bar,textvariable=self.mode,values=('Object density','Terrain elevation','Saved navigation','Water cells'),state='readonly',width=19);m.pack(side='left',padx=6);m.bind('<<ComboboxSelected>>',lambda e:self.draw())
        ttk.Button(bar,text='Refresh',command=self.refresh).pack(side='right')
        ttk.Label(outer,text='Click a cell or drag a rectangle. Double-click a cell to open it in the 3D editor.',style='Hint.TLabel',wraplength=850).pack(anchor='w',pady=(7,6))
        body=ttk.Frame(outer);body.pack(fill='both',expand=True)
        self.canvas=tk.Canvas(body,bg='#10151b',highlightthickness=0,width=600,height=550);
        side=ttk.Frame(body,padding=(10,0));side.pack(side='right',fill='y');side.configure(width=275);side.pack_propagate(False);self.canvas.pack(side='left',fill='both',expand=True)
        self.summary=tk.StringVar(self);ttk.Label(side,textvariable=self.summary,justify='left',wraplength=250).pack(anchor='w',pady=(0,8))
        ttk.Button(side,text='Focus selected cells in 3D',command=self.focus_area,style='Accent.TButton').pack(fill='x',pady=2)
        ttk.Button(side,text='Isolate selected cells in 3D',command=self.isolate_area).pack(fill='x',pady=2)
        ttk.Button(side,text='Show all references',command=self.clear_region).pack(fill='x',pady=2)
        ttk.Button(side,text='Select all references in area',command=self.select_area).pack(fill='x',pady=2)
        ttk.Button(side,text='Select whole world',command=self.whole).pack(fill='x',pady=2)
        ttk.Label(side,text='Placed references in selection',style='Section.TLabel').pack(anchor='w',pady=(12,3))
        self.query=tk.StringVar(self);ttk.Entry(side,textvariable=self.query).pack(fill='x');self.query.trace_add('write',lambda *_:self.list_rows())
        self.rows=tk.Listbox(side,bg=BG,fg=FG,selectbackground='#385b74',exportselection=False,highlightthickness=0);sb=ttk.Scrollbar(side,command=self.rows.yview);self.rows.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');self.rows.pack(fill='both',expand=True,pady=4)
        self.rows.bind('<Double-Button-1>',lambda e:self.focus_reference());self.rows.bind('<Return>',lambda e:self.focus_reference());ttk.Button(side,text='Focus selected reference',command=self.focus_reference).pack(fill='x')
        self.note=tk.StringVar(self);ttk.Label(outer,textvariable=self.note,style='Hint.TLabel',wraplength=850).pack(anchor='w',pady=(5,0))
        self.canvas.bind('<Configure>',lambda e:self.draw());self.canvas.bind('<Button-1>',self.press);self.canvas.bind('<B1-Motion>',self.motion);self.canvas.bind('<ButtonRelease-1>',self.release);self.canvas.bind('<Double-Button-1>',self.double)
        self.bind('<FocusIn>',self.check_refresh,add='+');self.refresh()

    def source(self):
        w=self.app.world
        return {w.world_slot:vars(w),**{int(k):v for k,v in w.other_worlds.items()}}

    def current_signature(self):
        return (id(self.app.world),getattr(self.app,'workspace_revision',0),str(getattr(self.app,'project',None)))

    def check_refresh(self,event=None):
        if self.signature!=self.current_signature():self.refresh()

    def refresh(self):
        from core import World
        from multiworld import META
        source=self.source();self.choices={f'{d["name"]}  ·  {d["edid"]}':slot for slot,d in sorted(source.items()) if not d.get('draft_anchor')}
        self.selector.configure(values=list(self.choices));self.signature=self.current_signature()
        if not self.choices:
            self.data=self.index=None;self.slot=None;self.world_choice.set('');self.summary.set('Create an outdoor area first.');self.note.set('No custom exterior is available.');self.rows.delete(0,'end');self.draw();return
        if self.slot not in self.choices.values():self.slot=self.app.world.world_slot if self.app.world.world_slot in self.choices.values() else next(iter(self.choices.values()));self.area=(0,0,0,0)
        self.world_choice.set(next(k for k,v in self.choices.items() if v==self.slot));d=source[self.slot]
        self.data=self.app.world if self.slot==self.app.world.world_slot else World(**{k:v for k,v in d.items() if k not in META},world_slot=self.slot)
        self.index=CellIndex(self.data);self.area=tuple(min(b-1,max(0,v)) for v,b in zip(self.area,self.data.dimensions*2));self.update_area();self.draw()

    def choose(self,event=None):
        self.slot=self.choices.get(self.world_choice.get());self.area=(0,0,0,0);self.refresh()

    def draw(self):
        c=self.canvas;c.delete('all');self.gridbox=None
        if self.data is None:return
        w=self.data;step=max(1,min((c.winfo_width()-58)/w.size,(c.winfo_height()-58)/w.height_cells));side=step*w.height_cells;ox=(c.winfo_width()-step*w.size)/2;oy=(c.winfo_height()-side)/2;self.gridbox=(ox,oy,step)
        mode=self.mode.get();heights=[w.heights[y*32+16][x*32+16] for y in range(w.height_cells) for x in range(w.size)] if mode=='Terrain elevation' else []
        lo=min(heights,default=0);hi=max(heights,default=0);peak=max((len(v) for v in self.index.by_cell.values()),default=1)
        for y in range(w.height_cells):
            for x in range(w.size):
                count=len(self.index.by_cell.get((x,y),()));key=f'{x},{y}';xx=ox+x*step;yy=oy+(w.height_cells-1-y)*step
                if mode=='Object density':
                    t=math.log1p(count)/math.log1p(max(1,peak));col='#%02x%02x%02x'%(int(31+44*t),int(43+120*t),int(51+147*t))
                elif mode=='Terrain elevation':
                    t=(heights[y*w.size+x]-lo)/max(1,hi-lo);col='#%02x%02x%02x'%(int(49+141*t),int(66+114*t),int(68+92*t))
                elif mode=='Saved navigation':col='#397e62' if key in self.index.nav else '#28333d'
                else:col='#397d9d' if key in self.index.water else '#28333d'
                c.create_rectangle(xx,yy,xx+step,yy+step,fill=col,outline='#182028')
                if step>=30 and count and mode=='Object density':c.create_text(xx+step/2,yy+step/2,text=str(count),fill=FG,font=('Segoe UI',9))
        x0,y0,x1,y1=self.area;c.create_rectangle(ox+x0*step,oy+(w.height_cells-1-y1)*step,ox+(x1+1)*step,oy+(w.height_cells-y0)*step,outline='#ffd78b',width=3,tags='selection')
        interval=max(1,math.ceil(30/max(step,1)))
        for i in range(0,w.size,interval):
            c.create_text(ox+(i+.5)*step,oy+side+12,text=str(i),fill=MUTED)
        for i in range(0,w.height_cells,interval):
            c.create_text(ox-13,oy+(w.height_cells-i-.5)*step,text=str(i),fill=MUTED)
        c.create_text(ox,oy-13,text='N ↑',anchor='w',fill=FG)

    def point(self,event,clamp=False):
        if self.gridbox is None:return None
        ox,oy,step=self.gridbox;s=self.data.height_cells;x=math.floor((event.x-ox)/step);y=s-1-math.floor((event.y-oy)/step)
        if clamp:return min(self.data.size-1,max(0,x)),min(s-1,max(0,y))
        if 0<=x<self.data.size and 0<=y<s:return x,y

    def press(self,event):
        self.anchor=self.point(event)
        if self.anchor is not None:self.area=bounds(self.anchor,self.anchor);self.draw()

    def motion(self,event):
        if self.anchor is not None:
            self.area=bounds(self.anchor,self.point(event,True));self.canvas.delete('selection');ox,oy,step=self.gridbox;x0,y0,x1,y1=self.area;s=self.data.height_cells;self.canvas.create_rectangle(ox+x0*step,oy+(s-1-y1)*step,ox+(x1+1)*step,oy+(s-y0)*step,outline='#ffd78b',width=3,tags='selection')

    def release(self,event):
        if self.anchor is not None:self.area=bounds(self.anchor,self.point(event,True));self.anchor=None;self.update_area();self.draw()

    def double(self,event):
        p=self.point(event)
        if p is not None:self.anchor=None;self.area=bounds(p,p);self.update_area();self.draw();self.focus_area()

    def whole(self):
        if self.data is not None:self.area=(0,0,self.data.size-1,self.data.height_cells-1);self.update_area();self.draw()

    def update_area(self):
        if self.index is None:return
        cells,objects,water,nav=self.index.counts(self.area);x0,y0,x1,y1=self.area
        self.summary.set(f'{self.data.size} × {self.data.height_cells} cells · {self.index.total:,} references\nSelection: ({x0}, {y0}) – ({x1}, {y1})\n{cells:,} cells · {objects:,} references\n{water:,} water cells · {nav:,} saved nav drafts')
        from world_allocation import stats
        capacity=stats(self.app.world)
        from paged_terrain import PagedTerrain
        cache_note=''
        if isinstance(self.data.heights,PagedTerrain):
            stats=self.data.heights.stats();cache_note=f' Terrain paging: {stats["resident"]:,}/{stats["total"]:,} decoded cells (limit {stats["capacity"]}).'
        self.note.set(f'{len(self.source())} project worldspaces · {capacity["pages_used"]:,} of {capacity["pages_used"]+capacity["pages_available"]:,} shared dynamic FormID pages reserved (including overflow references). Counts use placed reference origins. Generated entrances, NPC placements and export-time navmesh are not counted. Isolate hides ordinary references outside this area in 3D only. It is not an edit lock. Explicitly selected references remain visible.'+cache_note)
        self.list_rows()

    def list_rows(self):
        self.rows.delete(0,'end');self.row_slots=[]
        if self.index is None:return
        entries=getattr(self.app.game_master,'entries',{});q=self.query.get().strip().casefold();labels=[]
        for i in self.index.indices(self.area):
            o=self.data.objects[i];e=entries.get(o['base']);label=f'{o["slot"]:05} | {e.edid if e else hex(o["base"])}'
            if q in label.casefold():self.row_slots.append(o['slot']);labels.append(label)
        if labels:self.rows.insert('end',*labels)

    def enter(self):
        if self.slot is None:return False
        if self.signature!=self.current_signature():
            self.refresh();self.app.status.set('World changed; review the refreshed cell selection and retry.');return False
        if self.slot is None:return False
        if self.app.locations.busy():self.app.status.set('Finish the active edit before opening cells.');return False
        return self.app.locations.open((self.slot,-1))

    def focus_area(self):
        if not self.enter():return
        a=self.app;a.view.region.clear();a.selected=None;a.tool.set('Select');a.mode.set('3D terrain');self.prefetch_area(a.world);focus_region(a.view.camera,a.world,self.area);a.refresh_objects();a.redraw();a.lift();a.canvas.focus_set()

    def isolate_area(self):
        if not self.enter():return
        a=self.app;a.selected=None;a.tool.set('Select');a.mode.set('3D terrain');a.view.region.set(a.world,self.area);self.prefetch_area(a.world);focus_region(a.view.camera,a.world,self.area);a.refresh_objects();a.redraw();a.lift();a.canvas.focus_set();a.status.set('Regional view: ordinary references outside the selected cells are hidden. Terrain and travel context remain available.')

    def prefetch_area(self,world):
        from paged_terrain import PagedTerrain
        if isinstance(world.heights,PagedTerrain):
            world.heights.prefetch(self.area)
            if self.data is not None and self.data.heights is world.heights:self.update_area()

    def clear_region(self):
        self.app.clear_region()

    def select_area(self):
        if not self.enter():return
        a=self.app;a.view.region.clear();a.tool.set('Select');a.select_many(CellIndex(a.world).indices(self.area));a.refresh_objects();focus_region(a.view.camera,a.world,self.area);a.mode.set('3D terrain');a.redraw();a.lift();a.canvas.focus_set()

    def focus_reference(self):
        selected=self.rows.curselection()
        if not selected:return
        slot=self.row_slots[selected[0]]
        if not self.enter():return
        a=self.app;i=next((i for i,o in enumerate(a.world.objects) if o['slot']==slot),None)
        if i is None:self.refresh();return
        a.view.region.clear();a.selected=i;a.tool.set('Select');a.refresh_objects();a.focus_object();a.lift();a.canvas.focus_set()
