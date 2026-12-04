"""Sound Studio's single-sample voice registration and batch generation controls."""
import os
import time
from pathlib import Path
from queue import Queue,Empty
from threading import Event,Thread
import tkinter as tk
from tkinter import ttk
from copy import deepcopy
from dataclasses import replace
from tempfile import TemporaryDirectory
from dark_dialogs import modal,messagebox,filedialog
from preferences import settings_path,update_settings
from narrative import state
from ftt.narrative import voice_clone as clone
from ftt.narrative.voice_rights import OPTIONAL, RIGHTS, SHARING, PROJECT_SHARING, ATTEST
from ftt.narrative.voice_capture_ui import play_audio,VoiceControls
from ftt.narrative.dialogue_voice import raw_audio


def register_dialog(owner,default_name):
    with TemporaryDirectory(prefix='ftt-reference-') as folder:
        return _register_dialog(owner,default_name,Path(folder)/'recorded-reference.wav')

def _register_dialog(owner,default_name,recording_path):
    def build(d,f,finish):
        name=tk.StringVar(d,value=default_name);path=tk.StringVar(d);transcript=tk.StringVar(d);permission=tk.BooleanVar(d)
        ttk.Label(f,text='Register a cloned voice',style='Heading.TLabel').pack(anchor='w')
        ttk.Label(f,text='Choose one clean recording of a single speaker (5–15 seconds recommended).\nAn exact transcript improves fidelity, but is optional.',wraplength=510).pack(anchor='w',pady=6)
        ttk.Label(f,text=RIGHTS+'\n\n'+SHARING,wraplength=510,justify='left').pack(anchor='w',fill='x',pady=(2,6))
        ttk.Label(f,text='Voice name').pack(anchor='w');entry=ttk.Entry(f,textvariable=name,width=58);entry.pack(fill='x')
        ttk.Label(f,text='Reference WAV').pack(anchor='w',pady=(8,0));row=ttk.Frame(f);row.pack(fill='x');ttk.Entry(row,textvariable=path).pack(side='left',fill='x',expand=True)
        def browse():
            selected=filedialog.askopenfilename(parent=d,title='Choose voice sample',filetypes=[('WAV audio','*.wav')]);
            if selected:path.set(selected)
        ttk.Button(row,text='Browse…',command=browse).pack(side='left',padx=(5,0))
        sample={'response':'','speaker':'reference','allow_empty':True}
        def recorded(audio):
            sample['voice_audio']=audio;recording_path.write_bytes(raw_audio(sample));path.set(str(recording_path))
        ttk.Label(f,text='Or record a single reference with your microphone:').pack(anchor='w',pady=(6,0))
        recorder=VoiceControls(f,lambda:sample,recorded);recorder.pack(anchor='w')
        ttk.Label(f,text='Exact words in sample (optional)').pack(anchor='w',pady=(8,0));ttk.Entry(f,textvariable=transcript).pack(fill='x')
        ttk.Checkbutton(f,text='I have the necessary recording rights and speaker consent or authorization.',variable=permission).pack(anchor='w',pady=(10,2))
        ttk.Label(f,text=PROJECT_SHARING,wraplength=510,justify='left').pack(anchor='w',pady=(0,8))
        def save():
            try:
                if recorder.recorder is not None:raise ValueError('Stop recording before registering the voice.')
                if not permission.get():raise ValueError('Confirm permission to use the reference voice.')
                if not path.get().strip():raise ValueError('Choose a WAV sample first.')
                finish(clone.register(name.get(),path.get(),transcript.get()))
            except Exception as e:messagebox.showerror('Register voice',str(e),parent=d)
        row=ttk.Frame(f);row.pack(fill='x');ttk.Button(row,text='Register & assign',command=save,style='Accent.TButton').pack(side='right');ttk.Button(row,text='Cancel',command=finish).pack(side='right',padx=6)
        return entry
    return modal(owner,'Register cloned voice',build)


