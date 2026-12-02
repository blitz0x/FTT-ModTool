"""Project-wide readiness window; never publishes to the user's mod manager."""
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow
from background_publish import run_project_check,PublishCancelled
from dark_dialogs import messagebox, filedialog
from ftt.projects.project_readiness import inspect,format_report
from design_ui import BG,FG
from diagnostics import VERSION
from runtime_verification import STATUSES,record_result,latest,history_text

def open_window(app):
    win=getattr(app,'problems_window',None)
    if win is not None and win.winfo_exists():win.lift();return win
    win=ReadinessWindow(app);app.problems_window=win;return win

class ReadinessWindow(EditorWindow):
    def __init__(self,owner):
        self.app=getattr(owner,'app',owner);super().__init__(self.app);self.owner=owner;self.title('Mod Doctor — Project problems & readiness');self.configure(bg=BG);self.geometry('1050x740');self.minsize(760,620)
        bar=ttk.Frame(self,padding=10);bar.pack(fill='x')
        ttk.Button(bar,text='Refresh checks',command=self.refresh).pack(side='left')
        ttk.Button(bar,text='Rehearse full publish',style='Accent.TButton',command=lambda:self.refresh(True)).pack(side='left',padx=6)
        ttk.Button(bar,text='Copy report',command=self.copy).pack(side='left')
        ttk.Button(bar,text='Verify mod ZIP…',command=self.verify_zip).pack(side='left',padx=6)
        ttk.Button(bar,text='Finalize navigation…',command=lambda:__import__('ftt.navigation.navigation_project_ui', fromlist=["*"]).open_editor(self.app)).pack(side='left',padx=6)
        ttk.Button(bar,text='Close',command=self.destroy).pack(side='right')
        self.summary=tk.StringVar(self);ttk.Label(self,textvariable=self.summary,wraplength=970,padding=10).pack(fill='x')
        tabs=ttk.Notebook(self);tabs.pack(fill='both',expand=True,padx=10,pady=(0,10))
        frame=ttk.Frame(tabs);tabs.add(frame,text='Issues & notes')
        self.tree=ttk.Treeview(frame,columns=('level','area','name'),show='headings',selectmode='browse')
        for k,width in [('level',90),('area',140),('name',570)]:self.tree.heading(k,text=k.title());self.tree.column(k,width=width,stretch=k=='name')
        sb=ttk.Scrollbar(frame,command=self.tree.yview);self.tree.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True)
        self.detail=tk.StringVar(self);ttk.Label(frame,textvariable=self.detail,wraplength=850,padding=8).pack(fill='x');ttk.Button(frame,text='Open selected editor',command=self.open_selected).pack(anchor='w',padx=8,pady=4)
        self.repair_button=ttk.Button(frame,text='Apply suggested repair…',command=self.repair_selected,state='disabled');self.repair_button.pack(anchor='w',padx=8,pady=(0,4))
        self.tree.bind('<<TreeviewSelect>>',self.select);self.tree.bind('<Double-Button-1>',lambda e:self.open_selected())
        checks=ttk.Frame(tabs);tabs.add(checks,text='NVForever runtime verification');self.checks=ttk.Frame(checks,padding=8);self.checks.pack(fill='both',expand=True)
        history=ttk.Frame(tabs,padding=8);tabs.add(history,text='Runtime evidence history')
        self.history=tk.Text(history,bg=BG,fg=FG,wrap='word',relief='flat',state='disabled');scroll=ttk.Scrollbar(history,command=self.history.yview);self.history.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.history.pack(fill='both',expand=True)
        self.build_label=tk.StringVar(self);self.build_label.trace_add('write',lambda *_:self.update_runtime_rows())
        self.runtime_summary=tk.StringVar(self);self.outcome=tk.StringVar(self,value='')
        self.make_runtime_panel()
        self.refresh()
    def refresh(self,rehearse=False):
        # settings() would mutate the live project; checks use the committed model.
        if not self.app.publish_ready():
            if not hasattr(self,'result'):self.destroy()
            return
        world=self.app.world
        try:
            result=run_project_check(self,self.app,'Rehearsing full project export…' if rehearse else 'Checking project…',lambda w,m:inspect(w,m,rehearse=rehearse))
        except PublishCancelled:
            if not hasattr(self,'result'):self.destroy()
            return
        except Exception as exc:
            messagebox.showerror('Project readiness',str(exc),parent=self)
            if not hasattr(self,'result'):self.destroy()
            return
        if hasattr(self,'result') and self.result['revision']!=result['revision']:
            self.observed.delete('1.0','end');self.outcome.set('')
        self.world=world;self.result=result;self.checked_project=self.app.project;self.checked_master=self.app.game_master
        self.tree.delete(*self.tree.get_children());self.repair_button.state(['disabled']);self.detail.set('Select an issue for details. Results describe the committed project at the time of this check; refresh after edits.')
        for i,r in enumerate(self.result['issues']):self.tree.insert('','end',iid=str(i),values=(r['level'],r['area'],r['name']+': '+r['message']))
        self.summary.set(format_report(self.result).split('\n',4)[1]+' — '+format_report(self.result).split('\n',4)[2]+'. No changes to your project or installed mods.')
        self.refresh_build_labels();self.update_runtime_rows();self.update_history();self.select_runtime()
    def make_runtime_panel(self):
        f=self.checks
        ttk.Label(f,text='Manual game observations only. Refresh after project edits; each result belongs to the checked revision and the build label you enter.',wraplength=900).pack(fill='x',pady=(0,6))
        line=ttk.Frame(f);line.pack(fill='x')
        ttk.Label(line,text='Test build / profile / save:').pack(side='left');self.build_picker=ttk.Combobox(line,textvariable=self.build_label);self.build_picker.pack(side='left',fill='x',expand=True,padx=8)
        ttk.Button(line,text='Use last launch',command=self.use_last_launch).pack(side='right')
        ttk.Label(f,textvariable=self.runtime_summary,wraplength=900).pack(fill='x',pady=5)
        holder=ttk.Frame(f);holder.pack(fill='both',expand=True)
        self.runtime_tree=ttk.Treeview(holder,columns=('area','title','status'),show='headings',selectmode='browse',height=7)
        for col,width in [('area',125),('title',450),('status',130)]:
            self.runtime_tree.heading(col,text=col.title());self.runtime_tree.column(col,width=width,stretch=col=='title')
        sb=ttk.Scrollbar(holder,command=self.runtime_tree.yview);self.runtime_tree.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');self.runtime_tree.pack(fill='both',expand=True)
        self.runtime_tree.bind('<<TreeviewSelect>>',self.select_runtime)
        instructions=ttk.Frame(f);instructions.pack(fill='x',pady=5)
        self.instructions=tk.Text(instructions,bg=BG,fg=FG,wrap='word',height=6,relief='flat',state='disabled');scroll=ttk.Scrollbar(instructions,command=self.instructions.yview);self.instructions.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.instructions.pack(fill='x',expand=True)
        ttk.Label(f,text='Observed result / exact values / reason:').pack(anchor='w')
        self.observed=tk.Text(f,bg=BG,fg=FG,insertbackground=FG,wrap='word',height=3);self.observed.pack(fill='x')
        controls=ttk.Frame(f);controls.pack(fill='x',pady=(6,0))
        ttk.Combobox(controls,textvariable=self.outcome,values=STATUSES,state='readonly',width=18).pack(side='left')
        ttk.Button(controls,text='Record runtime result',style='Accent.TButton',command=self.record_runtime).pack(side='left',padx=6)
        ttk.Button(controls,text='Copy evidence history',command=self.copy_history).pack(side='right')
    def verify_zip(self):
        path=filedialog.askopenfilename(parent=self,title='Verify exported mod ZIP (keep its report alongside it)',filetypes=[('Mod ZIP','*.zip')])
        if not path:return
        from portable_release import verify_report
        from background_publish import run_job
        def job(control):
            control.stage('Verifying ZIP member names and SHA-256 hashes…')
            return verify_report(path)
        try:
            count=run_job(self,self.app,'Verifying mod ZIP…',job)
            messagebox.showinfo('Archive verified',f'{count} files match the export report. This checks integrity, not in-game behavior or asset rights.',parent=self)
        except PublishCancelled:return
        except Exception as exc:messagebox.showerror('Archive verification failed',str(exc),parent=self)

    def use_last_launch(self):
        from pathlib import Path
        from nvforever_playtest import launch_identity,test_home
        try:
            if not self.is_current() or not self.app.project:raise ValueError('Refresh project checks first.')
            last=getattr(self.app,'native_playtest_log',None)
            if not last or Path(last[0]).resolve()!=test_home(self.app.preferences_path,self.app.project).resolve():raise ValueError('No native launch recorded in this session for this project.')
            rows=launch_identity(last[1])
            if rows['Built project revision']!=self.result['revision']:raise ValueError('The last launched plugin was built from another project revision. Publish and launch the current project first.')
            self.build_label.set(f"{rows.get('Launch mode','NVForever')} executable SHA-256 {rows['Executable SHA-256']} | plugin SHA-256 {rows['Plugin SHA-256']}")
        except (ValueError,OSError) as exc:messagebox.showwarning('Runtime evidence',str(exc),parent=self)
    def refresh_build_labels(self):
        self.build_picker.configure(values=list(dict.fromkeys(r['build'] for r in reversed(self.world.runtime_results))))
    def update_runtime_rows(self):
        if not hasattr(self,'result') or not hasattr(self,'runtime_tree'):return
        rows=self.result['runtime_cases'];revision=self.result['revision'];results=self.world.runtime_results
        matches=latest(results,revision,VERSION,self.build_label.get())
        sel=self.runtime_tree.selection();wanted={c['id'] for c in rows}
        for iid in self.runtime_tree.get_children():
            if iid not in wanted:self.runtime_tree.delete(iid)
        for i,case in enumerate(rows):
            key=case['id'];r=matches.get(key);values=(case['area'],case['title'],r['status'] if r else 'Not run')
            if self.runtime_tree.exists(key):
                if tuple(self.runtime_tree.item(key,'values'))!=values:self.runtime_tree.item(key,values=values)
                if self.runtime_tree.index(key)!=i:self.runtime_tree.move(key,'',i)
            else:self.runtime_tree.insert('','end',iid=key,values=values)
        if not (sel and self.runtime_tree.exists(sel[0])) and rows:self.runtime_tree.selection_set(rows[0]['id'])
        self.select_runtime()
        counts={status:sum(c['id'] in matches and matches[c['id']]['status']==status for c in rows) for status in STATUSES}
        self.runtime_summary.set(f"ModTool {VERSION} · checked revision {revision[:12]} · {len(rows)} cases | "+' · '.join(f'{n} {k}' for k,n in counts.items())+f" · {sum(c['id'] not in matches for c in rows)} not run")
    def selected_case(self):
        sel=self.runtime_tree.selection()
        return next((c for c in self.result['runtime_cases'] if sel and c['id']==sel[0]),None)
    def select_runtime(self,event=None):
        if not hasattr(self,'result'):return
        c=self.selected_case()
        case_id=c['id'] if c else None
        if getattr(self,'_last_case',None)!=case_id:
            self.observed.delete('1.0','end');self.outcome.set('');self._last_case=case_id
        self.instructions.configure(state='normal');self.instructions.delete('1.0','end')
        previous=latest(self.world.runtime_results,self.result['revision'],VERSION,self.build_label.get()).get(c['id']) if c else None
        text=f"Procedure: {c['steps']}\n\nExpected: {c['expected']}" if c else 'No cases generated. Resolve project validation errors and refresh.'
        if previous:text+=f"\n\nLast recorded: {previous['status']} — {previous['actual']}"
        self.instructions.insert('1.0',text);self.instructions.configure(state='disabled')
    def record_runtime(self):
        if not self.is_current():
            messagebox.showerror('Runtime evidence','Active project/location changed. Refresh checks before recording.',parent=self);return
        c=self.selected_case()
        if not c:return
        try:
            record_result(self.app.world,c,self.result['revision'],VERSION,self.build_label.get(),self.outcome.get(),self.observed.get('1.0','end-1c'))
        except ValueError as exc:
            messagebox.showerror('Runtime evidence',str(exc),parent=self);return
        self.world=self.app.world;self.app.queue_project_autosave();self.observed.delete('1.0','end');self.outcome.set('');self.refresh_build_labels();self.update_runtime_rows();self.update_history()
    def update_history(self):
        self.history.configure(state='normal');self.history.delete('1.0','end');self.history.insert('1.0',history_text(self.world.runtime_results));self.history.configure(state='disabled')
    def copy_history(self):
        self.clipboard_clear();self.clipboard_append(history_text(self.world.runtime_results));self.update_idletasks()
    def select(self,event=None):
        sel=self.tree.selection()
        if not sel or not hasattr(self,'result'):
            self.repair_button.state(['disabled']);return
        row=self.result['issues'][int(sel[0])];self.detail.set(row['message']+(' Suggested repair: '+row['repair_label']+'.' if row.get('repair') else ''));self.repair_button.state(['!disabled'] if row.get('repair') else ['disabled'])
    def repair_selected(self):
        sel=self.tree.selection()
        if not sel or not self.is_current() or not self.app.publish_ready():
            self.detail.set('Refresh checks and commit pending edits before applying a repair.');return
        row=self.result['issues'][int(sel[0])]
        if row.get('repair')!='base_ground':return
        if not messagebox.askyesno('Set base ground',f"Set {row['name']} base ground to {row['repair_label']}? Existing painted layers will not be changed. You can undo this action.",parent=self):return
        if not self.is_current():self.detail.set('Project changed. Refresh checks.');return
        from mod_doctor import repair_ground
        try:repair_ground(self.app,row)
        except Exception as exc:messagebox.showerror('Mod Doctor',str(exc),parent=self);return
        self.refresh()
    def is_current(self):
        from runtime_verification import fingerprint
        return (hasattr(self,'result') and self.checked_project==self.app.project and self.checked_master is self.app.game_master and fingerprint(self.app.world)==self.result['revision'])
    def open_selected(self):
        sel=self.tree.selection()
        if not sel:return
        if not self.is_current():
            self.detail.set('Project changed since these checks. Refresh checks before opening an issue.');return
        from workspace_navigation import issue_route,open_target
        row=self.result['issues'][int(sel[0])]
        if row.get('action')=='navigation':
            from workspace_navigation import open_location_navigation
            open_location_navigation(self.app,row['key']);return
        route=issue_route(row)
        if route:open_target(self.app,route)
        else:self.detail.set(self.result['issues'][int(sel[0])]['message']+' — Review this item manually; no direct editor link is available.')
    def copy(self):
        self.clipboard_clear();self.clipboard_append(format_report(self.result)+"\n\nRuntime evidence (manual)\n"+history_text(self.world.runtime_results));self.update_idletasks()
