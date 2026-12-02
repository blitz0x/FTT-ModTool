"""Native geometry modes; the indices are not named anatomical sliders."""
from window_policy import EditorWindow, hold_owner
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from copy import copy
from ftt.characters.native_facegen import TAGS,baseline,effective,set_values,verify_geometry,geometry_changed,color_baseline
from processing import processing


def open_native(workshop,color=False):
    if workshop.model_future or workshop.future or workshop.shared_body:return
    c=workshop.character
    try:
        original=color_baseline(c.parts) if color else baseline(c.parts)
        tags={'FGTS':50} if color else TAGS
        if c.templated:raise ValueError('Inherited appearance is not supported')
        values={k:list(v) for k,v in effective(c).items() if k in tags}
    except ValueError as e:messagebox.showinfo('Native FaceGen',str(e),parent=workshop);return
    d=EditorWindow(workshop);d.title(('Native FaceGen color — ' if color else 'Native FaceGen — ')+(c.row.name or c.row.edid));d.geometry('640x570');d.minsize(530,430);hold_owner(d,workshop)
    f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
    ttk.Label(f,text='Native FaceGen coloration' if color else 'Native FaceGen geometry',style='Section.TLabel').pack(anchor='w')
    ttk.Label(f,text='Edit the 50 actual FGTS texture modes. Numbered modes can affect multiple regions. Native tint is not simulated in the workshop; verify in-game. Custom texture only overrides these values on export while retaining them in the draft. Exports change the NPC record, not the DDS. The game may use cached face textures.' if color else 'Edit the NPC’s actual statistical morph modes. Mode numbers are not anatomical labels. Use small steps, then Apply & preview. Native-only export keeps the race. Reset custom face sliders/sculpt or imported facial meshes before using native modes.',wraplength=520,style='Hint.TLabel').pack(fill='x',pady=5)
    table=ttk.Frame(f);table.pack(fill='both',expand=True)
    tree=ttk.Treeview(table,columns=('original','working','delta'),show='tree headings',selectmode='browse');tree.heading('#0',text='Texture mode' if color else 'Geometry mode');tree.column('#0',width=190);tree.heading('original',text='Original');tree.heading('working',text='Working');tree.heading('delta',text='Change')
    for col in ('original','working','delta'):tree.column(col,width=90,anchor='e')
    sb=ttk.Scrollbar(table,command=tree.yview);tree.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
    def update(tag,i):
        v=values[tag][i];o=original[tag][i];key=f'{tag}:{i}';row=(f'{o:.4f}',f'{v:.4f}',f'{v-o:+.4f}')
        if tree.exists(key):tree.item(key,values=row)
        else:tree.insert('','end',iid=key,text=f'{"Color" if tag=="FGTS" else "Symmetric" if tag=="FGGS" else "Asymmetric"} {i+1:02d}',values=row)
    for tag,n in tags.items():
        for i in range(n):update(tag,i)
    controls=ttk.Frame(f);controls.pack(fill='x',pady=6);value=tk.StringVar(d);status=tk.StringVar(d,value='Select a mode to change its coefficient.')
    ttk.Label(controls,text='Mode value').pack(side='left');entry=ttk.Entry(controls,textvariable=value,width=12);entry.pack(side='left',padx=4)
    def selection():
        key=tree.selection()
        if not key:raise ValueError('Select a mode')
        tag,i=key[0].split(':');return tag,int(i)
    def selected(event=None):
        if not tree.selection():return
        tag,i=selection();value.set(f'{values[tag][i]:.8g}');status.set(f'{tag} index {i} (original {original[tag][i]:.4f})')
    def change(step=None,reset=False):
        try:
            tag,i=selection();v=original[tag][i] if reset else float(value.get()) if step is None else values[tag][i]+step
            import math
            if not math.isfinite(v) or abs(v)>100:raise ValueError('Mode value must be finite and between −100 and 100')
            values[tag][i]=v;update(tag,i);selected();return True
        except ValueError as e:status.set(str(e));return False
    ttk.Button(controls,text='−0.25',command=lambda:change(-.25)).pack(side='left');ttk.Button(controls,text='+0.25',command=lambda:change(.25)).pack(side='left');ttk.Button(controls,text='Set',command=change).pack(side='left',padx=3);ttk.Button(controls,text='Reset mode',command=lambda:change(reset=True)).pack(side='left');entry.bind('<Return>',lambda e:(change(),'break')[1]);tree.bind('<<TreeviewSelect>>',selected)
    if color:
        strength=ttk.Frame(f);strength.pack(fill='x',pady=(0,4))
        ttk.Label(strength,text='Scale original coloration').pack(side='left')
        pct=tk.StringVar(d,value='100%');box=ttk.Combobox(strength,textvariable=pct,values=tuple(f'{i}%' for i in range(0,201,25)),state='readonly',width=7);box.pack(side='left',padx=4)
        for event in ('<MouseWheel>','<Button-4>','<Button-5>'):box.bind(event,lambda e:'break')
        def scale_original():
            scaled=[v*int(pct.get()[:-1])/100 for v in original['FGTS']]
            if any(abs(v)>100 for v in scaled):status.set('Scale exceeds the supported coefficient range.');return
            values['FGTS']=scaled
            for i in range(50):update('FGTS',i)
            selected();status.set('Scaled all original texture modes; Apply to commit.')
        ttk.Button(strength,text='Set all from original',command=scale_original).pack(side='left',padx=4)
    ttk.Label(f,textvariable=status,wraplength=520).pack(fill='x')
    footer=ttk.Frame(f);footer.pack(fill='x',pady=(8,0))
    def reset_all():
        for tag,n in tags.items():
            values[tag]=list(original[tag])
            for i in range(n):update(tag,i)
        selected()
    def apply():
        try:
            candidate=copy(c);set_values(candidate,values)
            if geometry_changed(candidate):
                with processing(d,'Verifying native FaceGen head…'):verify_geometry(candidate)
            c.native_facegen=candidate.native_facegen
        except (ValueError,OSError) as e:messagebox.showerror('Native FaceGen',str(e),parent=d);return
        d.destroy()
        if not color:workshop.facegen_mode.set(True);c.facegen_preview=True
        workshop.views.select(workshop.compare_tab);workshop.load_model(preserve_camera=True);workshop.status.set('Native FaceGen updated. Save to project to include in publishing.'+(' Coloration is exported to the NPC record; verify in-game.' if color else ''))
    if color:
        def neutralize():
            values['FGTS']=[0.]*50
            for i in range(50):update('FGTS',i)
            selected()
        ttk.Button(footer,text='Zero all',command=neutralize).pack(side='left',padx=(0,4))
    ttk.Button(footer,text='Reset all modes',command=reset_all).pack(side='left');ttk.Button(footer,text='Cancel',command=d.destroy).pack(side='right');ttk.Button(footer,text='Apply' if color else 'Apply & preview',style='Accent.TButton',command=apply).pack(side='right',padx=5)
    tree.selection_set('FGTS:0' if color else 'FGGS:0');selected();return d
