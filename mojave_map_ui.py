"""Read-only, selectable Mojave cell map, shared by travel and location browsing."""
from window_policy import EditorWindow
from original_locations import landmarks, exterior_title, major_landmark
import tkinter as tk
from tkinter import ttk
import math

class MojaveMapPanel(ttk.Frame):
    def __init__(self,parent,master,on_select=None,selected=None,changed=None):
        super().__init__(parent);self.game_master=master;self.cells=getattr(master,'mojave_cells',{});self.places=landmarks(master);self.on_select=on_select;self.selected=selected;self.changed=set(changed or ());self.included=set();self.scale=8.;self.center=[0.,0.];self.drag=None;self.marker_hits=[];self.initial=True
        bar=ttk.Frame(self);bar.pack(fill='x',pady=(0,4));ttk.Button(bar,text='Fit places',command=self.fit_places).pack(side='left');ttk.Button(bar,text='Fit all cells',command=self.fit).pack(side='left',padx=4);ttk.Button(bar,text='−',width=3,command=lambda:self.zoom_center(.8)).pack(side='right');ttk.Button(bar,text='+',width=3,command=lambda:self.zoom_center(1.25)).pack(side='right',padx=2)
        self.canvas=tk.Canvas(self,bg='#11171d',highlightthickness=1,highlightbackground='#3b4956',takefocus=True);self.canvas.pack(fill='both',expand=True);self.canvas.bind('<Configure>',self.resize);self.canvas.bind('<Button-1>',self.pick);self.canvas.bind('<MouseWheel>',self.zoom);self.canvas.bind('<Button-4>',self.zoom);self.canvas.bind('<Button-5>',self.zoom)
        for n in (2,3):self.canvas.bind(f'<Button-{n}>',self.start_drag);self.canvas.bind(f'<B{n}-Motion>',self.pan)
        for key,dx,dy in [('Left',-1,0),('Right',1,0),('Up',0,1),('Down',0,-1)]:self.canvas.bind('<'+key+'>',lambda e,x=dx,y=dy:self.step(x,y))
        self.canvas.bind('<plus>',lambda e:self.zoom_center(1.25));self.canvas.bind('<minus>',lambda e:self.zoom_center(.8))
        self.status=tk.StringVar(self);ttk.Label(self,textvariable=self.status,style='Hint.TLabel',wraplength=420).pack(fill='x',pady=(4,0));ttk.Label(self,text='Blue: named place   Large: major landmark   Green: project area   Gold: selected',style='Hint.TLabel',wraplength=420).pack(fill='x')
    def resize(self,e):
        if self.initial and e.width>60 and e.height>60:
            self.initial=False;self.fit_places()
            if self.selected in self.cells:self.select(self.selected,focus=True)
        else:self.draw()
    def fit_bounds(self,coords):
        if coords:
            xs,ys=zip(*coords);self.center=[(min(xs)+max(xs)+1)/2,(min(ys)+max(ys)+1)/2];self.scale=max(.5,min(40,(self.canvas.winfo_width()-40)/(max(xs)-min(xs)+1),(self.canvas.winfo_height()-40)/(max(ys)-min(ys)+1)))
        self.draw()
    def fit(self):self.fit_bounds(list(self.cells))
    def fit_places(self):self.fit_bounds(list(self.places) or list(self.cells))
    def xy(self,x,y):return ((x-self.center[0])*self.scale+self.canvas.winfo_width()/2,(self.center[1]-y)*self.scale+self.canvas.winfo_height()/2)
    def coords(self,x,y):return ((x-self.canvas.winfo_width()/2)/self.scale+self.center[0],self.center[1]-(y-self.canvas.winfo_height()/2)/self.scale)
    def name(self,coords):return exterior_title(self.game_master,coords)
    def draw(self):
        if not self.winfo_exists():return
        c=self.canvas;c.delete('all');self.marker_hits=[];w,h=c.winfo_width(),c.winfo_height();s=self.scale
        for x,y in self.cells:
            px,py=self.xy(x,y+1)
            if px+s<0 or py+s<0 or px>w or py>h:continue
            selected=(x,y)==self.selected;edited=(x,y) in self.changed
            c.create_rectangle(px,py,px+s,py+s,fill='#95743b' if selected else '#38634e' if edited else '#293b36' if (x,y) in self.included else '#293b42',outline='#77ab99' if (x,y) in self.included and not selected else '#151b22' if s>=4 else '',width=1)
            if s>=44:c.create_text(px+3,py+3,text=f'{x},{y}',anchor='nw',fill='#f0e6cd' if selected else '#a4b5bd',font=('Segoe UI',8))
        # Draw markers after the cell grid; use actual world coordinates.
        labels=[];markers=[]
        for cell,items in self.places.items():
            for name,x,y in items:
                px,py=self.xy(x/4096,y/4096)
                if 0<=px<=w and 0<=py<=h:markers.append((cell,name,px,py))
        markers.sort(key=lambda v:(v[0]!=self.selected,not major_landmark(v[1]),v[1].casefold()))
        for cell,name,px,py in markers:
            selected=cell==self.selected;col='#f0c57b' if selected else '#91d3ae' if cell in self.changed or cell in self.included else '#b8e6fa' if major_landmark(name) else '#8bc9e5';radius=5 if selected or major_landmark(name) else 3
            if major_landmark(name):c.create_oval(px-8,py-8,px+8,py+8,outline=col,width=1)
            c.create_oval(px-radius,py-radius,px+radius,py+radius,fill=col,outline='#11171d');self.marker_hits.append((px,py,cell))
        for cell,name,px,py in markers:
            selected=cell==self.selected
            # Avoid clutter at overview scale, always prioritize the selected cell.
            major=major_landmark(name);item=c.create_text(px+(10 if major else 7),py-5,text=name,anchor='sw',fill='#f1d49f' if selected else '#e2f3ff' if major else '#c9e1ed',font=('Segoe UI',10 if major else 9,'bold' if selected or major else 'normal'))
            b=c.bbox(item)
            if b and (b[2]>w or b[1]<0 or any(b[0]<q[2]+3 and b[2]+3>q[0] and b[1]<q[3]+2 and b[3]+2>q[1] for q in labels)):c.delete(item)
            elif b:labels.append(b)
        if self.selected in self.cells:
            x,y=self.selected;px,py=self.xy(x,y+1);c.create_rectangle(px,py,px+s,py+s,outline='#f0c57b',width=2)
        self.status.set(self.name(self.selected) if self.selected in self.cells else f'{sum(len(v) for v in self.places.values()):,} places · {len(self.cells):,} cells · click a place or cell')
    def select(self,cell,focus=False,notify=False):
        self.selected=cell if cell in self.cells else None
        if self.selected is not None and focus:
            x,y=self.selected;self.center=[x+.5,y+.5];self.scale=max(self.scale,24)
        self.draw()
        if notify and self.selected is not None and self.on_select:self.on_select(self.selected)
    def pick(self,e):
        self.canvas.focus_set();x,y=self.coords(e.x,e.y);key=math.floor(x),math.floor(y)
        hits=[(math.hypot(e.x-px,e.y-py),cell) for px,py,cell in self.marker_hits if math.hypot(e.x-px,e.y-py)<=7]
        if hits:key=min(hits)[1]
        if key in self.cells:self.select(key,notify=True)
    def step(self,dx,dy):
        if self.selected in self.cells:
            x,y=self.selected;key=(x+dx,y+dy)
            if key in self.cells:self.select(key,focus=True,notify=True)
        else:self.center[0]+=dx;self.center[1]+=dy;self.draw()
        return 'break'
    def start_drag(self,e):self.drag=(e.x,e.y)
    def pan(self,e):
        if self.drag:
            x,y=self.drag;self.center[0]-=(e.x-x)/self.scale;self.center[1]+=(e.y-y)/self.scale;self.drag=(e.x,e.y);self.draw()
    def zoom_center(self,factor):self.scale=max(.5,min(120,self.scale*factor));self.draw();return 'break'
    def zoom(self,e):
        before=self.coords(e.x,e.y);self.scale=max(.5,min(120,self.scale*(1.25 if getattr(e,'num',0)==4 or getattr(e,'delta',0)>0 else .8)));after=self.coords(e.x,e.y);self.center[0]+=before[0]-after[0];self.center[1]+=before[1]-after[1];self.draw();return 'break'

