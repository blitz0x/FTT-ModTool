"""Transactional visual authoring of the project's existing DIAL/INFO topics."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from design_ui import BG, FG, PANEL
from window_policy import EditorWindow
from narrative import state, allocate, story_quests
from ftt.narrative.dialogue_graph import links, entry, layout, warnings, remove_topic, next_stage
from ftt.narrative.quest_visuals import stage_label
from ftt.narrative.quest_stage_graph import nodes


class DialogueGraph(EditorWindow):
    W, H = 244, 116
    def __init__(self, owner, quest=None, topic=None):
        super().__init__(owner)
        self.owner=owner; self.world=owner.app.world
        self.baseline=deepcopy(state(self.world)); self.s=deepcopy(self.baseline)
        self.title('Quest conversations'); self.geometry('1260x790'); self.minsize(950,640); self.configure(bg=BG)
        self.quests={f"{v['name']} [{v['edid']}]":k for k,v in story_quests(self.s).items()}
        self.speakers={f"{v['name']} [{v['edid']}]":k for k,v in self.s['npcs'].items()}
        self.q=quest if quest in story_quests(self.s) else next(iter(story_quests(self.s)))
        self.zoom=1.0; self.current=None; self.drag=None; self.connect_from=None; self.nodes={}; self.loading=False
        top=ttk.Frame(self,padding=8); top.pack(fill='x')
        ttk.Label(top,text='Quest').pack(side='left')
        self.quest_var=tk.StringVar(value=self.label_for(self.quests,self.q)); cb=ttk.Combobox(top,textvariable=self.quest_var,values=list(self.quests),state='readonly',width=37); cb.pack(side='left',padx=6); cb.bind('<<ComboboxSelected>>',self.change_quest); cb.bind('<MouseWheel>',lambda e:'break')
        for title,fn in [('+ Starting choice',lambda:self.add_node(True)),('+ Follow-up choice',lambda:self.add_node(False)),('Connect choices',self.start_connect),('Auto layout',self.auto_layout)]:ttk.Button(top,text=title,command=fn).pack(side='left',padx=3)
        tools=ttk.Frame(self,padding=(8,0,8,6)); tools.pack(fill='x')
        self.branch_button=ttk.Button(tools,text='+ Create branch…',command=self.create_branch);self.branch_button.pack(side='left',padx=3)
        ttk.Button(tools,text='Quest outcome…',command=self.create_outcome).pack(side='left',padx=3)
        ttk.Button(tools,text='Preview conversation…',command=self.preview).pack(side='left',padx=3)
        for label,fn in [('−',lambda:self.zoom_by(1/1.2)),('+',lambda:self.zoom_by(1.2)),('Fit graph',self.fit_graph)]:ttk.Button(tools,text=label,command=fn).pack(side='right',padx=2)
        bottom=ttk.Frame(self,padding=8); bottom.pack(side='bottom',fill='x')
        ttk.Button(bottom,text='Cancel',command=self.close).pack(side='right'); ttk.Button(bottom,text='Save to project',style='Accent.TButton',command=self.save).pack(side='right',padx=6); ttk.Button(bottom,text='Check graph',command=self.check).pack(side='left')
        self.status=tk.StringVar(value=''); ttk.Label(bottom,textvariable=self.status,style='Hint.TLabel',wraplength=640).pack(side='left',padx=10)
        panes=ttk.Panedwindow(self,orient='horizontal'); panes.pack(fill='both',expand=True,padx=8,pady=(0,5))
        left=ttk.Frame(panes,padding=6); center=ttk.Frame(panes); right=ttk.Frame(panes,padding=8); panes.add(left,weight=1); panes.add(center,weight=5); panes.add(right,weight=2)
        ttk.Label(left,text='Find a conversation choice').pack(anchor='w'); self.search=tk.StringVar(); ttk.Entry(left,textvariable=self.search,width=23).pack(fill='x',pady=5)
        list_area=ttk.Frame(left); list_area.pack(fill='both',expand=True); self.list=ttk.Treeview(list_area,show='tree',selectmode='browse',height=10); self.list.column('#0',width=185,minwidth=100); sb=ttk.Scrollbar(list_area,orient='vertical',command=self.list.yview); sb.pack(side='right',fill='y'); self.list.configure(yscrollcommand=sb.set); self.list.pack(side='left',fill='both',expand=True); self.list.bind('<<TreeviewSelect>>',self.list_select); self.search.trace_add('write',lambda *_:self.refresh_list())
        ttk.Button(left,text='Delete choice',command=self.delete).pack(fill='x',pady=6)
        ttk.Label(center,text='Drag nodes to arrange • Connect choices, then click the next choice • Middle-drag to pan • Ctrl+wheel to zoom',style='Hint.TLabel',wraplength=600).pack(fill='x')
        area=ttk.Frame(center); area.pack(fill='both',expand=True); area.rowconfigure(0,weight=1); area.columnconfigure(0,weight=1)
        self.canvas=tk.Canvas(area,bg='#10151c',highlightthickness=0,width=600,height=500); self.canvas.grid(row=0,column=0,sticky='nsew')
        for orient,method,rc in [('horizontal',self.canvas.xview,(1,0)),('vertical',self.canvas.yview,(0,1))]:
            sb=ttk.Scrollbar(area,orient=orient,command=method); sb.grid(row=rc[0],column=rc[1],sticky='ew' if orient=='horizontal' else 'ns'); self.canvas.configure(**{('x' if orient=='horizontal' else 'y')+'scrollcommand':sb.set})
        self.canvas.bind('<Button-1>',self.press); self.canvas.bind('<B1-Motion>',self.motion); self.canvas.bind('<ButtonRelease-1>',lambda e:setattr(self,'drag',None)); self.canvas.bind('<Button-2>',lambda e:self.canvas.scan_mark(e.x,e.y)); self.canvas.bind('<B2-Motion>',lambda e:self.canvas.scan_dragto(e.x,e.y,gain=1)); self.canvas.bind('<MouseWheel>',lambda e:self.canvas.yview_scroll(-1 if e.delta>0 else 1,'units'))
        self.canvas.bind('<Control-MouseWheel>',lambda e:self.wheel_zoom(e))
        self.canvas.bind('<Control-Button-4>',lambda e:self.wheel_zoom(e,1));self.canvas.bind('<Control-Button-5>',lambda e:self.wheel_zoom(e,-1))
        self.edid=tk.StringVar(); self.name=tk.StringVar(); self.speaker=tk.StringVar(); self.stage=tk.StringVar(); self.root=tk.BooleanVar(); self.goodbye=tk.BooleanVar(); self.once=tk.BooleanVar()
        ttk.Label(right,text='Selected conversation choice').pack(anchor='w')
        for label,var in [('Editor ID',self.edid),('Player choice text',self.name),('Speaker',self.speaker),('When can the player say this?',self.stage)]:
            ttk.Label(right,text=label).pack(anchor='w',pady=(6,0))
            if var is self.speaker:
                cb=ttk.Combobox(right,textvariable=var,values=list(self.speakers),state='readonly',width=29); cb.bind('<MouseWheel>',lambda e:'break')
            elif var is self.stage:
                self.stage_display=tk.StringVar();self.stage_box=ttk.Combobox(right,textvariable=self.stage_display,state='readonly',width=29);self.stage_box.bind('<<ComboboxSelected>>',self.choose_stage);self.stage_box.bind('<MouseWheel>',lambda e:'break');cb=self.stage_box
            else:cb=ttk.Entry(right,textvariable=var,width=29)
            cb.pack(fill='x')
        ttk.Label(right,text='NPC response').pack(anchor='w',pady=(6,0)); self.response=tk.Text(right,height=6,width=30,wrap='word',bg=PANEL,fg=FG,insertbackground=FG,undo=True); self.response.pack(fill='both',expand=True)
        for label,var in [('Available at conversation start',self.root),('End conversation',self.goodbye),('Say once',self.once)]:ttk.Checkbutton(right,text=label,variable=var).pack(anchor='w')
        self.condition_button=ttk.Button(right,text='Conditions (0)',command=self.edit_conditions);self.condition_button.pack(fill='x',pady=3)
        self.action_button=ttk.Button(right,text="Quest actions (0)",command=self.edit_actions);self.action_button.pack(fill="x",pady=3)
        voice_bar=ttk.Frame(right);voice_bar.pack(fill='x',pady=3)
        self.voice_button=ttk.Button(voice_bar,text='Voice…',command=self.edit_voice);self.voice_button.pack(side='left',fill='x',expand=True)
        self.inverse_button=ttk.Button(right,text='Create opposite branch',command=self.opposite_branch);self.inverse_button.pack(fill='x',pady=3)
        ttk.Button(right,text='Apply choice edits',command=self.apply).pack(fill='x',pady=4)
        ttk.Label(right,text='Next choices (in order)').pack(anchor='w'); self.out=tk.Listbox(right,height=4,bg=PANEL,fg=FG,selectbackground='#39566e',exportselection=False); self.out.pack(fill='x')
        buttons=ttk.Frame(right); buttons.pack(fill='x',pady=4)
        for label,fn in [('↑',lambda:self.reorder(-1)),('↓',lambda:self.reorder(1)),('Unlink',self.unlink)]:ttk.Button(buttons,text=label,command=fn,width=7).pack(side='left',padx=2)
        self.protocol('WM_DELETE_WINDOW',self.close); self.bind('<Escape>',self.escape); self.ensure_positions(); self.select(topic if topic in self.topics else next(iter(self.topics),None),flush=False); self.grab_set(); self.after_idle(self.fit_graph)
    @property
    def topics(self):return self.s['quests'][self.q]['topics']
    @staticmethod
    def label_for(mapping,key):return next((a for a,b in mapping.items() if b==key),'')
    def ensure_positions(self):
        positions=layout(self.topics)
        for k,d in self.topics.items():d.setdefault('graph_pos',positions[k])
    def flush(self):
        if self.current is None:return True
        try:
            from records import valid_name,textbytes
            d=self.topics[self.current]; edid=valid_name(self.edid.get().strip()); name=self.name.get().strip(); response=self.response.get('1.0','end-1c').strip(); textbytes(name); textbytes(response)
            if not name or not response:raise ValueError('Enter player choice text and an NPC response.')
            stage=int(self.stage.get()) if self.stage.get().strip() else None
            if stage is not None and stage not in {0,*[r['index'] for r in self.s['quests'][self.q]['stages']]}:raise ValueError('Quest stage does not exist.')
            d.update(edid=edid,name=name,response=response,speaker=self.speakers[self.speaker.get()],stage=stage,top_level=self.root.get(),goodbye=self.goodbye.get(),once=self.once.get());return True
        except Exception as exc:messagebox.showerror('Topic edits',str(exc),parent=self);return False
    def select(self,k,flush=True):
        if flush and not self.flush():return False
        self.current=k; d=self.topics.get(k,{})
        for var,val in [(self.edid,d.get('edid','')),(self.name,d.get('name','')),(self.speaker,self.label_for(self.speakers,d.get('speaker'))),(self.stage,'' if d.get('stage') is None else str(d['stage'])),(self.root,entry(d)),(self.goodbye,d.get('goodbye',False)),(self.once,d.get('once',False))]:var.set(val)
        self.response.delete('1.0','end'); self.response.insert('1.0',d.get('response','')); self.refresh_stage_choices();self.refresh();return True
    def refresh_stage_choices(self):
        q=self.s['quests'][self.q];self.stage_ids=['',*[str(i) for i in sorted(nodes(q))]]
        self.stage_box.configure(values=['At any quest step',*[stage_label(q,int(i)) for i in self.stage_ids[1:]]])
        if self.stage.get() in self.stage_ids:self.stage_box.current(self.stage_ids.index(self.stage.get()))
        else:self.stage_display.set('Missing stage '+self.stage.get())
    def choose_stage(self,event=None):
        i=self.stage_box.current()
        if i>=0:self.stage.set(self.stage_ids[i])
    def edit_conditions(self):
        if not self.current or not self.flush():return
        from ftt.narrative.dialogue_conditions_ui import ConditionEditor
        k=self.current
        def apply(groups):
            self.topics[k]['conditions']=groups;self.refresh()
        ConditionEditor(self,self.topics[k],self.s,self.owner.app.game_master,apply)
    def edit_actions(self):
        if not self.current or not self.flush():return
        from ftt.narrative.quest_actions_ui import ActionEditor
        k=self.current
        def apply(rows):
            d=self.topics[k];d["actions"]=rows;d.pop("compiled_actions",None);self.refresh()
        ActionEditor(self,self.s,self.q,self.topics[k],apply,master=self.owner.app.game_master,world=self.world,app=self.owner.app)
    def edit_voice(self):
        if not self.current or not self.flush():return
        from ftt.narrative.dialogue_voice_ui import VoiceDialog
        VoiceDialog(self,self.topics[self.current],self.refresh)
    def opposite_branch(self):
        if not self.current or not self.flush():return
        from ftt.narrative.dialogue_conditions import INVERT
        old=self.current;source=self.topics[old];groups=source.get('conditions',[])
        if len(groups)!=1 or len(groups[0])!=1:return
        k=allocate(self.s);d=deepcopy(source);d['edid']='FTT_Topic_'+format(int(k),'06X');d['name']='Alternate dialogue option';d['response']='Alternate NPC response.';d['conditions'][0][0]['op']=INVERT[groups[0][0]['op']];d['choices']=[];d.pop('actions',None);d.pop('compiled_actions',None);d.pop('voice_audio',None);d['graph_pos']=[source['graph_pos'][0],source['graph_pos'][1]+158]
        while any(abs(d['graph_pos'][0]-x['graph_pos'][0])<self.W+16 and abs(d['graph_pos'][1]-x['graph_pos'][1])<self.H+16 for x in self.topics.values()):d['graph_pos'][1]+=158
        if d['graph_pos'][1]>100000:messagebox.showerror('Opposite branch','Move the node before adding a branch.',parent=self);return
        for parent in self.topics.values():
            if old in links(parent):parent['choices'].insert(parent['choices'].index(old)+1,k)
        self.topics[k]=d;self.select(k,False)
    def apply(self):
        if self.flush():self.refresh()
    def change_quest(self,event=None):
        if not self.flush():self.quest_var.set(self.label_for(self.quests,self.q));return
        self.q=self.quests[self.quest_var.get()]; self.current=None; self.connect_from=None; self.ensure_positions(); self.select(next(iter(self.topics),None),False); self.canvas.xview_moveto(0); self.canvas.yview_moveto(0)
    def refresh_list(self):
        self.loading=True; term=self.search.get().casefold(); self.list.delete(*self.list.get_children())
        for k,d in self.topics.items():
            if term in ' '.join((d['name'],d['edid'],d['response'],self.label_for(self.speakers,d['speaker']))).casefold():self.list.insert('','end',iid=k,text=('Entry: ' if entry(d) else 'Choice: ')+d['name'])
        if self.current and self.list.exists(self.current):self.list.selection_set(self.current)
        self.loading=False
    def list_select(self,event=None):
        sel=self.list.selection()
        if not self.loading and sel and sel[0]!=self.current:
            if self.connect_from:self.connect(sel[0])
            elif not self.select(sel[0]):self.refresh_list()
    def graph_warnings(self):
        from ftt.narrative.dialogue_conditions import warnings as condition_warnings
        return warnings(self.topics,self.q)+[msg for d in self.topics.values() for msg in condition_warnings(d,self.s,self.owner.app.game_master)]
    def refresh(self):
        count=sum(map(len,self.topics.get(self.current,{}).get('conditions',[])))
        self.condition_button.configure(text=f'Requirements to appear ({count})',state='normal' if self.current else 'disabled')
        from ftt.narrative.quest_actions import ready
        d=self.topics.get(self.current,{})
        n=len(d.get("actions",[]))
        try: status=" • invalid" if n and not ready(d,self.s) else ""
        except ValueError:status=" • invalid"
        self.action_button.configure(text=f"What happens after this ({n})"+status,state="normal" if self.current else "disabled")
        self.voice_button.configure(text="Voice • recorded" if "voice_audio" in d else "Voice…",state="normal" if self.current else "disabled")
        self.inverse_button.configure(state='normal' if count==1 else 'disabled')
        self.branch_button.configure(state='normal' if self.current and not d.get('goodbye') else 'disabled')
        self.refresh_list();self.out.delete(0,'end')
        for k in links(self.topics.get(self.current,{})):self.out.insert('end',self.topics.get(k,{}).get('name','Missing: '+k))
        self.draw(); ws=self.graph_warnings(); self.status.set('Select a destination topic to connect.' if self.connect_from else (f'{len(ws)} warning(s): {ws[0]}' if ws else f'{len(self.topics)} topics • no structural warnings'))
    def draw(self):
        c=self.canvas;c.delete('all');self.nodes={};self.ensure_positions()
        for k,d in self.topics.items():
            x,y=d['graph_pos']
            for t in links(d):
                if t not in self.topics:continue
                tx,ty=self.topics[t]['graph_pos']; mid=(x+self.W+tx)/2
                if k==t:c.create_line(x+self.W,y+40,x+self.W+26,y+40,x+self.W+26,y-14,x+40,y-14,x+40,y,fill='#7897b7',arrow='last',width=2)
                else:c.create_line(x+self.W,y+self.H/2,mid,y+self.H/2,mid,ty+self.H/2,tx,ty+self.H/2,fill='#7897b7',arrow='last',width=2)
        for k,d in self.topics.items():
            x,y=d['graph_pos'];tag='node_'+k; self.nodes[tag]=k
            c.create_rectangle(x,y,x+self.W,y+self.H,fill='#202c38',outline='#6bc2f4' if k==self.current else '#e2a45d' if d.get('conditions') else '#b17b9e' if d.get('goodbye') else '#526476',width=3 if k==self.current else 1,tags=tag)
            c.create_text(x+10,y+9,anchor='nw',text=('START' if entry(d) else 'FOLLOW-UP')+(' • ENDS' if d['goodbye'] else '')+(' • ACTIONS' if d.get('actions') else '')+(f' • {sum(map(len,d.get("conditions",[])))} RULES' if d.get('conditions') else ''),fill='#8fcef0',font=('TkDefaultFont',9,'bold'),tags=tag)
            title=d['name']; response=d['response']; c.create_text(x+10,y+29,anchor='nw',text=title[:56]+('…' if len(title)>56 else ''),width=self.W-20,fill=FG,font=('TkDefaultFont',10,'bold'),tags=tag)
            speaker=self.s['npcs'].get(d['speaker'],{}).get('name','Missing NPC'); c.create_text(x+10,y+65,anchor='nw',text=(speaker+': '+response)[:80]+('…' if len(speaker+': '+response)>80 else ''),width=self.W-20,fill='#b9c4d0',tags=tag)
        if self.zoom!=1:
            c.scale('all',0,0,self.zoom,self.zoom)
            for item in c.find_all():
                if c.type(item)=='text':
                    font=c.itemcget(item,'font'); parts=c.tk.splitlist(font); size=int(parts[1]) if len(parts)>1 else 10
                    c.itemconfigure(item,font=(parts[0],max(5,round(size*self.zoom)),*parts[2:]),width=float(c.itemcget(item,'width'))*self.zoom)
        bounds=c.bbox('all');c.configure(scrollregion=(0,0,max(c.winfo_width(),bounds[2]+30 if bounds else 0),max(c.winfo_height(),bounds[3]+30 if bounds else 0)))
    def create_outcome(self):
        if not self.flush():return
        from ftt.narrative.quest_outcomes_ui import OutcomeDialog
        OutcomeDialog(self)
    def create_branch(self):
        if self.current and self.flush():
            if self.topics[self.current]['goodbye']:return
            from ftt.narrative.dialogue_branches_ui import BranchDialog
            BranchDialog(self)
    def preview(self):
        if self.flush():
            from ftt.narrative.dialogue_branches_ui import PreviewDialog
            PreviewDialog(self)
    def zoom_by(self,factor):
        self.zoom=max(.25,min(2.0,self.zoom*factor));self.draw()
    def wheel_zoom(self,event,direction=None):
        self.zoom_by(1.15 if (direction if direction is not None else event.delta)>0 else 1/1.15);return 'break'
    def fit_graph(self):
        if not self.winfo_exists():return
        self.ensure_positions()
        w=max((d['graph_pos'][0]+self.W+35 for d in self.topics.values()),default=1)
        h=max((d['graph_pos'][1]+self.H+35 for d in self.topics.values()),default=1)
        self.zoom=max(.25,min(1.0,(self.canvas.winfo_width()-8)/w,(self.canvas.winfo_height()-8)/h));self.draw();self.canvas.xview_moveto(0);self.canvas.yview_moveto(0)
    def press(self,event):
        ids=self.canvas.find_withtag('current'); tags=self.canvas.gettags(ids[0]) if ids else (); k=next((self.nodes[t] for t in tags if t in self.nodes),None)
        if k is None:return
        if self.connect_from:self.connect(k);return
        if not self.select(k):return
        x,y=self.topics[k]['graph_pos'];self.drag=(k,self.canvas.canvasx(event.x)/self.zoom-x,self.canvas.canvasy(event.y)/self.zoom-y)
    def motion(self,event):
        if not self.drag:return
        k,dx,dy=self.drag;self.topics[k]['graph_pos']=[min(100000,max(0,self.canvas.canvasx(event.x)/self.zoom-dx)),min(100000,max(0,self.canvas.canvasy(event.y)/self.zoom-dy))];self.draw()
    def add_node(self,root):
        if not self.flush():return
        old=self.current
        if not root and (not old or self.topics[old]['goodbye']):messagebox.showerror('Linked choice','Select a non-ending parent topic first.',parent=self);return
        k=allocate(self.s); self.topics[k]=dict(edid='FTT_Topic_'+format(int(k),'06X'),name='New dialogue option',response='New NPC response.',speaker=self.topics[old]['speaker'] if old else next(iter(self.s['npcs'])),stage=next_stage(self.topics[old],self.q) if old and not root else None,goodbye=False,once=False,top_level=root,choices=[])
        if not root:self.topics[old].setdefault('choices',[]).append(k)
        self.ensure_positions()
        x,y=self.topics[k]['graph_pos']
        while any(abs(x-d['graph_pos'][0])<self.W+16 and abs(y-d['graph_pos'][1])<self.H+16 for t,d in self.topics.items() if t!=k):y+=158
        self.topics[k]['graph_pos']=[x,y];self.select(k,False)
    def start_connect(self):
        if not self.current or not self.flush():return
        if self.topics[self.current]['goodbye']:messagebox.showerror('Connect choices','An ending topic cannot have choices.',parent=self);return
        self.connect_from=self.current; self.refresh()
    def connect(self,target):
        source=self.connect_from;self.connect_from=None;d=self.topics[source]
        if d['speaker']!=self.topics[target]['speaker']:messagebox.showerror('Connect choices','A conversation branch must use the same speaker.',parent=self)
        elif target not in links(d):d.setdefault('choices',[]).append(target)
        self.refresh()
    def unlink(self):
        if self.current and self.out.curselection() and self.flush():self.topics[self.current]['choices'].pop(self.out.curselection()[0]);self.refresh()
    def reorder(self,delta):
        if not self.current or not self.out.curselection() or not self.flush():return
        i=self.out.curselection()[0];j=i+delta; choices=self.topics[self.current]['choices']
        if 0<=j<len(choices):choices[i],choices[j]=choices[j],choices[i];self.refresh();self.out.selection_set(j)
    def delete(self):
        if not self.current:return
        if messagebox.askyesno('Delete dialogue','Remove this topic and all incoming links from the draft?',parent=self):remove_topic(self.topics,self.current);self.current=None;self.connect_from=None;self.select(next(iter(self.topics),None),False)
    def auto_layout(self):
        if not self.flush():return
        for k,p in layout(self.topics).items():self.topics[k]['graph_pos']=p
        self.refresh();self.fit_graph()
    def check(self):
        if self.flush():
            self.refresh();ws=self.graph_warnings();messagebox.showinfo('Dialogue graph','\n'.join(ws) if ws else 'No structural warnings. Runtime availability and quest conditions still require a game test.',parent=self)
    def save(self):
        if not self.flush():return
        try:
            if state(self.world)!=self.baseline:raise ValueError('Project dialogue changed while this graph was open; reopen to avoid overwriting it.')
            self.owner.commit(self.s,'Edit dialogue graph',self.world);self.destroy()
        except Exception as exc:messagebox.showerror('Cannot save dialogue graph',str(exc),parent=self)
    def escape(self,event=None):
        if self.connect_from:self.connect_from=None;self.refresh()
        else:self.close()
        return 'break'
    def close(self):
        if messagebox.askyesno('Close dialogue graph','Discard unsaved graph edits?',parent=self):self.destroy()
