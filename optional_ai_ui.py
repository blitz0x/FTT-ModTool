"""Optional AI information and read-only compatibility checks, shared by editors."""
import tkinter as tk
from tkinter import ttk
from threading import Thread
from queue import SimpleQueue, Empty
from window_policy import EditorWindow
from preferences import settings_path
from dark_dialogs import modal, messagebox
from ai_management import components, uninstall
from optional_ai import NOTICE, UPSCALE_NOTE, CREATIVE_NOTE, hardware_report, installation_report
from creative_models import FAMILIES

class OptionalAIWindow(EditorWindow):
    def __init__(self,owner,path=None):
        super().__init__(owner);self.path=path or settings_path();self.title('Optional local AI');self.geometry('760x700');self.minsize(560,450)
        self.timer=None;self.results=SimpleQueue();self.protocol('WM_DELETE_WINDOW',self.destroy)
        self.bind('<Destroy>',self.closed,add='+')
        f=ttk.Frame(self,padding=14);f.pack(fill='both',expand=True);f.columnconfigure(0,weight=1);f.rowconfigure(3,weight=1)
        ttk.Label(f,text='Optional local AI',style='Section.TLabel').grid(row=0,column=0,sticky='w')
        ttk.Label(f,text=NOTICE,wraplength=680,justify='left').grid(row=1,column=0,sticky='ew',pady=(6,10))
        info=ttk.LabelFrame(f,text='Available add-ons (not required)',padding=8);info.grid(row=2,column=0,sticky='ew')
        for title,body in [('AI upscaling',UPSCALE_NOTE),('Creative generation and localized face editing',CREATIVE_NOTE)]:
            ttk.Label(info,text=title).pack(anchor='w');ttk.Label(info,text=body,wraplength=650,justify='left',style='Hint.TLabel').pack(anchor='w',pady=(0,6))
        ttk.Label(info,text='Estimated free disk for fresh creative setup: '+', '.join(f'{m.name}: {m.disk_gib} GiB' for m in FAMILIES.values()),wraplength=650,justify='left').pack(anchor='w')
        ttk.Label(info,text='To install or reuse an existing model, open a texture in Texture Remaster Studio, choose an AI mode and explicitly approve Prepare / Install. Downloads are stored per user, not in projects or mods.',wraplength=650,justify='left').pack(anchor='w',pady=(6,0))
        area=ttk.LabelFrame(f,text='Local installation and compatibility',padding=6);area.grid(row=3,column=0,sticky='nsew',pady=8);area.columnconfigure(0,weight=1);area.rowconfigure(0,weight=1)
        self.report=tk.Text(area,wrap='word',height=9,relief='flat',background=ttk.Style(self).lookup('TFrame','background') or '#20242b',foreground=ttk.Style(self).lookup('TLabel','foreground') or '#eeeeee');self.report.grid(row=0,column=0,sticky='nsew');scroll=ttk.Scrollbar(area,command=self.report.yview);scroll.grid(row=0,column=1,sticky='ns');self.report.configure(yscrollcommand=scroll.set)
        row=ttk.Frame(f);row.grid(row=4,column=0,sticky='ew');self.check=ttk.Button(row,text='Check local hardware (no downloads)',command=self.scan);self.check.pack(side='left');self.remove=ttk.Button(row,text='Uninstall component…',command=self.remove_component);self.remove.pack(side='left',padx=5);ttk.Button(row,text='Close',command=self.destroy).pack(side='right')
        self.show(installation_report(self.path)+'\n\nClick Check local hardware to inspect available driver tools. No download or model execution.')
    def show(self,value):
        self.report.configure(state='normal');self.report.delete('1.0','end');self.report.insert('1.0',value);self.report.configure(state='disabled')
    def scan(self):
        if self.timer is not None:return
        self.check.state(['disabled']);self.remove.state(['disabled']);self.show(installation_report(self.path)+'\n\nChecking local hardware…')
        path=self.path;queue=self.results
        def worker():
            try:queue.put(hardware_report(path))
            except Exception as exc:queue.put('Hardware check failed: '+str(exc))
        Thread(target=worker,daemon=True).start();self.timer=self.after(100,self.poll)
    def poll(self):
        self.timer=None
        try:report=self.results.get_nowait()
        except Empty:self.timer=self.after(100,self.poll);return
        self.show(installation_report(self.path)+'\n\n'+report);self.check.state(['!disabled']);self.remove.state(['!disabled'])
    def remove_component(self):
        if self.timer is not None:return
        choices={name:path for name,path in components().items() if path.exists()}
        if not choices:messagebox.showinfo('Optional AI','No managed components are installed.',parent=self);return
        def build(d,f,finish):
            value=tk.StringVar(d,value=next(iter(choices)))
            ttk.Label(f,text='Remove managed files only. Registered voices, projects, exported audio and external models remain untouched.',wraplength=580).pack(anchor='w')
            for name,path in choices.items():
                ttk.Radiobutton(f,text=name,variable=value,value=name).pack(anchor='w',pady=(6,0))
                ttk.Label(f,text=str(path),style='Hint.TLabel',wraplength=580).pack(anchor='w')
            ttk.Button(f,text='Uninstall selected',command=lambda:finish(value.get())).pack(anchor='e',pady=(10,0))
        name=modal(self,'Uninstall optional component',build)
        if not name or not messagebox.askyesno('Confirm uninstall','Remove '+name+'? You can reinstall it later.',parent=self):return
        self.check.state(['disabled']);self.remove.state(['disabled']);self.show('Removing '+name+'…')
        queue=self.results
        def worker():
            try:queue.put(uninstall(name))
            except Exception as exc:queue.put('Uninstall failed: '+str(exc))
        Thread(target=worker,daemon=True).start();self.timer=self.after(100,self.poll)
    def closed(self,event):
        if event.widget is self and self.timer is not None:self.after_cancel(self.timer);self.timer=None

def open_optional_ai(owner,path=None):
    previous=getattr(owner,'_optional_ai_window',None)
    if previous is not None and previous.winfo_exists():previous.lift();return previous
    owner._optional_ai_window=OptionalAIWindow(owner,path);return owner._optional_ai_window
