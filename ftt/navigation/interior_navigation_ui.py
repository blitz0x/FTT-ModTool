"""Modeless interior navmesh draft inspector. All generation off Tk thread."""
import copy,queue,threading,math
import tkinter as tk
from tkinter import ttk
from concurrent.futures import Future
from window_policy import EditorWindow,refresh_on_focus
from processing import track_future
from dark_dialogs import messagebox
from ftt.navigation.navigation_controls import NavigationControls, heading, hint, action, wrapped_label
from ftt.navigation.interior_nav_overlay import CANVAS_COLORS, redraw_scene
from ftt.navigation.interior_navigation import generate,signature,regions,STEPS,EXTENT,pack_draft,unpack_draft,move_vertex,split_triangle,generation_message,repair_layer_conflicts,DEFAULT_GRID,DEFAULT_CLEARANCE,navigation_category


def open_editor(app,editor):
    old=getattr(app,'interior_navigation_window',None)
    if old is not None and old.winfo_exists():
        if old.world is app.world and old.slot==editor.cell_slot:old.lift();redraw_scene(app,old.world,old.slot,enable=True);return old
        old.close()
    win=InteriorNavigationEditor(app,editor.cell_slot,editor.selection_keys());app.interior_navigation_window=win;redraw_scene(app,win.world,win.slot,enable=True);return win


