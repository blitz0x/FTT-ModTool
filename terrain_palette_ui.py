"""Compact visual landscape palette. Only displayed tiles request asset data."""
from collections import OrderedDict
import tkinter as tk
from tkinter import ttk
from design_ui import BG, PANEL, FG, MUTED
from picker_visual import image_bytes
from hitch_monitor import interacting, editor_priority


class TerrainPalette(ttk.Frame):
    def __init__(self,parent,app):
        super().__init__(parent);self.app=app;self.cache=OrderedDict();self.epoch=None;self.job=None;self.closed=False;self.row_signature=None
        self.repeat=tk.BooleanVar(self,value=False);self.base_name=tk.StringVar(self);self.selected_info=tk.StringVar(self)
        header=ttk.Frame(self);header.pack(fill='x');ttk.Label(header,text='Landscape materials',style='Section.TLabel').pack(side='left');ttk.Checkbutton(header,text='Textured',variable=app.land_textured,command=app.switch_landscape).pack(side='right')
        ttk.Label(self,textvariable=app.land_status,style='Hint.TLabel').pack(anchor='w')
        base=ttk.Frame(self);base.pack(fill='x',pady=(4,4));self.base_image=tk.Label(base,bg=PANEL,fg=MUTED,compound='center');self.base_image.pack(side='left',padx=(0,6));self.base_image.configure(image=self.placeholder(48))
        info=ttk.Frame(base);info.pack(side='left',fill='x',expand=True);ttk.Label(info,text='Base ground',style='Hint.TLabel').pack(anchor='w');ttk.Label(info,textvariable=self.base_name,wraplength=210).pack(anchor='w',fill='x');buttons=ttk.Frame(info);buttons.pack(fill='x');ttk.Button(buttons,text='Change…',command=app.texture_dialog).pack(side='left');ttk.Button(buttons,text='Inspect',command=lambda:app.inspect_land_texture(True)).pack(side='left',padx=3)
        ttk.Separator(self).pack(fill='x',pady=2)
        self.usage=tk.StringVar(self);ttk.Label(self,textvariable=self.usage,style='Hint.TLabel',wraplength=320).pack(anchor='w')
        actions=ttk.Frame(self);actions.pack(side='bottom',fill='x',pady=(3,0));actions.columnconfigure((0,1),weight=1)
        self.paint=ttk.Button(actions,text='Paint selected',style='Accent.TButton',command=lambda:app.activate_paint('Paint'));self.paint.grid(row=0,column=0,sticky='ew',padx=(0,2))
        ttk.Button(actions,text='Erase to base',command=lambda:app.activate_paint('Erase')).grid(row=0,column=1,sticky='ew',padx=(2,0));ttk.Button(actions,text='Clear all paint…',command=app.clear_paint).grid(row=1,column=0,columnspan=2,sticky='ew',pady=(3,0))
        preview=ttk.Frame(self);preview.pack(side='bottom',fill='x',pady=(1,0));self.selected_image=tk.Label(preview,bg=PANEL,fg=MUTED,compound='center');self.selected_image.pack(side='left',padx=(0,6));self.selected_image.configure(image=self.placeholder(96))
        detail=ttk.Frame(preview);detail.pack(side='left',fill='x',expand=True);ttk.Label(detail,textvariable=app.paint_label,wraplength=200).pack(anchor='w',fill='x');ttk.Label(detail,textvariable=self.selected_info,style='Hint.TLabel',wraplength=200).pack(anchor='w',fill='x');self.repeat_button=ttk.Checkbutton(detail,text='Repeat 2 × 2',variable=self.repeat,command=self.update_images);self.repeat_button.pack(anchor='w');self.inspect=ttk.Button(detail,text='Inspect…',command=lambda:app.inspect_land_texture(False));self.inspect.pack(anchor='w')
        palette_actions=ttk.Frame(self);palette_actions.pack(side='bottom',fill='x',pady=(3,0));ttk.Button(palette_actions,text='+ Add material',command=app.add_paint_texture).pack(side='left',fill='x',expand=True);self.remove=ttk.Button(palette_actions,text='Remove',command=app.remove_paint_texture);self.remove.pack(side='right',fill='x',expand=True,padx=(4,0))
        area=ttk.Frame(self);area.pack(fill='both',expand=True,pady=(3,0));ttk.Style(self).configure('TerrainPalette.Treeview',rowheight=50)
        self.tree=ttk.Treeview(area,show='tree',selectmode='browse',style='TerrainPalette.Treeview',height=3);self.tree.column('#0',width=180,minwidth=100,stretch=True);scroll=ttk.Scrollbar(area,command=self.tree.yview);scroll.pack(side='right',fill='y');self.tree.configure(yscrollcommand=scroll.set);self.tree.pack(fill='both',expand=True);self.tree.bind('<<TreeviewSelect>>',app.choose_paint_row);self.tree.bind('<Double-1>',self.double_click)
        self.bind('<Destroy>',self.close,add='+');self.job=self.after(100,self.tick)
    def placeholder(self,size):
        key=('placeholder',size)
        if key not in self.cache:
            im=tk.PhotoImage(master=self,width=size,height=size);im.put(PANEL,to=(0,0,size,size));self.cache[key]=im
        return self.cache[key]
    def double_click(self,event):
        row=self.tree.identify_row(event.y)
        if row:self.tree.selection_set(row);self.app.choose_paint_row();self.app.activate_paint('Paint')
    def close(self,event):
        if event.widget is not self:return
        self.closed=True
        if self.job is not None:self.after_cancel(self.job);self.job=None
    def tick(self):
        self.job=None
        if self.closed:return
        try:
            if self.winfo_ismapped() and not interacting(self.app) and not editor_priority(self.app):self.update_images()
        finally:
            if not self.closed:self.job=self.after(150,self.tick)
    def name(self,t):
        e=self.app.game_master.entries.get(t) if self.app.game_master else None
        return (e.edid or e.name) if e else (f'LTEX {t:08X}' if t else 'Not selected')
    def refresh(self,rows,used):
        a=self.app;sig=(id(a.game_master),tuple((t,self.name(t),t in used) for t in rows))
        if sig!=self.row_signature:
            self.row_signature=sig;old=self.tree.yview();self.tree.delete(*self.tree.get_children())
            for t in rows:self.tree.insert('','end',iid=str(t),text=self.name(t)+('  • painted' if t in used else ''),image=self.placeholder(48))
            if old:self.tree.yview_moveto(old[0])
        sel=str(a.paint_material)
        if sel in self.tree.get_children():
            if self.tree.selection()!=(sel,):self.tree.selection_set(sel);self.tree.see(sel)
        elif self.tree.selection():self.tree.selection_remove(*self.tree.selection())
        self.update_selection()
    def update_selection(self):
        a=self.app;t=a.paint_material;used=getattr(a,'paint_used',set());self.paint.state(['!disabled'] if t else ['disabled']);self.inspect.state(['!disabled'] if t else ['disabled']);self.repeat_button.state(['!disabled'] if t else ['disabled']);self.remove.state(['!disabled'] if t and t not in used and t in a.paint_palette else ['disabled'])
        if self.winfo_ismapped() and not interacting(self.app):self.update_images()
    def tile(self,t):
        if not t:return None,'Not selected'
        key=(self.epoch,t)
        if key in self.cache:self.cache.move_to_end(key);return self.cache[key]
        path,raw,msg=self.app.land_for(t)
        if not raw:
            return None,('Loading texture…' if msg.startswith('Loading') else 'Preview unavailable')
        try:
            try:data=image_bytes(raw,96,square=True)
            except (ImportError,OSError,ValueError,NotImplementedError):
                if not self.app.renderer:raise
                from terrain_visual import texture_preview
                data=texture_preview(self.app.renderer,path,raw,96);self.app.request_redraw()
            photo=tk.PhotoImage(master=self,data=data,format='PPM');thumb=photo.subsample(2,2)
            repeated=tk.PhotoImage(master=self,width=thumb.width()*2,height=thumb.height()*2)
            for x in (0,thumb.width()):
                for y in (0,thumb.height()):repeated.tk.call(str(repeated),'copy',str(thumb),'-to',x,y)
            value=((photo,thumb,repeated),'')
        except Exception:value=(None,'Preview unavailable')
        self.cache[key]=value
        # The displayed image references live on the labels/tree; the cache is bounded.
        while sum(isinstance(k[0],tuple) for k in self.cache)>96:
            oldest=next(k for k in self.cache if isinstance(k[0],tuple));self.cache.pop(oldest)
        return value
    def update_images(self):
        a=self.app;epoch=(id(a.game_master),a.mesh_epoch)
        if epoch!=self.epoch:
            self.epoch=epoch;self.cache.clear();self.base_image.photo=self.placeholder(48);self.selected_image.photo=self.placeholder(96);self.row_photos={}
            for row in self.tree.get_children():self.tree.item(row,image=self.placeholder(48))
        base=a.world.texture or (a.game_master.terrain_texture if a.game_master else 0);self.base_name.set(self.name(base) if base else 'Automatic / not loaded')
        t=a.paint_material
        for target,widget,size,index in ((base,self.base_image,48,1),(t,self.selected_image,96,2 if self.repeat.get() else 0)):
            tiles,msg=self.tile(target);photo=tiles[index] if tiles else self.placeholder(size);widget.photo=photo;widget.configure(image=photo,text='')
            if widget is self.selected_image:self.selected_info.set(msg or ('Painted on world' if t in getattr(a,'paint_used',set()) else 'Ready to paint'))
            elif target and msg:self.base_name.set(self.name(base)+' · '+msg)
        if not base:self.base_name.set('Automatic / not loaded')
        if not hasattr(self,'row_photos'):self.row_photos={}
        visible=set()
        for row in self.tree.get_children():
            if not self.tree.bbox(row):continue
            visible.add(row);tiles,_=self.tile(int(row));photo=tiles[1] if tiles else self.placeholder(48);self.tree.item(row,image=photo);self.row_photos[row]=photo
        for row in set(self.row_photos)-visible:
            if self.tree.exists(row):self.tree.item(row,image=self.placeholder(48))
            self.row_photos.pop(row,None)
