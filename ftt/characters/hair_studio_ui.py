"""Visual, race-compatible hairstyle chooser; edits only commit on Apply."""
from window_policy import EditorWindow, hold_owner
import tkinter as tk
from tkinter import ttk
from dark_dialogs import colorchooser, messagebox
from copy import copy
from dataclasses import replace
from ftt.characters.character_preview import load_pieces, aligned_pieces, combine, resolved_pieces, CHARACTER_FRONT_YAW, CHARACTER_BACK_YAW
from ftt.characters.character_workshop_ui import CharacterModelView
from processing import track_future
from ftt.characters.character_workshop import path_for
from ftt.characters.hair_studio import choices,selected,current,color,flags,assign,set_color
from ftt.characters.hair_preview_fit import DEFAULT as DEFAULT_FIT, validated as validated_fit, settings_for, default_for
from preferences import read_settings, update_settings
from ftt.characters.character_camera import front_yaw


def candidate_character(c,row):
    # The chooser must never mutate a live project, even while browsing.
    candidate=copy(c)
    candidate.resources=list(c.resources)
    candidate.replacements=dict(c.replacements)
    candidate.hair_choice=None
    candidate.resources=[r for r in c.original_resources if r.row.typ!='HAIR']
    candidate.hair_choice=row if row is not None and row!=current(c) else None
    if row is not None:candidate.component(row,'Hair',True)
    return candidate


def load_hair(candidate,base):
    if not any(p.label=='Head' for p in base):
        return load_pieces(candidate)
    hair,notes=load_pieces(candidate,only_hair=True)
    pieces,notes=aligned_pieces([p for p in base if p.label!='Hair']+hair,notes)
    return pieces,notes


def inspection_mesh(candidate,pieces,mode):
    head=next((p.mesh for p in pieces if p.label=='Head'),None)
    if mode in ('Hair only','Alpha mask'):pieces=[p for p in pieces if p.label=='Hair']
    elif mode=='Scalp only':pieces=[p for p in pieces if p.label!='Hair']
    elif mode=='Unfitted':pieces=[replace(p,mesh=p.unfitted_mesh,scalp_checked=True) if p.label=='Hair' and p.unfitted_mesh is not None else p for p in pieces]
    mesh,_,notes=combine(candidate,pieces,True,True,preview_hair_fit=mode!='Unfitted',hair_fit_head=head)
    if mesh and mode=='Geometry':
        # Distinct untextured surfaces show actual clipping, not a cosmetic fix.
        palette={'Hair':(.28,.68,.86),'Head':(.85,.67,.50)}
        colors=[]
        for p in resolved_pieces(candidate,pieces,True):
            if p.label in ('Upper body','Left hand','Right hand') or p.label.startswith('Inventory outfit:'):continue
            colors.extend([palette.get(p.label,(.65,.65,.65))]*len(p.mesh.vertices))
        if len(colors)==len(mesh.vertices):mesh.colors=colors
        mesh.parts=[(0,len(mesh.faces),None)];mesh.textures={};mesh.alpha_modes={};mesh.blend_ranges={}
    if mesh and mode=='Alpha mask':
        # Show the actual opacity channel as grayscale on the original cards.
        # White is opaque, black is transparent; this deliberately disables blending.
        from ftt.characters.hair_material import mask_texture
        converted={};parts=[]
        for start,count,path in mesh.parts:
            raw=mesh.textures.get(path)
            key='hair_mask/'+path if raw else None
            if key and key not in converted:
                try:converted[key]=mask_texture(raw)
                except (ImportError,OSError,ValueError,MemoryError,NotImplementedError,SyntaxError) as exc:notes.append(f'Alpha mask unavailable: {exc}');key=None
            parts.append((start,count,key))
        mesh.parts=parts;mesh.textures=converted;mesh.alpha_modes={start:None for start,_,_ in parts};mesh.blend_ranges={};mesh.colors=[(1.,1.,1.)]*len(mesh.vertices);mesh.alphas=[1.]*len(mesh.vertices);mesh.unlit=True
    return mesh,notes


