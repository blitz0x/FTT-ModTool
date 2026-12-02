"""Reusable reference collection editor. All edits remain local until Apply."""
import tkinter as tk
from tkinter import ttk, messagebox
from window_policy import EditorWindow,hold_owner
from ftt.records.record_lists import parse,dumps,resolve,local_targets

# Documented FNV actor values; unknown IDs remain displayable and preserved.
ACTOR_VALUES={-1:'None',**dict(enumerate(('Aggression','Confidence','Energy','Responsibility','Mood','Strength','Perception','Endurance','Charisma','Intelligence','Agility','Luck','Action Points','Carry Weight','Critical Chance','Heal Rate','Health','Melee Damage','Damage Resistance','Poison Resistance','Radiation Resistance','Speed Multiplier','Fatigue','Karma','XP','Perception Condition','Endurance Condition','Left Attack Condition','Right Attack Condition','Left Mobility Condition','Right Mobility Condition','Brain Condition','Barter','Big Guns','Energy Weapons','Explosives','Lockpick','Medicine','Melee Weapons','Repair','Science','Guns','Sneak','Speech','Survival','Unarmed','Inventory Weight','Paralysis','Invisibility','Chameleon','Night Eye','Turbo','Fire Resistance','Water Breathing','Radiation Level','Bloody Mess','Unarmed Damage','Assistance','Electric Resistance','Frost Resistance','Energy Resistance','EMP Resistance'))),72:'Ignore Crippled Limbs',73:'Dehydration',74:'Hunger',75:'Sleep Deprivation',76:'Damage'}

