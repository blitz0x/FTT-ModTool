"""Configuration for masked face editing, sharing prepared Remaster models."""
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow
from preferences import settings_path,read_settings
from creative_ai import BACKENDS,PROFILES,ready,reusable_local
from creative_models import DEFAULT,FAMILIES,family
from texture_remaster import Settings

class AIEditWindow(EditorWindow):
    def __init__(self,studio):
        super().__init__(studio);self.studio=studio;self.title('Localized AI face editing');self.geometry('650x580');self.minsize(510,500)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Optional local AI face editing',style='Section.TLabel').pack(anchor='w')
        ttk.Label(f,text='Optional download. Normal face painting works without AI; local hardware support varies.',wraplength=480,style='Hint.TLabel').pack(anchor='w',pady=3)
        from optional_ai_ui import open_optional_ai
        ttk.Button(f,text='AI setup & compatibility…',command=lambda:open_optional_ai(self)).pack(anchor='w')
        ttk.Label(f,text='1. Paint a cyan selection on the head or UV canvas. Use Hide / Reveal to refine the selection. Delete the AI mask layer to discard it.',wraplength=480).pack(anchor='w',pady=5)
        ttk.Button(f,text='Paint / edit selection',command=self.select).pack(anchor='w')
        ttk.Label(f,text='2. Reopen AI edit and describe the replacement.',wraplength=480).pack(anchor='w',pady=(10,4))
        prefs=read_settings(settings_path());paths=prefs.get('creative_family_paths',{});self.paths=dict(paths) if isinstance(paths,dict) else {};self.paths.setdefault(DEFAULT,prefs.get('creative_model_path',''))
        prior=getattr(studio,'ai_settings',None)
        self.prompt=tk.StringVar(self,value=prior.prompt if prior else '');ttk.Entry(f,textvariable=self.prompt).pack(fill='x',pady=4)
        self.family=tk.StringVar(self,value=self.valid(prior.creative_family if prior else prefs.get('creative_family'),FAMILIES,DEFAULT));self.backend=tk.StringVar(self,value=self.valid(prior.creative_backend if prior else prefs.get('creative_backend'),BACKENDS,BACKENDS[0]));self.profile=tk.StringVar(self,value=self.valid(prior.creative_profile if prior else prefs.get('creative_profile'),PROFILES,'Auto'))
        for label,var,values in [('Model family',self.family,tuple(FAMILIES)),('Backend',self.backend,BACKENDS),('Memory profile',self.profile,PROFILES)]:
            row=ttk.Frame(f);row.pack(fill='x',pady=2);ttk.Label(row,text=label,width=16).pack(side='left');c=ttk.Combobox(row,textvariable=var,values=values,state='readonly');c.pack(side='left',fill='x',expand=True);c.bind('<<ComboboxSelected>>',self.refresh)
            for seq in ('<MouseWheel>','<Button-4>','<Button-5>'):c.bind(seq,lambda e:'break')
        self.strength=tk.StringVar(self,value=str(prior.creativity if prior else 45));self.preserve=tk.StringVar(self,value=str(prior.preserve if prior else 15));self.seed=tk.StringVar(self,value=str(prior.seed if prior else 42))
        row=ttk.Frame(f);row.pack(fill='x',pady=6)
        for label,var in [('Strength %',self.strength),('Preserve detail %',self.preserve),('Seed',self.seed)]:
            ttk.Label(row,text=label).pack(side='left',padx=(0,3));ttk.Entry(row,textvariable=var,width=7 if var is not self.seed else 12).pack(side='left',padx=(0,8))
        self.info=tk.StringVar(self);ttk.Label(f,textvariable=self.info,wraplength=480,style='Hint.TLabel').pack(anchor='w',pady=6)
        self.error=tk.StringVar(self);ttk.Label(f,textvariable=self.error,wraplength=480).pack(anchor='w')
        ttk.Label(f,text='Uses the model already prepared in Texture Remaster Studio. No new download. Only selected pixels can change. The result is a separate undoable paint layer.',wraplength=480).pack(anchor='w',pady=4)
        row=ttk.Frame(f);row.pack(fill='x',side='bottom');ttk.Button(row,text='Close',command=self.destroy).pack(side='right');self.go=ttk.Button(row,text='Generate selected area',style='Accent.TButton',command=self.generate);self.go.pack(side='right',padx=5);self.refresh()
    @staticmethod
    def valid(value,choices,default):return value if isinstance(value,str) and value in choices else default
    def path(self):return self.paths.get(self.family.get(),'') or ''
    def refresh(self,event=None):
        fam=self.family.get();backend=self.backend.get();path=self.path();spec=family(fam)
        available=(not spec.flux or backend!='CPU only') and (ready(backend,path,fam) or reusable_local(backend,path,fam))
        self.info.set(('Masked regional img2img (FLUX/Krea)' if spec.flux else 'Mask-aware inpainting (Stable Diffusion)')+'\n'+(path or spec.repo)+'\n'+('Prepared local model found (inference untested).' if available else 'Optional model not prepared. Use Texture Remaster Studio to install or reuse a model.'))
        self.go.state(['!disabled'] if available else ['disabled'])
    def select(self):
        if self.studio.arm_ai_selection():self.destroy();self.studio.lift();self.studio.focus_set()
        else:self.error.set(self.studio.status.get())
    def generate(self):
        try:
            strength=int(self.strength.get());preserve=int(self.preserve.get());seed=int(self.seed.get());prompt=self.prompt.get().strip()
            if not prompt or not 0<=strength<=100 or not 0<=preserve<=100 or not 0<=seed<2147483647:raise ValueError('Enter a prompt, strength/detail from 0–100, and seed from 0–2147483646.')
            s=Settings(mode='Creative Remaster',preset='Skin',prompt=prompt,creativity=strength,preserve=preserve,seed=seed,creative_family=self.family.get(),creative_backend=self.backend.get(),creative_profile=self.profile.get(),creative_model=self.path())
            if self.studio.start_ai(s):self.destroy()
            else:self.error.set(self.studio.status.get())
        except ValueError as exc:self.error.set(str(exc))