def open_hair(workshop):
    c=workshop.character
    if workshop.model_future or workshop.future or workshop.shared_body:return
    if c.templated:
        messagebox.showinfo('Hair Studio','Inherited NPC appearance is not resolved.',parent=workshop);return
    d=EditorWindow(workshop);d.title('Hair Studio — '+(c.row.name or c.row.edid));d.geometry('1100x760');d.minsize(900,640);hold_owner(d,workshop)
    f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
    ttk.Label(f,text='Hairstyles from this NPC’s resolved race',style='Section.TLabel').pack(anchor='w')
    ttk.Label(f,text='Preview styles on the edited head. Adjust display-only fit below; Raw preserves the hair shape; unresolved styles start with geometry-derived offsets. Auto adds scalp conform. Unfitted shows the baseline without calibration.',wraplength=760,style='Hint.TLabel').pack(anchor='w',pady=(3,8))
    footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=(8,0))
    main=ttk.Panedwindow(f,orient='horizontal');main.pack(fill='both',expand=True)
    left=ttk.Frame(main,padding=4);right=ttk.Frame(main,padding=4);main.add(left,weight=1);main.add(right,weight=2)
    q=tk.StringVar(d);entry=ttk.Entry(left,textvariable=q);entry.pack(fill='x',pady=(0,5));entry.focus_set()
    table=ttk.Frame(left);table.pack(fill='both',expand=True);tree=ttk.Treeview(table,show='tree',selectmode='browse');tree.column('#0',width=245);sb=ttk.Scrollbar(table,command=tree.yview);sb.pack(side='right',fill='y');tree.configure(yscrollcommand=sb.set);tree.pack(fill='both',expand=True)
    canvas=tk.Canvas(right,bg='#10151b',highlightthickness=0);canvas.pack(fill='both',expand=True)
    preview=CharacterModelView(canvas,getattr(workshop.studio.app.view,'renderer',None));preview.set_background(workshop.background_mode.get(),False);preview.set_lighting(workshop.lighting_settings(),False);preview.set_materials(workshop.material_settings,False)
    def orbit(event):
        if preview.origin:
            x,y=preview.origin;preview.origin=(event.x,event.y);preview.camera.yaw=(preview.camera.yaw+(event.x-x)*.45)%360;preview.camera.pitch=max(-85,min(85,preview.camera.pitch+(event.y-y)*.35));preview.draw()
    canvas.bind('<B1-Motion>',orbit)
    viewtools=ttk.Frame(right);viewtools.pack(fill='x',pady=3)
    mode=tk.StringVar(d,value='On character');modebox=ttk.Combobox(viewtools,textvariable=mode,values=('On character','Unfitted','Hair only','Scalp only','Geometry','Alpha mask'),state='readonly',width=16);modebox.pack(side='left')
    for event in ('<MouseWheel>','<Button-4>','<Button-5>'):modebox.bind(event,lambda e:'break')
    def facing():
        head=next((p.mesh for p in (state['pieces'] or workshop.original_pieces) if p.label=='Head'),None)
        base=front_yaw(head.vertices,head.uvs) if head else CHARACTER_FRONT_YAW
        return (base+workshop.front_offset)%360
    def angle(offset):preview.camera.yaw=(facing()+offset)%360;preview.camera.pitch=0;preview.draw()
    for name,offset in [('Front',0),('Side',-90),('Back',180)]:ttk.Button(viewtools,text=name,command=lambda offset=offset:angle(offset)).pack(side='left',padx=2)
    fit_panel=ttk.LabelFrame(right,text='Preview fit — this NPC / hairstyle only',padding=5);fit_panel.pack(fill='x',pady=(2,0))
    fit_vars=[tk.StringVar(d,value=str(v)) for v in DEFAULT_FIT]
    fit_row=ttk.Frame(fit_panel);fit_row.pack(fill='x')
    ttk.Label(fit_row,text='Base').pack(side='left');base_box=ttk.Combobox(fit_row,textvariable=fit_vars[0],values=('Auto','Raw'),state='readonly',width=6);base_box.pack(side='left',padx=(3,6))
    fit_controls=[base_box]
    for i,label in enumerate(('Width %','Depth %','Height %'),1):
        ttk.Label(fit_row,text=label).pack(side='left',padx=(3,1));spin=ttk.Spinbox(fit_row,from_=50,to=150,increment=5,textvariable=fit_vars[i],width=4);spin.pack(side='left');fit_controls.append(spin)
    offset_row=ttk.Frame(fit_panel);offset_row.pack(fill='x',pady=3)
    for i,label in enumerate(('Left/right','Front/back','Up/down'),4):
        ttk.Label(offset_row,text=label).pack(side='left',padx=(3,1));spin=ttk.Spinbox(offset_row,from_=-30,to=30,increment=1,textvariable=fit_vars[i],width=4);spin.pack(side='left');fit_controls.append(spin)
    fit_actions=ttk.Frame(fit_panel);fit_actions.pack(fill='x')
    ttk.Label(fit_actions,text='Offsets: % of head height',style='Hint.TLabel').pack(side='left')
    detail=tk.StringVar(d);ttk.Label(right,textvariable=detail,wraplength=420,style='Hint.TLabel').pack(fill='x',pady=4)
    tools=ttk.Frame(right);tools.pack(fill='x');swatch=tk.Label(tools,bg='#606060',width=5,relief='flat');swatch.pack(side='left',padx=(0,6));rgb_label=tk.StringVar(d);ttk.Label(tools,textvariable=rgb_label).pack(side='left',padx=4)
    all_rows=choices(c);rows=[];state={'row':selected(c),'rgb':c.hair_color,'future':None,'poll':None,'pieces':None,'candidate':None,'generation':0,'camera':None,'notes':[]}
    def close():
        if state['poll'] is not None:d.after_cancel(state['poll']);state['poll']=None
        if state['future'] is not None:state['future'].cancel();state['future']=None
        d.destroy()
    d.protocol('WM_DELETE_WINDOW',close)
    def cleanup(event):
        if event.widget is d:
            if state['poll'] is not None:
                try:d.after_cancel(state['poll'])
                except tk.TclError:pass
                state['poll']=None
            if state['future'] is not None:state['future'].cancel()
    d.bind('<Destroy>',cleanup,add='+')
    def tint():
        row=state['row'];fixed=not row or flags(c,row) is None or flags(c,row)&8;rgb=None if fixed else state['rgb'] if state['rgb'] is not None else color(c,False)
        hx='#%02x%02x%02x'%rgb if rgb is not None else '#606060';swatch.configure(bg=hx);rgb_label.set('Fixed material' if fixed else hx.upper() if rgb else 'Original color')
        pick.state(['disabled'] if fixed else ['!disabled']);reset_color.state(['disabled'] if fixed else ['!disabled'])
        if state['pieces'] is not None:
            candidate=state['candidate'];candidate.hair_color=state['rgb'] if not fixed else None
            m,notes=inspection_mesh(candidate,state['pieces'],mode.get())
            old=preview.camera if preview.mesh is not None else state['camera']
            preview.set(m,'No supported geometry for this view')
            if old is not None:
                preview.camera=old
                preview.draw()
            else:
                preview.camera.yaw=facing();preview.camera.pitch=0;preview.draw()
            state['camera']=preview.camera
            warning='; '.join(state['notes']+notes)
            if mode.get()=='Alpha mask':warning='DDS opacity: white = opaque, black = transparent. '+warning
            detail.set(state.get('description','')+(' • No hair model specified' if state.get('bald') else '')+('\n'+warning[:180]+('…' if len(warning)>180 else '') if warning else ''))
    def fit_piece():
        return next((p for p in (state.get('pieces') or []) if p.label=='Hair'),None)
    def load_fit(path):
        for var,value in zip(fit_vars,settings_for(c,path,fit_piece())):var.set(str(value))
    def current_fit():
        return validated_fit([var.get() for var in fit_vars])
    def redraw_fit(*_):
        if state.get('candidate') is None:return
        path=state.get('path')
        if not path:return
        fit=current_fit()
        state['candidate'].hair_preview_fits={**getattr(c,'hair_preview_fits',{}),path:fit}
        tint()
    def normalize_fit(*_):
        for var,value in zip(fit_vars,current_fit()):var.set(str(value))
        redraw_fit()
    def preset_fit(scale):
        if state.get('pieces') is None:return
        for var,value in zip(fit_vars,('Raw',scale,scale,scale,0,0,0) if scale!=100 else default_for(fit_piece())):var.set(str(value))
        redraw_fit()
    def save_fit():
        path=state.get('path')
        if not path:return True
        if state.get('pieces') is None:return False
        fit=current_fit();fits=dict(getattr(c,'hair_preview_fits',{}))
        if fit==default_for(fit_piece()):fits.pop(path,None)
        else:fits[path]=fit
        pref_path=getattr(workshop.studio.app,'preferences_path',None)
        try:
            if pref_path:
                stored=read_settings(pref_path).get('character_hair_preview_fits',{})
                stored=dict(stored) if isinstance(stored,dict) else {}
                if fits:stored[workshop.project_key]=fits
                else:stored.pop(workshop.project_key,None)
                update_settings(pref_path,character_hair_preview_fits=stored)
        except OSError as exc:
            messagebox.showerror('Preview fit',str(exc),parent=d);return False
        c.hair_preview_fits=fits;normalize_fit();workshop.refresh_models();workshop.status.set('Hair preview calibration saved locally; game assets unchanged.');return True
    for control in fit_controls:
        for event in ('<MouseWheel>','<Button-4>','<Button-5>'):control.bind(event,lambda e:'break')
        if control is base_box:control.bind('<<ComboboxSelected>>',redraw_fit)
        else:
            control.configure(command=normalize_fit);control.bind('<Return>',normalize_fit);control.bind('<FocusOut>',normalize_fit)
    ttk.Button(fit_actions,text='85% raw',command=lambda:preset_fit(85)).pack(side='right',padx=2)
    ttk.Button(fit_actions,text='Reset',command=lambda:preset_fit(100)).pack(side='right',padx=2)
    ttk.Button(fit_actions,text='Save preview fit',command=save_fit).pack(side='right',padx=2)
    modebox.bind('<<ComboboxSelected>>',lambda e:tint())
    def pick_color():
        rgb=state['rgb'] if state['rgb'] is not None else color(c,False)
        _,hx=colorchooser.askcolor(color='#%02x%02x%02x'%rgb if rgb else '#65452e',parent=d,title='NPC hair color')
        if hx:state['rgb']=tuple(int(hx[i:i+2],16) for i in (1,3,5));tint()
    def reset_rgb():state['rgb']=None;tint()
    pick=ttk.Button(tools,text='Choose color…',command=pick_color);pick.pack(side='left',padx=4);reset_color=ttk.Button(tools,text='Original color',command=reset_rgb);reset_color.pack(side='left')
    def poll(generation):
        state['poll']=None
        if generation!=state['generation']:return
        future=state['future']
        if not future.done():state['poll']=d.after(80,lambda:poll(generation));return
        state['future']=None
        try:
            pieces,notes=future.result();state['pieces']=pieces;state['notes']=notes;load_fit(state['path']);tint()
            apply.state(['!disabled'] if any(p.label=='Hair' for p in pieces) or state.get('bald') else ['disabled'])
            for control in fit_controls:control.state(['!disabled'])
        except Exception as exc:preview.set(None,'Mesh unavailable');detail.set(detail.get()+' • '+str(exc));apply.state(['disabled'])
    def select_row(row):
        if state['poll'] is not None:d.after_cancel(state['poll']);state['poll']=None
        if state['future'] is not None:state['future'].cancel();state['future']=None
        if preview.mesh is not None:state['camera']=preview.camera
        state['generation']+=1;state['row']=row;state['pieces']=None;state['notes']=[];state['candidate']=None;state['path']=None
        apply.state(['disabled']);tint()
        for control in fit_controls:control.state(['disabled'])
        if not row:preview.set(None,'No explicit original hairstyle');detail.set('Original hairstyle is unresolved.');return
        data=c.index.read(row).fields()
        try:path=path_for(data.get('MODL',b''),'model')
        except ValueError as exc:preview.set(None,'Invalid model path');detail.set(str(exc));apply.state(['disabled']);return
        state['description']=f'{row.name or row.edid} • {row.source} • {path or "No model path"}';detail.set(state['description']);preview.set(None,'Loading hairstyle on head…')
        state['bald']=not path
        state['path']=path;load_fit(path)
        state['candidate']=candidate_character(c,row)
        state['future']=track_future(d,'Loading hairstyle…',workshop.studio.app.mesh_executor.submit(load_hair,state['candidate'],tuple(workshop.pieces)));state['poll']=d.after(80,lambda:poll(state['generation']))
    def on_select(_=None):
        sel=tree.selection()
        if sel:
            row=rows[int(sel[0])]
            if row!=state['row']:select_row(row)
    def refresh(*_):
        words=q.get().casefold().split();rows[:]=[r for r in all_rows if all(w in f'{r.name} {r.edid} {r.source}'.casefold() for w in words)];tree.delete(*tree.get_children())
        for i,r in enumerate(rows):tree.insert('','end',iid=str(i),text=(r.name or r.edid)+('  • original' if r==current(c) else ''))
        if state['row'] in rows:tree.selection_set(str(rows.index(state['row'])));tree.see(str(rows.index(state['row'])))
    def copy_report():
        report=[f'NPC: {c.row.name or c.row.edid} ({c.row.source} {c.row.id:08X})',state.get('description','No selected style'),f'Color: {rgb_label.get()}',f'Preview fit: {current_fit()}', 'Preview: static head assembly; experimental FaceGen when compatible; no full skeletal deformation.']
        for p in state['pieces'] or []:
            if p.label not in ('Head','Hair'):continue
            m=p.mesh;report.append(f'{p.label}: {len(m.vertices)} vertices, {len(m.faces)} triangles; bounds {m.bounds}')
            if p.unfitted_mesh is not None:report.append(f'  Before scalp fit: bounds {p.unfitted_mesh.bounds}; changed vertices {sum(a!=b for a,b in zip(p.unfitted_mesh.vertices,m.vertices))}')
            for start,count,path in m.parts:report.append(f'  {count} triangles | {path} | alpha test {m.alpha_modes.get(start)} | blend {start in m.blend_ranges}')
            if p.resource:report.append(f'  Record texture: {p.resource.path}; mapped diffuse: {p.target}')
            report.extend(m.texture_errors)
        if state['pieces'] and state['candidate']:
            mesh,_,_=combine(state['candidate'],state['pieces'],True,True)
            if mesh:report.extend(['Effective preview hair materials:',*mesh.hair_material_report])
        report.append(f'Geometry-derived default fit: {default_for(fit_piece())}; applied only when no saved fit exists.');report.extend(state['notes']);d.clipboard_clear();d.clipboard_append('\n'.join(report))
    ttk.Button(footer,text='Copy diagnostics',command=copy_report).pack(side='left',padx=6)
    def original():
        state['rgb']=None;select_row(current(c));refresh()
    def commit():
        if current_fit()!=settings_for(c,state.get('path'),fit_piece()) and not save_fit():return
        try:
            row=state['row'];rgb=state['rgb']
            if row is None or flags(c,row) is None or flags(c,row)&8:rgb=None
            assign(c,row);set_color(c,rgb)
        except Exception as exc:messagebox.showerror('Hair Studio',str(exc),parent=d);return
        close();workshop.fill_resources();workshop.views.select(workshop.compare_tab);workshop.head_only.set(True);workshop.hide_hair.set(False);workshop.load_model();workshop.status.set('Hair appearance updated. Save to project to include it in publishing.')
    ttk.Button(footer,text='Restore original hair',command=original).pack(side='left');ttk.Button(footer,text='Cancel',command=close).pack(side='right');apply=ttk.Button(footer,text='Apply to NPC',style='Accent.TButton',command=commit);apply.pack(side='right',padx=6)
    tree.bind('<<TreeviewSelect>>',on_select);q.trace_add('write',refresh);refresh();select_row(state['row']);return d
