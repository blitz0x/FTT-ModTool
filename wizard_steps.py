"""Shared guided workflow rail: display only; editors own validation and navigation."""
import tkinter as tk
from tkinter import ttk
from design_ui import PANEL,FG,MUTED,SELECT,SUCCESS,ACC,BORDER


class WizardSteps(ttk.Frame):
    def __init__(self,parent,names=()):
        super().__init__(parent)
        self.rail=ttk.Frame(self);self.rail.pack(fill='x')
        ttk.Style(self).configure('Wizard.Horizontal.TProgressbar',background=ACC,troughcolor=PANEL,bordercolor=BORDER,lightcolor=ACC,darkcolor=ACC)
        self.progress=ttk.Progressbar(self,style='Wizard.Horizontal.TProgressbar');self.progress.pack(fill='x',pady=(5,0))
        self.names=();self.labels=[];self.set_names(names)

    def set_names(self,names):
        names=tuple(names)
        if names==self.names:return
        self.names=names
        for label in self.labels:label.destroy()
        self.labels=[]
        # Long optional-page workflows use two rows, not microscopic labels.
        columns=max(1,len(names) if len(names)<=7 else (len(names)+1)//2)
        for i in range(12):self.rail.columnconfigure(i,weight=0,uniform='')
        for i in range(columns):self.rail.columnconfigure(i,weight=1,uniform='wizardsteps')
        for i,name in enumerate(names):
            label=tk.Label(self.rail,text=f'{i+1}  {name}',bg=PANEL,fg=MUTED,pady=7,width=1)
            label.grid(row=i//columns,column=i%columns,sticky='nsew',padx=(0,3 if i%columns<columns-1 else 0),pady=(0,3 if len(names)>columns and i<columns else 0))
            self.labels.append(label)
        self.progress.configure(maximum=max(1,len(names)))

    def show(self,current,*,completed=None,value=None):
        """Page-based progress by default; pass actual completion for free-form flows."""
        completed=set(range(current)) if completed is None and current is not None else set(completed or ())
        for i,label in enumerate(self.labels):
            done=i in completed
            label.configure(bg='#263c33' if done else SELECT if i==current else PANEL,fg=SUCCESS if done else FG if i==current else MUTED)
        self.progress.configure(value=(min(len(self.names),current+1) if current is not None else len(completed)) if value is None else value)