class MojaveMap(EditorWindow):
    """Modal chooser kept compatible with Travel's existing callback contract."""
    def __init__(self,parent,master,accept,selected=None,app=None,next_3d=False):
        super().__init__(parent);self.game_master=master;self.cells=getattr(master,'mojave_cells',{});self.accept=accept;self.app=app;self.previous=self.grab_current();self.title('Choose Mojave location');self.geometry('850x690');self.minsize(500,400);self.protocol('WM_DELETE_WINDOW',self.close);self.grab_set()
        header=ttk.Frame(self,padding=8);header.pack(fill='x');ttk.Label(header,text='Choose a Mojave location',style='Title.TLabel').pack(anchor='w');ttk.Label(header,text='Click a named place or cell. Scroll to zoom; middle/right drag to pan. '+('Continue in 3D to choose the exact position. Double-click to continue in 3D.' if next_3d else ('Preview the selected cell in 3D before using it. ' if app is not None else '')+'This selects an area, not an exact position. Double-click to use the selection.'),style='Hint.TLabel',wraplength=750).pack(anchor='w')
        footer=ttk.Frame(self,padding=8);footer.pack(side='bottom',fill='x');ttk.Button(footer,text='Cancel',command=self.close).pack(side='right');self.use=ttk.Button(footer,text='Choose position in 3D…' if next_3d else 'Use location',style='Accent.TButton',command=self.choose);self.use.pack(side='right',padx=6);self.preview_btn=ttk.Button(footer,text='Preview selected cell in 3D…',command=self.preview);self.preview_btn.pack(side='left') if app is not None else None;self.preview_status=tk.StringVar(self);ttk.Label(footer,textvariable=self.preview_status,style='Hint.TLabel',wraplength=220).pack(side='left',padx=4)
        self.panel=MojaveMapPanel(self,master,self.changed,selected);self.panel.pack(fill='both',expand=True,padx=8);self.canvas=self.panel.canvas;self.canvas.bind('<Double-Button-1>',lambda e:self.choose());self.bind('<Escape>',lambda e:self.close());self.bind('<Return>',lambda e:self.choose());self.changed(selected)
    @property
    def selected(self):return self.panel.selected
    @selected.setter
    def selected(self,value):self.panel.select(value);self.changed(value)
    def changed(self,cell):
        self.use.state(['!disabled'] if cell in self.cells else ['disabled']);self.preview_btn.state(['!disabled'] if cell in self.cells and self.app is not None else ['disabled']);self.preview_status.set('')
    def preview(self):
        if self.app is None or self.selected not in self.cells:return
        from types import SimpleNamespace
        from vanilla_interior_ui import VanillaInteriorPicker
        from window_policy import center_dialog
        xy=self.selected;cid=self.cells[xy].id
        vals={k:tk.StringVar(self,value='160' if k=='distance' else '0') for k in ('x','y','z','angle','distance','turn')}
        route=SimpleNamespace(manager=self,app=self.app,npc_mode=True,preview_mode=True,npc_name='',values=vals,labels={'cell':tk.StringVar(self,value=self.panel.name(xy))},moves={},manual_landing=None)
        try:
            win=VanillaInteriorPicker(route,cid,None,mojave=xy);win.transient(self);center_dialog(win,self);return win
        except (ValueError,OSError,TypeError) as exc:self.preview_status.set('Cannot preview: '+str(exc))
    def choose(self):
        if self.selected in self.cells:coords=self.selected;self.close();self.accept(coords)
    def close(self):
        self.destroy()
        if self.previous and self.previous.winfo_exists():self.previous.grab_set()
