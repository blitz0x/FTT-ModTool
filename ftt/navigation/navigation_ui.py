"""Modeless per-cell navigation workspace; main renderer is not touched."""
from window_policy import EditorWindow
import tkinter as tk
from processing import processing, track_future
from concurrent.futures import Future
import copy, queue, threading
from tkinter import ttk
from dark_dialogs import messagebox, filedialog
from ftt.navigation.navigation import N,STEP,key,generate_cell,build_meshes,components,triangle_states,edit_triangle,triangle_count,inspect_tiles,inspect_world,authored_cell,authored_count
from brush_slider import BrushSlider
from ftt.navigation.navigation_controls import NavigationControls, heading, hint, action, wrapped_label

class NavigationEditor(EditorWindow):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.title('Navigation meshes | Exterior world');self.geometry('1050x760');self.minsize(850,670);self.configure(bg='#171b22');self.protocol('WM_DELETE_WINDOW',self.close);self.cell=(0,0);self.active=False;self.last=None;self.slope=tk.IntVar(value=35);self.clearance=tk.IntVar(value=22);self.geometry_mode=tk.BooleanVar(value=True);self.avoid_water=tk.BooleanVar(value=True);self.mode=tk.IntVar(value=0);self.export=tk.BooleanVar(value=app.world.navigation.get('export',False));self.status=tk.StringVar();self.detail=tk.StringVar();self.radius=tk.IntVar(value=1);self.generation=None;self.generation_job=None;self.triangle_mode=tk.BooleanVar(value=False);self.regions=tk.BooleanVar(value=False);self.inspection=None;self.last_screen=None;self.job_kind='generation';self.manual_mode=tk.StringVar(value='Move vertices');self.manual_enabled=tk.BooleanVar(value=False);self.vertex_drag=None;self.manual_preview=None;self.manual_face_items=[];self.manual_vertex_items=[];self.door_report=None;self.door_export=tk.BooleanVar(value=app.world.navigation.get('door_links',False));self.grid_export=tk.BooleanVar(value=app.world.navigation.get('spatial_grid',False));self.auto_export=tk.BooleanVar(value=app.world.auto_navigation and 'export' not in app.world.navigation)
        top=ttk.Frame(self,padding=10);top.pack(fill='x');ttk.Label(top,text='EXTERIOR NAVIGATION',foreground='#79b7d6',font=('Segoe UI',14,'bold')).pack(side='left');app.button(top,'Close',self.close).pack(side='right');self.cancel_button=app.button(top,'Cancel operation',self.cancel_generation);self.cancel_button.pack(side='right',padx=4);self.cancel_button.state(['disabled'])
        body=ttk.Frame(self,padding=(10,0,10,8));body.pack(fill='both',expand=True);self.controls=NavigationControls(body);self.controls.pack(side='left',fill='y',padx=(0,10));left=self.controls.build;settings=self.controls.settings;advanced=self.controls.advanced;center=ttk.Frame(body);center.pack(side='left',fill='both',expand=True)
        heading(left,'World cells');self.overview=tk.Canvas(left,bg='#10151b',highlightthickness=0,width=225,height=125);self.overview.pack(fill='x',pady=4);self.overview.bind('<Button-1>',self.choose_cell);self.overview.bind('<Configure>',lambda e:self.draw_overview());ttk.Label(left,textvariable=self.detail,wraplength=242).pack(fill='x',pady=4)
        heading(left,'Generate navigation');action(left,app,'Generate travel coverage',self.generate_travel,True);action(left,app,'Generate selected cell',lambda:self.generate(False));action(left,app,'Generate missing cells',lambda:self.generate(True,missing_only=True))
        heading(left,'Inspect & repair');action(left,app,'Validate connectivity',self.check);action(left,app,'Inspect door landings',self.check_doors);ttk.Checkbutton(left,text='Color connected regions',variable=self.regions,command=self.show_regions).pack(anchor='w',pady=4);self.publish_mode=tk.StringVar(self);ttk.Label(left,textvariable=self.publish_mode,style='Hint.TLabel',wraplength=242,justify='left').pack(fill='x',pady=4)
        heading(settings,'Generation settings')
        for title,var,lo,hi in [('Max slope (degrees)',self.slope,0,75),('Object clearance (units)',self.clearance,0,1024)]:
            row=ttk.Frame(settings);row.pack(fill='x');ttk.Label(row,text=title).pack(side='left');ttk.Label(row,textvariable=var).pack(side='right');ttk.Scale(settings,from_=lo,to=hi,variable=var,orient='horizontal').pack(fill='x',pady=(0,4))
        ttk.Checkbutton(settings,text='Use model geometry',variable=self.geometry_mode).pack(anchor='w');ttk.Checkbutton(settings,text='Avoid submerged terrain',variable=self.avoid_water).pack(anchor='w');hint(settings,'Settings apply to selected or missing cells and full-world regeneration. Travel coverage uses automatic project defaults.');action(settings,app,'Regenerate entire world',lambda:self.generate(True));action(settings,app,'Clear selected cell',self.clear)
        heading(advanced,'Publishing settings');hint(advanced,'Automatic mode preserves existing painting and fills missing travel / NPC cells on publish.')
        from ftt.navigation.navi_export_ui import add as add_navi_toggle
        self.navi_export=add_navi_toggle(self,advanced,compact=True);self.auto_check=ttk.Checkbutton(advanced,text='Finalize automatically',variable=self.auto_export,command=self.toggle_auto);self.auto_check.pack(anchor='w');self.manual_checks=[]
        for label,var,command in [('Manual geometry',self.export,self.toggle_export),('Spatial grids',self.grid_export,self.toggle_grid_export),('Door links',self.door_export,self.toggle_door_export)]:
            b=ttk.Checkbutton(advanced,text=label,variable=var,command=command);b.pack(anchor='w');self.manual_checks.append(b)
        heading(advanced,'Diagnostics');action(advanced,app,'Finalize project…',lambda:__import__('ftt.navigation.navigation_project_ui', fromlist=["*"]).open_editor(app));action(advanced,app,'Finalization preflight',self.check_finalization);action(advanced,app,'Mark drafts reviewed',self.mark_reviewed);action(advanced,app,'Inspect master examples',self.check_master_examples);action(advanced,app,'Share native evidence…',self.share_native_evidence);action(advanced,app,'Inspect existing ESP / ESM…',self.share_plugin_evidence);action(advanced,app,'Inspect NAVI candidates…',self.inspect_map_candidates)
        self.controls.finish()
        bar=ttk.Frame(center);bar.pack(fill='x');ttk.Label(bar,text='Paint:').pack(side='left');
        for val,txt in [(1,'Walkable'),(0,'Blocked'),(2,'Preferred')]:ttk.Radiobutton(bar,text=txt,variable=self.mode,value=val).pack(side='left',padx=5)
        ttk.Checkbutton(bar,text='Triangle',variable=self.triangle_mode,command=self.change_brush).pack(side='left',padx=5);ttk.Label(bar,text='Brush:').pack(side='left',padx=(10,0));self.brush_combo=ttk.Combobox(bar,textvariable=self.radius,values=[1,2,3,4],state='readonly',width=3);self.brush_combo.pack(side='left');
        history=ttk.Frame(center);history.pack(fill='x',pady=(3,0));app.button(history,'Redo',lambda:self.history(True)).pack(side='right');app.button(history,'Undo',lambda:self.history(False)).pack(side='right',padx=3)
        manual_bar=ttk.Frame(center);manual_bar.pack(fill='x',pady=(5,0));ttk.Checkbutton(manual_bar,text='Edit geometry',variable=self.manual_enabled,command=self.manual_switch).pack(side='left');self.manual_combo=ttk.Combobox(manual_bar,textvariable=self.manual_mode,values=('Move vertices','Split triangle','Flip shared edge','Paint triangle'),state='readonly',width=17);self.manual_combo.pack(side='left',padx=5);self.manual_combo.bind('<<ComboboxSelected>>',lambda e:self.manual_switch());app.button(manual_bar,'Reset geometry',self.reset_geometry).pack(side='right');ttk.Label(history,text='Border vertices locked',foreground='#a4b2c0').pack(side='left',padx=5)
        self.canvas=tk.Canvas(center,bg='#10151b',highlightthickness=0);self.canvas.pack(fill='both',expand=True,pady=5);self.canvas.bind('<Configure>',lambda e:self.draw());self.canvas.bind('<Button-1>',self.begin);self.canvas.bind('<B1-Motion>',self.drag);self.canvas.bind('<ButtonRelease-1>',self.end);self.canvas.bind('<Escape>',self.cancel_vertex);self.canvas.bind('<Control-z>',lambda e:self.history(False));self.canvas.bind('<Control-y>',lambda e:self.history(True));self.canvas.bind('<Control-Shift-Z>',lambda e:self.history(True));
        wrapped_label(center,text='Green: walkable  •  Gold: preferred  •  Red: blocked  •  Blue: submerged  •  Dots: objects  •  Edges: cyan joined, orange blocked, gray missing',foreground='#a4b2c0',wraplength=480)
        bottom=ttk.Frame(self,padding=(10,4,10,8));bottom.pack(fill='x',side='bottom',before=body);wrapped_label(bottom,textvariable=self.status,foreground='#79b7d6',wraplength=820);self.status.set('Generate travel coverage, or select a cell and generate its navigation. Check publishing settings under Advanced if using manual export.');self.sync_export();self.draw()
        from window_policy import refresh_on_focus
        refresh_on_focus(self,app,self.reconcile_workspace)
    def reconcile_workspace(self):
        if self.inspection and self.inspection[:2]!=(id(self.world),getattr(self.app,'workspace_revision',0)):
            self.inspection=None;self.status.set('Project changed. Run Validate connectivity to refresh region colors.')
        if self.vertex_drag and self.vertex_drag[:3]!=(id(self.world),self.cell,getattr(self.app,'workspace_revision',0)):self.cancel_vertex()
        self.sync_export();self.navi_export.set(self.world.navi_export);self.draw()
    @property
    def world(self):return self.app.world
    def cells(self):return self.world.navigation.get('cells',{})
    def start(self,label):
        if self.inspection is not None:self.status.set('Navigation changed. Run Validate connectivity to refresh region colors.')
        self.inspection=None;self.door_report=None;self.app.snapshot_fields(label,('navigation',))
    def commit(self):self.app.finish_edit();self.app.dirty=True;self.sync_export();self.draw();self.app.queue_project_autosave()
    def draw_overview(self):
        c=self.overview;c.delete('all');s=self.world.size;sy=self.world.height_cells;step=max(1,min((c.winfo_width()-8)/s,(c.winfo_height()-8)/sy))
        self.overstep=step
        for y in range(sy):
            for x in range(s):
                tiles=self.cells().get(key(x,y));fill='#294c40' if tiles is not None and authored_count(self.world.navigation,x,y) else '#503438' if tiles is not None else '#29323d';a=4+x*step;b=4+(sy-1-y)*step;c.create_rectangle(a,b,a+step,b+step,fill=fill,outline='#667c8b' if (x,y)==self.cell else '#171b22',width=2 if (x,y)==self.cell else 1)
                if s<=8:c.create_text(a+step/2,b+step/2,text=f'{x},{y}',fill='#e3e8ef',font=('Segoe UI',8))
    def choose_cell(self,e):
        self.end();s=self.world.size;step=self.overstep;x=int((e.x-4)//step);y=self.world.height_cells-1-int((e.y-4)//step)
        if 0<=x<s and 0<=y<self.world.height_cells:self.cell=(x,y);self.draw()
    def draw(self):
        if self.vertex_drag and self.vertex_drag[:3]!=(id(self.world),self.cell,getattr(self.app,'workspace_revision',0)):
            self.vertex_drag=None;self.manual_preview=None
        c=self.canvas;c.delete('all');cx,cy=self.cell
        if cx>=self.world.size or cy>=self.world.height_cells:self.cell=cx,cy=(0,0)
        self.draw_overview();tiles=self.cells().get(key(cx,cy));self.detail.set(f'Cell {cx}, {cy} — '+(f'{authored_count(self.world.navigation,cx,cy)} walkable triangles' if tiles is not None else 'Not generated'))
        size=max(16,min(c.winfo_width(),c.winfo_height())-24);self.tile_size=size/N;self.origin=((c.winfo_width()-size)/2,(c.winfo_height()-size)/2);ox,oy=self.origin;d=self.tile_size;water=self.world.water.get(key(cx,cy));heights=[self.world.height(cx*4096+i*STEP+128,cy*4096+j*STEP+128) for j in range(N) for i in range(N)];lo=min(heights);hi=max(heights)
        labels=self.region_labels()
        palette=('#4b805d','#b27b56','#677bb1','#a260a0','#569ba0','#b3a35a')
        custom=self.world.navigation.get('manual',{}).get(key(cx,cy))
        mesh=self.manual_preview or custom or (authored_cell(self.world.navigation,cx,cy) if self.manual_enabled.get() else None)
        if mesh is not None:
            self.draw_manual(mesh,labels,palette,custom is not None)
        else:
            for j in range(N):
                for i in range(N):
                    k=j*N+i;h=heights[k];shade=int(55+55*(h-lo)/max(1,hi-lo));t=tiles[k] if tiles is not None else None
                    a=ox+i*d;b=oy+(N-1-j)*d
                    if t is None:
                        color='#365c78' if water and h<water['height'] else '#%02x%02x%02x'%(shade,shade,shade)
                        c.create_rectangle(a,b,a+d,b+d,fill=color,outline='#242e33');continue
                    for half,(state,coords) in enumerate(zip(triangle_states(t),((a,b+d,a+d,b+d,a+d,b),(a,b+d,a+d,b,a,b)))):
                        color='#4b805d' if state==1 else '#b59345' if state==2 else '#784447'
                        if not state and water and h<water['height']:color='#365c78'
                        region=labels.get((cx*N+i,cy*N+j,half))
                        if state and region is not None:color=palette[region%len(palette)]
                        c.create_polygon(*coords,fill=color,outline='#b4cb9f' if state else '#242e33')
        if tiles is not None:self.draw_borders(mesh or authored_cell(self.world.navigation,cx,cy))
        for obj in self.world.objects:
            x=obj['x']-cx*4096;y=obj['y']-cy*4096
            if 0<=x<4096 and 0<=y<4096:
                a=ox+x/STEP*d;b=oy+(N-y/STEP)*d;c.create_oval(a-3,b-3,a+3,b+3,fill='#dde6ee',outline='#19232d')
        if self.door_report and self.door_report[:2]==(id(self.world),getattr(self.app,'workspace_revision',0)):
            for row in self.door_report[2]:
                if row.cell!=self.cell:continue
                a,b=self.screen((row.position[0]-cx*4096,row.position[1]-cy*4096));color='#77edc2' if row.triangle is not None else '#ff916f'
                c.create_oval(a-6,b-6,a+6,b+6,outline=color,width=2,tags=('door_nav',));c.create_text(a+9,b-8,text=row.label,fill=color,anchor='w',tags=('door_nav',))
    def check_finalization(self):
        if self.generation:return
        self.end();frozen=copy.copy(self.world)
        frozen.navigation=copy.deepcopy(self.world.navigation);frozen.heights=[row[:] for row in self.world.heights]
        from ftt.navigation.nav_finalize import audit_world
        self.start_job('finalization','Checking finalization geometry…',lambda stop:(audit_world(frozen,stop.is_set),''))
    def check_master_examples(self):
        if self.generation:return
        master=self.app.game_master
        if master is None:self.status.set('Load the original game Data folder first.');return
        from ftt.navigation.nav_finalize import master_evidence
        path=master.path
        self.start_job('evidence','Reading finalized examples from FalloutNV.esm…',lambda stop:(master_evidence(path,stop.is_set),''))
    def share_native_evidence(self):
        if self.generation:return
        master=self.app.game_master
        if master is None:self.status.set('Load the original game Data folder first.');return
        from ftt.navigation.native_nav_evidence import collect
        path=master.path
        self.start_job('native_evidence','Collecting matched native navigation examples…',lambda stop:(collect(path,stop.is_set),''))
    def share_plugin_evidence(self):
        if self.generation:return
        path=filedialog.askopenfilename(parent=self,title="Select an existing mod with finalized navigation",filetypes=[("Game plugins","*.esp *.esm"),("All files","*.*")])
        if not path:return
        from ftt.navigation.native_nav_evidence import collect
        self.start_job("native_evidence","Collecting existing plugin navigation evidence…",lambda stop:(collect(path,stop.is_set),""))
    def inspect_map_candidates(self):
        if self.generation:return
        path=filedialog.askopenfilename(parent=self,title='Select your exported project plugin',filetypes=[('Game plugins','*.esp *.esm'),('All files','*.*')])
        if not path:return
        from ftt.navigation.native_nav_map import inspect_plugin
        self.start_job('map_candidates','Building read-only NAVI candidate report…',lambda stop:(inspect_plugin(path,stop.is_set),''))
    def show_map_candidates(self,data):
        import json,os,tempfile
        from pathlib import Path
        summary=data['summary'];self.status.set(f"{summary['candidates']}/{summary['meshes']} NAVI candidates; {summary['with_grid']} have spatial grids; {summary['skipped']} skipped. No plugin records written.")
        p=filedialog.asksaveasfilename(parent=self,title='Save NAVI candidate report',initialfile='FTT-NAVI-Candidates.json',defaultextension='.json',filetypes=[('JSON report','*.json')])
        if not p:return
        tmp=None
        try:
            dest=Path(p)
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=dest.parent,delete=False) as f:
                tmp=Path(f.name);json.dump(data,f,indent=2,allow_nan=False)
            os.replace(tmp,dest)
        except Exception as e:messagebox.showerror('NAVI candidates',str(e),parent=self)
        finally:
            if tmp is not None:tmp.unlink(missing_ok=True)
    def show_native_evidence(self,data):
        import json, os, tempfile
        from pathlib import Path
        summary=data['summary']
        self.status.set(f"Observed {summary['exterior']} exterior and {summary['interior']} interior samples; {summary['matched_maps']} matched NAVI entries. No native records changed.")
        if not summary['samples'] and not data.get('navi_records'):
            messagebox.showinfo('Native navigation evidence','No supported finalized navigation examples were found in the selected plugin.',parent=self);return
        p=filedialog.asksaveasfilename(parent=self,title='Save native navigation evidence',initialfile='FTT-Native-Navigation-Evidence.json',defaultextension='.json',filetypes=[('JSON evidence','*.json')])
        if not p:return
        tmp=None
        try:
            dest=Path(p)
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=dest.parent,delete=False) as f:
                tmp=Path(f.name);json.dump(data,f,indent=2,allow_nan=False)
            os.replace(tmp,dest);self.status.set(f"Saved {summary['samples']} matched navigation samples to {dest.name}. Share this JSON for format investigation.")
        except Exception as e:
            messagebox.showerror('Native navigation evidence',str(e),parent=self)
        finally:
            if tmp is not None:tmp.unlink(missing_ok=True)
    def show_finalization(self,data):
        from ftt.navigation.nav_finalize import format_preflight
        self.status.set(format_preflight(data))
    def show_master_examples(self,data):
        import json
        win=tk.Toplevel(self);win.title('Master navigation evidence (read only)');win.geometry('740x520');win.transient(self)
        ttk.Label(win,text='Observed record headers and lengths only. Unknown payloads are not used in exports.',wraplength=700).pack(fill='x',padx=8,pady=8)
        raw=json.dumps(data,indent=2);self.app.button(win,'Copy report',lambda:(win.clipboard_clear(),win.clipboard_append(raw))).pack(anchor='w',padx=8)
        frame=ttk.Frame(win);frame.pack(fill='both',expand=True,padx=8,pady=8);text=tk.Text(frame,bg='#171b22',fg='#d9e2ec',wrap='none');scroll=ttk.Scrollbar(frame,command=text.yview);text.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');text.pack(fill='both',expand=True);text.insert('1.0',raw);text.configure(state='disabled')
        self.status.set(f"Observed {len(data['grids'])} NVGD grids and {len(data['map_entries'])} NVMI entries. Read-only evidence, not finalization.")
    def check_doors(self):
        if self.generation:return
        self.end()
        frozen=copy.copy(self.world)
        for attr in ('navigation','heights','objects','interiors','door_links','cross_links','route','arrival','extra_gates'):
            setattr(frozen,attr,copy.deepcopy(getattr(self.world,attr)))
        from ftt.navigation.nav_doors import inspect
        self.start_job('doors','Inspecting exterior door landings…',lambda stop:(inspect(frozen,stop.is_set),''))
    def apply_door_inspection(self,rows):
        self.door_report=(id(self.world),getattr(self.app,'workspace_revision',0),rows)
        self.status.set(f'{sum(r.triangle is not None for r in rows)}/{len(rows)} exterior door landings on walkable triangles. Green: linked; orange: blocked, missing or height mismatch. Interior/original destinations not finalized.')
        self.draw()
        if getattr(self,'door_window',None) and self.door_window.winfo_exists():self.door_window.destroy()
        win=tk.Toplevel(self);self.door_window=win;win.title('Exterior door landing report');win.geometry('720x340');win.transient(self)
        tree=ttk.Treeview(win,columns=('cell','triangle','status'),show='tree headings');tree.heading('#0',text='Door / landing');tree.heading('cell',text='Cell');tree.heading('triangle',text='Triangle');tree.heading('status',text='Status');tree.column('#0',width=230);tree.column('cell',width=85);tree.column('triangle',width=80);tree.column('status',width=280)
        scroll=ttk.Scrollbar(win,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
        for i,r in enumerate(rows):tree.insert('', 'end',iid=str(i),text=f'{r.label} [{r.door:08X}]',values=(f'{r.cell[0]}, {r.cell[1]}',r.triangle if r.triangle is not None else '—',r.status))
        def focus(e):
            selected=tree.selection()
            if not selected or not self.door_report or self.door_report[:2]!=(id(self.world),getattr(self.app,'workspace_revision',0)):return
            row=rows[int(selected[0])]
            if all(0<=v<b for v,b in zip(row.cell,self.world.dimensions)):self.cell=row.cell;self.draw();self.lift();win.lift()
        tree.bind('<Double-1>',focus)
        ttk.Label(win,text='Double-click a row to inspect its arrival cell. Results are a snapshot, not a runtime pathfinding test.',wraplength=690).pack(fill='x',padx=8,pady=6)
    def sync_export(self):
        n=self.world.navigation;auto=self.world.auto_navigation and 'export' not in n
        self.auto_export.set(auto);self.publish_mode.set('Publishing: automatic finalization' if auto else 'Publishing: manual export — review Advanced settings');self.auto_check.state(['!disabled' if self.world.auto_navigation else 'disabled'])
        for k,var in [('export',self.export),('door_links',self.door_export),('spatial_grid',self.grid_export)]:var.set(auto or bool(n.get(k)))
        for b in self.manual_checks:b.state(['disabled' if auto else '!disabled'])
    def toggle_auto(self):
        if self.generation or not self.world.auto_navigation:self.sync_export();return
        self.end();self.start('Exterior navigation mode');n=self.world.navigation
        if self.auto_export.get():
            for k in ('export','door_links','spatial_grid'):n.pop(k,None)
        else:n.update(export=False,door_links=False,spatial_grid=False)
        self.commit()
    def generate_travel(self):
        if self.generation:return
        if self.app.game_master is None:self.status.set('Load the game Data folder first.');return
        self.end();frozen=copy.deepcopy(self.world);master=self.app.game_master
        for k in ('export','door_links','spatial_grid'):frozen.navigation.pop(k,None)
        existing=set(frozen.navigation.get('cells',{}))
        def compute(stop):
            from ftt.navigation.auto_exterior_nav import prepare
            n,notes,warnings,_=prepare(frozen,frozen,master,stop.is_set)
            return {k:v for k,v in n.get('cells',{}).items() if k not in existing},' '.join(notes+warnings) or 'No additional travel or NPC cells needed.'
        self.start_job('generation','Generating editable travel-area navigation…',compute)
    def toggle_grid_export(self):
        if self.generation:self.grid_export.set(self.world.navigation.get('spatial_grid',False));return
        self.start('Navigation spatial grid setting');self.world.navigation.setdefault('export',False);self.world.navigation['spatial_grid']=bool(self.grid_export.get());self.commit()
    def toggle_door_export(self):
        if self.generation:self.door_export.set(self.world.navigation.get('door_links',False));return
        if self.door_export.get() and not messagebox.askyesno('Experimental door links','Write experimental NVDP / XNDP metadata only for valid exterior arrival triangles when NAVM export is enabled? NAVI merging and runtime behavior are not verified.',parent=self):self.door_export.set(False);return
        self.start('Navigation door export setting');self.world.navigation.setdefault('export',False);self.world.navigation['door_links']=bool(self.door_export.get());self.commit()
    def screen(self,p):
        ox,oy=self.origin;d=self.tile_size/STEP;return ox+p[0]*d,oy+(4096-p[1])*d
    def local_point(self,e):
        ox,oy=self.origin;d=self.tile_size/STEP;return (e.x-ox)/d,4096-(e.y-oy)/d
    def draw_manual(self,mesh,labels,palette,custom):
        from ftt.navigation.manual_nav import boundary
        c=self.canvas;cx,cy=self.cell;v=mesh['vertices'];points=[self.screen(p) for p in v];self.manual_face_items=[];self.manual_vertex_items=[]
        for i,(a,b,d,state) in enumerate(mesh['faces']):
            color='#4b805d' if state==1 else '#b59345' if state==2 else '#784447'
            region=labels.get(('manual',cx,cy,i) if custom else (cx*N+(i//2)%N,cy*N+(i//2)//N,i%2))
            if state and region is not None:color=palette[region%len(palette)]
            self.manual_face_items.append(c.create_polygon(*points[a],*points[b],*points[d],fill=color,outline='#b4cb9f' if state else '#242e33',tags=('manual_face',)))
        if self.manual_enabled.get() and self.manual_mode.get()=='Move vertices':
            selected=self.vertex_drag[3] if self.vertex_drag else None
            for i,(x,y) in enumerate(points):
                locked=boundary(v[i]);r=4 if i==selected else 2.5
                self.manual_vertex_items.append(c.create_oval(x-r,y-r,x+r,y+r,fill='#f6d38b' if i==selected else '#7b8795' if locked else '#c9edff',outline='',tags=('nav_vertex',)))
    def draw_borders(self,mesh):
        from ftt.navigation.manual_nav import active_boundary
        cx,cy=self.cell;near={}
        for a,b in active_boundary(mesh):
            dx=-1 if a[0]==b[0]==0 else 1 if a[0]==b[0]==4096 else 0
            dy=-1 if a[1]==b[1]==0 else 1 if a[1]==b[1]==4096 else 0
            nx,ny=cx+dx,cy+dy
            if not(0<=nx<self.world.size and 0<=ny<self.world.height_cells):continue
            if (nx,ny) not in near:
                other=authored_cell(self.world.navigation,nx,ny);near[nx,ny]=active_boundary(other) if other is not None else None
            edges=near[nx,ny];target=tuple((p[0]-dx*4096,p[1]-dy*4096) for p in (b,a));color='#929ca6' if edges is None else '#63d9dc' if target in edges else '#e9a35f'
            self.canvas.create_line(*self.screen(a),*self.screen(b),fill=color,width=3,tags=('nav_border',))
    def manual_switch(self):
        self.end();self.status.set('Drag an interior vertex, split a triangle, flip a shared edge, or paint its state. Geometry follows terrain.' if self.manual_enabled.get() else 'Grid painting; manually edited cells require geometry mode or Reset geometry.');self.draw()
    def reset_geometry(self):
        if self.generation:return
        self.end();k=key(*self.cell)
        if k not in self.world.navigation.get('manual',{}):return
        if not messagebox.askyesno('Reset geometry?','Discard manual vertex, split and triangle-state edits for this cell? Restore the original grid painting.',parent=self):return
        self.start('Reset navigation geometry');self.world.navigation['manual'].pop(k)
        if not self.world.navigation['manual']:self.world.navigation.pop('manual')
        self.commit()
    def manual_commit(self,mesh,label):
        from ftt.navigation.manual_nav import validate
        try:validate(mesh)
        except ValueError as e:self.status.set(str(e));self.draw();return
        if self.app.history_pending is not None:self.status.set('Finish the other edit first.');self.draw();return
        self.start(label);self.world.navigation.setdefault('manual',{})[key(*self.cell)]=mesh;self.commit();self.status.set(label+' committed. Review slope and clearance before export.')
    def manual_begin(self,e):
        from ftt.navigation.manual_nav import boundary,hit_face,split,painted,flip_edge,nearest_edge
        import math
        mesh=authored_cell(self.world.navigation,*self.cell)
        if mesh is None:self.status.set('Generate the selected cell before editing geometry.');return
        x,y=self.local_point(e);mode=self.manual_mode.get()
        self.canvas.focus_set()
        if mode=='Move vertices':
            i=min(range(len(mesh['vertices'])),key=lambda i:math.dist((e.x,e.y),self.screen(mesh['vertices'][i])))
            if math.dist((e.x,e.y),self.screen(mesh['vertices'][i]))>9:return
            if boundary(mesh['vertices'][i]):self.status.set('Cell-border vertices are locked to preserve neighboring links.');return
            self.vertex_drag=(id(self.world),self.cell,getattr(self.app,'workspace_revision',0),i,mesh,(x,y));self.manual_preview=copy.deepcopy(mesh);self.draw();return
        if mode=='Flip shared edge':
            edge,distance=nearest_edge(mesh,x,y)
            if distance*self.tile_size/STEP<=9:
                try:self.manual_commit(flip_edge(mesh,*edge),'Flip navigation edge')
                except ValueError as exc:self.status.set(str(exc))
            return
        i=hit_face(mesh,x,y)
        if i is None:return
        try:
            if mode=='Split triangle':self.manual_commit(split(mesh,i),'Split navigation triangle')
            elif mesh['faces'][i][3]!=self.mode.get():self.manual_commit(painted(mesh,i,self.mode.get()),'Paint manual triangle')
        except ValueError as exc:self.status.set(str(exc))
    def manual_drag(self,e):
        if self.vertex_drag[:3]!=(id(self.world),self.cell,getattr(self.app,'workspace_revision',0)):self.cancel_vertex();return
        from ftt.navigation.manual_nav import area
        x,y=self.local_point(e);i=self.vertex_drag[3];start=self.vertex_drag[5];original=self.vertex_drag[4]['vertices'][i];v=self.manual_preview['vertices'];v[i]=[round(original[0]+x-start[0]),round(original[1]+y-start[1])]
        for fi,(a,b,c,state) in enumerate(self.manual_preview['faces']):
            if i not in (a,b,c):continue
            item=self.manual_face_items[fi];self.canvas.coords(item,*self.screen(v[a]),*self.screen(v[b]),*self.screen(v[c]));self.canvas.itemconfigure(item,outline='#ff6a6a' if area(v[a],v[b],v[c])<=0 else '#b4cb9f' if state else '#242e33')
        if self.manual_vertex_items:
            x,y=self.screen(v[i]);self.canvas.coords(self.manual_vertex_items[i],x-4,y-4,x+4,y+4)
    def cancel_vertex(self,e=None):
        if self.vertex_drag:
            self.vertex_drag=None;self.manual_preview=None;self.draw()
        return 'break'
    def finish_vertex(self):
        identity,cell,revision,i,original,_=self.vertex_drag;mesh=self.manual_preview;self.vertex_drag=None;self.manual_preview=None
        if (identity,cell,revision)!=(id(self.world),self.cell,getattr(self.app,'workspace_revision',0)):self.draw();self.status.set('Project changed; vertex move discarded.');return
        if mesh==original:self.draw();return
        self.manual_commit(mesh,'Move navigation vertex')
    def region_labels(self):
        if self.regions.get() and self.inspection and self.inspection[:2]==(id(self.world),getattr(self.app,'workspace_revision',0)):
            return self.inspection[2]
        return {}
    def show_regions(self):
        if self.regions.get():
            if not self.generation:self.check()
            else:self.draw()
        else:self.draw()
    def change_brush(self):
        self.end()
        if self.triangle_mode.get():self.radius.set(1);self.brush_combo.configure(state='disabled')
        else:self.brush_combo.configure(state='readonly')
    def locate(self,e):
        ox,oy=self.origin;d=self.tile_size;i=int((e.x-ox)//d);j=N-1-int((e.y-oy)//d)
        if not (0<=i<N and 0<=j<N):return None
        if self.triangle_mode.get():
            fx=(e.x-ox)/d-i;fy=N-(e.y-oy)/d-j
            return i,j,0 if fy<=fx else 1
        return i,j
    def paint(self,p):
        if p is None or key(*self.cell) in self.world.navigation.get('manual',{}):return
        tiles=self.world.navigation.setdefault('cells',{}).setdefault(key(*self.cell),[0]*(N*N));i,j=p[:2];r=self.radius.get()-1
        if len(p)==3:
            k=j*N+i;tiles[k]=edit_triangle(tiles[k],p[2],self.mode.get());return
        for y in range(max(0,j-r),min(N,j+r+1)):
            for x in range(max(0,i-r),min(N,i+r+1)):tiles[y*N+x]=self.mode.get()
    def begin(self,e):
        if self.generation:return
        if self.manual_enabled.get():self.manual_begin(e);return
        if key(*self.cell) in self.world.navigation.get('manual',{}):self.status.set('Use Edit geometry / Paint triangle for manual cells, or Reset geometry.');return
        p=self.locate(e)
        if p is None:return
        self.canvas.focus_set();self.start('Paint navigation');self.active=True;self.last=p;self.last_screen=(e.x,e.y);self.paint(p);self.draw()
    def drag(self,e):
        if self.vertex_drag:self.manual_drag(e);return
        if not self.active:return
        p=self.locate(e)
        if p is None or p==self.last:return
        if self.triangle_mode.get():
            from types import SimpleNamespace
            a,b=self.last_screen;dx=e.x-a;dy=e.y-b;n=max(1,int(max(abs(dx),abs(dy))/max(1,self.tile_size/4))+1)
            for i in range(1,n+1):self.paint(self.locate(SimpleNamespace(x=a+dx*i/n,y=b+dy*i/n)))
        else:
            a,b=self.last[:2];dx=p[0]-a;dy=p[1]-b;n=max(abs(dx),abs(dy),1)
            for i in range(1,n+1):self.paint((round(a+dx*i/n),round(b+dy*i/n)))
        self.last=p;self.last_screen=(e.x,e.y);self.draw()
    def end(self,e=None):
        if self.vertex_drag:
            if e is not None:
                self.manual_drag(e)
                if self.vertex_drag:self.finish_vertex()
            else:self.cancel_vertex()
        if self.active:self.active=False;self.last=None;self.last_screen=None;self.commit()
    def generate(self,all_cells,missing_only=False):
        if self.generation:return
        self.end();self.job_kind='generation';w=self.world;targets=[(x,y) for y in range(w.height_cells) for x in range(w.size)] if all_cells else [self.cell]
        if missing_only:
            targets=[p for p in targets if key(*p) not in self.cells()]
            if not targets:self.status.set('All selected cells already have drafts. Existing navigation was not changed.');return
        if any(key(*p) in self.cells() for p in targets) and not messagebox.askyesno('Replace navigation?','Replace generated tiles and all manual geometry edits in the selected area?',parent=self):return
        try:
            slope,clearance,avoid=self.slope.get(),self.clearance.get(),self.avoid_water.get()
            if not (0<=slope<=75 and 0<=clearance<=1024):raise ValueError('Invalid slope or clearance')
            if self.geometry_mode.get() and self.app.game_master:
                from ftt.navigation.nav_geometry import CollisionTiles
                from meshes import MeshLibrary, parse_nif, model_path
                from preview_travel import portals
                from ftt.travel.door_network import EXTERIOR
                master=self.app.game_master;library=MeshLibrary(getattr(master,'data_dir',master.path.parent),self.app.world.variant_assets,self.app.world.pbr_materials)
                objects=copy.deepcopy(list(w.objects)+[p.obj for p in portals(w,EXTERIOR,master) if p.generated]);frozen=copy.copy(w);frozen.heights=[row[:] for row in w.heights];frozen.water=copy.deepcopy(w.water);stop=threading.Event();results=queue.Queue()
                self.generation_revision=getattr(self.app,'workspace_revision',0);self.generation=(stop,results,w,master);self.status.set('Analyzing model geometry… You can cancel without changing navigation.');self.cancel_button.state(['!disabled']);self.configure(cursor='watch')
                activity=track_future(self,'Analyzing navigation geometry…',Future())
                def run():
                    try:
                        def load(base):
                            entry=master.entries.get(base)
                            return parse_nif(library.read_asset(model_path(entry.model))) if entry and entry.model else None
                        def ignore(o):return getattr(master.entries.get(o['base']),'typ',None)=='LIGH'
                        geometry=CollisionTiles(frozen,objects,load,clearance,targets,ignore,stop.is_set)
                        data={}
                        for x,y in targets:
                            if stop.is_set():raise InterruptedError('Generation canceled')
                            data[key(x,y)]=geometry.generate(x,y,slope,avoid)
                        results.put((data,f'{geometry.loaded} model instances; {len(geometry.missing)} missing model types use conservative origin clearance.'))
                    except Exception as e:results.put((None,str(e)))
                    finally:activity.set_result(None)
                threading.Thread(target=run,name='NavGeometry',daemon=True).start();self.generation_job=self.after(50,self.poll_generation)
            elif all_cells:
                frozen=copy.copy(w);frozen.heights=[row[:] for row in w.heights];frozen.water=copy.deepcopy(w.water);frozen.objects=copy.deepcopy(w.objects)
                def compute(stop):
                    data={}
                    for x,y in targets:
                        if stop.is_set():raise InterruptedError('Generation canceled')
                        data[key(x,y)]=generate_cell(frozen,x,y,slope,clearance,avoid)
                    return data,'Origin-based clearance (no mesh geometry).'
                self.start_job('generation','Generating terrain navigation…',compute)
            else:
                with processing(self,'Generating navigation…'):
                    data={key(x,y):generate_cell(w,x,y,slope,clearance,avoid) for x,y in targets};self.apply_generation(data,'Origin-based clearance (no mesh geometry).')
        except Exception as e:messagebox.showerror('Navigation generation',str(e),parent=self)
    def start_job(self,kind,text,compute):
        stop=threading.Event();results=queue.Queue();self.job_kind=kind;self.generation_revision=getattr(self.app,'workspace_revision',0)
        self.generation=(stop,results,self.world,self.app.game_master);self.status.set(text);self.cancel_button.state(['!disabled']);self.configure(cursor='watch')
        activity=track_future(self,text,Future())
        def run():
            try:results.put(compute(stop))
            except Exception as e:results.put((None,str(e)))
            finally:activity.set_result(None)
        threading.Thread(target=run,name='Navigation-'+kind,daemon=True).start();self.generation_job=self.after(50,self.poll_generation)
    def apply_generation(self,data,note):
        if not data:self.status.set(note or "No new cells needed.");return
        self.start('Generate navigation');self.world.navigation.setdefault('cells',{}).update(data)
        from ftt.navigation.navigation import scene_signature
        source=scene_signature(self.world);self.world.navigation.setdefault('sources',{}).update({k:source for k in data})
        for k in data:self.world.navigation.get('manual',{}).pop(k,None)
        if not self.world.navigation.get('manual'):self.world.navigation.pop('manual',None)
        self.commit();self.status.set(f'Generated {len(data)} cells. {note} Review before export.')
    def poll_generation(self):
        self.generation_job=None
        if not self.generation:return
        stop,results,w,master=self.generation
        try:data,note=results.get_nowait()
        except queue.Empty:self.generation_job=self.after(50,self.poll_generation);return
        self.generation=None;self.cancel_button.state(['disabled']);self.configure(cursor='')
        if stop.is_set():self.status.set('Inspection canceled.' if self.job_kind in ('inspection','doors','finalization','evidence','native_evidence','map_candidates') else 'Generation canceled. Navigation unchanged.')
        elif self.world is not w or self.app.game_master is not master or getattr(self.app,'workspace_revision',0)!=self.generation_revision or self.app.history_pending is not None:self.status.set('Project or game data changed. Run the operation again.')
        elif data is None:self.status.set('Navigation operation failed: '+note)
        elif self.job_kind=='inspection':self.apply_inspection(data)
        elif self.job_kind=='doors':self.apply_door_inspection(data)
        elif self.job_kind=='finalization':self.show_finalization(data)
        elif self.job_kind=='evidence':self.show_master_examples(data)
        elif self.job_kind=='native_evidence':self.show_native_evidence(data)
        elif self.job_kind=='map_candidates':self.show_map_candidates(data)
        else:self.apply_generation(data,note)
    def cancel_generation(self):
        if self.generation:self.generation[0].set();self.status.set('Canceling navigation operation…')
    def mark_reviewed(self):
        if self.generation or not self.cells():return
        self.end()
        if not messagebox.askyesno('Accept reviewed navigation','Mark every existing draft in this exterior as reviewed against the current terrain and object layout? This does not regenerate geometry or prove clearance.',parent=self):return
        from ftt.navigation.navigation import scene_signature
        self.start('Accept reviewed exterior navigation');source=scene_signature(self.world);self.world.navigation['sources']={k:source for k in self.cells()};self.commit();self.status.set('Drafts marked reviewed against the current scene. Runtime pathfinding remains unverified.')
    def clear(self):
        if self.generation:return
        self.end();k=key(*self.cell)
        if k in self.cells():
            if not messagebox.askyesno('Clear navigation cell?','Remove this cell’s saved navigation and manual corrections? Undo is available.',parent=self):return
            self.start('Clear navigation cell');self.cells().pop(k);self.world.navigation.get('manual',{}).pop(k,None);self.world.navigation.get('sources',{}).pop(k,None)
            if not self.world.navigation.get('sources'):self.world.navigation.pop('sources',None)
            if not self.world.navigation.get('manual'):self.world.navigation.pop('manual',None)
            self.commit()
    def history(self,redo):
        if self.generation:return 'break'
        self.end();self.inspection=None;self.door_report=None;(self.app.redo_action if redo else self.app.undo_action)();self.sync_export();self.draw();self.app.queue_project_autosave();return 'break'
    def check(self):
        if self.generation:return
        self.end()
        if self.world.navigation.get('manual'):
            frozen=copy.copy(self.world);frozen.navigation=copy.deepcopy(self.world.navigation);frozen.heights=[row[:] for row in self.world.heights]
            self.start_job('inspection','Checking authored mesh connectivity…',lambda stop:(inspect_world(frozen,stop.is_set),''))
        elif len(self.cells())>16:
            cells={k:list(v) for k,v in self.cells().items()}
            self.start_job('inspection','Checking navigation connectivity…',lambda stop:(inspect_tiles(cells,stop.is_set),''))
        else:self.apply_inspection(inspect_tiles(self.cells()))
    def apply_inspection(self,data):
        labels,sizes,borders=data;self.inspection=(id(self.world),getattr(self.app,'workspace_revision',0),labels)
        count=sum(bool(authored_count(self.world.navigation,*map(int,k.split(',')))) for k in self.cells());self.status.set(f'{count} meshed cells • {sum(sizes):,} triangles • {len(sizes)} connected regions • largest region {max(sizes,default=0):,} triangles • {len(borders)} joined cell pairs / {sum(borders.values())} shared border edges. Topology only.');self.draw()
    def toggle_export(self):
        if self.generation:self.export.set(self.world.navigation.get('export',False));return
        if self.export.get() and not messagebox.askyesno('Experimental export','Include unfinalized NAVM records? Use a disposable test save. Cross-cell links and runtime pathfinding are unverified.',parent=self):self.export.set(False);return
        self.start('Navigation export setting');self.world.navigation['export']=bool(self.export.get());self.commit()
    def close(self):
        self.cancel_generation()
        if self.generation_job is not None:self.after_cancel(self.generation_job);self.generation_job=None
        self.generation=None;self.end();self.destroy()