class InteriorNavigationEditor(EditorWindow):
    def __init__(self,app,slot,support_slots=()):
        super().__init__(app);self.app=app;self.world=app.world;self.world_slot=app.world.world_slot;self.slot=slot;self.support_slots=tuple(support_slots);self.job=None;self.poll_id=None;self.draw_id=None;self.labels={};self.sizes=[];self.shown=[];self._cached_raw=None;self._cached_draft=None;self.selected_face=None;self.vertex=None;self.selection_raw=None;self.projection=None;self.drag=None;self.door_rows=();self.door_groups={};self.door_revision=None;self.job_kind=None;self.door_report=None;self.native_report=None;self.native_details=None;self.native_raw=None;self.native_focus=None;self.paint_stroke=None
        self.title('Navigation meshes | Interior');self.geometry('1000x720');self.minsize(820,540);self.protocol('WM_DELETE_WINDOW',self.close)
        self.step=tk.StringVar(value=str(DEFAULT_GRID));self.clearance=tk.IntVar(value=DEFAULT_CLEARANCE);self.slope=tk.IntVar(value=45);self.use_selected=tk.BooleanVar(value=False);self.kit_floors=tk.BooleanVar(value=True);self.state=tk.IntVar(value=0);self.color_regions=tk.BooleanVar(value=False);self.z=tk.StringVar(value='0');self.band=tk.StringVar(value='48');self.status=tk.StringVar();self.stats=tk.StringVar();self.heading=tk.StringVar();self.auto_export=tk.BooleanVar(value=app.world.auto_navigation);self.native_export=tk.BooleanVar(value=False);self.door_export=tk.BooleanVar(value=False);self.mode=tk.StringVar(value='Paint');self.xyz=[tk.StringVar() for _ in range(3)]
        top=ttk.Frame(self,padding=10);top.pack(fill='x');ttk.Label(top,textvariable=self.heading,style='Section.TLabel').pack(side='left');app.button(top,'Close',self.close).pack(side='right');self.cancel_button=app.button(top,'Cancel operation',self.cancel);self.cancel_button.pack(side='right',padx=4);self.cancel_button.state(['disabled'])
        body=ttk.Frame(self,padding=(10,0,10,8));body.pack(fill='both',expand=True);self.controls=NavigationControls(body);self.controls.pack(side='left',fill='y',padx=(0,10));left=self.controls.build;settings=self.controls.settings;advanced=self.controls.advanced;center=ttk.Frame(body);center.pack(side='left',fill='both',expand=True)
        heading(left,'Generate navigation');hint(left,'Build a walkable draft from the room’s floors and stairs. Existing edits are protected by a replacement confirmation.')
        self.generate_button=action(left,app,'Generate interior',self.generate,True)
        heading(left,'Inspect & repair');action(left,app,'Validate connectivity',self.inspect);action(left,app,'Inspect door landings',self.inspect_doors);action(left,app,'Repair overlapping floors',self.repair_floors);action(left,app,'Inspect regions & seams…',self.native_preflight)
        ttk.Checkbutton(left,text='Color connected regions',variable=self.color_regions,command=self.schedule_draw).pack(anchor='w',pady=4)
        heading(left,'Draft coverage');ttk.Label(left,textvariable=self.stats,wraplength=242,justify='left').pack(fill='x',pady=4)
        self.publish_mode=tk.StringVar(self);ttk.Label(left,textvariable=self.publish_mode,style='Hint.TLabel',wraplength=242,justify='left').pack(fill='x',pady=(3,6));hint(left,'Green triangles are walkable. Use the elevation selector to inspect other floors.')
        heading(settings,'Generation settings');ttk.Label(settings,text='Grid spacing (game units)').pack(anchor='w');ttk.Combobox(settings,textvariable=self.step,values=STEPS,state='readonly',width=10).pack(fill='x')
        for title,var,lo,hi in [('Object clearance',self.clearance,0,64),('Maximum slope',self.slope,0,60)]:
            row=ttk.Frame(settings);row.pack(fill='x',pady=(8,0));ttk.Label(row,text=title).pack(side='left');ttk.Label(row,textvariable=var).pack(side='right');ttk.Scale(settings,from_=lo,to=hi,variable=var).pack(fill='x')
        ttk.Checkbutton(settings,text='Detect floors in structural kits',variable=self.kit_floors).pack(anchor='w',pady=(6,0));ttk.Checkbutton(settings,text=f'Use selected floors ({len(self.support_slots)})',variable=self.use_selected).pack(anchor='w',pady=6)
        hint(settings,'Structural floor detection uses geometry, arrival height and materials. Select extra floor objects in World Builder before opening this tool. Clearance is approximate.')
        action(settings,app,'Back to generation',lambda:self.controls.select(self.controls.panels['Build']))
        heading(advanced,'Publishing settings');hint(advanced,'Automatic finalization is recommended. These controls are for manual export and troubleshooting.')
        from ftt.navigation.navi_export_ui import add as add_navi_toggle
        self.navi_export=add_navi_toggle(self,advanced,compact=True)
        ttk.Checkbutton(advanced,text='Finalize automatically',variable=self.auto_export,command=self.toggle_auto_export).pack(anchor='w');self.manual_native=ttk.Checkbutton(advanced,text='Manual geometry and grids',variable=self.native_export,command=self.toggle_native_export);self.manual_native.pack(anchor='w');self.manual_door=ttk.Checkbutton(advanced,text='Manual door metadata',variable=self.door_export,command=self.toggle_door_export);self.manual_door.pack(anchor='w')
        heading(advanced,'Diagnostics');action(advanced,app,'Finalize project…',lambda:__import__('ftt.navigation.navigation_project_ui', fromlist=["*"]).open_editor(app));heading(advanced,'Reset');action(advanced,app,'Clear draft',self.clear);hint(advanced,'Original game meshes are not changed. Global NAVI is experimental.')
        self.controls.finish()
        bar=ttk.Frame(center);bar.pack(fill='x');ttk.Label(bar,text='Paint:').pack(side='left')
        for val,txt in [(1,'Walkable'),(0,'Blocked'),(2,'Preferred')]:ttk.Radiobutton(bar,text=txt,value=val,variable=self.state).pack(side='left',padx=4)
        history=ttk.Frame(center);history.pack(fill='x',pady=(3,0));app.button(history,'Paint in 3D',self.paint_3d).pack(side='left')
        app.button(history,'Redo',lambda:self.history(True)).pack(side='right');app.button(history,'Undo',lambda:self.history(False)).pack(side='right',padx=3)
        edit=ttk.Frame(center);edit.pack(fill='x',pady=(6,0));ttk.Label(edit,text='Geometry:').pack(side='left');ttk.Combobox(edit,textvariable=self.mode,values=('Paint','Move vertex','Split triangle'),state='readonly',width=15).pack(side='left',padx=5);self.mode.trace_add('write',lambda *_:self.clear_selection());app.button(edit,'Split selected',self.split_selected).pack(side='right')
        coords=ttk.Frame(center);coords.pack(fill='x',pady=4);ttk.Label(coords,text='Vertex').pack(side='left');
        for axis,var in zip('XYZ',self.xyz):
            ttk.Label(coords,text=axis).pack(side='left',padx=(5,2));field=ttk.Entry(coords,textvariable=var,width=7);field.pack(side='left');field.bind('<Return>',lambda e:self.apply_vertex())
        app.button(coords,'Apply XYZ',self.apply_vertex).pack(side='left',padx=6)
        layer=ttk.Frame(center);layer.pack(fill='x',pady=5);ttk.Label(layer,text='View Z').pack(side='left');self.z_combo=ttk.Combobox(layer,textvariable=self.z,width=10);self.z_combo.pack(side='left',padx=4);ttk.Label(layer,text='Slice ±').pack(side='left');ttk.Combobox(layer,textvariable=self.band,values=(16,32,48,64,128,256,512),width=6).pack(side='left',padx=4);self.z.trace_add('write',lambda *_:(self.cancel_paint(),self.schedule_draw()));self.band.trace_add('write',lambda *_:(self.cancel_paint(),self.schedule_draw()))
        self.canvas=tk.Canvas(center,bg='#10151b',highlightthickness=0);self.canvas.pack(fill='both',expand=True);self.canvas.bind('<Configure>',lambda e:self.schedule_draw());self.canvas.bind('<Button-1>',self.click);self.canvas.bind('<B1-Motion>',self.pointer_drag);self.canvas.bind('<ButtonRelease-1>',self.pointer_release);self.canvas.bind('<Escape>',lambda e:self.clear_selection());self.canvas.bind('<Control-z>',lambda e:self.history(False));self.canvas.bind('<Control-y>',lambda e:self.history(True));wrapped_label(center,text='Green: walkable  •  Gold: preferred  •  Red: blocked  •  Drag to paint  •  Esc cancels a stroke',foreground='#a4b2c0',wraplength=480)
        bottom=ttk.Frame(self,padding=(10,4,10,8));bottom.pack(fill='x',side='bottom',before=body);wrapped_label(bottom,textvariable=self.status,foreground='#79b7d6',wraplength=780);refresh_on_focus(self,app,self.refresh);self.refresh(reset_z=True)
    def paint_3d(self):
        if not self.editable():self.status.set('Generate a current mesh before painting.');return
        from ftt.navigation.interior_nav_overlay import scene_window
        view=scene_window(self.app,self.world,self.slot)
        if view is None or not view.winfo_ismapped():view=self.app.open_interiors(self.slot)
        if view is not None:
            view.nav_brush_state.set(self.state.get());view.enter_nav_paint();self.close();view.lift();view.canvas.focus_set()
    def show_floor(self):
        if not self.cell():self.status.set('Location unavailable.');return
        from ftt.navigation.interior_nav_overlay import scene_window
        view=scene_window(self.app,self.world,self.slot)
        if view is None or not view.winfo_ismapped():
            view=self.app.open_interiors(self.slot)
        if view is not None:
            redraw_scene(self.app,self.world,self.slot,enable=True);self.lift()
            self.status.set('Floor overlay enabled in World Builder. Keep both windows visible to see live painting.')
        else:self.status.set('Open this interior in World Builder to see the floor overlay.')
    def cell(self):
        if self.app.world is not self.world or self.world.world_slot!=self.world_slot:return None
        return next((c for c in self.world.interiors if c['slot']==self.slot),None)
    def data(self):
        raw=(self.cell() or {}).get('navigation')
        if raw is not self._cached_raw:
            self._cached_draft=unpack_draft(raw) if raw is not None else None;self._cached_raw=raw
        return self._cached_draft
    def refresh(self,reset_z=False):
        c=self.cell();d=self.data();self.navi_export.set(self.app.world.navi_export);auto=self.app.world.auto_navigation;ready=bool(c and d and not d['missing'] and d['source']==signature(c) and any(f[3] for f in d['faces']));self.auto_export.set(auto);self.publish_mode.set('Publishing: automatic finalization' if auto else 'Publishing: manual export — review Advanced settings');self.native_export.set(ready if auto else bool(c and c.get('navigation_export')));self.door_export.set(ready if auto else bool(c and c.get('navigation_export') and c.get('navigation_door_links')));self.manual_native.state(['disabled' if auto else '!disabled']);self.manual_door.state(['disabled' if auto else '!disabled'])
        if self.door_revision!=getattr(self.app,'workspace_revision',0):
            self.door_rows=();self.door_groups={}
            if self.door_report is not None and self.door_report.winfo_exists():self.door_report.title('OUTDATED — inspect door landings again')
        if reset_z or not c or not d or self.selection_raw is not c.get('navigation') or d['source']!=signature(c):self.clear_selection()
        self.heading.set('INTERIOR NAVIGATION — '+(c['name'] if c else 'Location unavailable'));self.labels={};self.sizes=[]
        if not c or not d or self.native_raw is not c.get('navigation') or d['source']!=signature(c):
            self.native_details=None;self.native_raw=None;self.native_focus=None
            if self.native_report is not None and self.native_report.winfo_exists():self.native_report.title('OUTDATED — rerun native preflight')
        elif self.native_details:
            self.labels=self.native_details['labels'];self.sizes=[g['count'] for g in self.native_details['groups']]
        if not c:self.status.set('Location changed. Reopen navigation from the active interior.')
        elif d is None:self.status.set('Generate a draft from floor and stair geometry.')
        elif d['source']!=signature(c):self.status.set('Scene geometry changed. Regenerate before making further edits.')
        elif not any(f[3] for f in d['faces']):self.status.set('No walkable triangles. Regenerate with structural kit floors, finer spacing, or inspect blocked triangles and clearance.')
        elif d['missing']:self.status.set('Draft has missing asset models. Review coverage and resolve missing models before publishing.')
        else:self.status.set('Draft ready. Navigation and door links finalize automatically on publish.' if auto else 'Draft ready. Select an elevation to paint or edit geometry.')
        fs=d['faces'] if d else [];zs=sorted({round(sum(p[2] for p in f[:3])/3,1) for f in fs});self.z_combo['values']=zs
        if reset_z and zs:self.z.set(str(zs[0]))
        self.stats.set(f'{sum(bool(f[3]) for f in fs):,} walkable / {len(fs):,} triangles\n{len(d.get("missing",[])) if d else 0} missing asset models')
        self.schedule_draw()
    def schedule_draw(self):
        if self.draw_id is None:self.draw_id=self.after_idle(self.draw)
    def draw(self):
        self.draw_id=None;c=self.canvas;c.delete('all');self.shown=[];self.projection=None;d=self.data()
        if not d and not self.local_landings():return
        try:z=float(self.z.get());band=float(self.band.get())
        except ValueError:return
        if not math.isfinite(z) or not math.isfinite(band) or band<=0:return
        fs=d['faces'] if d else [];visible=[(i,f) for i,f in enumerate(fs) if abs(sum(p[2] for p in f[:3])/3-z)<=band]
        pts=[p for f in fs for p in f[:3]]+[p.endpoint.position for p,_ in self.local_landings() if p.endpoint.position is not None];
        if not pts:return
        x0=min(p[0] for p in pts);x1=max(p[0] for p in pts);y0=min(p[1] for p in pts);y1=max(p[1] for p in pts);scale=max(.001,min((c.winfo_width()-32)/max(1,x1-x0),(c.winfo_height()-32)/max(1,y1-y0)));ox=(c.winfo_width()-(x1-x0)*scale)/2;oy=(c.winfo_height()-(y1-y0)*scale)/2
        self.projection=(ox,oy,x0,y1,scale)
        palette=('#4b805d','#b27b56','#677bb1','#a260a0','#569ba0','#b3a35a')
        # Closest layer is painted last and receives the click.
        visible.sort(key=lambda t:-abs(sum(p[2] for p in t[1][:3])/3-z))
        for i,f in visible:
            state=int(self.paint_stroke['states'][i]) if self.paint_stroke and self.paint_stroke['raw'] is self._cached_raw else f[3]
            color=CANVAS_COLORS[state]
            if not self.paint_stroke and f[3] and self.color_regions.get() and i in self.labels:color=palette[self.labels[i]%len(palette)]
            p=[(ox+(v[0]-x0)*scale,oy+(y1-v[1])*scale) for v in f[:3]];c.create_polygon(*[v for q in p for v in q],fill=color,outline='#a0b1a8',tags=(f'face:{i}',));self.shown.append(i)
        self.draw_selection();self.draw_doors(z,band);self.draw_native_focus(z,band)
    def commit(self,label,data):
        self.cancel_paint();c=self.cell()
        if c is None or self.app.history_pending is not None:return False
        self.app.snapshot_fields(label,('interiors',))
        if data is None:
            c.pop('navigation',None);c.pop('navigation_export',None);c.pop('navigation_door_links',None)
        else:c['navigation']=data
        self.app.finish_edit();self.app.dirty=True;self.app.queue_project_autosave();self.refresh(reset_z=label=='Generate interior navigation');redraw_scene(self.app,self.world,self.slot);return True
    def toggle_auto_export(self):
        if self.job or self.app.history_pending is not None:
            self.auto_export.set(self.app.world.auto_navigation);return
        self.app.snapshot_fields('Automatic interior navigation',shared=('auto_navigation',))
        self.app.world.auto_navigation=bool(self.auto_export.get());self.app.finish_edit();self.app.dirty=True;self.app.queue_project_autosave();self.refresh()
    def toggle_native_export(self):
        c=self.cell();value=self.native_export.get()
        if not c or self.job or self.app.history_pending is not None:
            self.native_export.set(bool(c and c.get('navigation_export')));return
        if value:
            d=self.data()
            if not d or not any(f[3] for f in d['faces']) or d['source']!=signature(c) or d['missing']:
                self.native_export.set(False);self.status.set('A current draft with walkable triangles and no missing models is required. Generate or correct the draft first.');return
        if value and not messagebox.askyesno('Experimental interior navigation','Include native geometry and spatial grids? NAVI requires project opt-in. Runtime pathfinding remains unverified. Use a disposable profile.',parent=self):
            self.native_export.set(False);return
        self.app.snapshot_fields('Interior navigation export',('interiors',))
        c['navigation_export']=bool(value)
        if not value:c.pop('navigation_door_links',None)
        self.app.finish_edit();self.app.dirty=True;self.app.queue_project_autosave();self.refresh()
    def toggle_door_export(self):
        c=self.cell();value=self.door_export.get()
        if not c or self.job or self.app.history_pending is not None or not c.get('navigation_export'):
            self.door_export.set(bool(c and c.get('navigation_export') and c.get('navigation_door_links')))
            self.status.set('Enable native interior geometry export first.');return
        self.app.snapshot_fields('Interior door navigation export',('interiors',))
        c['navigation_door_links']=bool(value)
        self.app.finish_edit();self.app.dirty=True;self.app.queue_project_autosave();self.refresh()
        self.status.set('Experimental door metadata enabled. Inspect door landings before publishing.' if value else 'Door navigation metadata disabled.')
    def repair_floors(self):
        self.cancel_paint();c=self.cell();d=self.data()
        if self.job:return
        if not c or not d:self.status.set('Generate interior navigation before repairing floors.');return
        fixed,count=repair_layer_conflicts(d,conflicts_only=True)
        if not count:self.status.set('No overlapping floor samples to repair.');return
        if self.commit('Repair overlapping navigation floors',pack_draft(fixed)):
            self.status.set(f'Resolved {count} overlapping floor samples. Review the floor overlay; undo is available.')
    def native_preflight(self):
        c=self.cell()
        if not c or self.job:return
        d=self.data()
        if not d or not any(f[3] for f in d['faces']):
            self.status.set('No walkable triangles to check. Click Generate interior with structural kit floors enabled; try 32-unit spacing if needed.');return
        from ftt.navigation.interior_nav_regions import inspect
        frozen=copy.deepcopy(c);stop=threading.Event();results=queue.Queue();rev=getattr(self.app,'workspace_revision',0)
        self.job_kind='native';self.job=(stop,results,self.app.game_master,rev);self.cancel_button.state(['!disabled']);self.generate_button.state(['disabled']);self.status.set('Checking native interior geometry…');activity=track_future(self,'Checking native interior geometry…',Future())
        def run():
            try:results.put((inspect(frozen,cancel=stop.is_set),''))
            except Exception as exc:results.put((None,str(exc)))
            finally:activity.set_result(None)
        threading.Thread(target=run,name='InteriorNativePreflight',daemon=True).start();self.poll_id=self.after(50,self.poll)
    def generate(self):
        self.cancel_paint();c=self.cell();master=self.app.game_master
        if self.job:return
        if not c:self.status.set('Location changed. Reopen navigation from the active interior.');return
        if not master:self.status.set('Load game data before generating navigation.');return
        if c.get('navigation') and not messagebox.askyesno('Replace draft?','Replace generated interior triangles and manual corrections?',parent=self):return
        from meshes import MeshLibrary,parse_nif,model_path
        try:step=int(self.step.get());clearance=int(self.clearance.get());slope=int(self.slope.get())
        except (ValueError,tk.TclError):self.status.set('Invalid generation settings.');return
        from ftt.navigation.auto_interior_nav import connected_slots
        linked=connected_slots(c,self.app.world)
        kits=self.kit_floors.get();frozen={'objects':copy.deepcopy(c['objects']),'spawn':copy.deepcopy(c.get('spawn'))};selected=self.support_slots if self.use_selected.get() else ();stop=threading.Event();results=queue.Queue();rev=getattr(self.app,'workspace_revision',0);self.job_kind='generate';self.job=(stop,results,master,rev);self.cancel_button.state(['!disabled']);self.generate_button.state(['disabled']);self.status.set('Generating layered navigation…');activity=track_future(self,'Generating interior navigation…',Future())
        assets=self.app.world.variant_assets;materials=self.app.world.pbr_materials
        def run():
            try:
                library=MeshLibrary(getattr(master,'data_dir',master.path.parent),assets,materials)
                def load(base):
                    e=master.entries.get(base);return parse_nif(library.read_asset(model_path(e.model))) if e and e.model else None
                def cat(base):
                    e=master.entries.get(base);return navigation_category(e)
                report={};draft=generate(frozen,load,cat,step,clearance,slope,stop.is_set,selected,kit_floors=kits,report=report,linked_slots=linked)
                results.put(((pack_draft(draft),report),''))
            except Exception as e:results.put((None,str(e)))
            finally:activity.set_result(None)
        threading.Thread(target=run,name='InteriorNavigation',daemon=True).start();self.poll_id=self.after(50,self.poll)
    def poll(self):
        self.poll_id=None
        if not self.job:return
        stop,results,master,rev=self.job
        try:data,note=results.get_nowait()
        except queue.Empty:self.poll_id=self.after(50,self.poll);return
        kind=self.job_kind;self.job_kind=None;self.job=None;self.cancel_button.state(['disabled']);self.generate_button.state(['!disabled'])
        if stop.is_set():self.status.set('Canceled. Draft unchanged.')
        elif not self.cell() or master is not self.app.game_master or rev!=getattr(self.app,'workspace_revision',0) or self.app.history_pending is not None:self.status.set('Project changed. Repeat the operation.')
        elif data is None:self.status.set('Operation failed: '+note)
        elif kind=='doors':
            self.door_rows,self.door_groups=data;self.door_revision=rev;self.show_door_report();self.schedule_draw();self.status.set('Door report is geometric only. Exterior endpoints and engine traversal are not verified.')
        elif kind=='stitch':
            raw,report=data
            if self.commit('Stitch interior navigation seam',raw):self.apply_native_report(report);self.status.set(f"Seam stitched. {report['summary']['regions']} exact regions remain. Review clearance before export.")
        elif kind=='native':
            self.apply_native_report(data)
            r=data['summary'];self.status.set(f"Native geometry: {r['triangles']:,} triangles, {r['vertices']:,} vertices, {r['regions']} exact connected regions. Draft regions: {r['draft_regions']}."+(' Step-compatible seams need explicit continuous geometry.' if r['step_seam_warning'] else '')+' Geometry preflight only; NAVI checked on export.')
        else:
            raw,report=data;prior=self.data();message=generation_message(report)
            if not report['walkable'] and (not report['blocked'] or (prior and any(f[3] for f in prior['faces']))):
                self.status.set(message+' Existing draft unchanged.')
            elif self.commit('Generate interior navigation',raw):self.status.set(message)
    def apply_native_report(self,data):
        self.native_details=data;self.native_raw=self.cell()['navigation'];self.native_focus=None;self.labels=data['labels'];self.sizes=[g['count'] for g in data['groups']];self.color_regions.set(True);self.stats.set(f'{len(self.sizes)} exact native regions\nLargest: {max(self.sizes):,} triangles\n{len(data["seams"])} step seam candidates');self.show_native_report();self.schedule_draw()
    def show_native_report(self):
        if self.native_report is not None and self.native_report.winfo_exists():self.native_report.destroy()
        win=tk.Toplevel(self);self.native_report=win;win.title('Native navigation — connectivity');win.geometry('770x490');win.configure(bg='#20262e')
        ttk.Label(win,text='EXACT EXPORTED REGIONS',style='Section.TLabel').pack(anchor='w',padx=10,pady=8)
        ttk.Label(win,text='Double-click a region or gap to highlight it in the map. Nearby boundaries are hints, not proven routes. Separate floors and real obstacles should remain separate.',wraplength=740).pack(anchor='w',padx=10)
        frame=ttk.Frame(win);frame.pack(fill='both',expand=True,padx=10,pady=8);tree=ttk.Treeview(frame,columns=('count','detail'),show='tree headings');scroll=ttk.Scrollbar(frame,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
        for k,t,w in [('#0','Region / connection',220),('count','Triangles / gap',130),('detail','Details',380)]:tree.heading(k,text=t);tree.column(k,width=w)
        items={};d=self.native_details
        for r,g in enumerate(d['groups']):
            lo,hi=g['bounds'];item=tree.insert('','end',text=f'Region {r+1}',values=(g['count'],f'Z {lo[2]:.1f} to {hi[2]:.1f}'));items[item]=('region',r)
        parent=tree.insert('','end',text='Step-compatible seams',values=(len(d['seams']),'Exact XY edge; different Z'),open=True)
        for i,s in enumerate(d['seams']):
            a,b=s['regions'];item=tree.insert(parent,'end',text=f'Region {a+1} ↔ {b+1}',values=(f"{s['gap']:.2f} units",'Use continuous geometry; review floor clearance'));items[item]=('seam',i)
        parent=tree.insert('','end',text='Nearby boundary hints',values=(len(d['gaps']),'One grid spacing or less; may be obstructed'),open=True)
        for i,g in enumerate(d['gaps']):
            a,b=g['regions'];item=tree.insert(parent,'end',text=f'Region {a+1} ↔ {b+1}',values=(f"{g['distance']:.2f} units",'Inspect missing / blocked floor tiles'));items[item]=('gap',i)
        def focus(event=None):
            if not self.cell() or self.native_raw is not self.cell().get('navigation') or self.native_details is not d or self.data()['source']!=signature(self.cell()):win.title('OUTDATED — rerun native preflight');return
            target=items.get(tree.focus())
            if not target:return
            self.native_focus=target;kind,i=target
            if kind=='region':p=self.data()['faces'][d['groups'][i]['first']][:3]
            elif kind=='seam':p=d['seams'][i]['edge']+d['seams'][i]['other']
            else:p=d['gaps'][i]['points']
            self.z.set(str(sum(v[2] for v in p)/len(p)));self.lift();self.schedule_draw()
        def repair():
            target=items.get(tree.focus())
            if not target or target[0]!='seam':self.status.set('Select a step-compatible seam in the report first.');return
            if self.native_details is not d or not self.editable() or self.native_raw is not self.cell().get('navigation'):self.status.set('Preflight is outdated or busy; inspect again.');return
            if not messagebox.askyesno('Stitch selected seam','Align only this matching XY edge at its midpoint height? Review actual floor clearance afterward. Undo is available.',parent=win):return
            self.stitch_native_seam(d['seams'][target[1]])
        tree.bind('<Double-1>',focus);actions=ttk.Frame(win);actions.pack(fill='x',padx=10,pady=5);self.app.button(actions,'Stitch selected step seam…',repair).pack(side='left');self.app.button(actions,'Close',win.destroy).pack(side='right')
    def stitch_native_seam(self,seam):
        if not self.editable():return
        from ftt.navigation.interior_nav_regions import stitch
        frozen=copy.deepcopy(self.cell());stop=threading.Event();results=queue.Queue();rev=getattr(self.app,'workspace_revision',0);self.job_kind='stitch';self.job=(stop,results,self.app.game_master,rev);self.cancel_button.state(['!disabled']);self.generate_button.state(['disabled']);self.status.set('Checking selected seam repair…');activity=track_future(self,'Checking selected seam repair…',Future())
        def run():
            try:results.put((stitch(frozen,seam,stop.is_set),''))
            except Exception as e:results.put((None,str(e)))
            finally:activity.set_result(None)
        threading.Thread(target=run,name='InteriorSeamRepair',daemon=True).start();self.poll_id=self.after(50,self.poll)
    def draw_native_focus(self,z,band):
        if not self.native_focus or not self.native_details or not self.projection or not self.cell() or self.native_raw is not self.cell().get('navigation') or self.data()['source']!=signature(self.cell()):return
        kind,i=self.native_focus;d=self.native_details;c=self.canvas
        if kind=='region':
            for j in self.shown:
                if d['labels'].get(j)==i:c.itemconfigure(f'face:{j}',outline='#f4d18b',width=2)
            return
        p=d['seams'][i]['edge'] if kind=='seam' else d['gaps'][i]['points'];coords=[self.project_point(v) for v in p]
        c.create_line(*[n for v in coords for n in v],fill='#f4d18b',width=4,dash=(5,3),tags='native-gap')
        for x,y in coords:c.create_oval(x-5,y-5,x+5,y+5,outline='#f4d18b',width=2,tags='native-gap')
    def cancel(self):
        if self.job:self.job[0].set();self.status.set('Canceling…')
    def clear(self):
        if not self.job and self.data() and messagebox.askyesno('Clear navigation?','Remove the saved interior navigation draft?',parent=self):self.commit('Clear interior navigation',None)
    def inspect(self):
        d=self.data()
        if self.job:return
        if not d:self.status.set('Generate interior navigation before checking connectivity.');return
        self.native_focus=None;self.labels,self.sizes=regions(d);self.color_regions.set(True);self.stats.set(f'{sum(self.sizes):,} walkable triangles\n{len(self.sizes)} connected regions\nLargest: {max(self.sizes,default=0):,}\n{len(d.get("missing",[]))} missing asset models');self.schedule_draw()
        if d['source']!=signature(self.cell()):self.status.set('Stale draft: connectivity describes previous geometry.')
        else:self.status.set('Connectivity is geometric only, not engine pathfinding.')
    def inspect_doors(self):
        if self.job or not self.cell():return
        from ftt.navigation.interior_nav_doors import snapshot,inspect
        try:frozen=snapshot(self.world)
        except (ValueError,KeyError,TypeError) as e:self.status.set(str(e));return
        stop=threading.Event();results=queue.Queue();rev=getattr(self.app,'workspace_revision',0);self.job_kind='doors';self.job=(stop,results,self.app.game_master,rev);self.cancel_button.state(['!disabled']);self.generate_button.state(['disabled']);self.status.set('Inspecting project door landings…');activity=track_future(self,'Inspecting interior door landings…',Future())
        def run():
            try:results.put((inspect(frozen,stop.is_set),''))
            except Exception as e:results.put((None,str(e)))
            finally:activity.set_result(None)
        threading.Thread(target=run,name='InteriorDoorNavigation',daemon=True).start();self.poll_id=self.after(50,self.poll)
    def local_landings(self):
        if self.door_revision!=getattr(self.app,'workspace_revision',0):return []
        return [(p,row.link.excluded) for row in self.door_rows for p in (row.a,row.b) if p.endpoint.key[:2]==(self.world_slot,self.slot)]
    def draw_doors(self,z,band):
        if not self.projection:return
        for p,excluded in self.local_landings():
            pos=p.endpoint.position
            if pos is None or abs((p.surface_z if p.surface_z is not None else pos[2])-z)>band:continue
            x,y=self.project_point(pos);color='#999999' if excluded else '#77edc2' if p.region is not None else '#ff916f'
            self.canvas.create_oval(x-6,y-6,x+6,y+6,fill=color,outline='#17232a',width=2,tags='nav-door');self.canvas.create_text(x+9,y-8,text=f'Door {p.endpoint.key[2]}',anchor='w',fill=color,tags='nav-door')
    def show_door_report(self):
        if self.door_report is not None and self.door_report.winfo_exists():self.door_report.destroy()
        win=tk.Toplevel(self);self.door_report=win;win.title('Project interior door navigation — inspection');win.geometry('1100x490');win.configure(bg='#20262e')
        ttk.Label(win,text='PROJECT DOOR LANDINGS — AUTHORING ONLY',style='Section.TLabel').pack(anchor='w',padx=10,pady=8)
        ttk.Label(win,text='Green = walkable • Orange = needs attention • Gray = excluded / exterior. Groups use exact XYZ shared edges and included interior door pairs; disconnected stair steps are not treated as connected. Repeat after editing.',wraplength=1060).pack(anchor='w',padx=10)
        frame=ttk.Frame(win);frame.pack(fill='both',expand=True,padx=10,pady=8);tree=ttk.Treeview(frame,columns=('landing','region','group','link'),show='tree headings');scroll=ttk.Scrollbar(frame,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
        for k,text,w in [('#0','Door / location',285),('landing','Landing status',215),('region','Triangle / region',120),('group','Route group',85),('link','Connection',265)]:tree.heading(k,text=text);tree.column(k,width=w)
        tree.tag_configure('valid',foreground='#77edc2');tree.tag_configure('invalid',foreground='#ffac94');tree.tag_configure('neutral',foreground='#a4b2c0');items={}
        for i,row in enumerate(self.door_rows):
            parent=tree.insert('','end',text=row.link.label,values=('', '', '',row.status),open=True)
            for p in (row.a,row.b):
                group=self.door_groups.get((*p.endpoint.key[:2],p.region),'—') if not row.link.excluded else '—';tag='neutral' if row.link.excluded or p.endpoint.key[1]==-1 else 'valid' if p.region is not None else 'invalid'
                item=tree.insert(parent,'end',text=p.endpoint.name,values=(p.status,f'{p.triangle} / {p.region+1 if p.region is not None else "—"}' if p.triangle is not None else '—',group,''),tags=(tag,));items[item]=p
        def focus(event=None):
            p=items.get(tree.focus())
            if self.door_revision!=getattr(self.app,'workspace_revision',0):self.status.set('Door report outdated. Inspect again.');return
            if p and p.endpoint.key[:2]==(self.world_slot,self.slot):
                self.z.set(str(p.surface_z if p.surface_z is not None else p.endpoint.position[2]));self.lift();self.schedule_draw()
            elif p:self.status.set('Open that interior to inspect its landing marker.')
        tree.bind('<Double-1>',focus);ttk.Label(win,text='Double-click a door in the current interior to show its elevation slice. Distinct route groups indicate no exact interior-only route between those door regions.',wraplength=1060).pack(anchor='w',padx=10,pady=4);self.app.button(win,'Close',win.destroy).pack(anchor='e',padx=10,pady=5)
    def paint(self,event):
        # Retain one-click API for callers/tests; mouse bindings use a stroke.
        if self.begin_paint(event):self.end_paint(event)
    def begin_paint(self,event):
        if not self.editable() or self.projection is None:return False
        self.cancel_paint();self.canvas.focus_set();raw=self.cell()['navigation']
        if self.color_regions.get():self.color_regions.set(False);self.schedule_draw()
        self.paint_stroke=dict(raw=raw,states=list(raw['states']),value=str(self.state.get()),last=(event.x,event.y),projection=self.projection,token=object(),revision=0,revision_at_start=getattr(self.app,'workspace_revision',0),changed=set())
        self.paint_segment(event);return True
    def valid_stroke(self):
        p=self.paint_stroke;c=self.cell()
        return bool(p and c and c.get('navigation') is p['raw'] and self.projection==p['projection'] and not self.job and self.app.history_pending is None and getattr(self.app,'workspace_revision',0)==p['revision_at_start'])
    def paint_segment(self,event):
        if not self.valid_stroke():self.cancel_paint();return
        p=self.paint_stroke;x,y=p['last'];nx,ny=event.x,event.y
        # Interpolate between events so fast drags cannot skip small triangles.
        # Clamp to the viewport to bound work when the pointer leaves the window.
        w,h=self.canvas.winfo_width(),self.canvas.winfo_height()
        from ftt.navigation.nav_paint_stroke import clipped_samples
        dirty=False
        for px,py in clipped_samples((x,y),(nx,ny),w,h):
            for item in reversed(self.canvas.find_overlapping(px,py,px,py)):
                tag=next((t for t in self.canvas.gettags(item) if t.startswith('face:')),None)
                if tag is None:continue
                i=int(tag[5:]);val=p['value']
                if p['states'][i]!=val:
                    p['states'][i]=val;p['changed'].add(i);dirty=True
                    self.canvas.itemconfigure(item,fill=CANVAS_COLORS[int(val)])
                break
        p['last']=(nx,ny)
        if dirty:
            p['revision']+=1
            self.status.set(f"Painting {len(p['changed'])} triangles — release to save; Esc to cancel.")
            redraw_scene(self.app,self.world,self.slot)
    def end_paint(self,event):
        if not self.paint_stroke:return
        self.paint_segment(event);p=self.paint_stroke
        if not p:return
        valid=self.valid_stroke() and self.editable();self.paint_stroke=None
        if valid and p['changed']:
            if self.commit('Paint interior navigation',dict(p['raw'],states=''.join(p['states']))):return
        self.schedule_draw();redraw_scene(self.app,self.world,self.slot)
    def cancel_paint(self):
        if self.paint_stroke is None:return
        self.paint_stroke=None;self.schedule_draw();redraw_scene(self.app,self.world,self.slot)
    def pointer_drag(self,event):
        if self.paint_stroke is not None:return self.paint_segment(event)
        return self.drag_vertex(event)
    def pointer_release(self,event):
        if self.paint_stroke is not None:return self.end_paint(event)
        return self.release_vertex(event)
    def clear_selection(self):
        self.cancel_paint();self.selected_face=None;self.vertex=None;self.selection_raw=None;self.drag=None
        for var in self.xyz:var.set('')
        self.schedule_draw()
    def project_point(self,p):
        ox,oy,x0,y1,scale=self.projection;return ox+(p[0]-x0)*scale,oy+(y1-p[1])*scale
    def draw_selection(self):
        c=self.canvas;c.delete('selection');d=self.data()
        if not d or self.projection is None or self.selected_face not in self.shown or self.selection_raw is not self.cell().get('navigation'):return
        f=d['faces'][self.selected_face];pts=[self.project_point(p) for p in f[:3]]
        c.create_polygon(*[v for p in pts for v in p],fill='',outline='#f4d18b',width=2,tags=('selection',))
        for v,(x,y) in zip(f[:3],pts):
            c.create_oval(x-5,y-5,x+5,y+5,fill='#f4d18b' if tuple(v)==self.vertex else '#10151b',outline='#f4d18b',width=2,tags=('selection',))
    def editable(self):
        c=self.cell();d=self.data()
        from ftt.navigation.interior_nav_overlay import scene_window
        view=scene_window(self.app,self.world,self.slot)
        return bool(c and d and not getattr(view,'_nav_brush',None) and not self.job and self.app.history_pending is None and d['source']==signature(c))
    def click(self,event):
        if self.mode.get()=='Paint':return self.begin_paint(event)
        if not self.editable() or self.projection is None:return
        self.canvas.focus_set();d=self.data();c=self.canvas
        # A selected vertex handle can be clicked even just outside its face.
        if self.mode.get()=='Move vertex' and self.selected_face in self.shown and self.selection_raw is self.cell().get('navigation'):
            f=d['faces'][self.selected_face];v=min(f[:3],key=lambda p:math.dist(self.project_point(p),(event.x,event.y)))
            if math.dist(self.project_point(v),(event.x,event.y))<=9:
                self.select_vertex(self.selected_face,v);self.drag=(event.x,event.y,self.vertex,self.projection,self.selection_raw);return
        for item in reversed(c.find_overlapping(event.x,event.y,event.x,event.y)):
            tag=next((t for t in c.gettags(item) if t.startswith('face:')),None)
            if tag:
                i=int(tag[5:]);self.selected_face=i;self.selection_raw=self.cell()['navigation'];self.vertex=None
                for var in self.xyz:var.set('')
                if self.mode.get()=='Move vertex':
                    v=min(d['faces'][i][:3],key=lambda p:math.dist(self.project_point(p),(event.x,event.y)));self.select_vertex(i,v)
                    if math.dist(self.project_point(v),(event.x,event.y))<=9:self.drag=(event.x,event.y,self.vertex,self.projection,self.selection_raw)
                else:self.status.set('Triangle selected. Click Split selected to subdivide.')
                self.draw_selection();return
        self.clear_selection()
    def select_vertex(self,index,v):
        self.selected_face=index;self.vertex=tuple(v);self.selection_raw=self.cell()['navigation']
        for var,n in zip(self.xyz,v):var.set(str(n))
        self.status.set('Drag a vertex in XY or enter precise XYZ values, then Apply XYZ. Shared vertices move together.');self.draw_selection()
    def drag_vertex(self,event):
        if self.drag is None:return
        x,y,old,projection,raw=self.drag
        if self.projection!=projection or not self.cell() or self.cell().get('navigation') is not raw:self.clear_selection();return
        scale=projection[-1];new=(round(old[0]+(event.x-x)/scale,3),round(old[1]-(event.y-y)/scale,3),old[2])
        for var,n in zip(self.xyz,new):var.set(str(n))
        # Only a detached marker is updated per motion. No history, mesh rebuild or disk work.
        self.canvas.delete('drag');px,py=self.project_point(new);self.canvas.create_oval(px-6,py-6,px+6,py+6,fill='#79b7d6',outline='white',tags=('drag',))
    def release_vertex(self,event):
        if self.drag is None:return
        x,y,*_=self.drag;self.drag_vertex(event);self.drag=None;self.canvas.delete('drag')
        if abs(event.x-x)+abs(event.y-y)>2:self.apply_vertex()
    def apply_vertex(self):
        if not self.editable() or self.vertex is None or self.selection_raw is not self.cell().get('navigation'):return
        try:
            data=self.data();new=tuple(float(v.get()) for v in self.xyz);result=move_vertex(data,self.vertex,new)
            if result is data:return
            index=self.selected_face
            if self.commit('Move interior navigation vertex',pack_draft(result)):
                self.select_vertex(index,new);self.status.set('Vertex moved. Recheck connectivity and clearance.');self.schedule_draw()
        except (ValueError,OverflowError) as e:self.status.set(str(e))
    def split_selected(self):
        if not self.editable() or self.selected_face is None or self.selection_raw is not self.cell().get('navigation'):return
        try:
            if self.commit('Split interior navigation triangle',pack_draft(split_triangle(self.data(),self.selected_face))):self.status.set('Triangle subdivided; walkability and shared edges preserved.')
        except ValueError as e:self.status.set(str(e))
    def history(self,redo):
        self.cancel_paint()
        if not self.job:(self.app.redo_action if redo else self.app.undo_action)();self.refresh()
        return 'break'
    def close(self):
        self.cancel_paint();self.cancel()
        for i in (self.poll_id,self.draw_id):
            if i is not None:self.after_cancel(i)
        if getattr(self.app,'interior_navigation_window',None) is self:self.app.interior_navigation_window=None
        self.destroy()