class ClonePanel(ttk.LabelFrame):
    def __init__(self,owner,parent):
        super().__init__(parent,text='Optional AI voice cloning',padding=(8,5));self.owner=owner;self.app=owner.app;self.job=None;self.names={};self.actor=None
        ttk.Label(self,text='Optional • No AI needed for ordinary dialogue or mods. Clone and share only with the necessary rights and consent.',style='Hint.TLabel',wraplength=900).pack(anchor='w',fill='x',pady=(0,4))
        row=ttk.Frame(self);row.pack(fill='x');self.choice=tk.StringVar(self);self.combo=ttk.Combobox(row,textvariable=self.choice,state='readonly',width=26);self.combo.pack(side='left',fill='x',expand=True);self.combo.bind('<<ComboboxSelected>>',self.assign)
        self.register_button=ttk.Button(row,text='Register voice…',command=self.register);self.register_button.pack(side='left',padx=4)
        self.setup_button=ttk.Button(row,text='Voice engine setup…',command=self.setup);self.setup_button.pack(side='left')
        self.diagnose_button=ttk.Button(row,text='Diagnose GPU',command=self.diagnose);self.diagnose_button.pack(side='left',padx=4)
        actions=ttk.Frame(self);actions.pack(fill='x',pady=(5,0));self.all_button=ttk.Button(actions,text='Generate entire NPC voice',command=lambda:self.start('all'),style='Accent.TButton');self.all_button.pack(side='left');self.one_button=ttk.Button(actions,text='Regenerate selected line',command=lambda:self.start('one'));self.one_button.pack(side='left',padx=4);self.preview_button=ttk.Button(actions,text='Test voice',command=lambda:self.start('preview'));self.preview_button.pack(side='left');self.restore_button=ttk.Button(actions,text='Restore original game voice',command=self.restore);self.restore_button.pack(side='left',padx=4);self.cancel_button=ttk.Button(actions,text='Cancel task',command=self.cancel);self.cancel_button.pack(side='right')
        self.summary=tk.StringVar(self);ttk.Label(self,textvariable=self.summary,style='Hint.TLabel',wraplength=900).pack(anchor='w',fill='x',pady=(4,0))
        self.note=tk.StringVar(self,value="" if clone.installed() else "Optional voice support is not installed. Install only if you want to use cloning.");ttk.Label(self,textvariable=self.note,style='Hint.TLabel',wraplength=900).pack(anchor='w',fill='x',pady=(4,0));self.activity=tk.StringVar(self);ttk.Label(self,textvariable=self.activity,style='Hint.TLabel').pack(anchor='w');self.progress=ttk.Progressbar(self,mode='determinate',maximum=1);self.progress.pack(fill='x',pady=(4,0));self.bind('<Destroy>',self.destroyed,add='+')
    def destroyed(self,e):
        if e.widget is self:self.cancel()
    def cancel(self):
        if self.job:self.job[0].set();self.note.set('Cancelling… completed recordings will be retained for resume.')
    def refresh(self,actor=None):
        self.actor=actor;entries=clone.library();self.names={'No cloned voice':None}
        for key,entry in sorted(entries.items(),key=lambda item:item[1]['name'].casefold()):self.names[f"{entry['name']} [{key[:8]}]"]=key
        npc=state(self.owner.world)['npcs'].get(actor,{});key=npc.get('cloned_voice');name=next((name for name,k in self.names.items() if k==key),None)
        if key and (name is None or not clone.reference(key).is_file()):name='Missing voice reference — select another';self.names[name]=key
        self.combo.configure(values=tuple(self.names));self.choice.set(name or 'No cloned voice');self.update_buttons()
        rows=clone.eligible(self.owner.all_lines) if actor else [];total=len(rows);original=sum(r.key[0] in ('private','inherited') for r in rows);generated=sum('voice_audio' in r.topic for r in rows)
        label='Generate available lines' if getattr(self.owner,'voice_source_missing',False) else 'Generate entire NPC voice'
        self.all_button.configure(text=f'{label} ({total})' if actor else label)
        self.summary.set(f'{total} spoken responses: {original} original game + {total-original} project · {generated} already recorded · {len(self.owner.all_lines)-total} non-spoken or unsupported. Search and selection never limit generation.' if actor else 'Select a character to assign a cloned voice.')
    def update_buttons(self):
        busy=bool(self.job);key=self.names.get(self.choice.get());ready=bool(self.actor and key and key in clone.library() and clone.reference(key).is_file());row=self.owner.selected();npc=state(self.owner.world)['npcs'].get(self.actor,{});one=bool(row and clone.eligible([row]) and (row.key[0]!='private' or npc.get('private_voice')))
        self.combo.configure(state='readonly' if self.actor and not busy else 'disabled')
        for button,enabled in [(self.register_button,self.actor and not busy),(self.setup_button,not busy),(self.diagnose_button,not busy),(self.all_button,ready and bool(clone.eligible(self.owner.all_lines)) and not busy),(self.one_button,ready and one and not busy),(self.preview_button,ready and not busy),(self.restore_button,bool(npc.get('private_voice') or npc.get('inherited_voice')) and not busy),(self.cancel_button,busy)]:button.state(['!disabled'] if enabled else ['disabled'])
    def assign(self,event=None,key=None):
        if self.job or not self.actor:return
        if event is not None:key=self.names.get(self.choice.get())
        if self.app.world is not self.owner.world:return
        s=deepcopy(state(self.owner.world));npc=s['npcs'].get(self.actor)
        if npc is None:return
        if key:npc['cloned_voice']=key
        else:npc.pop('cloned_voice',None)
        self.app.commit_narrative(s,self.owner.world.project_characters,'Assign cloned voice');self.owner.refresh()
    def register(self):
        npc=state(self.owner.world)['npcs'].get(self.actor)
        if not npc:return
        key=register_dialog(self.owner,npc['name'])
        if key:
            self.assign(key=key)
            # Register once, then offer the entire NPC batch immediately.
            if clone.installed() and clone.eligible(self.owner.all_lines):self.start('all')
    def restore(self):
        if self.job or not self.actor:return
        if not messagebox.askyesno('Restore original game voice','Remove the entire original-game voice replacement pack? Authored project dialogue recordings will remain. Undo is available.',parent=self.owner):return
        s=deepcopy(state(self.owner.world));npc=s['npcs'][self.actor];npc.pop('private_voice',None);npc.pop('inherited_voice',None)
        self.app.commit_narrative(s,self.owner.world.project_characters,'Restore original game voice');self.owner.cache.clear();self.owner.refresh()
    def diagnose(self,python=None):
        if self.job:return
        python=python or clone.configuration()[0]
        def done(report):
            path=clone.save_diagnostic(report);details=clone.diagnostic_text(report)+'\n\nSaved report: '+str(path)
            if report.get('ok'):
                self.note.set('CUDA test passed: '+report.get('gpu','GPU')+' | CUDA '+str(report.get('cuda_build')))
                messagebox.showinfo('Voice GPU diagnostic',details,parent=self.owner)
            else:
                self.note.set('CUDA check failed: '+report.get('reason','Unknown error'))
                messagebox.showerror('Voice GPU diagnostic',details+'\n\nOpen Voice engine setup and select Install voice support. CPU generation is disabled unless explicitly enabled.',parent=self.owner)
        self.launch(lambda cancel,notify:clone.diagnose(python,cancel,notify),done,'Checking PyTorch, CUDA driver and real GPU kernel…')
    def setup(self):
        if self.job:return
        def build(d,f,finish):
            ttk.Label(f,text='Optional local voice cloning',style='Heading.TLabel').pack(anchor='w')
            status='Installed and validated' if clone.installed() else 'Not installed or setup incomplete — optional'
            ttk.Label(f,text=OPTIONAL+'\n\n'+RIGHTS+'\n\n'+SHARING,wraplength=620,justify='left').pack(anchor='w',pady=6)
            ttk.Label(f,text=status).pack(anchor='w',pady=(4,0))
            ttk.Label(f,text='FTT detects your NVIDIA GPU and driver, chooses the compatible runtime automatically, and verifies that the GPU works before activating voice support. No manual CUDA or Python setup is required. Existing voice samples, recordings and model cache are kept. Allow 10 GiB free disk space. CPU-only installation is available for computers without supported NVIDIA graphics, but is substantially slower.',wraplength=620).pack(anchor='w',pady=6)
            ttk.Button(f,text='Install voice support',style='Accent.TButton',command=lambda:finish('install')).pack(fill='x',pady=3)
            ttk.Button(f,text='Diagnose GPU',command=lambda:finish('diagnose')).pack(fill='x',pady=2)
            ttk.Button(f,text='Manage optional AI / uninstall…',command=lambda:finish('manage')).pack(fill='x',pady=2)
        action=modal(self.owner,'Voice engine setup',build)
        if not action:return
        if action=='diagnose':self.diagnose();return
        if action=='install':
            from ai_runtime import cuda_hardware,select_voice_backend
            from voice_install import install_voice
            def detect(cancel,notify):
                try:
                    hardware=cuda_hardware();select_voice_backend(hardware)
                    return hardware,''
                except RuntimeError as exc:return None,str(exc)
            def detected(result):
                hardware,error=result;cpu=hardware is None
                if cpu:
                    detail='No supported NVIDIA acceleration was detected.\n\n'+error+'\n\nInstall CPU-only voice support instead? Generating a full NPC voice can be very slow. Choose No to leave the current installation unchanged.'
                else:
                    detail='Detected '+hardware['name']+'. FTT will install compatible GPU acceleration automatically. Continue?'
                detail+='\n\nValid dependencies from an unfinished installation will be reused. Otherwise, managed dependencies will be replaced. Model files, voice samples and projects are kept. Downloads may be several GiB. No voice samples are uploaded.'
                if not messagebox.askyesno('Optional voice cloning',detail,parent=self.owner):self.note.set('Voice setup cancelled. Existing installation unchanged.');return
                update_settings(settings_path(),voice_clone_allow_cpu=False,voice_clone_python='',voice_clone_model='')
                def done(result):
                    update_settings(settings_path(),voice_clone_allow_cpu=cpu);self.note.set('Voice support installed and validated ('+('CPU-only' if cpu else hardware['name'])+'). Use Test voice to verify speech generation.')
                self.launch(lambda cancel,notify:install_voice(cancel,notify,cpu=cpu),done,'Preparing voice environment…')
            self.launch(detect,detected,'Checking hardware compatibility…')
        elif action=='manage':
            from optional_ai_ui import open_optional_ai
            open_optional_ai(self.owner)
    def start(self,mode):
        if self.job or not self.actor:return
        key=self.names.get(self.choice.get());python,model=clone.configuration()
        if not clone.installed():messagebox.showerror('Voice engine','Voice support is not installed or has not passed validation. Open Voice engine setup and select Install voice support.',parent=self.owner);return
        all_rows=self.owner.all_lines;row=self.owner.selected();rows=clone.eligible(all_rows) if mode=='all' else clone.eligible([row]) if row else []
        npc=state(self.owner.world)['npcs'][self.actor]
        if mode=='one' and row and row.key[0]=='private' and not npc.get('private_voice'):
            messagebox.showerror('Generate entire NPC voice','Create the entire NPC voice pack first.',parent=self.owner);return
        if mode=='all' and any(r.key[0]=='private' for r in rows) and not npc.get('clone'):
            try:
                from original_npcs import guard
                guard(self.app.game_master,npc['base'])
            except Exception as exc:messagebox.showerror('Original actor voice',str(exc),parent=self.owner);return
        if mode=='preview' and not rows:
            from ftt.narrative.sound_studio import Line
            rows=[Line(('preview',),'Preview','Test',dict(response='I have a new voice. What would you like to know?',speaker='preview'))]
        if not rows:return
        if not messagebox.askyesno('Permission to clone this voice', RIGHTS+'\n\n'+SHARING+'\n\n'+ATTEST+'\nContinue with voice generation?',parent=self.owner):return
        actor_name=state(self.owner.world)['npcs'][self.actor]['name']
        if mode!='preview':
            existing=sum('voice_audio' in r.topic for r in rows);skipped=len(all_rows)-len(rows) if mode=='all' else 0
            coverage='\n\nOriginal voice archives were not located. This is NOT the complete inherited library. Locate voice archives first for full coverage.' if mode=='all' and getattr(self.owner,'voice_source_missing',False) else ''
            if not messagebox.askyesno('Generate character voice',f'Generate {len(rows)} spoken line(s) for {actor_name}, replacing {existing} existing recording(s)?\n{skipped} non-spoken or unsupported response(s) will not be synthesized.\n\nCompleted recordings are checkpointed; run again to resume after interruption. All replacements will be applied together as one undoable project edit. Original quest scripts and subtitles remain intact. Original-game voice packs use a private voice type; non-verbal and other-plugin audio may be unavailable.'+coverage,parent=self.owner):return
        rows=[replace(r,topic=deepcopy(r.topic)) for r in rows]
        world=self.owner.world;snapshot=deepcopy(state(world));revision=getattr(self.app,'workspace_revision',0);master=getattr(self.app,'game_master',None)
        def done(result):
            if mode=='preview':play_audio(self.owner,result);self.note.set('Voice test complete. No project audio changed.');return
            if self.app.world is not world or getattr(self.app,'workspace_revision',0)!=revision or getattr(self.app,'game_master',None) is not master or state(world)!=snapshot:raise ValueError('The project changed during generation. No recordings were replaced; refresh and generate again.')
            self.app.commit_narrative(result,world.project_characters,'Generate cloned character voice');clone.finish_checkpoint(rows,key,python,model);self.owner.cache.clear();self.owner.refresh();self.note.set(f'{len(rows)} voice lines replaced for {actor_name}. Review audio rights before sharing; lip sync is generated on export.')
        self.launch(lambda cancel,notify:clone.generate(snapshot,rows,key,python,model,cancel,notify,preview=mode=='preview'),done,f'Preparing {len(rows)} line(s)…',len(rows))
    def launch(self,work,done,label,total=0):
        if self.job:return
        active=getattr(self.app,'_voice_clone_thread',None)
        if active is not None and active.is_alive():messagebox.showerror('Voice engine','Another voice task is still running. Cancel it or wait for it to stop.',parent=self.owner);return
        cancel=Event();q=Queue();self.job=(cancel,q);self.progress.configure(maximum=max(1,total),value=0,mode='determinate' if total else 'indeterminate');self.note.set(label);self.update_buttons()
        self.activity.set("");started=time.monotonic();last_progress=started;device="Detecting device…";completed_count=0
        if not total:self.progress.start(12)
        def worker():
            try:q.put(('done',work(cancel,lambda line:q.put(('status',line)))))
            except Exception as e:q.put(('error',str(e)))
        thread=Thread(target=worker,daemon=True);self.app._voice_clone_thread=thread;thread.start()
        def poll():
            nonlocal last_progress,device,completed_count
            if not self.winfo_exists():cancel.set();return
            if total:
                elapsed=int(time.monotonic()-started);idle=int(time.monotonic()-last_progress)
                self.activity.set(f"{device}  |  {completed_count}/{total} completed  |  Elapsed {elapsed//60}:{elapsed%60:02}  |  {idle}s in current stage")
            try:
                while True:
                    kind,value=q.get_nowait()
                    if kind=='status':
                        if value.startswith('PROGRESS:'):
                            completed=value.split(':',1)[1];completed_count=int(completed.split('/')[0]);last_progress=time.monotonic();self.progress.configure(value=completed_count);self.note.set(f'Generated {completed} spoken responses…')
                        elif value.startswith('STATUS:'):self.note.set(value[7:]);last_progress=time.monotonic()
                        elif value.startswith('DEVICE:'):device=value[7:]
                        elif value.startswith('DIAGNOSTIC:'):pass
                        elif not total and value:self.note.set(value[-180:])
                        continue
                    self.progress.stop();self.job=None;self.update_buttons()
                    if cancel.is_set():self.note.set('Cancelled. Completed batch recordings retained; Generate again to resume.' if total else 'Cancelled.')
                    elif kind=='error':self.note.set('Voice task failed. Completed batch recordings retained; Generate again to resume.' if total else 'Voice setup or diagnostic failed. See the error details.');messagebox.showerror('Voice engine',value if 'FTT_CUDA_FAILED:' in value else (value[:450]+'\n…\n'+value[-2500:] if len(value)>3000 else value),parent=self.owner)
                    else:
                        try:done(value)
                        except Exception as e:self.note.set('Voice task not applied.');messagebox.showerror('Voice engine',str(e),parent=self.owner)
                    return
            except Empty:self.after(100,poll)
        self.after(100,poll)
