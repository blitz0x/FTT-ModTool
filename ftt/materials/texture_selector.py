"""Compact landscape swatch and shared visual chooser for constrained selectors."""
import tkinter as tk
from tkinter import ttk
from picker_visual import choose_record, image_bytes

class TextureSwatch(tk.Label):
    def __init__(self,parent,app,selection,size=72):
        super().__init__(parent,bg='#10151b',fg='#dce4ed',compound='center',wraplength=size)
        self.app=app;self.selection=selection;self.size=size;self.key=None;self.job=None;self.closed=False
        self.placeholder=tk.PhotoImage(master=self,width=size,height=size);self.placeholder.put('#202832',to=(0,0,size,size));self.photo=None
        self.configure(image=self.placeholder,text='No texture');self.bind('<Destroy>',self.close,add='+');self.job=self.after(80,self.tick)
    def close(self,event=None):
        if event is not None and event.widget is not self:return
        self.closed=True
        if self.job is not None:self.after_cancel(self.job);self.job=None
    def tick(self):
        self.job=None
        if self.closed:return
        try:
            if self.winfo_ismapped():self.refresh()
        except tk.TclError:pass
        finally:
            if not self.closed:self.job=self.after(160,self.tick)
    def refresh(self):
        n=self.selection();a=self.app
        path,raw,msg=a.land_for(n) if n and a.game_master else (None,None,'No texture')
        key=(id(a.game_master),getattr(a,'mesh_epoch',None),n,path,id(raw),msg)
        if key==self.key:return
        self.key=key;self.photo=None
        if raw:
            try:
                try:data=image_bytes(raw,self.size,square=True)
                except (ImportError,OSError,ValueError,NotImplementedError):
                    if not getattr(a,'renderer',None):raise
                    from terrain_visual import texture_preview
                    data=texture_preview(a.renderer,path,raw,self.size);a.request_redraw()
                self.photo=tk.PhotoImage(master=self,data=data,format='PPM')
            except Exception:msg='No preview'
        self.configure(image=self.photo or self.placeholder,text='' if self.photo else ('Loading…' if msg.startswith('Loading') else 'No preview' if n else 'No texture'))

def choose_texture(owner,app,ids,selected,callback):
    allowed=set(ids);master=app.game_master
    if not master or not allowed:return None
    return choose_record(owner,app,'Choose ground texture',{'LTEX'},callback,allowed_ids=allowed,selected_id=selected,repeat=True)
