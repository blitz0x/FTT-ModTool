"""Help → Developer Diagnostics. All Tk updates happen on the UI thread."""
import queue, threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog,messagebox
from window_policy import EditorWindow
from design_ui import BG,FG
from developer_diagnostics import history,new_path,run,compare,export_run
from release_check import FOUNDATION,REFERENCE,available_modules


def open_window(app):
    win=getattr(app,'developer_diagnostics_window',None)
    if win is not None and win.winfo_exists():win.lift();win.focus_set();return win
    win=DeveloperDiagnostics(app);app.developer_diagnostics_window=win;return win

class DeveloperDiagnostics(EditorWindow):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.title('FTT ModTool | Developer Diagnostics');self.geometry('1080x700');self.minsize(850,570);self.configure(bg=BG)
        self.root=Path(app.preferences_path).parent/'DeveloperDiagnostics';self.events=queue.Queue();self.worker=None;self.cancel=None;self.timer=None;self.path=None;self.closing=False;self.runs=[];self.report=None
        self.status=tk.StringVar(value='Ready');self.summary=tk.StringVar(value='Select a saved run or start a check.');self.current=tk.StringVar(value='')
        outer=ttk.Frame(self,padding=16);outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='Developer Diagnostics',font=('Segoe UI',20,'bold')).pack(anchor='w')
        ttk.Label(outer,text='Check application reliability and compare synthetic performance. Your open project is not used.',wraplength=900).pack(anchor='w',pady=(4,12))
        actions=ttk.Frame(outer);actions.pack(fill='x');self.buttons=[]
        for label,kind in [('Foundation checks','foundation'),('Reference workflows','reference'),('Complete suite','all'),('Performance tests','performance')]:
            b=ttk.Button(actions,text=label,command=lambda k=kind:self.start(k));b.pack(side='left',padx=(0,6));self.buttons.append(b)
        self.stop=ttk.Button(actions,text='Cancel run',command=self.cancel_run);self.stop.pack(side='left');self.export=ttk.Button(actions,text='Export report ZIP…',command=self.export_report);self.export.pack(side='right')
        ttk.Label(outer,textvariable=self.status,font=('Segoe UI',12,'bold')).pack(anchor='w',pady=(12,3));ttk.Label(outer,textvariable=self.current,wraplength=950).pack(anchor='w')
        self.progress=ttk.Progressbar(outer,mode='determinate');self.progress.pack(fill='x',pady=(5,6));ttk.Label(outer,textvariable=self.summary,wraplength=950).pack(anchor='w',pady=(0,8))
        pane=ttk.Panedwindow(outer,orient='horizontal');pane.pack(fill='both',expand=True)
        left=ttk.Frame(pane);right=ttk.Frame(pane);pane.add(left,weight=1);pane.add(right,weight=3)
        ttk.Label(left,text='Saved runs').pack(anchor='w');self.saved=ttk.Treeview(left,columns=('version','state'),show='tree headings',selectmode='browse');self.saved.heading('#0',text='Run / local time');self.saved.heading('version',text='Build');self.saved.heading('state',text='Result');self.saved.column('#0',width=155,minwidth=100);self.saved.column('version',width=110,minwidth=75);self.saved.column('state',width=70,minwidth=60);self.saved.pack(fill='both',expand=True,pady=(4,0));self.saved.bind('<<TreeviewSelect>>',self.select_history)
        ttk.Label(right,text='Results').pack(anchor='w');body=ttk.Frame(right);body.pack(fill='both',expand=True,pady=(4,0));self.rows=ttk.Treeview(body,columns=('status','tests','time','delta'),show='tree headings',selectmode='browse');self.rows.heading('#0',text='System / measurement');self.rows.column('#0',width=220,minwidth=120)
        for col,label,width in [('status','Result',90),('tests','Tests',55),('time','Time',85),('delta','Change',75)]:self.rows.heading(col,text=label);self.rows.column(col,width=width,minwidth=45,anchor='center',stretch=False)
        scroll=ttk.Scrollbar(body,orient='vertical',command=self.rows.yview);self.rows.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.rows.pack(side='left',fill='both',expand=True);self.rows.bind('<<TreeviewSelect>>',self.show_log)
        for tag,color in [('passed','#65c78b'),('failed','#f28b82'),('warning','#e6b96b')]:self.rows.tag_configure(tag,foreground=color)
        self.details=tk.Text(right,height=7,wrap='word',bg=BG,fg=FG,insertbackground=FG,relief='flat',state='disabled');self.details.pack(fill='x',pady=(8,0));self.set_details('Select a result to inspect its log. Positive performance changes mean slower.')
        ttk.Label(outer,text='Synthetic checks only — actual NVForever gameplay and Windows compatibility require separate testing.',wraplength=900).pack(anchor='w',pady=(8,0))
        self.protocol('WM_DELETE_WINDOW',self.close);self.refresh_history();self.check_availability();self.timer=self.after(100,self.poll)
    def active(self):return self.worker is not None
    def check_availability(self):
        try:valid=bool(available_modules())
        except Exception:valid=False
        for b in self.buttons:b.configure(state='normal' if valid and not self.active() else 'disabled')
        self.stop.configure(state='normal' if self.active() else 'disabled');self.export.configure(state='normal' if self.path and self.report and not self.active() else 'disabled')
        if not valid:self.status.set('Test archive missing or unreadable. Restore TestSuite.zip from the development build.')
    def set_details(self,text):
        self.details.configure(state='normal');self.details.delete('1.0','end');self.details.insert('1.0',text);self.details.configure(state='disabled')
    def refresh_history(self):
        self.runs=history(self.root);self.saved.delete(*self.saved.get_children())
        from datetime import datetime
        for i,(path,report) in enumerate(self.runs):
            try:stamp=datetime.fromisoformat(report['utc']).astimezone().strftime('%m/%d %H:%M')
            except (KeyError,ValueError):stamp='Unknown time'
            state=report.get('state','unknown')
            if state=='running':state='Incomplete'
            elif state=='complete':state='Issues' if report.get('summary',{}).get('nonpassing_modules') or report.get('summary',{}).get('skipped') else 'Passed'
            self.saved.insert('', 'end',iid=str(i),text=f"{report['kind'].title()} · {stamp}",values=(report.get('version',''),state))
        if self.runs:
            i=next((i for i,(p,r) in enumerate(self.runs) if p==self.path),0);self.saved.selection_set(str(i));self.saved.see(str(i));self.display(*self.runs[i])
    def select_history(self,event=None):
        if self.active():return
        sel=self.saved.selection()
        if sel and int(sel[0])<len(self.runs):self.display(*self.runs[int(sel[0])])
    def start(self,kind):
        if self.active():return
        if kind=='all' and not messagebox.askyesno('Complete suite','Run every test module? This is much longer than foundation checks. Test windows may appear; avoid interacting with them.',parent=self):return
        try:modules=available_modules()
        except Exception as exc:self.status.set(str(exc));return
        self.path=new_path(self.root);self.report=None;self.cancel=threading.Event();self.rows.delete(*self.rows.get_children());self.status.set('Running '+kind+' diagnostics');self.summary.set('Isolated temporary settings and synthetic fixtures.');self.current.set('Starting…');self.set_details('Results are saved automatically. Avoid interacting with test windows.')
        self.planned=len(FOUNDATION) if kind=='foundation' else len(REFERENCE) if kind=='reference' else len(modules) if kind=='all' else 1;self.counts=[0,0,0,0];self.progress.configure(mode='determinate',maximum=max(1,self.planned),value=0)
        if kind=='performance':self.progress.configure(mode='indeterminate');self.progress.start(16)
        path=self.path;cancel=self.cancel;events=self.events
        def task():
            try:run(kind,path,cancel,lambda *args:events.put(args))
            except Exception as exc:events.put(('error',str(exc)))
            finally:events.put(('done',None))
        self.worker=threading.Thread(target=task,name='DeveloperDiagnostics',daemon=True);self.worker.start();self.check_availability()
    def cancel_run(self):
        if self.cancel:self.cancel.set();self.current.set('Cancelling current check…');self.stop.configure(state='disabled')
    def add_result(self,row):
        status=row['status'];tag='passed' if status=='passed' else 'failed' if status in ('failed','timeout') else 'warning'
        self.rows.insert('','end',iid=row['module'],text=row['module'].removeprefix('test_').replace('_',' ').title(),values=(status,row['tests'] if row['tests'] is not None else '—',f"{row['seconds']:.1f}s",'—'),tags=(tag,))
    def poll(self):
        self.timer=None
        while True:
            try:kind,value=self.events.get_nowait()
            except queue.Empty:break
            if kind=='start' and not self.cancel.is_set():self.current.set(str(value))
            elif kind=='result':
                self.add_result(value);self.counts[0]+=1;self.counts[1]+=int(value['status']=='passed');self.counts[2]+=int(value['status']!='passed');self.counts[3]+=value['tests'] or 0;self.progress.configure(value=self.counts[0]);self.summary.set(f'{self.counts[0]}/{self.planned} modules finished · {self.counts[1]} passed · {self.counts[2]} flagged · {self.counts[3]} tests reported')
            elif kind=='error':self.status.set('Diagnostic error: '+value);self.set_details(value)
            elif kind=='done':
                self.worker.join();self.worker=None;self.progress.stop()
                if (self.path/'report.json').is_file():self.refresh_history()
                self.check_availability()
                if self.closing:self.shutdown();self.destroy();return
        self.timer=self.after(100,self.poll)
    def display(self,path,report):
        self.path=path;self.report=report;self.rows.delete(*self.rows.get_children());state=report.get('state','unknown');self.current.set(f"Build {report.get('version','?')} · {report.get('utc','')} · {report.get('platform','')}");self.progress.stop();self.progress.configure(mode='determinate',maximum=1,value=1 if state in ('complete','passed','failed') else 0)
        if report['kind']=='regression':
            rows=report.get('modules',[]);planned=len(report.get('planned_modules',[])) or len(rows);passed=sum(r['status']=='passed' for r in rows);total=sum(r.get('tests') or 0 for r in rows);skips=sum(r.get('skips',0) for r in rows)
            for r in rows:self.add_result(r)
            self.status.set('Regression: all modules passed' if passed==planned and state=='complete' and not skips else 'Regression: '+('issues or skips detected' if state=='complete' else state))
            self.summary.set(f'{len(rows)}/{planned} modules attempted · {passed} passed · {len(rows)-passed} flagged · {total} tests reported · {skips} skipped');self.progress.configure(maximum=max(1,planned),value=len(rows));self.set_details(report.get('error','Select a result to view its test log.'))
        else:
            baseline=report.get('baseline',{});older=None;deltas={}
            for p,r in self.runs:
                if r.get('utc','')<report.get('utc','') and (deltas:=compare(report,r)):older=r;break
            for name,row in baseline.get('measurements_ms',{}).items():
                delta=deltas.get(name);tag='warning' if delta is not None and delta>20 else 'passed' if delta is not None and delta< -20 else ''
                self.rows.insert('','end',iid=name,text=name.replace('_',' ').title(),values=('Measured','—',f"{row['median']:.2f} ms",f'{delta:+.1f}%' if delta is not None else '—'),tags=(tag,))
            self.status.set('Performance: '+state);self.summary.set(f"{len(baseline.get('measurements_ms',{}))} measurements · median of {baseline.get('runs',0)} runs · "+(f"Compared with {older.get('version')} ({older.get('utc','')[:10]})" if older else 'No earlier compatible baseline'));self.set_details(report.get('error','Positive changes mean slower. Timing varies with system load; highlighted changes are not automatically defects.'))
        self.check_availability()
    def show_log(self,event=None):
        if not self.path or not self.rows.selection():return
        key=self.rows.selection()[0];p=self.path/('performance.log' if self.report and self.report['kind']=='performance' else key+'.log')
        if p.is_file():
            try:
                with p.open('rb') as f:f.seek(max(0,p.stat().st_size-24000));data=f.read().decode('utf-8',errors='replace')
                self.set_details(data)
            except OSError as exc:self.set_details(str(exc))
    def export_report(self):
        if not self.path or not self.report or self.active():return
        p=filedialog.asksaveasfilename(parent=self,title='Export selected diagnostic run',initialfile=f'FTT-Diagnostics-{self.path.name}.zip',defaultextension='.zip',filetypes=[('Diagnostic ZIP','*.zip')])
        if not p:return
        try:export_run(self.path,p);self.status.set('Exported '+str(p))
        except Exception as exc:messagebox.showerror('Export diagnostic report',str(exc),parent=self)
    def close(self):
        if self.active():self.closing=True;self.cancel_run();return
        self.shutdown();self.destroy()
    def shutdown(self):
        self.progress.stop()
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        if self.worker is not None:self.cancel.set();self.worker.join(timeout=4)
