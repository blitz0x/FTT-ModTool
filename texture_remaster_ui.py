"""Shared non-destructive remaster dialog; worker never calls Tk."""
from window_policy import EditorWindow
from processing import track_future, processing
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog
from dark_dialogs import messagebox, simpledialog
from threading import Event
from queue import SimpleQueue,Empty
import webbrowser
from preferences import settings_path,read_settings,update_settings
from ai_upscale import default_engine,verify_engine,DOWNLOAD,model_pair,install_engine,MODEL as UPSCALE_MODEL
from PIL import ImageTk
from ftt.materials.texture_viewport import TextureCamera,TextureDisplay
import ftt.materials.remaster_preferences as last_settings
from creative_ai import BACKENDS,PROFILES,ready,install,MODEL_URL,ROOT,model_source,reusable_local,setup_reason
from creative_models import FAMILIES,DEFAULT,family
from optional_ai import NOTICE, UPSCALE_NOTE, CREATIVE_NOTE
from optional_ai_ui import open_optional_ai
from texture_remaster import Settings,decode,decode_size,output_size,remaster,bake,comparison_tile,CREATIVE_MODES,CREATIVE_PRESETS,uses_upscaler

class RemasterDialog(EditorWindow):
    def __init__(self,owner,raw,apply,executor,path='',data_map=False,original_raw=None,archive_raw=None,archive_name='',preferences_path=None):
        current=decode(raw)
        super().__init__(owner);self.owner=owner;self.raw=raw;self.original_raw=archive_raw if archive_raw is not None else original_raw;self.apply_result=apply;self.executor=executor;self.source=current;self.result=current;self.job=None;self.timer=None;self.photos=[];self.camera=TextureCamera();self.displays=[];self.draw_timer=None;self.drag=None;self.cancel_event=None;self.messages=SimpleQueue();self.preview_settings=None;self.preview_source_raw=None;self.prefs=preferences_path if preferences_path is not None else settings_path();self.title('Texture Remaster Studio');self.geometry('1120x860');self.minsize(860,740);self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Destroy>',self.destroyed,add='+')
        self.source_options={'Current texture':(raw,'Current applied texture')}
        if self.original_raw is not None:
            self.source_options['Original texture']=(self.original_raw, 'Archive: '+archive_name if archive_raw is not None else 'Installed asset (no archived original found)')
        if archive_raw is not None and original_raw is not None and original_raw!=archive_raw:
            self.source_options['Installed texture']=(original_raw,'Installed asset, including loose overrides')
        self.selected_raw=raw
        self.selected_source='Current texture'
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Texture Remaster Studio',style='Section.TLabel').pack(anchor='w')
        ttk.Label(f,text=path,wraplength=780).pack(anchor='w')
        optional=ttk.Frame(f);optional.pack(fill='x',pady=(3,4))
        ttk.Label(optional,text='Optional AI — separate downloads; local hardware support varies.',style='Hint.TLabel').pack(side='left')
        ttk.Button(optional,text='AI setup & compatibility…',command=lambda:open_optional_ai(self,self.prefs)).pack(side='right')
        self.preference_status=tk.StringVar(self,value='Remaster settings are remembered automatically.')
        ttk.Label(f,textvariable=self.preference_status,style='Hint.TLabel',wraplength=1000).pack(anchor='w')

        footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=(8,0))
        self.status=tk.StringVar(self,value='Choose settings, then preview or apply.')
        ttk.Label(footer,textvariable=self.status,wraplength=500).pack(side='left',fill='x',expand=True)
        self.cancel_btn=ttk.Button(footer,text='Cancel',command=self.close);self.cancel_btn.pack(side='right')
        self.apply_btn=ttk.Button(footer,text='Apply to selected texture',style='Accent.TButton',command=lambda:self.start(True));self.apply_btn.pack(side='right',padx=5)
        self.preview_btn=ttk.Button(footer,text='Refresh preview',command=lambda:self.start(False));self.preview_btn.pack(side='right')

        controls=ttk.Frame(f);controls.pack(fill='x',pady=6)
        self.target=tk.StringVar(self,value='Original')
        ttk.Label(controls,text='Resolution (long edge)').pack(side='left')
        combo=ttk.Combobox(controls,textvariable=self.target,values=('Original','1K','2K','4K','8K'),state='readonly',width=10)
        self.target_box=combo;combo.pack(side='left',padx=5);combo.bind('<MouseWheel>',lambda e:'break');combo.bind('<<ComboboxSelected>>',self.changed)
        self.data=tk.BooleanVar(self,value=data_map)
        self.data_btn=ttk.Checkbutton(controls,text='Data map: resize only',variable=self.data,command=self.changed);self.data_btn.pack(side='left',padx=8)
        self.source_kind=tk.StringVar(self,value='Current texture')
        ttk.Label(controls,text='Texture source').pack(side='left',padx=(10,0))
        self.source_box=ttk.Combobox(controls,textvariable=self.source_kind,values=tuple(self.source_options),state='readonly',width=16)
        self.source_box.pack(side='left',padx=5);self.source_box.bind('<<ComboboxSelected>>',self.source_changed);self.source_box.bind('<MouseWheel>',lambda e:'break');self.source_box.bind('<Button-4>',lambda e:'break');self.source_box.bind('<Button-5>',lambda e:'break')
        self.res=tk.StringVar(self);ttk.Label(controls,textvariable=self.res).pack(side='right')
        self.source_detail=tk.StringVar(self);ttk.Label(f,textvariable=self.source_detail,style='Hint.TLabel').pack(anchor='w')

        mode_row=ttk.Frame(f);mode_row.pack(fill='x',pady=(0,4))
        self.mode=tk.StringVar(self,value='Standard Upscale')
        ttk.Label(mode_row,text='Remaster mode').pack(side='left')
        self.mode_box=ttk.Combobox(mode_row,textvariable=self.mode,values=CREATIVE_MODES,state='readonly',width=20)
        self.mode_box.pack(side='left',padx=5);self.mode_box.bind('<<ComboboxSelected>>',self.mode_changed)
        self.preset=tk.StringVar(self,value='Auto')
        ttk.Label(mode_row,text='Material preset').pack(side='left',padx=(10,0))
        self.preset_box=ttk.Combobox(mode_row,textvariable=self.preset,values=CREATIVE_PRESETS,state='readonly',width=16)
        self.preset_box.pack(side='left',padx=5);self.preset_box.bind('<<ComboboxSelected>>',self.changed)
        self.quick_skin=ttk.Button(mode_row,text='Skin',command=lambda:self.quick_preset('Skin'));self.quick_skin.pack(side='right')
        self.quick_gore=ttk.Button(mode_row,text='Gore / damage',command=lambda:self.quick_preset('Gore / damage'));self.quick_gore.pack(side='right',padx=4)
        self.quick_hair=ttk.Button(mode_row,text='Hair',command=lambda:self.quick_preset('Hair'));self.quick_hair.pack(side='right')

        self.creative_options=ttk.LabelFrame(f,text='Optional creative AI (separate runtime and model)',padding=4);self.creative_options.pack(fill='x')
        guide=ttk.Frame(self.creative_options);guide.pack(fill='x',pady=(0,4))
        ttk.Label(guide,text='Creative guidance').pack(anchor='w')
        self.prompt=tk.StringVar(self)
        self.prompt_box=ttk.Entry(guide,textvariable=self.prompt)
        self.prompt_box.pack(fill='x')
        self.prompt_box.bind('<KeyRelease>',self.changed)
        ttk.Label(guide,text='Examples: "more realistic burned flesh", "grittier wasteland skin", "sharper cloth weave"',style='Hint.TLabel').pack(anchor='w')

        local=ttk.Frame(self.creative_options);local.pack(fill='x',pady=(0,4))
        prefs=read_settings(self.prefs);backend=prefs.get('creative_backend',BACKENDS[0]);profile=prefs.get('creative_profile','Auto');self._backend_detected=prefs.get('creative_backend') in BACKENDS
        self.creative_backend=tk.StringVar(self,value=backend if backend in BACKENDS else BACKENDS[0]);self.creative_profile=tk.StringVar(self,value=profile if profile in PROFILES else 'Auto')
        ttk.Label(local,text='Creative engine').pack(side='left');self.backend_box=ttk.Combobox(local,textvariable=self.creative_backend,values=BACKENDS,width=19,state='readonly');self.backend_box.pack(side='left',padx=4)
        self.profile_box=ttk.Combobox(local,textvariable=self.creative_profile,values=PROFILES,width=16,state='readonly');self.profile_box.pack(side='left',padx=4)
        for cb in (self.backend_box,self.profile_box):
            cb.bind('<<ComboboxSelected>>',self.hardware_changed)
            for event in ('<MouseWheel>','<Button-4>','<Button-5>'):cb.bind(event,lambda e:'break')
        self.install_btn=ttk.Button(local,text='Prepare optional AI…',command=self.install_model);self.install_btn.pack(side='right')
        self.model_status=tk.StringVar(self);ttk.Label(local,textvariable=self.model_status).pack(side='left',padx=4)
        self.seed=42
        self.new_seed=ttk.Button(local,text='New variation',command=self.variation);self.new_seed.pack(side='right',padx=4)

        selected=prefs.get('creative_family',DEFAULT)
        self.creative_family=tk.StringVar(self,value=selected if selected in FAMILIES else DEFAULT)
        self.family_paths=dict(prefs.get('creative_family_paths',{}));self.family_paths.setdefault(DEFAULT,prefs.get('creative_model_path',''))
        self.creative_model=tk.StringVar(self,value=self.family_paths.get(self.creative_family.get(),''))
        families=ttk.Frame(self.creative_options);families.pack(fill='x',pady=(0,4))
        ttk.Label(families,text='Model family').pack(side='left')
        self.family_box=ttk.Combobox(families,textvariable=self.creative_family,values=tuple(FAMILIES),state='readonly',width=21);self.family_box.pack(side='left',padx=4)
        self.family_box.bind('<<ComboboxSelected>>',self.family_changed)
        for event in ('<MouseWheel>','<Button-4>','<Button-5>'):self.family_box.bind(event,lambda e:'break')
        self.family_hint=tk.StringVar(self);ttk.Label(families,textvariable=self.family_hint,style='Hint.TLabel').pack(side='left',padx=4)
        self.upscale_model=tk.StringVar(self,value=prefs.get('upscale_model_path',''))
        self.model_buttons=[]
        self.creative_location=self.location_row(self.creative_options,'Creative model',self.creative_model,lambda:self.choose_model('creative',False),lambda:self.choose_model('creative',True),lambda:self.set_model('creative',''))

        airow=self.ai_method_row=ttk.Frame(f);airow.pack(fill='x',pady=(0,4))
        self.method=tk.StringVar(self,value='Conventional')
        self.engine=tk.StringVar(self,value=str(read_settings(self.prefs).get('ai_upscale_engine') or default_engine()))
        self.tile=tk.StringVar(self,value='256')
        self.ai_strength=tk.StringVar(self,value='75%')
        ttk.Label(airow,text='Upscaling method').pack(side='left')
        self.method_box=ttk.Combobox(airow,textvariable=self.method,values=('Conventional','AI — Real-ESRGAN'),state='readonly',width=21);self.method_box.pack(side='left',padx=5);self.method_box.bind('<<ComboboxSelected>>',self.method_changed)
        ttk.Label(airow,text='AI strength').pack(side='left',padx=(8,0))
        self.strength_box=ttk.Combobox(airow,textvariable=self.ai_strength,values=('25%','50%','75%','100%'),state='readonly',width=6);self.strength_box.pack(side='left',padx=4)
        ttk.Label(airow,text='GPU tile').pack(side='left',padx=(8,0))
        self.tile_box=ttk.Combobox(airow,textvariable=self.tile,values=('64','128','256','512','Auto'),state='readonly',width=6);self.tile_box.pack(side='left',padx=4)
        for cb in (self.mode_box,self.preset_box,self.method_box,self.strength_box,self.tile_box):
            cb.bind('<MouseWheel>',lambda e:'break');cb.bind('<Button-4>',lambda e:'break');cb.bind('<Button-5>',lambda e:'break')
        for cb in (self.strength_box,self.tile_box):cb.bind('<<ComboboxSelected>>',self.changed)

        self.upscale_options=ttk.LabelFrame(f,text='Optional Real-ESRGAN upscaler (Vulkan)',padding=4);self.upscale_options.pack(fill='x')
        self.upscale_location=self.location_row(self.upscale_options,'Upscale model',self.upscale_model,lambda:self.choose_model('upscale',False),None,lambda:self.set_model('upscale',''))
        setup=ttk.Frame(self.upscale_options);setup.pack(fill='x',pady=(0,4))
        self.engine_status=tk.StringVar(self)
        ttk.Label(setup,textvariable=self.engine_status,style='Hint.TLabel',wraplength=520).pack(side='left',fill='x',expand=True)
        self.browse_btn=ttk.Button(setup,text='Locate AI engine…',command=self.browse_engine);self.browse_btn.pack(side='right')
        self.upscale_install=ttk.Button(setup,text='Install optional upscaler…',command=self.install_upscaler);self.upscale_install.pack(side='right',padx=4)

        self.vars={};self.scales=[];sliders=self.slider_frame=ttk.Frame(f);sliders.pack(fill='x')
        slider_defs=(('creativity','Creativity',0,100),('preserve','Preserve original',0,100),('sharpen','Detail / sharpen',0,100),('denoise','Noise reduction',0,100),('brightness','Brightness',-50,50),('contrast','Contrast',-50,50),('saturation','Saturation',-50,50))
        defaults={'creativity':35,'preserve':70}
        for i,(key,title,lo,hi) in enumerate(slider_defs):
            row=ttk.Frame(sliders);row.grid(row=i//2,column=i%2,sticky='ew',padx=5,pady=2);sliders.columnconfigure(i%2,weight=1)
            v=tk.DoubleVar(self,value=defaults.get(key,0));self.vars[key]=v
            ttk.Label(row,text=title,width=17).pack(side='left')
            s=ttk.Scale(row,from_=lo,to=hi,variable=v,command=lambda _=None:self.changed());s.pack(side='left',fill='x',expand=True)
            s.bind('<MouseWheel>',lambda e:'break');s.bind('<Button-4>',lambda e:'break');s.bind('<Button-5>',lambda e:'break');self.scales.append(s)
            number=tk.StringVar(self,value=str(int(v.get())))
            v.trace_add('write',lambda *_,v=v,n=number:n.set(f'{v.get():.0f}'))
            ttk.Label(row,textvariable=number,width=4).pack(side='right')

        tools=ttk.Frame(f);tools.pack(fill='x',pady=4)
        self.zoom=tk.StringVar(self,value='Fit')
        ttk.Label(tools,text='Linked zoom').pack(side='left')
        cb=ttk.Combobox(tools,textvariable=self.zoom,state='readonly',values=('Fit','1.5×','2×','4×','8×','16×','32×'),width=7)
        cb.pack(side='left',padx=4);cb.bind('<<ComboboxSelected>>',self.select_zoom)
        for event in ('<MouseWheel>','<Button-4>','<Button-5>'):cb.bind(event,lambda e:'break')
        ttk.Button(tools,text='−',width=3,command=lambda:self.change_zoom(1/1.2)).pack(side='left')
        ttk.Button(tools,text='+',width=3,command=lambda:self.change_zoom(1.2)).pack(side='left',padx=2)
        ttk.Button(tools,text='Fit / center',command=self.recenter).pack(side='left')
        ttk.Button(tools,text='Creative skin',command=lambda:self.quick_setup('Skin','more realistic skin pores and subtle surface variation')).pack(side='left',padx=(8,0))
        ttk.Button(tools,text='Creative gore',command=lambda:self.quick_setup('Gore / damage','more realistic burned flesh, raw tissue detail and stronger material separation')).pack(side='left',padx=4)
        ttk.Button(tools,text='Reset adjustments',command=self.reset).pack(side='right')

        ttk.Label(f,text='Wheel: zoom at cursor • Drag either image: pan • Arrow keys: pan • Home: fit / center',style='Hint.TLabel').pack(anchor='w')
        area=ttk.Frame(f);area.pack(fill='both',expand=True);area.columnconfigure((0,1),weight=1,uniform='preview');area.rowconfigure(1,weight=1);self.labels=[];self.image_items=[]
        self.preview_titles=[tk.StringVar(self,value='Current texture'),tk.StringVar(self,value='Remastered preview')]
        for i,title in enumerate(self.preview_titles):
            ttk.Label(area,textvariable=title,style='Section.TLabel').grid(row=0,column=i,sticky='w')
            c=tk.Canvas(area,bg='#171b22',highlightthickness=0,width=1,height=1,takefocus=True,cursor='fleur');c.grid(row=1,column=i,sticky='nsew',padx=3)
            self.labels.append(c);self.image_items.append(c.create_image(0,0,anchor='nw'))
            c.bind('<Configure>',lambda e:self.queue_draw())
            for button in (1,2,3):
                c.bind(f'<ButtonPress-{button}>',self.pan_start);c.bind(f'<B{button}-Motion>',self.pan_move);c.bind(f'<ButtonRelease-{button}>',self.pan_end)
            for event in ('<MouseWheel>','<Button-4>','<Button-5>'):c.bind(event,self.wheel_zoom)
            for key,dx,dy in (('Left',-30,0),('Right',30,0),('Up',0,-30),('Down',0,30)):c.bind(f'<{key}>',lambda e,dx=dx,dy=dy:self.nudge(dx,dy))
            c.bind('<Home>',lambda e:self.recenter());c.bind('<Double-Button-1>',lambda e:self.recenter())
        self._prefs_timer=None;self._dirty_preferences=set()
        self._remembered_vars={k:getattr(self,k) for k in (*last_settings.CHOICES,'prompt')}
        self._remembered_vars.update(self.vars)
        for key,value in last_settings.load(self.prefs).items():
            if key=='seed':self.seed=value
            elif key=='source_kind' and value not in self.source_options:continue
            else:self._remembered_vars[key].set(value)
        self._last_saved_controls=self.control_snapshot()
        for key,var in self._remembered_vars.items():var.trace_add('write',lambda *_,key=key:self.queue_preferences(key))
        # Commit actual dropdown selections immediately, even a re-selection of
        # the opening value in an older modeless window. Text/slider edits debounce.
        for key,widget in (('target',self.target_box),('source_kind',self.source_box),('mode',self.mode_box),('preset',self.preset_box),('method',self.method_box),('ai_strength',self.strength_box),('tile',self.tile_box)):
            widget.bind('<<ComboboxSelected>>',lambda e,key=key:self.commit_choice(key),add='+')
        self.prompt_box.bind('<FocusOut>',lambda e:self.save_preferences(),add='+')
        for scale in self.scales:scale.bind('<ButtonRelease-1>',lambda e:self.save_preferences(),add='+')
        self.preference_status.set('Last-used settings restored.' if last_settings.load(self.prefs) else 'Remaster settings are remembered automatically.')
        self.changed();self.draw()

    def control_snapshot(self):
        return last_settings.validated({**{k:v.get() for k,v in self._remembered_vars.items()},'seed':self.seed})

    def queue_preferences(self,key):
        self._dirty_preferences.add(key)
        if self._prefs_timer is not None:self.after_cancel(self._prefs_timer)
        self._prefs_timer=self.after(350,self.save_preferences)

    def commit_choice(self,key):
        self._dirty_preferences.add(key)
        self.save_preferences()

    def save_preferences(self,force=False):
        if self._prefs_timer is not None:self.after_cancel(self._prefs_timer);self._prefs_timer=None
        try:
            current=self.control_snapshot()
            keys=set(current) if force else self._dirty_preferences.copy()
            changes={k:current[k] for k in keys if k in current}
            if changes:
                last_settings.save(self.prefs,changes)
                # A visible readback check prevents claiming saved settings when
                # the preference store is inaccessible or has lost the write.
                stored=last_settings.load(self.prefs)
                if any(stored.get(k)!=v for k,v in changes.items()):raise OSError('saved values could not be read back')
                self.preference_status.set('Remaster settings saved.')
            self._dirty_preferences.difference_update(keys)
            self._last_saved_controls=current
        except (OSError,tk.TclError) as exc:
            from diagnostics import log
            log.warning('Remaster settings save failed (%s): %s',self.prefs,exc)
            try:self.preference_status.set('Settings NOT saved: '+str(exc)+' • '+str(self.prefs))
            except tk.TclError:pass

    def active_raw(self):return self.source_options[self.source_kind.get()][0]
    def active_image(self):return self.source

    def sync_source(self):
        name=self.source_kind.get()
        raw,description=self.source_options[name]
        if name!=self.selected_source:
            if raw is not self.selected_raw:self.source=decode(raw)
            self.selected_source=name;self.selected_raw=raw
            self.result=self.source;self.preview_settings=None;self.preview_source_raw=None
            self.displays=[];self.drag=None;self.queue_draw()
        self.preview_titles[0].set(name)
        self.source_detail.set('Input: '+description+' • Apply replaces current texture only.' + (' • No original available.' if 'Original texture' not in self.source_options else ''))


    def settings(self):
        return Settings({'Original':0,'1K':1024,'2K':2048,'4K':4096,'8K':8192}[self.target.get()],**{k:round(v.get()) for k,v in self.vars.items()},data_map=self.data.get(),ai=self.method.get()!='Conventional' and not self.data.get(),engine=self.engine.get(),tile=0 if self.tile.get()=='Auto' else int(self.tile.get()),ai_strength=int(self.ai_strength.get().rstrip('%')),mode=self.mode.get(),preset=self.preset.get(),prompt=self.prompt.get().strip(),creative_backend=self.creative_backend.get(),creative_profile=self.creative_profile.get(),seed=self.seed,creative_model=self.creative_model.get(),upscale_model=self.upscale_model.get(),creative_family=self.creative_family.get())

    def location_row(self,parent,label,var,choose,folder,reset):
        row=ttk.Frame(parent);row.pack(fill='x',pady=(0,4))
        ttk.Label(row,text=label,width=15).pack(side='left')
        display=tk.StringVar(self)
        entry=ttk.Entry(row,textvariable=display,state='readonly');entry.pack(side='left',fill='x',expand=True,padx=4)
        for label,cmd in [('Browse file…',choose),('Folder…',folder),('Default',reset)]:
            if cmd:
                b=ttk.Button(row,text=label,command=cmd);b.pack(side='left',padx=2);self.model_buttons.append(b)
        return display

    def set_model(self,kind,path):
        if self.job:return
        try:
            if path:
                if kind=='creative':path=model_source(path,self.creative_family.get())
                else:path=str(model_pair(path)[0])
            var=self.creative_model if kind=='creative' else self.upscale_model
            var.set(path)
            if kind=='creative':
                self.family_paths[self.creative_family.get()]=path
                update_settings(self.prefs,creative_family_paths=self.family_paths,creative_model_path=self.family_paths.get(DEFAULT,''))
            else:update_settings(self.prefs,upscale_model_path=path)
            self.preview_settings=None;self.changed()
        except (ValueError,OSError) as exc:messagebox.showerror('Model location',str(exc),parent=self)

    def family_changed(self,*_):
        if self.job:return
        self.creative_model.set(self.family_paths.get(self.creative_family.get(),''))
        update_settings(self.prefs,creative_family=self.creative_family.get())
        self.preview_settings=None;self.changed()

    def choose_model(self,kind,folder=False):
        if self.job:return
        if folder:path=filedialog.askdirectory(parent=self,title='Select complete Diffusers folder for '+self.creative_family.get())
        elif kind=='creative':
            if not family(self.creative_family.get()).checkpoint:messagebox.showinfo('Model format','This family requires a complete Diffusers folder.',parent=self);return
            path=filedialog.askopenfilename(parent=self,title='Select full compatible checkpoint',filetypes=[('SafeTensors','*.safetensors')])
        else:path=filedialog.askopenfilename(parent=self,title='Select compatible 4x NCNN model (matching .param and .bin)',filetypes=[('NCNN model','*.param *.bin')])
        if path:self.set_model(kind,path)

    def install_upscaler(self,resume=None):
        if self.job:return
        if not messagebox.askyesno('Optional upscaler',NOTICE+'\n\n'+UPSCALE_NOTE+'\n\nDownload the official Real-ESRGAN portable package into ModTool user storage? Existing external models will not be overwritten. The portable archive includes default models, but only required files are extracted.',parent=self):return
        self.cancel_event=Event();self.messages=SimpleQueue();self.status.set('Installing upscaler…')
        self.job=self.executor.submit(install_engine,self.upscale_model.get(),self.cancel_event,self.messages.put,repair=resume is None)
        self.job=track_future(self,'Installing optional upscaler…',self.job);self.sync_controls();self.timer=self.after(100,lambda:self.finish_install(True,resume))

    def variation(self):
        if self.job:return
        self.seed=(self.seed+1)%2147483647;self.queue_preferences('seed');self.changed()

    def hardware_changed(self,*_):
        self._backend_detected=True
        try:update_settings(self.prefs,creative_backend=self.creative_backend.get(),creative_profile=self.creative_profile.get())
        except OSError:pass
        self.changed()

    def install_model(self,resume=None):
        if self.job:return
        if not self._backend_detected:
            # Hardware probing occurs only after a creative setup request, not at launch.
            from ai_runtime import creative_backend
            self.cancel_event=Event();self.status.set('Detecting compatible GPU runtime…');self.job=self.executor.submit(creative_backend);self.sync_controls()
            def detected():
                if not self.job.done():self.timer=self.after(100,detected);return
                job=self.job;self.job=None;self.timer=None
                if self.cancel_event.is_set():self.sync_controls();self.status.set('Setup canceled.');return
                try:backend=dict(cu128=BACKENDS[0],cu118=BACKENDS[1],cpu=BACKENDS[2])[job.result()]
                except Exception as exc:
                    self.sync_controls();self.status.set('GPU setup unavailable. Select CPU only explicitly if desired.');messagebox.showerror('Creative AI',str(exc),parent=self);return
                self._backend_detected=True;self.creative_backend.set(backend);self.sync_controls();self.install_model(resume)
            self.timer=self.after(100,detected);return
        backend=self.creative_backend.get()
        path=self.creative_model.get()
        name=self.creative_family.get();spec=family(name)
        if spec.flux and backend=='CPU only':messagebox.showerror('Creative AI','FLUX requires a BF16-capable NVIDIA GPU. Use SD 1.5 or SDXL for CPU mode.',parent=self);return
        detail=(f'Use existing {name} model: {path}\nInstall missing runtime and support files. Verify your model license.' if path else f'Install {name} and missing {backend} runtime. Allow at least {spec.disk_gib} GiB free space. Model license: {spec.url}.')
        detail+=f'\nSelected hardware backend: {backend}. Private Python is installed automatically if needed.'
        if backend=='CPU only':detail+=' CPU generation can be very slow.'
        if spec.gated:detail+='\nFLUX.1 dev weights have non-commercial license terms; review them before use. High system RAM and VRAM recommended.'
        try:model_source(path,name)
        except (ValueError,OSError) as exc:
            self.status.set('Select a valid creative model path first.');messagebox.showerror('Creative AI',str(exc),parent=self);return
        if resume is not None:detail+='\nAfter setup, the requested '+('apply' if resume else 'preview')+' will continue automatically.'
        if not messagebox.askyesno('Optional creative AI',NOTICE+'\n\n'+CREATIVE_NOTE+'\n\n'+detail+'\nDownloads may come from PyTorch, PyPI and Hugging Face. No game textures are uploaded. Continue?',parent=self):return
        token=None
        if spec.gated and not path:
            token=simpledialog.askstring('Hugging Face access','Accept the model license at '+spec.url+' first. Enter a Hugging Face read token (used only for this installation, never saved by ModTool).',show='*',parent=self)
            if not token:return
        update_settings(self.prefs,creative_backend=backend)
        self.cancel_event=Event();self.messages=SimpleQueue();self.status.set('Installing optional model…')
        self.job=self.executor.submit(install,backend,self.cancel_event,self.messages.put,path,name,token,repair=resume is None and ready(backend,path,name));self.job=track_future(self,'Installing optional creative AI…',self.job)
        self.sync_controls();self.timer=self.after(100,lambda:self.finish_install(False,resume))

    def finish_install(self,upscale=False,resume=None):
        self.timer=None
        if not self.job:return
        try:
            while True:self.status.set(self.messages.get_nowait())
        except Empty:pass
        if not self.job.done():self.timer=self.after(100,lambda:self.finish_install(upscale,resume));return
        job=self.job;self.job=None;self.sync_controls()
        try:
            result=job.result()
            if self.cancel_event.is_set():self.status.set('Installation canceled; texture unchanged.');return
            if upscale:
                self.engine.set(result);update_settings(self.prefs,ai_upscale_engine=result);self.preview_settings=None;self.sync_controls()
                self.status.set('Upscaler ready.')
            else:self.status.set(result)
            if resume is not None:self.start(resume,after_setup='upscale' if upscale else 'creative')
        except Exception as exc:
            if self.cancel_event.is_set():self.status.set('Installation canceled; retry when ready.')
            else:self.status.set('Installation failed; standard upscale remains available.');messagebox.showerror('Creative AI',str(exc),parent=self)

    def quick_preset(self,preset):
        if self.job:return
        self.preset.set(preset)
        if self.mode.get()=='Standard Upscale':self.mode.set('Creative Remaster')
        self.changed()

    def quick_setup(self,preset,prompt):
        if self.job:return
        self.mode.set('Creative Remaster');self.preset.set(preset);self.prompt.set(prompt)
        self.vars['creativity'].set(55 if preset!='Gore / damage' else 65);self.vars['preserve'].set(70 if preset!='Gore / damage' else 58)
        self.changed()

    def browse_engine(self):
        if self.job:return
        path=filedialog.askopenfilename(parent=self,title='Select extracted Real-ESRGAN executable',filetypes=[('All files','*'),('Windows executable','*.exe')])
        if not path:return
        self.engine.set(path)
        try:update_settings(self.prefs,ai_upscale_engine=path)
        except OSError:pass
        self.changed()

    def mode_changed(self,*_):
        self.changed()

    def method_changed(self,*_):
        if self.method.get()!='Conventional' and self.target.get()=='Original' and self.mode.get()=='Standard Upscale' and max(self.source.size)<8192:
            w=max(self.source.size);self.target.set('2K' if w<2048 else '4K' if w<4096 else '8K')
        self.changed()

    def source_changed(self,*_):
        if self.job:return
        self.changed();self.draw()

    def changed(self,*_):
        self.sync_source();settings=self.settings();w,h=output_size(self.source.size,settings.target)
        mode='data map resize only' if settings.data_map else settings.mode.lower()
        self.preview_titles[0].set(self.source_kind.get())
        self.res.set(f'{self.source.width} × {self.source.height} → {w} × {h}  •  {mode}')
        same=(w,h)==self.source.size
        if same and uses_upscaler(settings,self.source.size):self.status.set('AI enhancement at current resolution — no enlargement required.')
        elif same and not settings.data_map and settings.mode!='Standard Upscale':self.status.set('Creative generation at current resolution — no upscaler required.')
        else:self.status.set('Settings changed — refresh preview or apply.')
        self.sync_controls()

    def sync_controls(self):
        busy=self.job is not None
        self.target_box.configure(state='disabled' if busy else 'readonly');self.data_btn.state(['disabled'] if busy else ['!disabled']);self.source_box.configure(state='disabled' if busy or len(self.source_options)==1 else 'readonly')
        ai=uses_upscaler(self.settings(),self.source.size)
        creative=self.mode.get()!='Standard Upscale' and not self.data.get()
        # Standard processing is the default. Reveal setup only when the relevant AI mode is selected.
        if creative and not self.creative_options.winfo_manager():self.creative_options.pack(fill='x',before=self.ai_method_row)
        elif not creative and self.creative_options.winfo_manager():self.creative_options.pack_forget()
        show_upscale=self.method.get()!='Conventional' and not self.data.get()
        if show_upscale and not self.upscale_options.winfo_manager():self.upscale_options.pack(fill='x',before=self.slider_frame)
        elif not show_upscale and self.upscale_options.winfo_manager():self.upscale_options.pack_forget()
        self.method_box.configure(state='disabled' if busy or self.data.get() else 'readonly')
        self.mode_box.configure(state='disabled' if busy or self.data.get() else 'readonly')
        self.preset_box.configure(state='readonly' if creative and not busy else 'disabled')
        state='normal' if creative and not busy else 'disabled'
        self.prompt_box.configure(state=state)
        for cb in (self.strength_box,self.tile_box):cb.configure(state='readonly' if ai and not busy else 'disabled')
        self.browse_btn.state(['disabled'] if busy else ['!disabled'])
        try:verify_engine(self.engine.get(),self.upscale_model.get());engine_ready=True
        except (ValueError,OSError):engine_ready=False
        creative_hint='Local prompt-driven generation; UV placement is approximate.' if creative else 'Standard Upscale focuses on faithful enhancement.'
        spec=family(self.creative_family.get());installed=ready(self.creative_backend.get(),self.creative_model.get(),spec.name)
        reusable=not installed and reusable_local(self.creative_backend.get(),self.creative_model.get(),spec.name)
        reason='' if installed or reusable else setup_reason(self.creative_backend.get(),self.creative_model.get(),spec.name)
        self.model_status.set('Files prepared' if installed else 'Local model • cached support' if reusable else 'Optional setup' if creative else 'Not required')
        from pathlib import Path
        self.creative_location.set(self.creative_model.get() or str(ROOT/'models'/'hub'/('models--'+spec.repo.replace('/','--'))))
        self.upscale_location.set(self.upscale_model.get() or str(Path(self.engine.get()).parent/'models'/f'{UPSCALE_MODEL}.param'))
        for b in self.model_buttons:b.state(['disabled'] if busy else ['!disabled'])
        self.upscale_install.configure(text='Repair optional upscaler…' if engine_ready else 'Install optional upscaler…');self.upscale_install.state(['disabled'] if busy else ['!disabled'])
        self.backend_box.configure(state='readonly' if creative and not busy else 'disabled');self.profile_box.configure(state='readonly' if creative and not busy and self.creative_backend.get()!='CPU only' else 'disabled')
        self.family_box.configure(state='readonly' if creative and not busy else 'disabled');self.family_hint.set(('High-memory NVIDIA only • gated download' if spec.flux else 'Lower memory • CPU can be slow' if spec.name==DEFAULT else 'Higher memory • CPU can be slow'))
        self.install_btn.configure(text='Repair optional AI…' if installed else 'Prepare optional AI…');self.install_btn.state(['!disabled'] if creative and not busy else ['disabled']);self.new_seed.state(['!disabled'] if creative and not busy else ['disabled'])
        same=output_size(self.source.size,self.settings().target)==self.source.size
        if creative and same:upscale_hint='Same-size creative remaster: Real-ESRGAN is bypassed. '
        elif ai and same:upscale_hint='Same-size neural enhancement. ' if engine_ready else 'Upscaler or model missing — install runtime or choose compatible files. '
        elif ai:upscale_hint='Real-ESRGAN files found • hardware untested. ' if engine_ready else 'Optional upscaler not configured. '
        else:upscale_hint='Conventional processing — no AI required. '
        self.engine_status.set(upscale_hint+creative_hint)
        self.cancel_btn.configure(text='Cancel processing' if busy else 'Cancel')
        for s in self.scales:s.state(['disabled'] if self.data.get() or busy else ['!disabled'])
        # Disable creativity controls for faithful mode.
        for key in ('creativity','preserve'):
            idx=list(self.vars).index(key);self.scales[idx].state(['disabled'] if (self.data.get() or busy or not creative) else ['!disabled'])
        for b in (self.quick_skin,self.quick_gore,self.quick_hair):b.state(['disabled'] if busy or self.data.get() else ['!disabled'])
        needs_generation=creative and self.settings().creativity>0 and self.settings().preserve<100
        needs_setup=needs_generation and not (installed or reusable)
        for b in (self.apply_btn,self.preview_btn):b.state(['disabled'] if busy else ['!disabled'])
        self.preview_btn.configure(text='Prepare & preview…' if needs_setup else 'Refresh preview')
        self.apply_btn.configure(text='Prepare & apply…' if needs_setup else 'Apply to selected texture')
        if not busy and needs_setup:self.status.set(reason+' Preview or Apply will offer setup.')
        elif not busy and ai and not engine_ready:self.status.set('Upscaler missing or invalid. Preview or Apply will offer setup.')

    def reset(self):
        if self.job:return
        self.target.set('Original');self.method.set('Conventional');self.mode.set('Standard Upscale');self.preset.set('Auto');self.prompt.set('');self.source_kind.set('Current texture');self.tile.set('256');self.ai_strength.set('75%');self.seed=42
        for k,v in self.vars.items():v.set(35 if k=='creativity' else 70 if k=='preserve' else 0)
        self.changed();self.save_preferences(force=True)

    def viewport_size(self):
        # Same visible UV rectangle in both panes, even if their sizes differ
        # by a pixel or the remastered texture has a different resolution.
        return tuple(max(1,min(getter(c) for c in self.labels)) for getter in (tk.Misc.winfo_width,tk.Misc.winfo_height))
    def zoom_value(self):return self.camera.zoom
    def update_zoom(self):self.zoom.set('Fit' if self.camera.zoom==1 else f'{self.camera.zoom:.3g}×')
    def recenter(self):
        self.camera.fit();self.drag=None;self.update_zoom();self.queue_draw();return 'break'
    def select_zoom(self,event=None):
        value=1. if self.zoom.get()=='Fit' else float(self.zoom.get().rstrip('×'))
        if value==1:return self.recenter()
        self.camera.set_zoom(value,self.source.size,self.viewport_size());self.update_zoom();self.queue_draw()
    def change_zoom(self,factor,anchor=(0.,0.)):
        self.camera.set_zoom(self.camera.zoom*factor,self.source.size,self.viewport_size(),anchor)
        self.update_zoom();self.queue_draw();return 'break'
    def wheel_zoom(self,e):
        num=getattr(e,'num',0);delta=getattr(e,'delta',0)
        if num==4:steps=1
        elif num==5:steps=-1
        elif delta:steps=max(-4,min(4,delta/120 if abs(delta)>=120 else (1 if delta>0 else -1)))
        else:return 'break'
        return self.change_zoom(1.2**steps,(e.x-e.widget.winfo_width()/2,e.y-e.widget.winfo_height()/2))
    def pan_start(self,e):
        e.widget.focus_set();self.drag=(e.widget,e.x,e.y);return 'break'
    def pan_end(self,e):self.drag=None;return 'break'
    def pan_move(self,e):
        if self.drag is None or self.drag[0] is not e.widget:return 'break'
        _,x,y=self.drag;self.drag=(e.widget,e.x,e.y);return self.nudge(e.x-x,e.y-y)
    def nudge(self,dx,dy):
        self.camera.pan(dx,dy,self.source.size,self.viewport_size());self.queue_draw();return 'break'
    def queue_draw(self):
        if self.draw_timer is None:self.draw_timer=self.after(20,self.draw)
    def draw(self):
        if self.draw_timer is not None:self.after_cancel(self.draw_timer);self.draw_timer=None
        size=self.viewport_size()
        if min(size)<4:return
        self.camera.clamp(self.source.size,size)
        region=self.camera.region(self.source.size,size)
        if region is None:return
        images=(self.source,self.result)
        if not self.displays or self.displays[0].image is not images[0]:self.displays=[TextureDisplay(images[0]),None]
        if images[1] is images[0]:self.displays[1]=self.displays[0]
        elif self.displays[1] is None or self.displays[1].image is not images[1]:self.displays[1]=TextureDisplay(images[1])
        self.photos=[ImageTk.PhotoImage(d.render(region),master=self) for d in self.displays]
        _,(x,y,_,_)=region
        for c,item,p in zip(self.labels,self.image_items,self.photos):
            c.coords(item,x+(c.winfo_width()-size[0])//2,y+(c.winfo_height()-size[1])//2);c.itemconfigure(item,image=p)

    def start(self,apply,after_setup=False):
        if self.job:return
        self.save_preferences();self.sync_source();settings=self.settings();source_raw=self.selected_raw
        needs_generation=settings.mode!='Standard Upscale' and not settings.data_map and settings.creativity>0 and settings.preserve<100
        if needs_generation and not (ready(settings.creative_backend,settings.creative_model,settings.creative_family) or reusable_local(settings.creative_backend,settings.creative_model,settings.creative_family)):
            if after_setup=='creative':self.status.set('Creative setup did not complete. Check model location and prepare again.');return
            self.install_model(resume=apply);return
        if uses_upscaler(settings,self.source.size):
            try:verify_engine(settings.engine,settings.upscale_model)
            except (ValueError,OSError) as exc:
                if after_setup=='upscale':self.status.set('Upscaler still unavailable: '+str(exc));messagebox.showerror('AI engine',str(exc),parent=self);return
                self.status.set('Upscaler unavailable: '+str(exc))
                self.install_upscaler(resume=apply);return
        self.cancel_event=Event();self.messages=SimpleQueue();self.status.set('Processing full resolution in background…')
        args=(source_raw,settings,self.cancel_event,self.messages.put)
        self.job=self.executor.submit(bake,*args,prepared=self.result if self.preview_settings==settings and self.preview_source_raw is source_raw else None) if apply else self.executor.submit(remaster,*args)
        self.job=track_future(self,'Processing full-resolution texture…',self.job)
        self.sync_controls();self.timer=self.after(80,lambda:self.finish(apply,settings,source_raw))

    def finish(self,apply,settings,source_raw):
        self.timer=None
        if not self.job:return
        try:
            while True:self.status.set(self.messages.get_nowait())
        except Empty:pass
        if not self.job.done():self.timer=self.after(80,lambda:self.finish(apply,settings,source_raw));return
        job=self.job;self.job=None;self.sync_controls()
        try:
            result=job.result()
            if self.cancel_event.is_set():self.status.set('Canceled — texture unchanged.');return
            if apply:
                with processing(self,'Applying remastered texture…'):self.apply_result(result)
                self.close();return
            self.result=result;self.preview_settings=settings;self.preview_source_raw=source_raw;self.draw();self.status.set('Full-resolution preview ready.' if self.settings()==settings else 'Preview reflects previous settings; refresh to update.')
        except Exception as e:
            if self.cancel_event.is_set():self.status.set('Canceled — texture unchanged.')
            else:messagebox.showerror('Texture remaster',str(e),parent=self);self.status.set('Processing failed; existing texture retained.')

    def close(self):
        self.save_preferences()
        if self.job is not None:
            self.cancel_event.set();self.job.cancel();self.status.set('Canceling…');return
        self.destroy()

    def destroyed(self,e):
        if e.widget is not self:return
        if hasattr(self,'_last_saved_controls'):self.save_preferences()
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        if self.draw_timer is not None:self.after_cancel(self.draw_timer);self.draw_timer=None
        if self.job:
            self.cancel_event.set();self.job.cancel();self.job=None
