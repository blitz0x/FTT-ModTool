"""Shared texture extraction control for both workshops."""
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog
from dark_dialogs import messagebox
from pathlib import Path
from ftt.materials.texture_export import export_resource
from processing import processing

class ExportMenu(ttk.Menubutton):
    def __init__(self,parent,owner,selection,read,root,status):
        super().__init__(parent,text='Export texture…')
        self.owner=owner;self.selection=selection;self.read=read;self.root_path=root;self.status=status
        self.actions=tk.Menu(self,tearoff=False,bg='#222832',fg='#dce4ed',activebackground='#385b74',activeforeground='#ffffff');self.configure(menu=self.actions)
        self.refresh()
    def refresh(self):
        self.actions.delete(0,'end');selected=self.selection();kind=selected[0] if selected else None
        self.configure(text='Export original NIF…' if kind=='model' else 'Export texture…')
        self.state(['!disabled'] if kind else ['disabled'])
        if kind=='model':self.actions.add_command(label='Original NIF…',command=lambda:self.save(True,'nif'))
        elif kind=='texture':
            for original,label in ((True,'Original'),(False,'Working')):
                if not original:self.actions.add_separator()
                for fmt in ('png','dds'):
                    self.actions.add_command(label=f'{label} as {fmt.upper()}…',command=lambda o=original,f=fmt:self.save(o,f))
    def save(self,original,fmt):
        selected=self.selection()
        if not selected:return
        kind,path=selected
        if (kind=='model')!=(fmt=='nif'):return
        try:
            with processing(self.owner,'Reading resource…'):raw=self.read(original)
            if not raw:raise ValueError('No resource data available')
            stem=Path(path.replace('\\','/')).stem or 'texture'
            name=stem+('' if original else '_edited')+'.'+fmt
            dest=filedialog.asksaveasfilename(parent=self.owner,title='Export '+('original' if original else 'working')+' resource',initialfile=name,defaultextension='.'+fmt,filetypes=[(fmt.upper()+' file','*.'+fmt)])
            if not dest:return
            with processing(self.owner,'Exporting resource…'):saved=export_resource(raw,dest,self.root_path,fmt)
            self.status.set(f'Exported {saved.name} at original resolution.' if fmt!='nif' else f'Exported {saved.name}.')
        except Exception as e:messagebox.showerror('Export resource',str(e),parent=self.owner)
