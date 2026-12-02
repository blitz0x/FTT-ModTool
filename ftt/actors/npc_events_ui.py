"""Visual event-to-action binding for project NPCs."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from window_policy import EditorWindow
from design_ui import PANEL,FG
from narrative import state
from ftt.actors.npc_events import EVENTS,LABELS,update,compile_script
from ftt.narrative.quest_actions_ui import ActionEditor
from ftt.narrative.quest_actions import compile_topic

class EventEditor(EditorWindow):
    def __init__(self,owner,key,object_mode=False):
        super().__init__(owner);self.owner=owner;self.key=key;self.world=owner.app.world;self.baseline=deepcopy(state(self.world));self.s=deepcopy(self.baseline)
        self.object_mode=object_mode
        if object_mode:
            from object_events import EVENTS as ev,LABELS as labels,objects,label
            self.event_types=ev;self.labels=labels;title='Object events • '+label(objects(self.world)[key])
        else:self.event_types=EVENTS;self.labels=LABELS;title='NPC events • '+self.s['npcs'][key]['name']
        self.title(title);self.geometry('760x540');self.minsize(620,430);self.protocol('WM_DELETE_WINDOW',self.close)
        f=ttk.Frame(self,padding=14);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Choose an event and edit its connected action graph. These are attached native event blocks, not polled background scripts.',style='Hint.TLabel',wraplength=690).pack(anchor='w',pady=(0,8))
        self.tree=ttk.Treeview(f,columns=('event','actions'),show='headings',selectmode='browse',height=6)
        for k,t,w in [('event','Event',340),('actions','Actions',100)]:self.tree.heading(k,text=t);self.tree.column(k,width=w)
        self.tree.pack(fill='x');self.tree.bind('<<TreeviewSelect>>',self.refresh_preview);self.tree.bind('<Double-Button-1>',lambda e:self.edit_graph())
        row=ttk.Frame(f);row.pack(fill='x',pady=6);ttk.Button(row,text='Edit node graph…',command=self.edit_graph,style='Accent.TButton').pack(side='left');ttk.Button(row,text='Edit action list…',command=self.edit).pack(side='left',padx=6);ttk.Button(row,text='Clear event',command=self.clear).pack(side='left',padx=6)
        ttk.Label(f,text=('Activation replaces default behavior and runs on every activation of any placed instance. Only script-free custom activators are eligible.' if object_mode else 'Repeated events can run many times. Use a quest stage guard for one-time rewards. Death means any cause, not necessarily a player kill.'),style='Hint.TLabel',wraplength=690).pack(anchor='w',pady=6)
        self.preview=tk.Text(f,height=7,wrap='none',bg=PANEL,fg=FG,insertbackground=FG);self.preview.pack(fill='both',expand=True);self.preview.configure(state='disabled')
        self.status=tk.StringVar(self);ttk.Label(f,textvariable=self.status,style='Hint.TLabel',wraplength=690).pack(fill='x',pady=4)
        row=ttk.Frame(f);row.pack(fill='x');ttk.Button(row,text='Cancel',command=self.close).pack(side='right');ttk.Button(row,text='Save to project',command=self.save,style='Accent.TButton').pack(side='right',padx=6)
        self.refresh();self.tree.selection_set('OnActivate' if object_mode else 'OnDeath');self.refresh_preview();self.grab_set()
    def refresh(self):
        old=self.tree.selection();self.tree.delete(*self.tree.get_children());events=self.events()
        for k in self.event_types:self.tree.insert('','end',iid=k,values=(self.labels[k],len(events.get(k,[]))))
        if old:self.tree.selection_set(old[0])
        self.refresh_preview()
    def refresh_preview(self,event=None):
        sel=self.tree.selection();rows=self.events().get(sel[0],[]) if sel else []
        text=compile_topic({'actions':rows},self.s,attached=True)[0];self.preview.configure(state='normal');self.preview.delete('1.0','end');self.preview.insert('1.0',text);self.preview.configure(state='disabled')
    def edit(self):
        sel=self.tree.selection()
        if not sel:return
        event=sel[0];rows=self.events().get(event,[])
        return ActionEditor(self,self.s,next(iter(self.s['quests']),None),{'name':self.labels[event],'actions':rows},lambda rows:self.apply(event,rows),context=self.labels[event]+' — run actions in order.',master=self.owner.app.game_master,attached=True,world=self.owner.app.world,app=self.owner.app)
    def events(self):
        return (self.s.get('object_events',{}).get(self.key,{}) if self.object_mode else self.s['npcs'][self.key]).get('events',{})
    def edit_graph(self):
        sel=self.tree.selection()
        if not sel:return
        from ftt.gameplay.attachment_graph_ui import AttachmentGraphWindow
        win=getattr(self,'graph_window',None)
        if win is not None and win.winfo_exists():win.lift();return win
        self.graph_window=AttachmentGraphWindow(self,sel[0]);return self.graph_window
    def apply_candidate(self,event,rows,candidate):
        if self.object_mode:
            from object_events import update as update_object
            update_object(candidate,self.key,event,rows)
        else:update(candidate,self.key,event,rows)
        self.s=candidate;self.refresh()
    def apply(self,event,rows):self.apply_candidate(event,rows,deepcopy(self.s))
    def dirty(self):
        win=getattr(self,'graph_window',None)
        return self.s!=self.baseline or bool(win is not None and win.winfo_exists() and win.dirty())
    def close(self):
        win=getattr(self,'graph_window',None)
        if win is not None and win.winfo_exists():
            win.close()
            if win.winfo_exists():return
        if self.s!=self.baseline and not messagebox.askyesno('Discard events?','Discard unsaved event changes?',parent=self):return
        self.destroy()
    def clear(self):
        sel=self.tree.selection()
        if sel:self.apply(sel[0],[])
    def save(self):
        try:
            if self.world is not self.owner.app.world or self.baseline!=state(self.world):raise ValueError('Project changed. Reopen the event editor.')
            self.owner.commit(self.s,'Save object events' if self.object_mode else 'Save NPC events',self.world);self.destroy()
        except ValueError as exc:self.status.set(str(exc))
