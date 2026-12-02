"""Independent material calibration palette; shader uniforms only."""
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow
from preview_materials import FIELDS, DEFAULT


def open_materials(workshop):
    existing=workshop.material_dialog
    if existing is not None and existing.winfo_exists():
        existing.lift();return existing
    d=EditorWindow(workshop);workshop.material_dialog=d;d.title('Preview materials');d.geometry('520x430');d.minsize(450,390)
    f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
    ttk.Label(f,text='Game material calibration',style='Section.TLabel').pack(anchor='w')
    ttk.Label(f,text='Preview only • both models • Game lighting / OpenGL required. Skin controls apply to identified skin surfaces, not hair or clothing.',style='Hint.TLabel',wraplength=420).pack(fill='x',pady=(4,8))
    def use_game():
        workshop.light_preset.set('Game');workshop.change_lighting()
    ttk.Button(f,text='Use Game lighting',command=use_game).pack(anchor='w',pady=(0,5))
    variables={}
    def changed(*_):workshop.change_materials({k:int(v.get().rstrip('%')) for k,v in variables.items()})
    for key,title,lo,hi in FIELDS:
        row=ttk.Frame(f);row.pack(fill='x',pady=3)
        ttk.Label(row,text=title).pack(side='left')
        v=tk.StringVar(d,value=f'{getattr(workshop.material_settings,key)}%');variables[key]=v
        cb=ttk.Combobox(row,textvariable=v,values=tuple(f'{n}%' for n in range(lo,hi+1,5)),state='readonly',width=7);cb.pack(side='right');cb.bind('<<ComboboxSelected>>',changed)
        for ev in ('<MouseWheel>','<Button-4>','<Button-5>'):cb.bind(ev,lambda e:'break')
    def reset():
        for key,v in variables.items():v.set(f'{getattr(DEFAULT,key)}%')
        changed()
    row=ttk.Frame(f);row.pack(side='bottom',fill='x',pady=6)
    ttk.Button(row,text='Reset materials',command=reset).pack(side='left');ttk.Button(row,text='Close',command=d.destroy).pack(side='right')
    d.material_vars=variables;d.apply_materials=changed
    return d
