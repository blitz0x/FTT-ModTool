"""Visual service configuration; independent of merchant and companion roles."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from ftt.actors.npc_services import KINDS,defaults
from ftt.actors.npc_stats import SKILLS
from ftt.narrative.voice_capture_ui import role_controls

class ServicesPanel(ttk.Frame):
    def __init__(self,parent,d,dialog=None):
        super().__init__(parent,padding=10);self.entries={};self.enabled={};self.dialog=dialog;self.recordings={k:deepcopy(v) for k,v in d.get('role_voice',{}).items() if k.startswith('service:')};self.custom_rows=[];self.voice_controls={}
        ttk.Label(self,text='NPC services',style='Title.TLabel').pack(anchor='w')
        ttk.Label(self,text='Enable any services this NPC offers. Configure its dialogue and place the actor before publishing. Services can coexist with merchant or companion roles.',wraplength=680,style='Hint.TLabel').pack(fill='x',pady=(4,8))
        tabs=ttk.Notebook(self);tabs.pack(fill='both',expand=True)
        for kind,label in zip(KINDS,('Repair','Barber','Plastic surgeon','Skill trainer')):
            f=ttk.Frame(tabs,padding=12);tabs.add(f,text=label);f.columnconfigure(1,weight=1)
            old=d.get('services',{}).get('entries',{}).get(kind);v=old or defaults(kind)
            self.enabled[kind]=tk.BooleanVar(self,value=old is not None);self.entries[kind]={k:tk.StringVar(self,value=str(v[k])) for k in defaults(kind)}
            ttk.Checkbutton(f,text='Enable '+label.lower()+' service',variable=self.enabled[kind]).grid(row=0,column=0,columnspan=2,sticky='w',pady=(0,8))
            for i,k in enumerate(('prompt','response'),1):
                ttk.Label(f,text={'prompt':'Player prompt','response':'NPC response'}[k]).grid(row=i,column=0,sticky='w',pady=4);ttk.Entry(f,textvariable=self.entries[kind][k]).grid(row=i,column=1,sticky='ew',padx=6,pady=4)
            if dialog:
                bar=ttk.Frame(f);bar.grid(row=2,column=2,padx=4,sticky='w');var=self.entries[kind]['response'];controls=role_controls(bar,self.recordings,'service:'+kind,var.get,compact=True);controls.pack(side='left');self.voice_controls[kind]=controls;var.trace_add('write',lambda *_,c=controls:c.refresh());ttk.Button(bar,text='Voice…',command=lambda k=kind:self.voice(k),style='Compact.TButton',width=0).pack(side='left')
            if kind=='training':
                ttk.Label(f,text='Skill').grid(row=3,column=0,sticky='w',pady=4);ttk.Combobox(f,values=SKILLS,state='readonly',textvariable=self.entries[kind]['skill']).grid(row=3,column=1,sticky='ew',padx=6)
                for i,(k,label,lo,hi) in enumerate((('gain','Points per lesson',1,10),('limit','Maximum permanent skill',1,100),('price','Caps per lesson',0,1000000)),4):
                    ttk.Label(f,text=label).grid(row=i,column=0,sticky='w',pady=4);ttk.Spinbox(f,from_=lo,to=hi,textvariable=self.entries[kind][k],width=12).grid(row=i,column=1,sticky='w',padx=6)
                note='Lessons use dialogue, not the unused native training menu. The price and skill gain appear in the player prompt. Lessons stop when the player cannot afford them or the next lesson would exceed the permanent skill limit. Payment is removed from player inventory. No per-level lesson limit.'
            elif kind=='repair':note='Opens the native repair menu. The engine determines prices and repair ability; configure Repair under Attributes & skills. This adds the repair service flag without changing merchant stock. Original-game exterior repair NPCs are not supported yet.'
            else:note='Opens the native player appearance menu. This is a free service; no payment is taken.'
            ttk.Label(f,text=note+' Runtime testing required.',wraplength=640,justify='left',style='Hint.TLabel').grid(row=8,column=0,columnspan=2,sticky='ew',pady=12)
        if dialog:
            f=ttk.Frame(tabs,padding=10);tabs.add(f,text='Custom dialogue / services')
            ttk.Label(f,text='Add a conversation option for this NPC, with an optional recording. Assign supported quest and inventory actions here, or expand the conversation in Dialogue graph after saving.',wraplength=600,style='Hint.TLabel').pack(fill='x')
            self.custom_prompt=tk.StringVar(self);self.custom_response=tk.StringVar(self);self.custom_audio={}
            for label,var in (('Player says',self.custom_prompt),('NPC responds',self.custom_response)):
                ttk.Label(f,text=label).pack(anchor='w',pady=(8,0));ttk.Entry(f,textvariable=var).pack(fill='x')
            self.custom_controls=role_controls(f,self.custom_audio,'custom',self.custom_response.get);self.custom_controls.pack(fill='x',pady=(6,0));self.voice_controls['custom']=self.custom_controls;self.custom_response.trace_add('write',lambda *_:self.custom_controls.refresh())
            bar=ttk.Frame(f);bar.pack(fill='x',pady=5);ttk.Button(bar,text='Import / manage voice…',command=self.custom_voice).pack(side='left');ttk.Button(bar,text='Add dialogue option',command=self.add_custom).pack(side='left',padx=6);ttk.Button(bar,text='Remove selected',command=self.remove_custom).pack(side='left');ttk.Button(bar,text='Actions…',command=self.custom_actions).pack(side='left',padx=5);ttk.Button(bar,text='Clear draft',command=self.clear_draft).pack(side='right')
            self.custom_list=tk.Listbox(f,height=5,exportselection=False);self.custom_list.pack(fill='both',expand=True)
    def voice(self,kind):
        if any(c.recorder is not None for c in self.voice_controls.values()):return
        from ftt.actors.npc_role_voice import edit
        return edit(self.dialog,self.recordings,'service:'+kind,self.entries[kind]['response'].get().strip(),changed=self.voice_controls[kind].refresh)
    def custom_voice(self):
        if any(c.recorder is not None for c in self.voice_controls.values()):return
        from ftt.actors.npc_role_voice import edit
        return edit(self.dialog,self.custom_audio,'custom',self.custom_response.get().strip(),changed=self.custom_controls.refresh)
    def clear_draft(self):
        self.custom_controls.cancel();self.custom_audio.clear();self.custom_prompt.set('');self.custom_response.set('');self.custom_controls.refresh()
    def finish_custom(self):
        if any(c.recorder is not None for c in self.voice_controls.values()):raise ValueError('Click Stop to finish your recording first.')
        if self.custom_prompt.get().strip() or self.custom_response.get().strip() or self.custom_audio:
            if not self.custom_prompt.get().strip() or not self.custom_response.get().strip():raise ValueError('Finish both sides of the conversation, or click Clear draft to skip it.')
            self.add_custom()
    def add_custom(self):
        from dark_dialogs import messagebox
        if self.custom_controls.recorder is not None:messagebox.showerror('Recording in progress','Stop recording before adding this conversation.',parent=self.dialog);return
        prompt,response=self.custom_prompt.get().strip(),self.custom_response.get().strip()
        if not prompt or not response:messagebox.showerror('Custom dialogue','Enter both the player prompt and NPC response.',parent=self.dialog);return
        row=dict(name=prompt,response=response)
        if 'custom' in self.custom_audio:row['voice_audio']=deepcopy(self.custom_audio['custom'])
        self.custom_rows.append(row);self.custom_list.insert('end',prompt+(' · voice recorded' if 'voice_audio' in row else ''));self.clear_draft()
    def custom_actions(self):
        if not self.custom_list.curselection():return
        from ftt.narrative.quest_actions_ui import ActionEditor
        i=self.custom_list.curselection()[0];row=self.custom_rows[i]
        def apply(actions):
            row['actions']=actions;self.custom_list.delete(i);self.custom_list.insert(i,row['name']+f' · {len(actions)} actions');self.custom_list.selection_set(i)
        return ActionEditor(self.dialog,self.dialog.s,None,row,apply,master=self.dialog.app.game_master,world=self.dialog.world,app=self.dialog.app)
    def remove_custom(self):
        if self.custom_list.curselection():i=self.custom_list.curselection()[0];self.custom_rows.pop(i);self.custom_list.delete(i)
    def commit_custom(self,s,key,name):
        if not self.custom_rows:return
        from narrative import allocate
        q=allocate(s);quest=dict(name=name+' — Custom dialogue',edid='FTT_CustomDialogue_'+q,priority=30,start=True,stages=[],objectives=[],topics={})
        for row in self.custom_rows:
            t=allocate(s);d=dict(row,edid='FTT_CustomTopic_'+t,speaker=key,stage=None,goodbye=False,once=False)
            if 'voice_audio' in d:
                d['voice_audio']=deepcopy(d['voice_audio']);d['voice_audio']['speaker']=key
            quest['topics'][t]=d
        s['quests'][q]=quest
    def value(self):
        out={}
        for kind,vs in self.entries.items():
            if not self.enabled[kind].get():continue
            v={k:x.get().strip() for k,x in vs.items()}
            if kind=='training':
                for k in ('gain','limit','price'):
                    try:v[k]=int(v[k])
                    except ValueError:raise ValueError('Training '+k+' must be an integer')
            out[kind]=v
        return out
