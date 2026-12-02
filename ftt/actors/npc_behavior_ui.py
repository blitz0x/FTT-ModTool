"""Editable behavior presets and native NPC settings; no wheel-driven edits."""
import tkinter as tk
from tkinter import ttk
from ftt.actors.npc_behavior import ENUMS,PRESETS,defaults,catalog,validate
from ftt.actors.npc_inventory import item_label
from core import U
from dark_dialogs import messagebox

class BehaviorPanel(ttk.Frame):
    def __init__(self,parent,dialog,d):
        super().__init__(parent,padding=10);self.dialog=dialog;self.saved=d.get('behavior');self.seed=None;self.loaded=False;self.available=False
        self.mode=tk.StringVar(self,value='Custom behavior' if self.saved is not None else 'Use starting behavior');self.vars={};self.controls={}
        top=ttk.Frame(self);top.pack(fill='x');self.mode_box=ttk.Combobox(top,textvariable=self.mode,values=('Use starting behavior','Custom behavior'),state='readonly',width=24);self.mode_box.pack(side='left');self.mode_box.bind('<<ComboboxSelected>>',self.change_mode);self.mode_box.bind('<MouseWheel>',lambda e:'break');self.reset=ttk.Button(top,text='Reset to starting values',command=self.reset_defaults);self.reset.pack(side='right')
        self.hint=tk.StringVar(self);ttk.Label(self,textvariable=self.hint,style='Hint.TLabel',wraplength=680,justify='left').pack(fill='x',pady=(4,8))
        pre=ttk.LabelFrame(self,text='Personality presets',padding=8);pre.pack(fill='x');self.preset=tk.StringVar(self,value='Civilian');self.preset_box=ttk.Combobox(pre,textvariable=self.preset,values=list(PRESETS),state='readonly',width=25);self.preset_box.pack(side='left');self.preset_box.bind('<MouseWheel>',lambda e:'break');self.preset_btn=ttk.Button(pre,text='Apply preset',command=self.apply_preset);self.preset_btn.pack(side='left',padx=6);ttk.Label(pre,text='Editable starting points; factions are unchanged.',style='Hint.TLabel').pack(side='left',padx=6)
        body=ttk.LabelFrame(self,text='AI behavior',padding=8);body.pack(fill='x',pady=8);body.columnconfigure(1,weight=1);body.columnconfigure(3,weight=1)
        def field(k,label,row,col,values=None):
            ttk.Label(body,text=label).grid(row=row,column=col,sticky='w',padx=(0,6),pady=4);v=self.vars[k]=tk.StringVar(self)
            e=ttk.Combobox(body,textvariable=v,values=values,state='readonly',width=21) if values else ttk.Entry(body,textvariable=v,width=9)
            e.grid(row=row,column=col+1,sticky='ew',padx=(0,12),pady=4);self.controls[k]=e
            if values:e.bind('<MouseWheel>',lambda e:'break')
        field('aggression','Aggression',0,0,ENUMS['aggression']);field('confidence','Confidence',0,2,ENUMS['confidence']);field('assistance','Assistance',1,0,ENUMS['assistance']);field('mood','Mood',1,2,ENUMS['mood']);field('energy','Energy (0–100)',2,0);field('responsibility','Responsibility (0–100)',2,2)
        radius=ttk.LabelFrame(self,text='Combat and aggression radius',padding=8);radius.pack(fill='x');radius.columnconfigure(1,weight=1)
        self.vars['radius_enabled']=tk.BooleanVar(self);e=ttk.Checkbutton(radius,text='Enable aggression radius behavior',variable=self.vars['radius_enabled'],command=self.update_controls);e.grid(row=0,column=0,columnspan=2,sticky='w');self.controls['radius_enabled']=e
        ttk.Label(radius,text='Radius (game units)').grid(row=1,column=0,sticky='w',pady=4);self.vars['radius']=tk.StringVar(self);e=ttk.Entry(radius,textvariable=self.vars['radius'],width=12);e.grid(row=1,column=1,sticky='w');self.controls['radius']=e
        ttk.Label(radius,text='Combat style').grid(row=2,column=0,sticky='w',pady=4);self.vars['style']=tk.StringVar(self);self.style_box=ttk.Combobox(radius,textvariable=self.vars['style'],state='readonly');self.style_box.grid(row=2,column=1,sticky='ew');self.style_box.bind('<MouseWheel>',lambda e:'break');self.controls['style']=self.style_box
        self.style_labels={'Use starting style':None,'Engine default (no explicit style)':0,**{item_label(n,r):n for n,r in sorted(catalog(dialog.app.game_master).items(),key=lambda a:item_label(*a).casefold())}};self.style_box.configure(values=list(self.style_labels))
        ttk.Label(self,text='Aggression controls initiation of combat; confidence controls willingness to fight. Assistance depends on faction relationships. Radius is not a general detection-distance slider. Mood and energy are native settings, not a daily schedule. Combat styles are existing game records; vendor/training data is preserved.',style='Hint.TLabel',wraplength=680,justify='left').pack(fill='x',pady=8)
    def custom(self):return self.mode.get()=='Custom behavior'
    def refresh(self):
        seed=self.dialog.current_base();changed=seed!=self.seed;self.seed=seed
        try:
            r=self.dialog.templates.get(seed);s=defaults(r);self.available=True;raw=r.fields().get('ZNAM',b'');n=U('<I',raw)[0] if len(raw)==4 else 0;rec=catalog(self.dialog.app.game_master).get(n)
            self.hint.set('Starting combat style: '+(item_label(n,rec) if n else 'Engine default'))
            if not self.loaded and self.saved is not None:self.load(self.saved)
            elif not self.loaded or (changed and not self.custom()):self.load(s)
            self.loaded=True
        except ValueError as e:self.available=False;self.hint.set(str(e))
        self.update_controls()
    def load(self,s):
        for k in ENUMS:
            n=s[k];self.vars[k].set(ENUMS[k][n] if 0<=n<len(ENUMS[k]) else f'Unsupported ({n})')
        for k in ('energy','responsibility','radius'):self.vars[k].set(str(s[k]))
        self.vars['radius_enabled'].set(s['radius_enabled']);n=s['style'];label=next((k for k,v in self.style_labels.items() if v==n),None)
        if label is None:label=f'Missing style [{n:08X}]';self.style_labels[label]=n;self.style_box.configure(values=list(self.style_labels))
        self.vars['style'].set(label);self.update_controls()
    def update_controls(self):
        active=self.custom() and self.available
        for k,e in self.controls.items():e.configure(state=('readonly' if isinstance(e,ttk.Combobox) else 'normal') if active and (k!='radius' or self.vars['radius_enabled'].get()) else 'disabled')
        self.reset.configure(state='normal' if self.available else 'disabled');self.preset_box.configure(state='readonly' if self.available else 'disabled');self.preset_btn.configure(state='normal' if self.available else 'disabled')
    def change_mode(self,event=None):
        if not self.custom():self.reset_defaults()
        self.update_controls()
    def reset_defaults(self):
        try:self.load(defaults(self.dialog.templates.get(self.dialog.current_base())))
        except ValueError as e:messagebox.showerror('NPC behavior',str(e),parent=self.dialog)
    def apply_preset(self):
        if not self.available:return
        self.mode.set('Custom behavior');s=PRESETS[self.preset.get()]
        for k,n in s.items():self.vars[k].set(ENUMS[k][n] if k in ENUMS else str(n))
        self.update_controls()
    def value(self):
        if not self.custom():return None
        if not self.available:raise ValueError('Custom behavior requires a supported independent starting actor.')
        try:s={**{k:values.index(self.vars[k].get()) for k,values in ENUMS.items()},**{k:int(self.vars[k].get()) for k in ('energy','responsibility','radius')},'radius_enabled':self.vars['radius_enabled'].get(),'style':self.style_labels[self.vars['style'].get()]}
        except (ValueError,KeyError):raise ValueError('Enter valid NPC behavior values.')
        validate({'clone':True,'behavior':s});return s
