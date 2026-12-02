"""Project NPC stats panel; no external working file or appearance invalidation."""
import tkinter as tk
from tkinter import ttk
from decimal import Decimal, InvalidOperation
from ftt.actors.npc_stats import SPECIAL,SKILLS,defaults,catalog,validate
from ftt.actors.npc_inventory import item_label
from dark_dialogs import messagebox
from core import U

class StatsPanel(ttk.Frame):
    def __init__(self,parent,dialog,d):
        super().__init__(parent,padding=10);self.dialog=dialog;self.saved=d.get('stats');self.loaded=False;self.seed=None
        self.mode=tk.StringVar(self,value='Custom stats' if self.saved is not None else 'Use starting stats')
        top=ttk.Frame(self);top.pack(fill='x');ttk.Label(top,text='Actor configuration').pack(side='left');self.mode_box=ttk.Combobox(top,textvariable=self.mode,values=('Use starting stats','Custom stats'),state='readonly',width=22);self.mode_box.pack(side='left',padx=8);self.mode_box.bind('<<ComboboxSelected>>',self.change_mode);self.mode_box.bind('<MouseWheel>',lambda e:'break');self.reset=ttk.Button(top,text='Reset to starting values',command=self.reset_defaults);self.reset.pack(side='right')
        self.hint=tk.StringVar(self);ttk.Label(self,textvariable=self.hint,style='Hint.TLabel',wraplength=700,justify='left').pack(fill='x',pady=(4,8))
        config=ttk.LabelFrame(self,text='Level, health and class',padding=8);config.pack(fill='x');config.columnconfigure(3,weight=1);self.vars={};self.controls={};self.manual=[]
        def entry(parent,k,label,row,col,width=9,manual=False):
            ttk.Label(parent,text=label).grid(row=row,column=col,sticky='w',padx=(0,5),pady=2);v=self.vars[k]=tk.StringVar(self);e=ttk.Entry(parent,textvariable=v,width=width);e.grid(row=row,column=col+1,sticky='ew',padx=(0,12),pady=2);self.controls[k]=e
            if manual:self.manual.append(k)
        def flag(k,label,row,col):
            v=self.vars[k]=tk.BooleanVar(self);e=ttk.Checkbutton(config,text=label,variable=v,command=self.update_controls);e.grid(row=row,column=col,columnspan=2,sticky='w',pady=2);self.controls[k]=e
        flag('auto_calc','Auto-calculate stats',0,0);flag('scaled','Scale with player level',0,2)
        entry(config,'level','Level / multiplier',1,0);entry(config,'health','Base health',1,2)
        entry(config,'minimum','Minimum level',2,0);entry(config,'maximum','Maximum level',2,2)
        flag('essential','Essential',3,0);flag('respawn','Respawn',3,2)
        ttk.Label(config,text='Class').grid(row=4,column=0,sticky='w');self.vars['class']=tk.StringVar(self);self.class_box=ttk.Combobox(config,textvariable=self.vars['class'],state='readonly');self.class_box.grid(row=4,column=1,columnspan=3,sticky='ew');self.class_box.bind('<MouseWheel>',lambda e:'break');self.controls['class']=self.class_box
        self.class_labels={};self.template_class='Use starting class';self.refresh_classes()
        body=ttk.Frame(self);body.pack(fill='both',expand=True,pady=(8,0));body.columnconfigure(0,weight=1);body.columnconfigure(1,weight=2)
        sp=ttk.LabelFrame(body,text='SPECIAL',padding=8);sp.grid(row=0,column=0,sticky='nsew',padx=(0,5));sk=ttk.LabelFrame(body,text='Skills',padding=8);sk.grid(row=0,column=1,sticky='nsew',padx=(5,0))
        for i,k in enumerate(SPECIAL):entry(sp,'special'+str(i),k,i,0,5,True)
        for i,k in enumerate(SKILLS):entry(sk,'skill'+str(i),k,i%7,(i//7)*2,5,True)
        self.footer=tk.StringVar(self);ttk.Label(self,textvariable=self.footer,style='Hint.TLabel',wraplength=700,justify='left').pack(fill='x',pady=(5,0));self.last_scaled=False
        # Convert displayed level rather than interpreting a fixed level as a multiplier.
        self.controls['scaled'].configure(command=self.toggle_scale)
    def custom(self):return self.mode.get()=='Custom stats'
    def refresh_classes(self):
        m=self.dialog.app.game_master;self.class_labels={self.template_class:None,**{item_label(n,r):n for n,r in sorted(catalog(m).items(),key=lambda a:item_label(*a).casefold())}}
        self.class_box.configure(values=list(self.class_labels))
    def refresh(self):
        dlg=self.dialog;seed=(dlg.current_base(),dlg.current_origin());changed=seed!=self.seed;self.seed=seed
        try:
            r=dlg.templates.get(seed[0]);s=defaults(r,seed[1]=='generic');self.available=True
            c=r.fields().get('CNAM',b'');cid=U('<I',c)[0] if len(c)==4 else None
            rec=catalog(dlg.app.game_master).get(cid);label=item_label(cid,rec).split(' · ')[0] if cid else 'Not specified'
            self.hint.set('Starting class: '+label+'  |  Stored record values, not a live runtime calculation.')
            if not self.loaded and self.saved is not None:self.load(self.saved)
            elif (changed and not self.custom()) or not self.loaded:self.load(s)
            self.loaded=True
        except ValueError as e:self.available=False;self.hint.set(str(e))
        self.update_controls()
    def load(self,s):
        for k in ('essential','respawn','auto_calc','scaled','minimum','maximum','health'):self.vars[k].set(s[k])
        self.last_scaled=s['scaled'];self.vars['level'].set(f"{s['level']/1000:g}" if s['scaled'] else str(s['level']))
        for k,prefix in [('special','special'),('skills','skill')]:
            for i,v in enumerate(s[k]):self.vars[prefix+str(i)].set(str(v))
        c=s['class'];label=next((k for k,v in self.class_labels.items() if v==c),None)
        if label is None:
            label=f'Missing class [{c:08X}]';self.class_labels[label]=c;self.class_box.configure(values=list(self.class_labels))
        self.vars['class'].set(label)
    def change_mode(self,event=None):
        if not self.custom():self.reset_defaults()
        self.update_controls()
    def reset_defaults(self):
        try:self.load(defaults(self.dialog.templates.get(self.dialog.current_base()),self.dialog.current_origin()=='generic'));self.update_controls()
        except ValueError as e:messagebox.showerror('Cannot reset',str(e),parent=self)
    def toggle_scale(self):
        scaled=self.vars['scaled'].get()
        if scaled!=self.last_scaled:
            self.vars['level'].set('1.0' if scaled else '1');self.last_scaled=scaled
        self.update_controls()
    def update_controls(self):
        available=getattr(self,'available',False);active=self.custom() and available
        self.mode_box.configure(state='readonly' if available else 'disabled');self.reset.configure(state='normal' if available else 'disabled')
        for k,e in self.controls.items():
            enabled=active and (k not in self.manual or not self.vars['auto_calc'].get()) and (k not in ('minimum','maximum') or self.vars['scaled'].get())
            e.configure(state=('readonly' if k=='class' else 'normal') if enabled else 'disabled')
        level='Multiplier: 1.0 = player level. Set calculation min/max as needed.' if self.vars['scaled'].get() else 'Fixed level. Enable player scaling to set a multiplier and level limits.'
        mode='Automatic: the engine calculates SPECIAL and skills; stored values are retained.' if self.vars['auto_calc'].get() else 'Manual: SPECIAL typically 1–10, skills 0–100; raw values up to 255 supported.'
        self.footer.set(level+' '+mode+' Base health 0 can spawn a corpse. NPC perks require a separate runtime implementation.')
    def value(self):
        if not self.custom():return None
        if not getattr(self,'available',False):raise ValueError('Custom stats require a supported starting actor. Choose another actor or use starting stats.')
        s={k:self.vars[k].get() for k in ('essential','respawn','auto_calc','scaled')}
        try:
            if s['scaled']:
                n=Decimal(self.vars['level'].get())*1000
                if not n.is_finite() or n!=n.to_integral_value():raise ValueError('Enter a multiplier with at most three decimal places.')
                s['level']=int(n)
            else:s['level']=int(self.vars['level'].get())
            for k in ('minimum','maximum','health'):s[k]=int(self.vars[k].get())
            s['special']=[int(self.vars['special'+str(i)].get()) for i in range(7)];s['skills']=[int(self.vars['skill'+str(i)].get()) for i in range(13)]
        except (InvalidOperation,ValueError,OverflowError):raise ValueError('Enter valid numeric actor stats (multiplier permits three decimal places).')
        if self.vars['class'].get() not in self.class_labels:raise ValueError('Choose an actor class.')
        s['class']=self.class_labels[self.vars['class'].get()];validate({'clone':True,'stats':s});return s
