"""Visual editor for stage progression, with transactional native-record edits."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from window_policy import EditorWindow
from design_ui import BG,FG,PANEL,ScrollPanel
from narrative import state,story_quests
from ftt.narrative.quest_stage_graph import nodes,edges,positions,warnings,put_stage,add_transition,validated,remove_stage
from ftt.narrative.quest_visuals import stage_card,stage_label,transition_label,COLORS


class StageGraph(EditorWindow):
    W,H=228,106
    def __init__(self,owner,key,step=None):
        super().__init__(owner);self.owner=owner;self.world=owner.app.world;self.key=key;self.baseline=deepcopy(state(self.world));self.s=deepcopy(self.baseline)
        self.title('Quest flow • '+self.q['name']);self.geometry('1180x720');self.minsize(850,550);self.configure(bg=BG)
        self.selected=0;self.zoom=1.;self.pos=positions(self.s,key);self.drag=None;self.connect=None
        top=ttk.Frame(self,padding=10);top.pack(fill='x');ttk.Label(top,text=self.q['name'],style='Title.TLabel').pack(anchor='w');ttk.Label(top,text='See what the player does and what moves the quest forward. Blue arrows = conversations; gold = other detected logic.',style='Hint.TLabel',wraplength=800).pack(anchor='w')
        tools=ttk.Frame(self,padding=(10,0,10,6));tools.pack(fill='x')
        for name,fn in [('+ Add step',self.new_stage),('Connect steps…',self.start_link),('Auto layout',self.layout),('Fit graph',self.fit),('−',lambda:self.scale(0.8)),('+',lambda:self.scale(1.25))]:ttk.Button(tools,text=name,command=fn).pack(side='left',padx=(0,5))
        ttk.Button(tools,text='Check quest paths…',command=self.review).pack(side='right')
        foot=ttk.Frame(self,padding=10);foot.pack(side='bottom',fill='x');ttk.Button(foot,text='Cancel',command=self.close).pack(side='right');ttk.Button(foot,text='Save to project',style='Accent.TButton',command=self.save).pack(side='right',padx=6);self.status=tk.StringVar(self);ttk.Label(foot,textvariable=self.status,style='Hint.TLabel',wraplength=640).pack(side='left',fill='x',expand=True)
        pan=ttk.Panedwindow(self,orient='horizontal');pan.pack(fill='both',expand=True,padx=10);area=ttk.Frame(pan);self.inspector=ScrollPanel(pan,width=290,padding=8);side=self.inspector.content;pan.add(area,weight=4);pan.add(self.inspector,weight=1)
        ttk.Label(area,text='Select or drag a card • Middle-drag to pan • Ctrl+wheel to zoom',style='Hint.TLabel').pack(anchor='w',pady=(0,5))
        frame=ttk.Frame(area);frame.pack(fill='both',expand=True);frame.rowconfigure(0,weight=1);frame.columnconfigure(0,weight=1)
        self.canvas=tk.Canvas(frame,bg='#10151c',highlightthickness=0);self.canvas.grid(row=0,column=0,sticky='nsew')
        for orient,cmd,rc in [('horizontal',self.canvas.xview,(1,0)),('vertical',self.canvas.yview,(0,1))]:
            bar=ttk.Scrollbar(frame,orient=orient,command=cmd);bar.grid(row=rc[0],column=rc[1],sticky='ew' if orient=='horizontal' else 'ns');self.canvas.configure(**{('x' if orient=='horizontal' else 'y')+'scrollcommand':bar.set})
        c=self.canvas;c.bind('<Button-1>',self.press);c.bind('<B1-Motion>',self.motion);c.bind('<ButtonRelease-1>',lambda e:setattr(self,'drag',None));c.bind('<Button-2>',lambda e:c.scan_mark(e.x,e.y));c.bind('<B2-Motion>',lambda e:c.scan_dragto(e.x,e.y,gain=1));c.bind('<Control-MouseWheel>',lambda e:self.scale(1.2 if e.delta>0 else 1/1.2));c.bind('<Control-Button-4>',lambda e:self.scale(1.2));c.bind('<Control-Button-5>',lambda e:self.scale(1/1.2))
        ttk.Label(side,text='Selected quest step',style='Section.TLabel').pack(anchor='w');self.stage_label=tk.StringVar(self);ttk.Label(side,textvariable=self.stage_label,style='Hint.TLabel',wraplength=240).pack(anchor='w',pady=4)
        self.jump_var=tk.StringVar(self);self.jump=ttk.Combobox(side,textvariable=self.jump_var,state='readonly',width=30);self.jump.pack(fill='x');self.jump.bind('<<ComboboxSelected>>',self.jump_to)
        self._loaded=None
        self.journal=tk.StringVar(self);self.outcome=tk.StringVar(self);self.objective=tk.StringVar(self);self.step_fields=[]
        for title,var in [('Quest journal text',self.journal),('What happens at this step?',self.outcome),('Pip-Boy task (same ID; blank keeps existing)',self.objective)]:
            ttk.Label(side,text=title,wraplength=225).pack(anchor='w',pady=(6,2));w=ttk.Combobox(side,textvariable=var,values=('Normal','Complete','Fail'),state='readonly',width=28) if var is self.outcome else ttk.Entry(side,textvariable=var,width=32);w.pack(fill='x');self.step_fields.append(w)
        self.apply_btn=ttk.Button(side,text='Apply step edits',command=self.apply);self.apply_btn.pack(fill='x',pady=6)
        self.action_btn=ttk.Button(side,text='When this step begins…',command=self.stage_actions);self.action_btn.pack(fill='x');self.remove_btn=ttk.Button(side,text='Remove unused step…',command=self.delete_stage);self.remove_btn.pack(fill='x',pady=(4,0))
        ttk.Label(side,text='How the player moves on',style='Section.TLabel').pack(anchor='w',pady=(12,4));self.out=tk.Listbox(side,height=6,width=30,bg=PANEL,fg=FG,selectbackground='#39566e',exportselection=False);self.out.pack(fill='both',expand=True);self.out.bind('<<ListboxSelect>>',lambda e:self.edge_state());self.out.bind('<Double-Button-1>',lambda e:self.follow_connection())
        self.connection_detail=tk.StringVar(self);ttk.Label(side,textvariable=self.connection_detail,style='Hint.TLabel',wraplength=225,justify='left').pack(fill='x',pady=(3,0))
        self.follow_btn=ttk.Button(side,text='Go to next step',command=self.follow_connection);self.follow_btn.pack(fill='x',pady=(3,0))
        self.edge_btn=ttk.Button(side,text='Edit conversation actions…',command=self.transition_actions);self.edge_btn.pack(fill='x',pady=4)
        ttk.Label(side,text='Changes to a step are kept when switching cards. Save to project commits the draft. Check quest paths for connections that cannot be located.',style='Hint.TLabel',wraplength=255).pack(fill='x',pady=4)
        self.inspector.bind_children();self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Escape>',self.escape);self.select(step if step in nodes(self.q) else 0);self.grab_set();self.update_idletasks();self.fit()
        if self.zoom<0.65:self.zoom=0.65;self.draw()
        if step is not None:self.focus_step()
    @property
    def q(self):return self.s['quests'][self.key]
    def values(self):return self.journal.get(),self.outcome.get(),self.objective.get()
    def dirty(self):return self.selected!=0 and self._loaded is not None and self.values()!=self._loaded
    def flush(self):
        if not self.dirty():return True
        try:
            self.s=put_stage(self.world,self.s,self.key,self.selected,self.journal.get(),('Normal','Complete','Fail').index(self.outcome.get()),self.objective.get())
            self.objective.set(next((o['text'] for o in self.q['objectives'] if o['index']==self.selected),''));self._loaded=self.values();return True
        except ValueError as e:self.status.set(str(e));return False
    def select(self,i,flush=True):
        if flush and not self.flush():return False
        self.selected=i;r=nodes(self.q)[i];card=stage_card(self.q,i);self.stage_label.set(f'{card.kind} • Stage {i}');self.journal.set(r['text']);self.outcome.set(('Normal','Complete','Fail')[r['flag']]);self.objective.set(next((o['text'] for o in self.q['objectives'] if o['index']==i),''));self._loaded=self.values()
        for widget in self.step_fields:widget.configure(state=('readonly' if isinstance(widget,ttk.Combobox) else 'normal') if i else 'disabled')
        self.jump_ids=sorted(nodes(self.q));self.jump.configure(values=[stage_label(self.q,k) for k in self.jump_ids]);self.jump.current(self.jump_ids.index(i))
        for b in (self.apply_btn,self.action_btn,self.remove_btn):b.state(['!disabled'] if i else ['disabled'])
        self.outgoing=[e for e in edges(self.s,self.key) if e.source==i];self.out.delete(0,'end')
        for e in self.outgoing:self.out.insert('end',f'{e.target}: {transition_label(self.s,self.key,e)}')
        self.edge_state();self.draw();self.status.set(f'{len(nodes(self.q))-1} quest steps • {len(edges(self.s,self.key))} detected connections');return True
    def jump_to(self,event=None):
        index=self.jump.current()
        if index<0:return
        if not self.select(self.jump_ids[index]):self.jump.current(self.jump_ids.index(self.selected));return
        self.focus_step()
    def focus_step(self):
        x,y=self.pos[self.selected];bounds=self.canvas.bbox('all');self.canvas.xview_moveto(max(0,(x*self.zoom-20)/max(1,bounds[2]+40)));self.canvas.yview_moveto(max(0,(y*self.zoom-20)/max(1,bounds[3]+40)))
    def edge_state(self):
        sel=self.out.curselection();e=self.outgoing[sel[0]] if sel else None
        self.edge_btn.state(['!disabled'] if e and e.kind=='Dialogue' else ['disabled'])
        self.follow_btn.state(['!disabled'] if e and e.target in nodes(self.q) else ['disabled'])
        self.connection_detail.set(transition_label(self.s,self.key,e)[:200] if e else 'Select a connection to see what triggers it.')
    def follow_connection(self):
        sel=self.out.curselection()
        if sel and self.outgoing[sel[0]].target in nodes(self.q) and self.select(self.outgoing[sel[0]].target):self.focus_step()
    def draw(self):
        c=self.canvas;c.delete('all');z=self.zoom;ns=nodes(self.q)
        for e in edges(self.s,self.key):
            if e.source not in self.pos or e.target not in self.pos:continue
            x,y=self.pos[e.source];a,b=self.pos[e.target];x+=self.W;y+=self.H/2;b+=self.H/2;mid=(x+a)/2
            color='#76b7ed' if e.kind=='Dialogue' else '#d8b477';c.create_line(x*z,y*z,mid*z,y*z,mid*z,b*z,a*z,b*z,fill=color,width=max(1,2*z),arrow='last',smooth=False)
        for i,(x,y) in self.pos.items():
            r=ns[i];card=stage_card(self.q,i);color=COLORS[card.kind];tag=f'node:{i}';tags=(tag,)
            c.create_rectangle(x*z,y*z,(x+self.W)*z,(y+self.H)*z,fill='#1c2631',outline='#f2f6fa' if i==self.selected else color,width=2,tags=tags)
            c.create_rectangle(x*z,y*z,(x+self.W)*z,(y+27)*z,fill=color,outline='',tags=tags)
            c.create_text((x+9)*z,(y+13)*z,anchor='w',text=f'{card.kind}  •  Stage {i}',font=('TkDefaultFont',max(7,int(10*z)),'bold'),fill='#10151c',tags=tags)
            t=card.title;t=t if len(t)<=100 else t[:97]+'…';c.create_text((x+9)*z,(y+36)*z,anchor='nw',text=t,width=(self.W-18)*z,font=('TkDefaultFont',max(6,int(10*z))),fill=FG,tags=tags)
        bounds=c.bbox('all') or (0,0,800,500);c.configure(scrollregion=(min(0,bounds[0]-25),min(0,bounds[1]-25),bounds[2]+40,bounds[3]+40))
    def layout(self):self.pos=positions(self.s,self.key);self.fit()
    def fit(self):
        self.update_idletasks();x=max(v[0] for v in self.pos.values())+self.W+50;y=max(v[1] for v in self.pos.values())+self.H+50;self.zoom=max(.25,min(1.,self.canvas.winfo_width()/x,self.canvas.winfo_height()/y));self.draw();self.canvas.xview_moveto(0);self.canvas.yview_moveto(0)
    def scale(self,f):self.zoom=max(.25,min(2.5,self.zoom*f));self.draw();return 'break'
    def press(self,event):
        c=self.canvas;items=c.find_overlapping(c.canvasx(event.x),c.canvasy(event.y),c.canvasx(event.x),c.canvasy(event.y));i=next((int(t.split(':')[1]) for item in reversed(items) for t in c.gettags(item) if t.startswith('node:')),None)
        if i is None:return
        if self.connect is not None:
            source=self.connect;self.connect=None;self.link_dialog(source,i);return
        if not self.select(i):return
        x,y=self.pos[i];self.drag=(i,c.canvasx(event.x)/self.zoom-x,c.canvasy(event.y)/self.zoom-y)
    def motion(self,event):
        if self.drag:
            i,dx,dy=self.drag;self.pos[i]=(max(5,self.canvas.canvasx(event.x)/self.zoom-dx),max(5,self.canvas.canvasy(event.y)/self.zoom-dy));self.draw()
    def apply(self):
        if not self.flush():return False
        self.select(self.selected,flush=False);self.status.set('Step saved in this draft.');return True
    def delete_stage(self):
        if not self.flush():return False
        try:draft=remove_stage(self.world,self.s,self.key,self.selected)
        except ValueError as e:self.status.set(str(e));return False
        if not messagebox.askyesno('Remove stage?',f'Remove unused stage {self.selected} from this draft?',parent=self):return False
        self.s=draft;self.pos=positions(self.s,self.key);self.select(0,flush=False);self.fit();return True
    def stage_actions(self):
        if not self.selected or not self.flush():return
        row=nodes(self.q)[self.selected];self.action_editor(row,{'name':f'Stage {self.selected}','actions':row.get('actions',[])})
    def transition_actions(self):
        if not self.flush():return
        sel=self.out.curselection()
        if not sel:return
        e=self.outgoing[sel[0]]
        if e.kind=='Dialogue':
            row=self.q['topics'][e.owner];self.action_editor(row,row)
    def action_editor(self,row,topic):
        from ftt.narrative.quest_actions_ui import ActionEditor
        def apply(actions):
            old=row.get('actions');row['actions']=actions
            try:validated(self.world,self.s)
            except ValueError:
                if old is None:row.pop('actions',None)
                else:row['actions']=old
                raise
            self.select(self.selected)
        return ActionEditor(self,self.s,self.key,topic,apply,master=self.owner.app.game_master,world=self.world,app=self.owner.app)
    def new_stage(self):
        if not self.flush():return
        win=EditorWindow(self);win.title('Add quest step');f=ttk.Frame(win,padding=14);f.pack(fill='both',expand=True);used=set(nodes(self.q));suggest=next((i for i in range(10,32768,10) if i not in used),1);idx=tk.StringVar(win,value=str(suggest));text=tk.StringVar(win);flag=tk.StringVar(win,value='Normal');obj=tk.StringVar(win);error=tk.StringVar(win)
        for label,var in [('Step number (advanced; keep the suggested value)',idx),('Quest journal text',text),('What happens at this step?',flag),('Task shown in Pip-Boy (optional)',obj)]:
            ttk.Label(f,text=label).pack(anchor='w',pady=(4,0));w=ttk.Combobox(f,textvariable=var,values=('Normal','Complete','Fail'),state='readonly') if var is flag else ttk.Entry(f,textvariable=var,width=52);w.pack(fill='x')
        ttk.Label(f,textvariable=error,style='Hint.TLabel',wraplength=370).pack(fill='x',pady=4)
        def submit():
            try:i=int(idx.get());self.s=put_stage(self.world,self.s,self.key,i,text.get(),('Normal','Complete','Fail').index(flag.get()),obj.get(),adding=True)
            except ValueError as e:error.set(str(e));return
            win.destroy();self.pos=positions(self.s,self.key);self.select(i);self.fit()
        self.child_buttons(win,f,submit,'Add step');win.fields={'index':idx,'text':text,'flag':flag,'objective':obj};win.submit_stage=submit;return win
    def child_buttons(self,win,f,fn,label):
        bar=ttk.Frame(f);bar.pack(fill='x',pady=6);ttk.Button(bar,text='Cancel',command=win.destroy).pack(side='right');ttk.Button(bar,text=label,style='Accent.TButton',command=fn).pack(side='right',padx=6);win.transient(self);win.bind('<Destroy>',lambda e:self.grab_set() if e.widget is win and self.winfo_exists() else None,add='+');win.grab_set()
    def start_link(self):
        if not self.flush():return
        if nodes(self.q)[self.selected]['flag']:self.status.set('Choose a step that does not already finish or fail the quest.');return
        if not self.s['npcs']:self.status.set('Add a character before connecting steps through conversation.');return
        self.connect=self.selected;self.status.set(f'Connecting from step {self.selected}: click the next step (higher number). Esc cancels.')
    def link_dialog(self,source,target):
        if target<=source or nodes(self.q)[source]['flag']:self.status.set('Choose a later step with a higher number. The starting step cannot end the quest.');return
        win=EditorWindow(self);win.title(f'Connect steps {source} → {target}');f=ttk.Frame(win,padding=14);f.pack(fill='both',expand=True);speakers={f"{d['name']} [{d['edid']}]":k for k,d in self.s['npcs'].items()};npc=tk.StringVar(win,value=next(iter(speakers),''));choice=tk.StringVar(win);response=tk.StringVar(win);complete=tk.BooleanVar(win,value=True);show=tk.BooleanVar(win,value=True);error=tk.StringVar(win)
        ttk.Label(f,text='The player moves to the next step by choosing this conversation option. No rewards are added automatically.',style='Hint.TLabel',wraplength=420).pack(fill='x')
        for label,var in [('Who does the player talk to?',npc),('What does the player say?',choice),('What does the character reply?',response)]:
            ttk.Label(f,text=label).pack(anchor='w',pady=(6,2));w=ttk.Combobox(f,textvariable=var,values=list(speakers),state='readonly') if var is npc else ttk.Entry(f,textvariable=var,width=58);w.pack(fill='x')
        ttk.Checkbutton(f,text='Mark the previous task complete (if it exists)',variable=complete).pack(anchor='w',pady=4);ttk.Checkbutton(f,text='Show the next task in the Pip-Boy (if it exists)',variable=show).pack(anchor='w');ttk.Label(f,textvariable=error,style='Hint.TLabel',wraplength=420).pack(fill='x',pady=4)
        def submit():
            try:self.s,_=add_transition(self.world,self.s,self.key,source,target,speakers.get(npc.get()),choice.get(),response.get(),complete.get(),show.get())
            except ValueError as e:error.set(str(e));return
            win.destroy();self.select(source);self.status.set('Dialogue transition added in draft. Review skipped objectives and rewards.')
        self.child_buttons(win,f,submit,'Connect steps');win.fields={'speaker':npc,'choice':choice,'response':response,'complete':complete,'show':show};win.submit_transition=submit;return win
    def review(self):
        if not self.flush():return
        win=EditorWindow(self);win.title('Quest path review');win.geometry('700x480');f=ttk.Frame(win,padding=12);f.pack(fill='both',expand=True);ttk.Label(f,text='Quest path check — playtesting is still required',style='Section.TLabel').pack(anchor='w');t=tk.Text(f,bg=PANEL,fg=FG,wrap='word');t.pack(fill='both',expand=True,pady=6);ws=warnings(self.s,self.key);t.insert('end','\n'.join(ws) if ws else 'No structural path warnings.');t.insert('end','\n\nDetected connections:\n');
        for e in edges(self.s,self.key):t.insert('end',f'{e.source if e.source is not None else "Unknown"} → {e.target} | {transition_label(self.s,self.key,e)}\n')
        t.configure(state='disabled');ttk.Button(f,text='Close',command=win.destroy).pack(anchor='e');return win
    def save(self):
        if not self.flush():return False
        try:
            if self.owner.app.world is not self.world or state(self.world)!=self.baseline:raise ValueError('Project changed; reopen this graph to avoid overwriting changes.')
            self.owner.commit(self.s,'Edit quest stage graph',self.world);self.destroy();return True
        except ValueError as e:self.status.set(str(e));return False
    def escape(self,event=None):
        if self.connect is not None:self.connect=None;self.status.set('Connection cancelled.')
        else:self.close()
        return 'break'
    def close(self):
        if (self.s==self.baseline and not self.dirty()) or messagebox.askyesno('Discard stage graph edits?','Discard unsaved changes?',parent=self):self.destroy()