class ReferenceListEditor(EditorWindow):
    def __init__(self,parent,studio,row,spec,value,apply):
        super().__init__(parent);self.title(spec.label);self.geometry('950x620');self.minsize(700,420)
        self.studio=studio;self.row=row;self.spec=spec;self.apply=apply;self.locals=local_targets(studio.index,studio.patch.data['edits']);self.rows=parse(spec,value);self.options=[];self.pending=None
        root=ttk.Frame(self,padding=10);root.pack(fill='both',expand=True)
        ttk.Label(root,text=spec.label,font=('Segoe UI',14,'bold')).pack(anchor='w');ttk.Label(root,text='Search compatible records, add entries, and arrange the contents. Apply returns to the record inspector.').pack(anchor='w',pady=(2,8))
        panes=ttk.Panedwindow(root,orient='horizontal');panes.pack(fill='both',expand=True);left=ttk.Frame(panes);right=ttk.Frame(panes);panes.add(left,weight=1);panes.add(right,weight=1)
        ttk.Label(left,text='Available records').pack(anchor='w');self.q=tk.StringVar();search=ttk.Entry(left,textvariable=self.q);search.pack(fill='x',pady=3);self.q.trace_add('write',self.schedule)
        self.count=tk.StringVar();ttk.Label(left,textvariable=self.count).pack(anchor='w');self.available=self.table(left,('Record','Type','Source'),(220,65,115));self.available.bind('<Double-1>',lambda e:self.add());self.available.bind('<Return>',lambda e:self.add())
        bar=ttk.Frame(left);bar.pack(fill='x',pady=4);self.qty=tk.StringVar(value='1');self.level=tk.StringVar(value='1')
        if spec.counted:ttk.Label(bar,text='Quantity').pack(side='left');ttk.Entry(bar,textvariable=self.qty,width=8).pack(side='left',padx=4)
        if spec.leveled:ttk.Label(bar,text='Level').pack(side='left');ttk.Entry(bar,textvariable=self.level,width=6).pack(side='left',padx=4)
        if spec.perk:
            self.qty.set('1');self.level.set('0')
            ttk.Label(bar,text='Rank (1-based)').pack(side='left');ttk.Entry(bar,textvariable=self.qty,width=5).pack(side='left',padx=4)
            ttk.Label(bar,text='Priority').pack(side='left');ttk.Entry(bar,textvariable=self.level,width=5).pack(side='left',padx=4)
        self.reaction=tk.StringVar(value='Neutral')
        if spec.actor_mode:
            self.qty.set('0');ttk.Label(bar,text='Rank' if spec.actor_mode=='membership' else 'Disposition modifier').pack(side='left');ttk.Entry(bar,textvariable=self.qty,width=8).pack(side='left',padx=4)
            if spec.actor_mode=='relation':ttk.Label(bar,text='Reaction').pack(side='left');ttk.Combobox(bar,textvariable=self.reaction,values=('Neutral','Enemy','Ally','Friend'),state='readonly',width=10).pack(side='left',padx=4)
        if spec.env_mode:
            from environment_schema import SOUND_TYPES,ACOUSTIC_SLOTS
            self.env_options=SOUND_TYPES if spec.env_mode=='weather_sound' else ACOUSTIC_SLOTS if spec.env_mode=='acoustic' else ()
            ttk.Label(bar,text='Chance (%)' if spec.env_mode=='climate' else 'Sound slot / type').pack(side='left')
            if self.env_options:
                self.env_choice=tk.StringVar(value=self.env_options[0]);ttk.Combobox(bar,textvariable=self.env_choice,values=self.env_options,state='readonly',width=18).pack(side='left',padx=4)
            else:self.qty.set('100');ttk.Entry(bar,textvariable=self.qty,width=6).pack(side='left',padx=4)
        self.effect_vars=[]
        if spec.effect:
            # Keep the same list workflow, with typed per-entry parameters.
            panel=ttk.LabelFrame(left,text='Effect parameters',padding=5);panel.pack(fill='x',pady=3)
            for i,(label,default) in enumerate((('Magnitude','1'),('Area','0'),('Duration (seconds)','0'),('Delivery','0'),('Actor value','-1'))):
                var=tk.StringVar(value=default);self.effect_vars.append(var);ttk.Label(panel,text=label).grid(row=i,column=0,sticky='w',padx=3,pady=2)
                if i==3:
                    names=('Self','Touch','Target');display=tk.StringVar(value=names[0]);combo=ttk.Combobox(panel,textvariable=display,values=names,state='readonly');combo.grid(row=i,column=1,sticky='ew');combo.bind('<<ComboboxSelected>>',lambda e,v=var,d=display,n=names:v.set(str(n.index(d.get()))));var.trace_add('write',lambda *_,v=var,d=display,n=names:d.set(n[int(v.get())] if v.get() in ('0','1','2') else ''))
                elif i==4:
                    names={str(n):f'{label} ({n})' for n,label in ACTOR_VALUES.items()};rev={label:n for n,label in names.items()};display=tk.StringVar(value=names['-1']);combo=ttk.Combobox(panel,textvariable=display,values=list(rev),state='readonly');combo.grid(row=i,column=1,sticky='ew');combo.bind('<<ComboboxSelected>>',lambda e,v=var,d=display,r=rev:v.set(r[d.get()]));var.trace_add('write',lambda *_,v=var,d=display,n=names:d.set(n.get(v.get(),'Unknown ('+v.get()+')')))
                else:ttk.Entry(panel,textvariable=var).grid(row=i,column=1,sticky='ew')
            panel.columnconfigure(1,weight=1)
        actions=ttk.Frame(left);actions.pack(fill='x',pady=(0,4));self.button(actions,'Add selected →',self.add).pack(side='right');self.button(actions,'Replace selected',self.replace).pack(side='right',padx=4)
        ttk.Label(right,text='Current entries (in order)').pack(anchor='w');cols=('Record','Type','Magnitude','Area','Seconds','Delivery','Actor value','Checks') if spec.effect else ('Record','Type','Rank','Priority') if spec.perk else ('Record','Type','Rank') if spec.actor_mode=='membership' else ('Record','Type','Disposition','Reaction') if spec.actor_mode=='relation' else ('Record','Type','Quantity','Level') if spec.leveled else ('Record','Type','Quantity') if spec.counted else ('Record','Type','Chance (%)' if spec.env_mode=='climate' else 'Sound slot / type') if spec.env_mode else ('Record','Type');self.contents=self.table(right,cols,(160,55,70,60,65,65,70,55) if spec.effect else (220,60,70,65));self.contents.bind('<<TreeviewSelect>>',self.selected)
        tools=ttk.Frame(right);tools.pack(fill='x',pady=4)
        for label,fn in [('Remove',self.remove),('Move up',lambda:self.move(-1)),('Move down',lambda:self.move(1))]:self.button(tools,label,fn).pack(side='left',padx=2)
        if spec.effect:
            self.button(tools,'Set parameters',self.set_quantity).pack(side='left',padx=2)
            self.button(tools,'Conditions…',self.edit_conditions).pack(side='left',padx=2)
        if spec.perk:self.button(tools,'Set rank / priority',self.set_quantity).pack(side='left',padx=2)
        if spec.actor_mode:self.button(tools,'Set rank' if spec.actor_mode=='membership' else 'Set relation',self.set_quantity).pack(side='left',padx=2)
        if spec.env_mode:self.button(tools,'Set chance / slot',self.set_quantity).pack(side='left',padx=2)
        if spec.counted:self.button(tools,'Set level / quantity' if spec.leveled else 'Set quantity',self.set_quantity).pack(side='left',padx=2)
        footer=ttk.Frame(root);footer.pack(fill='x',pady=(8,0));self.status=tk.StringVar();ttk.Label(footer,textvariable=self.status).pack(side='left');self.button(footer,'Cancel',self.destroy).pack(side='right');self.button(footer,'Apply',self.commit).pack(side='right',padx=6)
        self.refresh();self.draw();search.focus_set();hold_owner(self,studio)
        self.protocol("WM_DELETE_WINDOW",self.destroy)
    def button(self,p,t,f):return self.studio.button(p,t,f)
    def table(self,p,cols,widths):
        f=ttk.Frame(p);f.pack(fill='both',expand=True);t=ttk.Treeview(f,columns=cols,show='headings',selectmode='browse');sb=ttk.Scrollbar(f,command=t.yview);t.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');t.pack(fill='both',expand=True)
        if self.spec.effect and len(cols)>3:
            h=ttk.Scrollbar(f,orient='horizontal',command=t.xview);t.configure(xscrollcommand=h.set);h.pack(side='bottom',fill='x');t.pack_forget();t.pack(fill='both',expand=True)
        for k,w in zip(cols,widths):t.heading(k,text=k);t.column(k,width=w,minwidth=50,stretch=k=='Record')
        return t
    def schedule(self,*_):
        if self.pending:self.after_cancel(self.pending)
        self.pending=self.after(200,self.refresh)
    def refresh(self):
        if self.pending:self.after_cancel(self.pending)
        self.pending=None;words=self.q.get().casefold().split();types=self.spec.types;opts=[]
        for n,(typ,name) in self.locals.items():
            if (not types or typ in types) and all(w in f'{name} {typ} project'.casefold() for w in words):opts.append((name,typ,'Project',f'project:{n:06X}'))
        opts.sort(key=lambda a:a[0].casefold());game=[]
        for r in self.studio.index.winners.values():
            if r.flags&0x20 or (types and r.typ not in types):continue
            token=f'{r.owner}:{r.object_id:06X}';name=r.name or r.edid or token
            if all(w in f'{name} {r.edid} {r.typ} {r.owner} {token}'.casefold() for w in words):game.append((name,r.typ,r.owner,token))
        game.sort(key=lambda a:a[0].casefold());total=len(opts)+len(game);self.options=(opts+game)[:250];self.available.delete(*self.available.get_children())
        for i,opt in enumerate(self.options):self.available.insert('','end',iid=str(i),values=opt[:3])
        self.count.set(f'{total:,} matches • first 250 shown • project records first')
    def describe(self,token):
        try:
            ident=resolve(self.studio.index,self.row.source,self.spec,token,self.locals)
            if ident[0]=='@project':typ,name=self.locals[ident[1]];return name+' [Project]',typ
            r=self.studio.index.winners[ident];return r.name or r.edid or token,r.typ
        except ValueError:return 'Unresolved: '+token,'?'
    def draw(self,select=None):
        self.contents.delete(*self.contents.get_children())
        for i,a in enumerate(self.rows):
            vals=a[1:] if not self.spec.effect else [*a[1:4],('Self','Touch','Target')[a[4]],ACTOR_VALUES.get(a[5],str(a[5])),len(a[6]) if len(a)==7 else 0]
            if self.spec.env_mode and self.env_options:vals=[self.env_options[a[1]]]
            if self.spec.actor_mode=='relation':vals=[a[1],('Neutral','Enemy','Ally','Friend')[a[2]]]
            self.contents.insert('','end',iid=str(i),values=(*self.describe(a[0]),*vals))
        if select is not None and 0<=select<len(self.rows):self.contents.selection_set(str(select));self.contents.see(str(select))
        self.status.set(f'{len(self.rows)} entries')
    def idx(self):
        sel=self.contents.selection();return int(sel[0]) if sel else None
    def selected(self,*_):
        i=self.idx()
        if i is not None and self.spec.effect:
            for v,n in zip(self.effect_vars,self.rows[i][1:6]):v.set(str(n))
        if i is not None and self.spec.perk:self.qty.set(str(self.rows[i][1]));self.level.set(str(self.rows[i][2]))
        if i is not None and self.spec.actor_mode:
            self.qty.set(str(self.rows[i][1]))
            if self.spec.actor_mode=='relation':self.reaction.set(('Neutral','Enemy','Ally','Friend')[self.rows[i][2]])
        if i is not None and self.spec.env_mode:
            if self.env_options:self.env_choice.set(self.env_options[self.rows[i][1]])
            else:self.qty.set(str(self.rows[i][1]))
        if i is not None and self.spec.counted:self.qty.set(str(self.rows[i][1]))
        if i is not None and self.spec.leveled:self.level.set(str(self.rows[i][2]))
    def quantity(self):
        n=int(self.qty.get());
        if not 1<=n<=self.spec.max_quantity:raise ValueError('Enter a positive quantity.')
        return n
    def entry_level(self):
        n=int(self.level.get())
        if not 1<=n<=32767:raise ValueError('Level must be between 1 and 32767.')
        return n
    def picked(self):
        sel=self.available.selection()
        if not sel:raise ValueError('Select an available record first.')
        token=self.options[int(sel[0])][3]
        if self.spec.env_mode:return self.env_entry(token)
        if self.spec.effect:return self.effect_entry(token)
        if self.spec.perk:return self.perk_entry(token)
        if self.spec.actor_mode:return self.actor_entry(token)
        return [token]+([self.quantity()] if self.spec.counted else [])+([self.entry_level()] if self.spec.leveled else [])
    def env_entry(self,token):
        row=[token,self.env_options.index(self.env_choice.get()) if self.env_options else int(self.qty.get())];parse(self.spec,dumps([row]));return row
    def actor_entry(self,token):
        row=[token,int(self.qty.get())]+([('Neutral','Enemy','Ally','Friend').index(self.reaction.get())] if self.spec.actor_mode=='relation' else [])
        parse(self.spec,dumps([row]));return row
    def perk_entry(self,token):
        row=[token,int(self.qty.get()),int(self.level.get())];parse(self.spec,dumps([row]));return row
    def effect_entry(self,token):
        row=[token]+[int(v.get()) for v in self.effect_vars];parse(self.spec,dumps([row]));return row
    def add(self):
        try:self.rows.append(self.picked());self.draw(len(self.rows)-1)
        except ValueError as e:self.status.set(str(e))
    def replace(self):
        i=self.idx()
        if i is None:return
        try:
            entry=self.picked()
            if self.spec.effect and len(self.rows[i])==7:entry.append(self.rows[i][6])
            self.rows[i]=entry;self.draw(i)
        except ValueError as e:self.status.set(str(e))
    def remove(self):
        i=self.idx()
        if i is not None:self.rows.pop(i);self.draw(min(i,len(self.rows)-1))
    def move(self,d):
        i=self.idx()
        if i is not None and 0<=i+d<len(self.rows):self.rows[i],self.rows[i+d]=self.rows[i+d],self.rows[i];self.draw(i+d)
    def set_quantity(self):
        i=self.idx()
        if i is not None:
            try:
                if self.spec.env_mode:self.rows[i]=self.env_entry(self.rows[i][0]);self.draw(i);return
                if self.spec.actor_mode:self.rows[i]=self.actor_entry(self.rows[i][0]);self.draw(i);return
                if self.spec.perk:self.rows[i]=self.perk_entry(self.rows[i][0]);self.draw(i);return
                if self.spec.effect:
                    entry=self.effect_entry(self.rows[i][0]);self.rows[i]=entry+self.rows[i][6:];self.draw(i);return
                values=[self.quantity()]+([self.entry_level()] if self.spec.leveled else []);self.rows[i][1:]=values;self.draw(i)
            except ValueError as e:self.status.set(str(e))
    def edit_conditions(self):
        i=self.idx()
        if i is None:self.status.set('Select an effect first.');return
        from ftt.records.record_condition_ui import ConditionEditor
        def apply(rows):
            self.rows[i]=self.rows[i][:6]+([rows] if rows else []);self.draw(i)
        d=ConditionEditor(self,self.studio,self.row,self.rows[i][6] if len(self.rows[i])==7 else [],apply,'Effect conditions')
    def commit(self):
        try:
            value=dumps(self.rows);parse(self.spec,value)
            for a in self.rows:
                resolve(self.studio.index,self.row.source,self.spec,a[0],self.locals)
                if self.spec.effect and len(a)==7:
                    from ftt.records.record_conditions import resolve_rows
                    resolve_rows(self.studio.index,self.row.source,a[6],self.locals)
            self.apply(value);self.destroy()
        except ValueError as e:self.status.set(str(e))
    def destroy(self):
        if self.pending:self.after_cancel(self.pending);self.pending=None
        super().destroy()
