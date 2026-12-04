"""Water editing controls. A drag is one history operation."""
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
import math
from water import CELL,cell_key,point_cell,stroke_cells,set_cells,wet_polygons

class WaterUI:
    def build_water_panel(self):
        p=self.water_panel=ttk.Frame(self.right_tabs,padding=8);self.right_tabs.add(p,text='Water')
        self.water_height=tk.StringVar(value='400');self.water_type=0;self.water_type_label=tk.StringVar(value='World default water');self.water_radius=tk.StringVar(value='1');self.water_visible=tk.BooleanVar(value=True);self.water_grid=tk.BooleanVar(value=False);self.water_info=tk.StringVar();self.water_previous=None;self.water_entry=None;self.water_brush_radius=0
        ttk.Label(p,text='WATER & SHORELINES',foreground='#79b7d6',font=('Segoe UI',11,'bold')).pack(anchor='w',pady=5)
        ttk.Label(p,text='Paint water into exterior cells. Terrain above the water level stays dry. Use terrain sculpting to shape banks and basins.',wraplength=240,justify='left').pack(anchor='w',pady=(0,8))
        ttk.Label(p,text='Water elevation (absolute Z)').pack(anchor='w');ttk.Entry(p,textvariable=self.water_height).pack(fill='x',pady=(2,5))
        self.button(p,'Use terrain height at cursor',lambda:self.activate_water('Water height')).pack(fill='x',pady=2)
        ttk.Label(p,textvariable=self.water_type_label,wraplength=240,foreground='#79b7d6').pack(anchor='w',pady=(6,2))
        self.button(p,'Choose water type',self.water_choose_type).pack(fill='x',pady=2);self.button(p,'Use world default',lambda:self.water_select_type(0)).pack(fill='x',pady=2)
        ttk.Label(p,text='Brush footprint (cells)').pack(anchor='w',pady=(8,0));ttk.Combobox(p,textvariable=self.water_radius,values=('1','3','5'),state='readonly').pack(fill='x',pady=3)
        for name,tool in [('Paint water','Water'),('Remove water','Dry'),('Sample existing cell','Sample water')]:self.button(p,name,lambda t=tool:self.activate_water(t)).pack(fill='x',pady=2)
        ttk.Checkbutton(p,text='Show water surfaces',variable=self.water_visible,command=self.redraw).pack(anchor='w',pady=(8,2));ttk.Checkbutton(p,text='Water cell outlines / elevations',variable=self.water_grid,command=self.redraw).pack(anchor='w',pady=2)
        ttk.Label(p,textvariable=self.water_info,foreground='#a4b2c0',wraplength=240,justify='left').pack(anchor='w',pady=8)
        self.button(p,'Clear all water',self.clear_water).pack(fill='x',pady=2)
    def activate_water(self,tool):
        self.tool.set(tool);self.right_tabs.select(self.water_panel);self.status.set({'Water':'Click or drag to paint water cells.','Dry':'Click or drag to remove water cells.','Sample water':'Click a water cell to read its settings.','Water height':'Click terrain to read its elevation.'}[tool]);self.redraw()
    def water_choose_type(self):self.choose('Choose water type',{'WATR'},lambda e:self.water_select_type(e.id))
    def water_select_type(self,t):
        self.water_type=t;e=self.game_master.entries.get(t) if self.game_master and t else None
        self.water_type_label.set(e.label() if e else (f'Water {t:08X}' if t else 'World default water'))
    def refresh_water_panel(self):
        if not hasattr(self,'water_info'):return
        w=self.world;arrival=w.water.get('0,0');warning=''
        if arrival and arrival['height']>w.height(2048,1888 if w.route else 2048)+8:warning='\nWarning: arrival marker is below water.'
        self.water_info.set(f'{len(w.water)} / {w.size*w.height_cells} cells have water.'+warning)
    def water_click(self,p,tool):
        cell=point_cell(self.world,p)
        if cell is None:return
        if tool=='Water height':self.water_height.set(f'{self.world.height(*p):.1f}');self.activate_water('Water');return
        if tool=='Sample water':
            data=self.world.water.get(cell_key(*cell))
            if data:self.water_height.set(str(data['height']));self.water_select_type(data['type']);self.status.set('Sampled water cell.')
            else:self.status.set('This cell has no water.')
            return
        try:
            h=float(self.water_height.get()) if tool=='Water' else 0
            if not math.isfinite(h) or not -100000<=h<=100000:raise ValueError('Water height must be between -100,000 and 100,000.')
            radius=(int(self.water_radius.get())-1)//2
            if radius not in (0,1,2):raise ValueError('Choose a 1, 3 or 5 cell brush.')
            if tool=='Water' and self.water_type and (not self.game_master or getattr(self.game_master.entries.get(self.water_type),'typ',None)!='WATR'):raise ValueError('Choose a loaded water type or use the world default.')
        except ValueError as e:self.error(e);return
        self.snapshot_fields('Paint water' if tool=='Water' else 'Remove water',('water',));self.stroke=True;self.water_entry={'height':h,'type':self.water_type} if tool=='Water' else None;self.water_brush_radius=radius;self.water_previous=p;self.water_dab(p)
    def water_dab(self,p):
        if p is None:return
        prev=self.water_previous or p;self.water_previous=p
        if set_cells(self.world,stroke_cells(self.world,prev,p,self.water_brush_radius),self.water_entry):self.refresh_water_panel();self.request_redraw()
    def clear_water(self):
        if self.world.water and messagebox.askyesno('Clear water','Remove water from every cell?',parent=self):
            self.end_stroke();self.snapshot_fields('Clear water',('water',));self.world.water.clear();self.refresh_water_panel();self.redraw()
    def water_overlay(self):
        if not self.water_grid.get():return
        c=self.canvas;w=self.world
        for key,data in w.water.items():
            cx,cy=map(int,key.split(','));x,y=cx*CELL,cy*CELL;h=data['height'];corners=((x,y),(x+CELL,y),(x+CELL,y+CELL),(x,y+CELL),(x,y))
            if self.mapbox:
                x0,y0,s=self.mapbox;lim=w.size*CELL;project=lambda x,y:(x0+x/lim*s,y0+s-y/w.extent[1]*s)
            else:project=lambda x,y:self.view.camera.project(x,y,h)[:2]
            pts=[v for a,b in corners for v in project(a,b)];c.create_line(*pts,fill='#7bd3ef',width=2,dash=(5,3),tags='water_grid');a,b=project(x+CELL/2,y+CELL/2);c.create_text(a,b,text=f'{h:g}',fill='#bceeff',tags='water_grid')

    def water_hover(self,p):
        c=self.canvas;c.delete('water_hover')
        if self.tool.get() not in ('Water','Dry','Sample water','Water height') or not point_cell(self.world,p):return
        w=self.world;radius=(int(self.water_radius.get())-1)//2 if self.tool.get() in ('Water','Dry') else 0
        cx,cy=point_cell(w,p);x0=max(0,cx-radius)*CELL;y0=max(0,cy-radius)*CELL;x1=min(w.size,cx+radius+1)*CELL;y1=min(w.height_cells,cy+radius+1)*CELL
        corners=((x0,y0),(x1,y0),(x1,y1),(x0,y1),(x0,y0))
        if self.mapbox:
            a,b,s=self.mapbox;lim=w.size*CELL;project=lambda x,y:(a+x/lim*s,b+s-y/w.extent[1]*s)
        else:
            def project(x,y):
                h=w.height(x,y)
                try:
                    if self.tool.get()=='Water':h=max(h,float(self.water_height.get()))
                    if not math.isfinite(h):h=w.height(x,y)
                except ValueError:pass
                return self.view.camera.project(x,y,h+12)[:2]
        c.create_line(*[v for x,y in corners for v in project(x,y)],fill='#91d7ef',width=2,tags='water_hover')
