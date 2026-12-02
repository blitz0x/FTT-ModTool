"""Preview the same offscreen turntable used for GIF export."""
from concurrent.futures import Future
import time
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
from dark_dialogs import filedialog, messagebox
from window_policy import EditorWindow, hold_owner
from ftt.materials.paint_turntable import Turntable, AXES, frame_delay


class SpinPreview(EditorWindow):
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner;self.title('Asset spin preview / GIF');self.geometry('720x670');self.minsize(620,560)
        self.timer=None;self.turntable=None;self.index=0;self.playing=False;self.photo=None;self.lock=Future();self.cleaned=False
        self.axis=tk.StringVar(self,value='Z');self.reverse=tk.BooleanVar(self,value=False);self.side=tk.StringVar(self,value='512');self.count=tk.StringVar(self,value='48');self.seconds=tk.StringVar(self,value='3.84');self.status=tk.StringVar(self,value='')
        self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Destroy>',self.destroyed,add='+')
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Spin preview',style='Section.TLabel').pack(anchor='w')
        ttk.Label(f,text='Uses the current viewing angle and all painted materials. Spin around a fixed model axis.',style='Hint.TLabel',wraplength=590).pack(anchor='w',pady=(0,8))
        row=ttk.Frame(f);row.pack(fill='x',pady=4);ttk.Label(row,text='Spin axis').pack(side='left')
        for a,label in zip(AXES,('X','Y','Z • upright')):
            ttk.Radiobutton(row,text=label,value=a,variable=self.axis,command=self.restart).pack(side='left',padx=5)
        ttk.Checkbutton(row,text='Reverse',variable=self.reverse,command=self.restart).pack(side='right')
        row=ttk.Frame(f);row.pack(fill='x',pady=4)
        for text,var,values in [('Size (px)',self.side,('256','512','768','1024')),('Frames',self.count,('24','36','48','60','72','96','120')),('Seconds / turn',self.seconds,('1','2','3','3.84','4','6','8','12'))]:
            ttk.Label(row,text=text).pack(side='left',padx=(5,3));box=ttk.Combobox(row,textvariable=var,values=values,state='readonly',width=6);box.pack(side='left',padx=(0,5));box.bind('<<ComboboxSelected>>',lambda e:self.restart())
        self.preview=tk.Label(f,bg='#10151b',bd=0);self.preview.pack(fill='both',expand=True,pady=8)
        row=ttk.Frame(f);row.pack(fill='x');self.play_btn=ttk.Button(row,text='Pause',command=self.toggle);self.play_btn.pack(side='left');ttk.Button(row,text='Restart',command=self.restart).pack(side='left',padx=4);ttk.Button(row,text='Next frame',command=self.step).pack(side='left');ttk.Label(row,textvariable=self.status,style='Hint.TLabel').pack(side='right')
        row=ttk.Frame(f);row.pack(fill='x',pady=(10,0));ttk.Button(row,text='Close',command=self.close).pack(side='right');self.export_btn=ttk.Button(row,text='Export GIF…',style='Accent.TButton',command=self.export);self.export_btn.pack(side='right',padx=5)
        try:
            owner.prepare_spin();owner.job=self.lock;owner.update_buttons();hold_owner(self,owner);self.restart()
        except Exception as exc:
            self.cleanup();self.destroy();messagebox.showerror('Spin preview',str(exc),parent=owner)
    def options(self):
        side,count=int(self.side.get()),int(self.count.get())
        return side,count,self.axis.get(),self.reverse.get(),frame_delay(float(self.seconds.get()),count)
    def stop(self):
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        self.playing=False;self.play_btn.configure(text='Play')
    def restart(self):
        self.stop();self.turntable=None;self.index=0
        try:
            side,count,axis,reverse,self.delay=self.options();self.turntable=Turntable(self.owner.view,side,count,axis,reverse);self.playing=True;self.play_btn.configure(text='Pause');self.export_btn.state(['!disabled']);self.tick()
        except Exception as exc:self.failed(exc)
    def failed(self,exc):
        self.stop();self.export_btn.state(['disabled']);self.status.set('Preview failed: '+str(exc))
    def show_frame(self):
        im=self.turntable.frame(self.index);im.thumbnail((420,420),Image.Resampling.LANCZOS);self.photo=ImageTk.PhotoImage(im,master=self);self.preview.configure(image=self.photo)
        self.status.set(f'{self.index+1}/{self.turntable.count} • {self.delay*self.turntable.count/1000:g} s / turn')
        self.index=(self.index+1)%self.turntable.count
    def tick(self):
        self.timer=None
        if not self.playing or not self.turntable:return
        started=time.monotonic()
        try:
            self.show_frame();self.timer=self.after(max(1,self.delay-round((time.monotonic()-started)*1000)),self.tick)
        except Exception as exc:self.failed(exc)
    def toggle(self):
        if self.playing:self.stop()
        elif self.turntable:self.playing=True;self.play_btn.configure(text='Pause');self.tick()
    def step(self):
        self.stop()
        if self.turntable:
            try:self.show_frame()
            except Exception as exc:self.failed(exc)
    def cleanup(self):
        if self.cleaned:return
        self.cleaned=True
        self.stop();self.turntable=None;self.photo=None
        if self.owner.job is self.lock:self.owner.job=None;self.lock.cancel()
        try:
            self.owner.restore_spin();self.owner.update_buttons()
        except tk.TclError:pass
    def close(self):
        self.cleanup();self.destroy()
    def destroyed(self,event):
        if event.widget is self and not self.cleaned:
            # Parent-driven destruction may already have destroyed our controls.
            self.cleaned=True
            if self.timer is not None:
                try:self.after_cancel(self.timer)
                except tk.TclError:pass
            if self.owner.job is self.lock:self.owner.job=None;self.lock.cancel()
            try:self.owner.restore_spin();self.owner.update_buttons()
            except tk.TclError:pass
    def export(self):
        self.stop();options=self.options()
        path=filedialog.asksaveasfilename(parent=self,title='Export spinning asset preview',defaultextension='.gif',filetypes=[('Animated GIF','*.gif')])
        if not path:return
        owner=self.owner;self.close();owner.start_spin(path,*options)
