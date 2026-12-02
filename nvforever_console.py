"""Modeless top-bar console for a user-supplied NVForever development build."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog
from design_ui import BG, FG, ACC, MUTED, section
from window_policy import EditorWindow
from preferences import read_settings, update_settings
from processing import track_future
from nvforever_backend import Backend, COMMANDS, fingerprint, run_process


def open_console(app):
    w=getattr(app,'nvforever_console',None)
    if w is None or not w.winfo_exists():
        w=app.nvforever_console=Console(app)
    w.refresh_setup();w.deiconify();w.lift();return w


class Console(EditorWindow):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.title('NVForever console');self.geometry('980x740');self.minsize(720,570)
        self.protocol('WM_DELETE_WINDOW',self.withdraw)
        self.backend=Backend();self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='NVForever');self.future=None;self.cancel=None;self.events=queue.Queue();self.timer=None;self.closed=False;self.help_ready=set();self.last_key=None;self.log_trimmed=False
        from game_setup_ui import configured_paths, open_setup
        prefs=configured_paths(app.preferences_path)
        self.cli=tk.StringVar(self,value=prefs['nvforever_cli']);self.engine=tk.StringVar(self,value=prefs['nvforever_engine']);self.command=tk.StringVar(self,value=next(iter(COMMANDS)));self.status=tk.StringVar(self,value='Not checked — configure fnvtool and read its help.');self.detail=tk.StringVar(self);self.timeout=tk.StringVar(self,value='120')
        p=ttk.Frame(self,padding=12);p.pack(fill='both',expand=True)
        section(p,'NVForever development console').pack(anchor='w')
        ttk.Label(p,text='Inspect your installed build and run its documented tools. No automatic game launch or project changes.',style='Hint.TLabel',wraplength=680).pack(anchor='w',pady=(2,8))
        config=ttk.LabelFrame(p,text='External executables',padding=7);config.pack(fill='x');config.columnconfigure(1,weight=1)
        self.paths=[];self.browse_buttons=[]
        for row,label,var in [(0,'fnvtool',self.cli),(1,'Engine',self.engine)]:
            ttk.Label(config,text=label).grid(row=row,column=0,sticky='w',padx=(0,6),pady=2)
            ent=ttk.Entry(config,textvariable=var,state='readonly');ent.grid(row=row,column=1,sticky='ew',pady=2);self.paths.append(ent)
        b=ttk.Button(config,text='Configure…',command=lambda:open_setup(app));b.grid(row=0,column=2,rowspan=2,padx=4);self.browse_buttons.append(b)
        buttons=ttk.Frame(config);buttons.grid(row=2,column=0,columnspan=3,sticky='ew',pady=(5,0))
        self.discover=ttk.Button(buttons,text='Discover capabilities',command=self.discover_all);self.discover.pack(side='left')
        self.engine_help=ttk.Button(buttons,text='Engine help',command=self.read_engine);self.engine_help.pack(side='left',padx=4)
        ttk.Label(buttons,textvariable=self.status,style='Hint.TLabel',wraplength=500).pack(side='left',fill='x',expand=True,padx=5)
        controls=ttk.LabelFrame(p,text='Inspection command',padding=7);controls.pack(fill='x',pady=7)
        line=ttk.Frame(controls);line.pack(fill='x');self.choice=ttk.Combobox(line,values=list(COMMANDS),textvariable=self.command,state='readonly',width=22);self.choice.pack(side='left');self.help_button=ttk.Button(line,text='Read help',command=self.read_help);self.help_button.pack(side='left',padx=4);ttk.Label(line,text='Timeout (s)').pack(side='right',padx=3);self.timeout_entry=ttk.Entry(line,textvariable=self.timeout,width=5);self.timeout_entry.pack(side='right')
        ttk.Label(controls,textvariable=self.detail,style='Hint.TLabel',wraplength=680).pack(anchor='w',pady=3)
        ttk.Label(controls,text='Arguments from local help — one argument per line; paths with spaces need no quotes.',style='Hint.TLabel',wraplength=680).pack(anchor='w')
        self.args=tk.Text(controls,height=3,wrap='none',undo=True);self.args.pack(fill='x',pady=3)
        line=ttk.Frame(controls);line.pack(fill='x');self.add_file=ttk.Button(line,text='Add file path…',command=self.insert_file);self.add_file.pack(side='left');self.add_dir=ttk.Button(line,text='Add folder path…',command=self.insert_dir);self.add_dir.pack(side='left',padx=3);ttk.Button(line,text='Project context',command=self.show_context).pack(side='left',padx=3)
        self.stop=ttk.Button(line,text='Cancel',command=self.cancel_job);self.stop.pack(side='right');self.run=ttk.Button(line,text='Run inspection',style='Accent.TButton',command=self.run_selected);self.run.pack(side='right',padx=4)
        ttk.Label(p,text='Output • commands, stdout, stderr and exit status',style='Section.TLabel').pack(anchor='w')
        f=ttk.Frame(p);f.pack(fill='both',expand=True,pady=(4,0));self.output=tk.Text(f,wrap='word',state='disabled',font=('Consolas' if os.name=='nt' else 'TkFixedFont',10));scroll=ttk.Scrollbar(f,command=self.output.yview);scroll.pack(side='right',fill='y');self.output.configure(yscrollcommand=scroll.set);self.output.pack(fill='both',expand=True)
        self.output.tag_configure('info',foreground=ACC);self.output.tag_configure('stderr',foreground='#e2ad83');self.output.tag_configure('stdout',foreground=FG)
        foot=ttk.Frame(p);foot.pack(fill='x',pady=(5,0));ttk.Button(foot,text='Clear output',command=self.clear).pack(side='left');ttk.Button(foot,text='Copy output',command=self.copy).pack(side='left',padx=4);ttk.Button(foot,text='Save log…',command=self.save_log).pack(side='left');ttk.Button(foot,text='Hide console',command=self.withdraw).pack(side='right')
        self.command.trace_add('write',self.changed);self.cli.trace_add('write',self.path_changed);self.changed();self.refresh_controls()
        self.append('info','Select your locally built fnvtool. Start with Discover capabilities or Read help.\nInspection results are not proof of in-game parity. Project context is not applied automatically; use the exact flags shown by your build.\n')
        recent=getattr(app,'native_playtest_log',None)
        if recent:
            home,log,plugins,pid=recent
            self.append('info',f'\nLast native playtest PID {pid}\nHome: {home}\nLoad order: {plugins}\nLaunch log: {log}\n')
    def refresh_setup(self):
        from game_setup_ui import configured_paths
        prefs=configured_paths(self.app.preferences_path)
        if self.cli.get()!=prefs['nvforever_cli']:self.cli.set(prefs['nvforever_cli'])
        if self.engine.get()!=prefs['nvforever_engine']:self.engine.set(prefs['nvforever_engine'])
    def browse(self,var):
        p=filedialog.askopenfilename(parent=self,title='Select compiled executable')
        if p:var.set(p)
    def insert_file(self):
        p=filedialog.askopenfilename(parent=self,title='Select inspection input')
        if p:self.insert_arg(p)
    def insert_dir(self):
        p=filedialog.askdirectory(parent=self,title='Select inspection folder')
        if p:self.insert_arg(p)
    def show_context(self):
        prefs=read_settings(self.app.preferences_path);mo2=prefs.get('mo2',{});mo2=mo2 if isinstance(mo2,dict) else {}
        master=getattr(self.app,'game_master',None);game=getattr(master,'data_dir',None) or prefs.get('data_dir') or prefs.get('master_path')
        from nvforever_playtest import test_home
        project=getattr(self.app,'project',None)
        home=test_home(self.app.preferences_path,project) if project else None
        legacy=(f'\nOptional MO2 profile: {mo2.get("profile") or "Not configured"}\nOptional MO2 mods: {mo2.get("mods") or "Not configured"}' if mo2.get('executable') else '')
        self.append('info',f'\nCurrent ModTool context (not passed automatically):\nProject: {project or "Unsaved project"}\nGame data: {game or "Not configured"}\nNative test home: {home or "Save project first"}\nNative mods: {home/"mods" if home else "Not configured"}{legacy}\nUse local help to supply the correct Data and mount arguments.\n')
    def insert_arg(self,p):
        current=self.args.get('1.0','end-1c');self.args.insert('end',('\n' if current and not current.endswith('\n') else '')+p+'\n')
    def path_changed(self,*_):self.help_ready.clear();self.status.set('Executable path changed — read local help.');self.refresh_controls()
    def changed(self,*_):
        c=COMMANDS.get(self.command.get());self.detail.set((c['purpose']+' • '+c['status']) if c else '');self.refresh_controls()
    def refresh_controls(self):
        if not hasattr(self,'run'):return
        busy=self.future is not None
        for w in self.browse_buttons+[self.discover,self.engine_help,self.help_button,self.add_file,self.add_dir,self.timeout_entry]:w.state(['disabled'] if busy else ['!disabled'])
        self.choice.configure(state='disabled' if busy else 'readonly');self.args.configure(state='disabled' if busy else 'normal');self.run.state(['!disabled'] if not busy and self.command.get() in self.help_ready else ['disabled']);self.stop.state(['!disabled'] if busy else ['disabled'])
    def append(self,kind,s):
        self.output.configure(state='normal');self.output.insert('end',s,kind)
        # Keep the UI transcript bounded even over repeated commands.
        count=self.output.count('1.0','end','chars')
        if count and count[0]>10_000_000:
            self.output.delete('1.0',f'1.0+{count[0]-9_000_000}c');self.log_trimmed=True
            self.output.insert('1.0','[Older output removed to keep the console responsive.]\n','info')
        self.output.configure(state='disabled');self.output.see('end')
    def clear(self):self.output.configure(state='normal');self.output.delete('1.0','end');self.output.configure(state='disabled')
    def copy(self):self.clipboard_clear();self.clipboard_append(self.output.get('1.0','end-1c'))
    def save_log(self):
        p=filedialog.asksaveasfilename(parent=self,defaultextension='.txt',filetypes=[('Text log','*.txt')])
        if p:
            try:Path(p).write_text(self.output.get('1.0','end-1c'),encoding='utf-8');self.status.set('Log saved.')
            except OSError as e:self.append('stderr',str(e)+'\n')
    def start(self,label,work):
        if self.future is not None:return
        self.cancel=threading.Event();self.append('info',f'\n[{time.strftime("%H:%M:%S")}] {label}\n');self.status.set(label+'…')
        self.future=track_future(self,'NVForever: '+label,self.executor.submit(work,self.cancel,lambda k,s:self.events.put((k,s))));self.refresh_controls();self.timer=self.after(45,self.poll)
    def report(self,r,emit):emit('info',f'\nExit {r.code}'+(f' • {r.stopped}' if r.stopped else '')+(' • output truncated' if r.truncated else '')+'\n')
    def read_help(self):
        path=self.cli.get();cmd=self.command.get()
        def job(cancel,emit):
            r=self.backend.probe(path,cmd,cancel,emit,force=True);self.report(r,emit);return 'Help available' if cmd in self.backend.help else 'Help not verified — see output'
        self.start(cmd+' help',job)
    def discover_all(self):
        path=self.cli.get()
        def job(cancel,emit):
            self.backend.help.clear();key=self.backend.identify(path);emit('info',f'CLI: {key[0]}\nSHA-256: {key[1]}\n');self.report(self.backend.probe(path,'',cancel,emit,force=True),emit)
            for cmd in COMMANDS:
                if cancel.is_set():break
                emit('info',f'\n--- {cmd} ---\n');self.report(self.backend.probe(path,cmd,cancel,emit,force=True),emit)
            return f'{sum(k in self.backend.help for k in COMMANDS)}/{len(COMMANDS)} command help checks available'
        self.start('Discover capabilities',job)
    def read_engine(self):
        path=self.engine.get()
        def job(cancel,emit):
            key=fingerprint(path);emit('info',f'Engine: {key[0]}\nSHA-256: {key[1]}\n');self.report(run_process([key[0],'--help'],cancel,emit,15),emit);return 'Engine help finished — see output'
        self.start('Engine help',job)
    def run_selected(self):
        path=self.cli.get();cmd=self.command.get();args=[s for s in self.args.get('1.0','end-1c').splitlines() if s.strip()]
        try:timeout=int(self.timeout.get());assert 1<=timeout<=600
        except (ValueError,AssertionError):self.status.set('Enter a timeout from 1 to 600 seconds.');return
        def job(cancel,emit):
            r=self.backend.execute(path,cmd,args,cancel,emit,timeout);self.report(r,emit);return f'{cmd}: exit {r.code}'+(f' ({r.stopped})' if r.stopped else '')
        self.start(cmd,job)
    def cancel_job(self):
        if self.cancel:self.cancel.set();self.status.set('Cancelling…')
    def poll(self):
        self.timer=None
        for _ in range(100):
            try:k,s=self.events.get_nowait()
            except queue.Empty:break
            self.append(k,s)
        if self.future.done() and self.events.empty():
            try:self.status.set(self.future.result())
            except Exception as e:self.append('stderr',f'\n{type(e).__name__}: {e}\n');self.status.set('Command could not complete. See output.')
            self.help_ready=set(self.backend.help);self.future=None;self.cancel=None;self.refresh_controls()
        else:self.timer=self.after(45,self.poll)
    def shutdown(self):
        if self.closed:return
        self.closed=True;self.cancel_job()
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        self.executor.shutdown(wait=False,cancel_futures=True)
        self.destroy()
