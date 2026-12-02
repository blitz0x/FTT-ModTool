"""Weathering controls and UV coverage preview for the active material."""
import tkinter as tk
from tkinter import ttk
from PIL import ImageTk
from dark_dialogs import messagebox
from ftt.materials.weathering import PRESETS,weather_mask

def open_weathering(p):
    p.finish_stroke()
    if p.job or p.paint_jobs or p.painting:return
    old=getattr(p,'weather_window',None)
    if old is not None and old.winfo_exists():old.lift();return
    d=tk.Toplevel(p);p.weather_window=d;d.title('Procedural Weathering');d.transient(p);d.geometry('430x460')
    f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
    kind=tk.StringVar(d,value=PRESETS[0]);coverage=tk.StringVar(d,value='35');scale=tk.StringVar(d,value='8');seed=tk.StringVar(d,value='1')
    ttk.Label(f,text='Use the selected material as rust, grime or wear. White areas receive material; black areas stay untouched.',wraplength=390).pack(anchor='w')
    combo=ttk.Combobox(f,textvariable=kind,values=PRESETS,state='readonly');combo.pack(fill='x',pady=5)
    for label,var in [('Coverage %',coverage),('Pattern scale (1–64)',scale),('Seed',seed)]:
        row=ttk.Frame(f);row.pack(fill='x',pady=3);ttk.Label(row,text=label).pack(side='left');ttk.Entry(row,textvariable=var,width=12).pack(side='right')
    label=ttk.Label(f);label.pack(pady=8)
    def args():return kind.get(),float(coverage.get()),float(scale.get()),int(seed.get())
    def preview(event=None):
        try:
            w,h=p.brush.size;factor=min(1,200/max(w,h));im=weather_mask((max(1,round(w*factor)),max(1,round(h*factor))),*args());label.photo=ImageTk.PhotoImage(im,master=d);label.configure(image=label.photo)
        except Exception as e:messagebox.showerror('Weathering',str(e),parent=d)
    def apply():
        try:
            values=args();weather_mask((16,16),*values)
            if p.apply_weathering(*values):d.destroy()
        except Exception as e:messagebox.showerror('Weathering',str(e),parent=d)
    combo.bind('<<ComboboxSelected>>',preview)
    row=ttk.Frame(f);row.pack(fill='x');ttk.Button(row,text='Refresh preview',command=preview).pack(side='left');ttk.Button(row,text='Add to active mask',command=apply).pack(side='right')
    ttk.Label(f,text='UV pattern, not geometry-based edge wear. Honors restricted face selection and brush opacity. Undo removes the generated stroke.',wraplength=390,style='Hint.TLabel').pack(anchor='w',pady=5);preview()
