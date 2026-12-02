"""Shared project toggle, with explicit experimental warning."""
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox

def add(editor,parent,*,compact=False):
    app=editor.app
    var=tk.BooleanVar(value=app.world.navi_export)
    def toggle():
        world=app.world
        if getattr(editor,'job',None) or getattr(editor,'generation',None) or app.history_pending is not None:
            var.set(world.navi_export);return
        if var.get() and not messagebox.askyesno('Experimental NAVI export','Write a project-only navigation map override for all included native meshes? Every exported mesh requires NVGD. Runtime map merging is not verified. Use a disposable profile and save.',parent=editor):
            var.set(world.navi_export);return
        app.snapshot_fields('Project NAVI export',shared=('navi_export',))
        world.navi_export=bool(var.get());app.finish_edit();app.dirty=True;app.queue_project_autosave()
    ttk.Checkbutton(parent,text='Experimental NAVI map' if compact else 'Include experimental NAVI map (entire project)',variable=var,command=toggle).pack(anchor='w')
    return var
