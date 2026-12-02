"""One project-wide finalization/rehearsal workspace, shared by both editors."""
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow
from dark_dialogs import messagebox, filedialog
from copy import deepcopy
from threading import Thread
from queue import Queue, Empty
from concurrent.futures import Future
from processing import track_future


def open_editor(app):
    old=getattr(app,'project_navigation_window',None)
    if old is not None and old.winfo_exists():old.lift();return old
    app.project_navigation_window=ProjectNavigation(app)
    return app.project_navigation_window


class ProjectNavigation(EditorWindow):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.title('Project navigation | Finalize & test routes');self.geometry('990x730');self.minsize(750,550)
        self.include_map=tk.BooleanVar(value=app.world.navi_export);self.status=tk.StringVar(value='Project navigation finalizes automatically by default. Rehearsal checks saved drafts; use Generate travel coverage first to save auto-generated exterior cells.');self.route_status=tk.StringVar();self.start=tk.StringVar();self.end=tk.StringVar();self.busy=False;self.result=None;self.job=None;self.labels={}
        top=ttk.Frame(self,padding=12);top.pack(fill='x');ttk.Label(top,text='PROJECT NAVIGATION',font=('Segoe UI',15,'bold'),foreground='#79b7d6').pack(anchor='w')
        ttk.Label(top,text='Optional diagnostic: rehearse native export for every authored draft in the included locations. No files in the game or project are changed.',wraplength=900).pack(anchor='w',pady=4)
        ttk.Checkbutton(top,text='Include experimental project NAVI map (runtime merging not verified)',variable=self.include_map,command=self.invalidate).pack(anchor='w')
        actions=ttk.Frame(top);actions.pack(fill='x',pady=5);self.run_button=app.button(actions,'Rehearse finalization',self.run);self.run_button.pack(side='left');self.apply_button=app.button(actions,'Apply export settings',self.apply);self.apply_button.pack(side='left',padx=6);self.apply_button.state(['disabled']);self.save_button=app.button(actions,'Save report…',self.save);self.save_button.pack(side='left');self.save_button.state(['disabled'])
        tabs=ttk.Notebook(self);tabs.pack(fill='both',expand=True,padx=12,pady=5);overview=ttk.Frame(tabs,padding=6);routes=ttk.Frame(tabs,padding=8);tabs.add(overview,text='Finalization report');tabs.add(routes,text='Route test')
        self.text=tk.Text(overview,wrap='word',bg='#141a21',fg='#dce6ee',insertbackground='#dce6ee',relief='flat',padx=8,pady=8);scroll=ttk.Scrollbar(overview,command=self.text.yview);self.text.configure(yscrollcommand=scroll.set,state='disabled');scroll.pack(side='right',fill='y');self.text.pack(fill='both',expand=True)
        ttk.Label(routes,text='Choose two emitted actor / spawn or door endpoints. Tests exact connected regions and paired door metadata, not movement physics.',wraplength=850).pack(anchor='w',pady=8)
        for label,var,attr in [('From',self.start,'start_box'),('To',self.end,'end_box')]:
            ttk.Label(routes,text=label).pack(anchor='w');box=ttk.Combobox(routes,textvariable=var,state='readonly');box.pack(fill='x',pady=(0,10));setattr(self,attr,box)
        app.button(routes,'Test route',self.test_route).pack(anchor='w');ttk.Label(routes,textvariable=self.route_status,wraplength=850,justify='left').pack(anchor='w',pady=12)
        ttk.Label(self,textvariable=self.status,wraplength=900,foreground='#79b7d6',padding=12).pack(fill='x');self.protocol('WM_DELETE_WINDOW',self.close)
    def invalidate(self):
        self.result=None;self.apply_button.state(['disabled']);self.save_button.state(['disabled']);self.labels={};self.start_box.configure(values=());self.end_box.configure(values=());self.start.set('');self.end.set('');self.route_status.set('');self.status.set('Settings changed. Rehearse again.')
    def write(self,text):
        self.text.configure(state='normal');self.text.delete('1.0','end');self.text.insert('1.0',text);self.text.configure(state='disabled')
    def run(self):
        if self.busy:return
        if self.app.game_master is None:self.status.set('Load the game Data folder first.');return
        if self.app.history_pending is not None:self.status.set('Finish the active edit before rehearsing.');return
        self.invalidate();self.busy=True;self.run_button.state(['disabled']);self.status.set('Rehearsing full project in an isolated temporary directory…');self.write('Checking authored navigation and compiling the selected project…')
        self.source=self.app.world;self.game_master=self.app.game_master;self.revision=getattr(self.app,'workspace_revision',0);snapshot=deepcopy(self.source);self.map_choice=self.include_map.get();out=Queue();self.out=out
        activity=track_future(self,'Project navigation rehearsal…',Future())
        def worker():
            try:
                from ftt.navigation.navigation_project import rehearse
                out.put((rehearse(snapshot,self.game_master,self.map_choice),None))
            except Exception as exc:out.put((None,str(exc)))
            finally:activity.set_result(None)
        Thread(target=worker,name='ProjectNavigation',daemon=True).start();self.job=self.after(75,self.poll)
    def current(self):
        return self.app.world is self.source and self.app.game_master is self.game_master and getattr(self.app,'workspace_revision',0)==self.revision and self.app.history_pending is None and self.include_map.get()==self.map_choice
    def poll(self):
        self.job=None
        try:result,error=self.out.get_nowait()
        except Empty:self.job=self.after(75,self.poll);return
        self.busy=False;self.run_button.state(['!disabled'])
        if not self.current():self.status.set('Project or options changed during rehearsal. Run again.');return
        if error:self.status.set('Rehearsal failed. No settings changed.');self.write(error);return
        self.result=result;candidate,rows,errors,report=result
        lines=['PROJECT NAVIGATION — structural rehearsal','',*rows]
        if errors:lines.extend(['','BLOCKERS',*errors])
        if report:
            from ftt.navigation.nav_finalize import format_preflight
            lines.extend(['','NATIVE TOPOLOGY',format_preflight(report['summary']),f"{len(report['transitions'])} reciprocal door pairs; {sum(x['status']=='Both linked' for x in report['transitions'])} have both generated triangles.",'','ENDPOINTS'])
            for key,r in report['endpoints'].items():
                label=f"{r['label']} | {r['location']} | {key}"
                lines.append(f"{label} — {r['status']}")
                self.labels[label]=key
            lines.extend(['','WARNINGS',*(report['warnings'] or ['No endpoint warnings in analyzed records.'])])
            values=list(self.labels);self.start_box.configure(values=values);self.end_box.configure(values=values)
            if values:self.start.set(values[0]);self.end.set(values[-1])
            self.apply_button.state(['!disabled'])
        self.write('\n'.join(lines));self.save_button.state(['!disabled']);self.status.set('Structural rehearsal passed. Review warnings before applying.' if report else 'Draft blockers found. No settings changed.')
    def apply(self):
        if not self.result or not self.result[3] or not self.current():self.status.set('Rehearse the current project before applying.');return
        if not messagebox.askyesno('Apply navigation settings','Enable native geometry, grids and door metadata for the rehearsed drafts? Runtime navigation remains experimental. No draft geometry will change.',parent=self):return
        from ftt.navigation.navigation_project import apply_settings
        self.app.snapshot_project_fields('Finalize project navigation settings',{slot:('navigation','interiors') for slot in [self.app.world.world_slot,*map(int,self.app.world.other_worlds)]},('navi_export',));apply_settings(self.app.world,self.result[0]);self.app.finish_edit();self.app.dirty=True;self.app.queue_project_autosave();self.revision=getattr(self.app,'workspace_revision',0);self.apply_button.state(['disabled']);self.status.set('Applied as one undoable project edit. Publish normally and test in a disposable NVForever save.')
    def test_route(self):
        if not self.result or not self.result[3] or not self.current():self.route_status.set('Rehearse the current project first.');return
        a=self.labels.get(self.start.get());b=self.labels.get(self.end.get())
        if not a or not b:self.route_status.set('Select two endpoints.');return
        from ftt.navigation.navigation_project import route
        r=self.result[3];path=route(r,a,b)
        if path is None:self.route_status.set('No verified generated topology connects these endpoints. Missing external/master navigation is not a proven blockage.')
        elif not path:self.route_status.set('Both endpoints share one exact connected region. Runtime movement remains unverified.')
        else:self.route_status.set('Connected through '+str(len(path))+' door transition(s):\n'+'\n'.join(f"{r['endpoints'][x]['location']} / {x} → {r['endpoints'][y]['location']} / {y}" for x,y in path))
    def save(self):
        path=filedialog.asksaveasfilename(parent=self,defaultextension='.txt',initialfile='FTT-Navigation-Report.txt',filetypes=[('Text report','*.txt')])
        if path:
            from pathlib import Path
            try:Path(path).write_text(self.text.get('1.0','end-1c'),encoding='utf-8')
            except OSError as exc:messagebox.showerror('Save report',str(exc),parent=self)
    def close(self):
        if self.job:self.after_cancel(self.job);self.job=None
        self.destroy()
