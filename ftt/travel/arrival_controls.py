"""Inline, draft-only arrival editor. Screen north is +Y; game facing zero is +Y."""
import math
import tkinter as tk
from tkinter import ttk
from ftt.travel.landing_visual import local_preview


def point(p):
    return dict(x=p[0],y=p[1],z=p[2],angle=math.degrees(p[5])%360)


def heading(x,y,tx,ty):
    return math.degrees(math.atan2(tx-x,ty-y))%360


class ArrivalControls(ttk.Frame):
    def __init__(self,parent,change,edit,stacked=False):
        super().__init__(parent);self.change=change;self.edit=edit;self.data=None;self.projection=None;self.drag=None
        self.columnconfigure(0,weight=3);self.columnconfigure(1,weight=2);self.rowconfigure(0,weight=1)
        self.canvas=tk.Canvas(self,bg='#111820',height=170,width=260,highlightthickness=0,cursor='crosshair');self.canvas.grid(row=0,column=0,columnspan=2 if stacked else 1,sticky='nsew',padx=(0,0 if stacked else 8))
        self.canvas.bind('<Configure>',lambda e:self.draw());self.canvas.bind('<Button-1>',self.press);self.canvas.bind('<B1-Motion>',self.move);self.canvas.bind('<ButtonRelease-1>',self.release);self.canvas.bind('<Button-3>',lambda e:self.aim(e));self.canvas.bind('<Double-Button-1>',lambda e:self.release(e))
        self.tools=ttk.Frame(self);self.tools.grid(row=1 if stacked else 0,column=0 if stacked else 1,columnspan=2 if stacked else 1,sticky='nsew');self.mode=tk.StringVar(self,value='Move');self.info=tk.StringVar(self,value='Choose a door')
        ttk.Label(self.tools,textvariable=self.info,style='Hint.TLabel').pack(anchor='w')
        modes=ttk.Frame(self.tools);modes.pack(fill='x',pady=2);self.widgets=[]
        for mode in ('Move','Face'):
            b=ttk.Radiobutton(modes,text=mode,variable=self.mode,value=mode);b.pack(side='left');self.widgets.append(b)
        grid=ttk.Frame(self.tools);grid.pack(fill='x');self.vars={k:tk.StringVar(self) for k in ('x','y','z','angle')}
        for i,(key,label) in enumerate((('x','X'),('y','Y'),('z','Z'),('angle','Facing °'))):
            row,col=divmod(i,2);ttk.Label(grid,text=label).grid(row=row,column=col*2,sticky='w',padx=(0,3));e=ttk.Entry(grid,textvariable=self.vars[key],width=8);e.grid(row=row,column=col*2+1,sticky='ew',padx=(0,4),pady=2);e.bind('<Return>',lambda ev:self.apply_fields());self.widgets.append(e)
        for col in (1,3):grid.columnconfigure(col,weight=1)
        row=ttk.Frame(self.tools);row.pack(fill='x',pady=2)
        for label,fn in (('−45°',lambda:self.rotate(-45)),('+45°',lambda:self.rotate(45)),('180°',lambda:self.rotate(180)),('Apply values',self.apply_fields)):
            b=ttk.Button(row,text=label,command=fn,style='Compact.TButton');b.pack(side='left',padx=(0,2));self.widgets.append(b)
        row=ttk.Frame(self.tools);row.pack(fill='x',pady=2)
        for label,fn in (('Other side',self.other_side),('Face away',self.away),('Reset',lambda:self.change(None)),('3D view…',edit)):
            b=ttk.Button(row,text=label,command=fn,style='Compact.TButton');b.pack(side='left',padx=(0,2));self.widgets.append(b)
        self.note=tk.StringVar(self,value='Click/drag XY · Face or right-click to aim · Z stays fixed');ttk.Label(self.tools,textvariable=self.note,style='Hint.TLabel',wraplength=260).pack(anchor='w')
    def set(self,data):
        self.data=data
        for b in self.widgets:b.state(['!disabled'] if data else ['disabled'])
        if data:
            door,pose,objects,manual=data;self.info.set('Custom landing' if manual else 'Automatic landing');p=point(pose)
            for k,v in p.items():self.vars[k].set(f'{v:.3f}'.rstrip('0').rstrip('.') or '0')
        else:
            self.info.set('No door selected')
            for v in self.vars.values():v.set('')
        self.draw()
    def draw(self):
        if not self.data:
            self.canvas.delete('all');self.canvas.create_text(12,12,anchor='nw',text='Select a door to edit its arrival',fill='#a5b2bf');self.projection=None;return
        door,pose,objects,_=self.data
        self.projection=local_preview(self.canvas,door,pose,objects,'Arrival plan · +Y up',show_coordinates=False,projection=self.drag)
    def submit(self,p):
        if not self.data:return
        if not all(math.isfinite(v) and abs(v)<1e8 for v in p.values()):self.note.set('Enter finite game coordinates.');return
        p['angle']%=360;self.note.set('Click/drag XY · Face or right-click to aim · Z stays fixed');self.change(p)
    def apply_fields(self):
        try:self.submit({k:float(v.get()) for k,v in self.vars.items()})
        except ValueError:self.note.set('Enter numeric X, Y, Z and facing.')
    def rotate(self,d):
        if self.data:p=point(self.data[1]);p['angle']+=d;self.submit(p)
    def other_side(self):
        if self.data:
            d,a,*_=self.data;p=point(a);p['x']=2*d[0]-p['x'];p['y']=2*d[1]-p['y'];self.submit(p)
    def away(self):
        if self.data:
            d,a,*_=self.data;p=point(a);p['angle']=heading(d[0],d[1],p['x'],p['y']);self.submit(p)
    def world_xy(self,e):
        if not self.data or not self.projection:return None
        cx,cy,s=self.drag or self.projection;d=self.data[0];return d[0]+(e.x-cx)/s,d[1]-(e.y-cy)/s
    def aim(self,e):
        xy=self.world_xy(e)
        if xy:
            p=point(self.data[1]);p['angle']=heading(p['x'],p['y'],*xy);self.submit(p)
    def press(self,e):
        if self.projection:self.drag=self.projection;self.move(e)
    def move(self,e):
        xy=self.world_xy(e)
        if not xy:return
        if self.mode.get()=='Face':self.aim(e);return
        p=point(self.data[1]);p['x'],p['y']=xy;self.submit(p)
    def release(self,e=None):
        self.drag=None;self.draw()
