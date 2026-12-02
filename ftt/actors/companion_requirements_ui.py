"""Friendly recruitment requirement editor. Reuses the verified dialogue CTDA compiler."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from window_policy import EditorWindow
from design_ui import BG
from ftt.narrative.dialogue_conditions import choices, describe, validate, validate_row

PRESETS={'Minimum skill / SPECIAL':'Skill / SPECIAL','Minimum player level':'Player level','Possess an item':'Inventory item','Belong to a faction':'Faction membership','Complete a project quest':'Quest stage','Reach a quest stage':'Quest stage','Minimum fame':'Fame','Maximum infamy':'Infamy'}

def completion_choices(s):
    return {f"{q['name']} [{q['edid']}] — {row['index']}: {row['text']}":(key,row['index']) for key,q in s['quests'].items() for row in q['stages'] if row['flag']==1}

def preset_row(preset,ref,value,s):
    kind=PRESETS[preset];op='>='
    if preset=='Complete a project quest':ref,value=ref;op='='
    elif preset=='Reach a quest stage':op='>='
    elif kind=='Faction membership':op='=';value=1
    elif kind=='Infamy':op='<='
    row=dict(kind=kind,ref=ref,op=op,value=int(value));validate_row(row,s);return row

class RecruitmentEditor(EditorWindow):
    def __init__(self,owner,s,m,groups,on_apply):
        super().__init__(owner);self.owner=owner;self.s=s;self.m=m;self.groups=deepcopy(groups);self.on_apply=on_apply
        self.title('Companion recruitment requirements');self.geometry('810x560');self.minsize(640,450);self.configure(bg=BG)
        outer=ttk.Frame(self,padding=12);outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='What must the player do before this companion joins?',style='Title.TLabel').pack(anchor='w')
        ttk.Label(outer,text='All listed requirements must pass. Leave the list empty for immediate recruitment. Requirements are checked each time the player recruits; other companion commands are unaffected.',wraplength=740,justify='left').pack(anchor='w',pady=6)
        self.tree=ttk.Treeview(outer,show='tree',selectmode='browse',height=5);self.tree.pack(fill='both',expand=True)
        bar=ttk.Frame(outer);bar.pack(fill='x',pady=5)
        ttk.Button(bar,text='Remove selected',command=self.remove).pack(side='left');ttk.Button(bar,text='Clear all',command=self.clear).pack(side='left',padx=5);ttk.Button(bar,text='Advanced AND / OR…',command=self.advanced).pack(side='right')
        form=ttk.LabelFrame(outer,text='Add a requirement',padding=8);form.pack(fill='x');form.columnconfigure(1,weight=1)
        self.preset=tk.StringVar(self,value=next(iter(PRESETS)));self.ref=tk.StringVar(self);self.query=tk.StringVar(self);self.value=tk.StringVar(self,value='50')
        ttk.Label(form,text='Requirement').grid(row=0,column=0,sticky='w');c=ttk.Combobox(form,textvariable=self.preset,values=list(PRESETS),state='readonly');c.grid(row=0,column=1,sticky='ew');c.bind('<<ComboboxSelected>>',self.change)
        ttk.Label(form,text='Search').grid(row=1,column=0,sticky='w');ttk.Entry(form,textvariable=self.query).grid(row=1,column=1,sticky='ew',pady=3)
        ttk.Label(form,text='Select').grid(row=2,column=0,sticky='w');self.refbox=ttk.Combobox(form,textvariable=self.ref,state='readonly');self.refbox.grid(row=2,column=1,sticky='ew',pady=3)
        self.value_label=ttk.Label(form,text='Minimum value');self.value_label.grid(row=3,column=0,sticky='w');self.value_entry=ttk.Entry(form,textvariable=self.value);self.value_entry.grid(row=3,column=1,sticky='ew',pady=3)
        ttk.Button(form,text='+ Add requirement',command=self.add).grid(row=4,column=1,sticky='e',pady=4)
        self.hint=tk.StringVar(self);ttk.Label(outer,textvariable=self.hint,wraplength=740,style='Hint.TLabel').pack(anchor='w',pady=4)
        bottom=ttk.Frame(outer);bottom.pack(fill='x');ttk.Button(bottom,text='Cancel',command=self.close).pack(side='right');ttk.Button(bottom,text='Apply requirements',style='Accent.TButton',command=self.save).pack(side='right',padx=6)
        self.query.trace_add('write',lambda *_:self.filter());self.change();self.refresh();self.transient(owner);self.grab_set();self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Escape>',lambda e:self.close())
    def change(self,event=None):
        p=self.preset.get();kind=PRESETS[p];self.refs=completion_choices(self.s) if p=='Complete a project quest' else choices(kind,self.s,self.m);self.query.set('');self.ref.set('Speech' if kind=='Skill / SPECIAL' else next(iter(self.refs),''));self.filter()
        self.value.set('50' if kind=='Skill / SPECIAL' else '10' if kind=='Quest stage' else '1');fixed=p=='Complete a project quest' or kind=='Faction membership';self.value_entry.configure(state='disabled' if fixed else 'normal');self.value_label.configure(text='Selected automatically' if fixed else 'Maximum value' if kind=='Infamy' else 'Minimum value')
        self.hint.set('Select a completion stage from an existing project quest. Create the quest first if none are listed. This checks that exact stage.' if p=='Complete a project quest' else 'Quest stage checks the current numeric stage, not historical completion.' if kind=='Quest stage' else 'Items are checked, not consumed. Recruitment is hidden until requirements pass.')
    def filter(self):
        vals=[x for x in self.refs if self.query.get().casefold() in x.casefold()];self.refbox.configure(values=vals)
        if self.ref.get() not in vals:self.ref.set(vals[0] if vals else '')
    def refresh(self):
        self.tree.delete(*self.tree.get_children());
        for i,g in enumerate(self.groups):self.tree.insert('','end',iid=str(i),text=' OR '.join(describe(r,self.s,self.m) for r in g))
    def add(self):
        try:
            if self.ref.get() not in self.refs:raise ValueError('Choose a valid record or actor value.')
            row=preset_row(self.preset.get(),self.refs[self.ref.get()],self.value.get(),self.s);new=self.groups+[[row]];validate({'conditions':new},self.s);self.groups=new;self.refresh()
        except Exception as exc:messagebox.showerror('Recruitment requirement',str(exc),parent=self)
    def remove(self):
        if self.tree.selection():del self.groups[int(self.tree.selection()[0])];self.refresh()
    def clear(self):self.groups=[];self.refresh()
    def advanced(self):
        from ftt.narrative.dialogue_conditions_ui import ConditionEditor
        def apply(groups):self.groups=deepcopy(groups);self.refresh()
        return ConditionEditor(self,{'name':'Companion recruitment','conditions':self.groups},self.s,self.m,apply,recruitment=True)
    def save(self):
        try:validate({'conditions':self.groups},self.s);self.on_apply(deepcopy(self.groups));self.close()
        except Exception as exc:messagebox.showerror('Recruitment requirements',str(exc),parent=self)
    def close(self):
        self.destroy()
        if self.owner.winfo_exists():self.owner.grab_set()
