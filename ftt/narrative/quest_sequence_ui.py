"""Guided multi-task quest creation; no script or record IDs exposed."""
from hitch_monitor import timed
import tkinter as tk
from tkinter import ttk
from copy import deepcopy
from narrative import state
from window_policy import EditorWindow
from design_ui import BG, PANEL, FG, ACC, MUTED, SELECT, SUCCESS, WARNING, BORDER
from ftt.narrative.quest_sequence import build_sequence,MODES,VISIT,DEFEAT,AUTOMATIC,target_issue,combat_plan_issue
from ftt.actors.npc_inventory import catalog,item_label
from ftt.narrative.quest_item_picker import QuestItemPicker
from ftt.narrative.quest_journeys import JOURNEYS, roles, draft, missing
from ftt.narrative.quest_visuals import Card,linear_diagram,QuestDiagram,open_diagram

class SequenceWizard(EditorWindow):
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner;self.world=owner.app.world;self.baseline=deepcopy(state(self.world));self.master_data=owner.app.game_master
        self.title('Create a multi-step quest');self.geometry('900x700');self.minsize(700,600);self.configure(bg=BG)
        self.npcs={f'{d["name"]} [{d["edid"]}]':k for k,d in self.baseline['npcs'].items()};self.labels=list(self.npcs);self.target_labels=[label for label,k in self.npcs.items() if not target_issue(self.baseline['npcs'][k],self.master_data)];first=next(iter(self.labels),'')
        from ftt.narrative.quest_targets import locations
        self.destinations=locations(self.world,self.master_data);self.steps=[];self.rewards=[];self.item=None;self.page=0;self.selected_index=None;self.vars={};self.status=tk.StringVar(self)
        top=ttk.Frame(self,padding=12);top.pack(fill='x');self.heading=ttk.Label(top,style='Title.TLabel');self.heading.pack(anchor='w');self.subtitle=ttk.Label(top,style='Hint.TLabel',wraplength=760,justify='left');self.subtitle.pack(anchor='w',pady=(3,8))
        from wizard_steps import WizardSteps
        self.steps_ui=WizardSteps(top,('Setup','Tasks','Rewards','Review'));self.steps_ui.pack(fill='x');self.step_tabs=self.steps_ui.labels
        bar=ttk.Frame(self,padding=12);bar.pack(side='bottom',fill='x');ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='left');self.next=ttk.Button(bar,text='Next',command=self.advance,style='Accent.TButton');self.next.pack(side='right');self.back=ttk.Button(bar,text='Back',command=lambda:self.show(self.page-1));self.back.pack(side='right',padx=6)
        self.status_label=tk.Label(self,textvariable=self.status,bg=BG,fg=WARNING,wraplength=800,justify='left',anchor='w');self.status_label.pack(side='bottom',fill='x',padx=12,pady=4)
        shell=ttk.Frame(self);shell.pack(fill='both',expand=True);self.canvas=tk.Canvas(shell,bg=BG,highlightthickness=0);scroll=ttk.Scrollbar(shell,orient='vertical',command=self.canvas.yview);scroll.pack(side='right',fill='y');self.canvas.pack(side='left',fill='both',expand=True);self.canvas.configure(yscrollcommand=scroll.set);self.body=ttk.Frame(self.canvas,padding=12);win=self.canvas.create_window(0,0,window=self.body,anchor='nw');self.body.bind('<Configure>',lambda e:self.canvas.configure(scrollregion=self.canvas.bbox('all')));self.canvas.bind('<Configure>',lambda e:self.canvas.itemconfigure(win,width=e.width));self.pages=[ttk.Frame(self.body) for _ in range(4)];self.bind('<Configure>',self.resize_help,add='+');self.bind('<MouseWheel>',self.scroll_form,add='+');self.bind('<Button-4>',self.scroll_form,add='+');self.bind('<Button-5>',self.scroll_form,add='+')
        def field(f,row,key,label,value='',choices=None):
            ttk.Label(f,text=label).grid(row=row,column=0,sticky='w',pady=4,padx=(0,12));v=self.vars[key]=tk.StringVar(self,value=value);w=ttk.Entry(f,textvariable=v) if choices is None else ttk.Combobox(f,textvariable=v,values=choices,state='readonly');w.grid(row=row,column=1,sticky='ew',pady=4);return w
        f=self.pages[0];f.columnconfigure(1,weight=1)
        ttk.Button(f,text='Browse multi-step quest templates…',style='Accent.TButton',command=self.open_templates).grid(row=5,column=0,columnspan=2,sticky='ew',pady=(12,4))
        ttk.Label(f,text='Start with a complete editable journey, or build your own tasks on the next page.',style='Hint.TLabel',wraplength=650).grid(row=6,column=0,columnspan=2,sticky='w')
        field(f,0,'name','Quest name');field(f,1,'giver','Quest giver (starting NPC)',first,self.labels);field(f,2,'offer','Player chooses','Do you need help?');field(f,3,'reply','Character replies','Yes, I have a task for you.')
        self.markers=tk.BooleanVar(self,value=True);ttk.Checkbutton(f,text='Add compass markers where supported',variable=self.markers).grid(row=4,column=1,sticky='w',pady=8)
        f=self.pages[1];f.columnconfigure(1,weight=1);f.rowconfigure(0,weight=1)
        self.tree=ttk.Treeview(f,columns=('mode','npc','status'),show='tree headings',height=7,selectmode='browse');self.tree.heading('#0',text='Ordered task / objective');self.tree.heading('mode',text='Requirement');self.tree.heading('npc',text='Contact / target');self.tree.column('mode',width=170);self.tree.column('npc',width=135);self.tree.heading('status',text='Setup');self.tree.column('status',width=135,stretch=False);self.tree.column('#0',width=260);self.tree.tag_configure('missing',foreground=WARNING);self.tree.tag_configure('ready',foreground=SUCCESS);self.tree.grid(row=0,column=0,columnspan=2,sticky='nsew');self.tree.bind('<<TreeviewSelect>>',self.select_step)
        row=ttk.Frame(f);row.grid(row=1,column=0,columnspan=2,sticky='ew',pady=4)
        for label,fn in [('Templates…',self.open_templates),('+ New task',self.reset_task),('Move up',lambda:self.move(-1)),('Move down',lambda:self.move(1)),('Remove',self.remove_step),('Add return to giver',self.add_return)]:ttk.Button(row,text=label,command=fn).pack(side='left',padx=(0,5))
        field(f,2,'mode','Task type',MODES[0],MODES);self.npc_box=field(f,3,'npc','Contact / defeat target',first,self.labels);field(f,4,'objective','Objective shown to player','');field(f,5,'choice','Player says','I have completed the task.');field(f,6,'answer','Character replies','Thank you for your help.')
        self.item_row=ttk.Frame(f);self.item_row.grid(row=7,column=0,columnspan=2,sticky='ew');self.item_text=tk.StringVar(self,value='No item selected');ttk.Label(self.item_row,textvariable=self.item_text).pack(side='left',fill='x',expand=True);ttk.Button(self.item_row,text='Choose item…',command=self.pick_item).pack(side='right');self.qty=tk.StringVar(self,value='1');ttk.Entry(self.item_row,textvariable=self.qty,width=7).pack(side='right',padx=5);ttk.Label(self.item_row,text='Qty').pack(side='right')
        field(f,8,'destination','Visit destination','',list(self.destinations));self.task_hint=ttk.Label(f,style='Hint.TLabel',wraplength=750,justify='left');self.task_hint.grid(row=10,column=0,columnspan=2,sticky='ew',pady=(3,6));self.task_widgets=[(w,int(w.grid_info()['row'])) for w in f.grid_slaves()];self.vars['mode'].trace_add('write',lambda *a:self.show_item());self.show_item()
        self.add=ttk.Button(f,text='Add task to quest',command=self.store_task,style='Accent.TButton');self.add.grid(row=9,column=1,sticky='e',pady=6)
        ttk.Button(f,text='Preview task order…',command=self.preview_flow).grid(row=9,column=0,sticky='w',pady=6)
        f=self.pages[2];f.columnconfigure(1,weight=1);field(f,0,'xp','Experience reward','100');field(f,1,'caps','Caps reward','0');self.reward_tree=ttk.Treeview(f,columns=('qty',),show='tree headings',height=6);self.reward_tree.heading('#0',text='Reward item');self.reward_tree.heading('qty',text='Quantity');self.reward_tree.grid(row=2,column=0,columnspan=2,sticky='ew',pady=8);r=ttk.Frame(f);r.grid(row=3,column=0,columnspan=2,sticky='ew');ttk.Button(r,text='+ Add reward',command=self.pick_reward).pack(side='left');ttk.Button(r,text='Remove',command=self.remove_reward).pack(side='left',padx=6)
        f=self.pages[3]
        self.review_diagram=QuestDiagram(f,height=116);self.review_diagram.pack(fill='x',pady=(0,8))
        review_frame=ttk.Frame(f);review_frame.pack(fill='both',expand=True);self.review=tk.Text(review_frame,height=15,wrap='word',bg=PANEL,fg=FG,highlightthickness=0,padx=8,pady=8,state='disabled');rs=ttk.Scrollbar(review_frame,orient='vertical',command=self.review.yview);rs.pack(side='right',fill='y');self.review.configure(yscrollcommand=rs.set);self.review.pack(side='left',fill='both',expand=True);ttk.Label(f,text='All stages, conditions, scripts and objectives will be generated in one project edit. You can refine them in the advanced editors afterward.',wraplength=800,style='Hint.TLabel').pack(anchor='w',pady=10)
        from wizard_drafts import DraftControls
        self.draft_controls=DraftControls(self,top,'sequence_quest',self.capture_fields,self.restore_fields,lambda:dict(npcs=self.npcs,destinations=self.destinations))
        self.show(0);self.grab_set()
    def capture_fields(self):
        return dict(fields={k:v.get() for k,v in self.vars.items()},steps=self.steps,rewards=self.rewards,item=self.item,quantity=self.qty.get(),markers=self.markers.get(),selected=self.selected_index)
    def restore_fields(self,data):
        # Restore a half-edited task as well as already-added tasks.
        self.steps=data['steps'];self.rewards=[tuple(r) for r in data['rewards']]
        self.refresh();self.reset_task();self.refresh_rewards()
        i=data['selected']
        if i is not None and 0<=i<len(self.steps):
            # Keep the edit index, but do not enqueue a tree selection event
            # which would overwrite the recovered, uncommitted field edits.
            self.selected_index=i;self.add.configure(text='Update selected task')
        for k,v in data['fields'].items():self.vars[k].set(v)
        self.item=data['item'];self.qty.set(data['quantity']);self.markers.set(data['markers']);self.item_text.set(item_label(self.item,catalog(self.master_data).get(self.item)) if self.item is not None else 'No item selected');self.show(0)

    def resize_help(self,event):
        if event.widget is self:
            for lab in (self.subtitle,self.status_label,self.task_hint):lab.configure(wraplength=max(300,event.width-45))
    def scroll_form(self,event):
        if isinstance(event.widget,(tk.Text,ttk.Combobox,ttk.Treeview)):return
        self.canvas.yview_scroll((-1 if getattr(event,'num',None)==4 or getattr(event,'delta',0)>0 else 1)*3,'units');return 'break'
    def get(self,k):return self.vars[k].get()
    def show(self,page):
        self.page=max(0,min(3,page));titles=['Quest setup','Build the quest journey','Completion rewards','Review & create'];hints=['Name the adventure as it appears in the Pip-Boy. Choose who starts it and write the player’s choice and character’s reply.','Build the player’s journey in order. Fill in a task and select Add task to quest. Select a saved row to edit or reorder it. Add a return conversation after a final automatic task.','Choose experience, caps and optional items. Enter 0 for no XP or caps. Rewards are granted once, after the last task.','Read the ordered adventure before creating it. Your project is unchanged until you select Create quest.']
        self.heading.configure(text=f'{self.page+1} / 4   {titles[self.page]}');self.subtitle.configure(text=hints[self.page]);self.status.set('');self.back.configure(state='disabled' if self.page==0 else 'normal');self.next.configure(text='Create quest' if self.page==3 else 'Next')
        for f in self.pages:f.pack_forget()
        self.pages[self.page].pack(fill='both',expand=True);self.canvas.yview_moveto(0)
        self.steps_ui.show(self.page)
        if self.page==3:
            self.review_diagram.show(self.flow_diagram());self.review.configure(state='normal');self.review.delete('1.0','end');self.review.insert('1.0',self.review_journey());self.review.configure(state='disabled')
    def flow_diagram(self):
        giver=self.baseline['npcs'].get(self.npcs.get(self.get('giver')),{}).get('name','Choose a character')
        cards=[Card('start','Start','Accept quest',giver)]
        for i,task in enumerate(self.steps):
            issue=missing(task,self.baseline['npcs'],list(self.destinations.values()),self.master_data)
            cards.append(Card(i,'Task',task.get('objective') or 'Describe task',issue or self.contact(task)))
        if self.steps and self.steps[-1]['mode'] not in AUTOMATIC:
            cards.append(Card('finish','Complete','Finish quest',f'{self.get("xp")} XP / {self.get("caps")} caps'))
        return linear_diagram(cards)
    def preview_flow(self):
        return open_diagram(self,'Player journey',self.flow_diagram(),'Shows tasks already added to the list. Add or update the task you are editing to include it here. This is a planned journey, not a runtime simulation.')
    def review_journey(self):
        lines=[self.get('name'),f'{len(self.steps)} objectives (player tasks)', '', 'ACCEPT — '+self.get('giver'), 'Player: '+self.get('offer'), 'NPC: '+self.get('reply')]
        for i,s in enumerate(self.steps,1):
            lines.extend(['',f'{i:02d}  {s["objective"]}',f'{s["mode"]} — {self.contact(s)}'])
            if s['mode'] in MODES[1:3]:lines.append(f'{s["count"]} × '+item_label(s['item'],catalog(self.master_data).get(s['item'])))
            if s['mode'] not in AUTOMATIC:lines.extend(['Player: '+s['choice'],'NPC: '+s['response']])
            elif s['mode']==VISIT:lines.append('Advances automatically when the player enters the interior.')
            else:lines.append('Advances when this target is dead, including a death before this objective. Any cause counts; no automatic hostility is added.')
        lines.extend(['',f'COMPLETE — {self.get("xp")} XP, {self.get("caps")} caps, {len(self.rewards)} item reward(s).','Review passed authoring validation; test the entire journey and save/reload in NVForever.'])
        return '\n'.join(lines)
    def open_templates(self,initial=None):
        from dark_dialogs import messagebox
        if self.steps and not messagebox.askyesno('Replace draft tasks?', 'Replace the current task list with a new template? The existing quest draft has not been saved.',parent=self):return
        if self.get('giver') not in self.npcs:self.status.set('Choose a quest giver first.');self.show(0);self.status.set('Choose a quest giver first.');return
        win=EditorWindow(self);win.title('Multi-step quest templates');win.geometry('760x580');win.minsize(590,470);win.transient(self)
        from design_ui import ScrollPanel
        outer=ttk.Frame(win,padding=12);outer.pack(fill='both',expand=True)
        bar=ttk.Frame(outer);bar.pack(side='bottom',fill='x');ttk.Button(bar,text='Cancel',command=win.destroy).pack(side='right');apply=ttk.Button(bar,text='Use template',style='Accent.TButton');apply.pack(side='right',padx=6)
        scroll=ScrollPanel(outer,width=700,padding=4);scroll.pack(fill='both',expand=True);f=scroll.content
        ttk.Label(f,text='Choose a quest journey',style='Title.TLabel').pack(anchor='w');ttk.Label(f,text='Assign a project NPC to each role. Locations and items are chosen in the task editor. Templates fill in suggested XP and caps; you can change them on the Rewards page.',style='Hint.TLabel',wraplength=540).pack(fill='x',pady=6)
        selected=tk.StringVar(win,value=initial if initial in JOURNEYS else next(iter(JOURNEYS)));combo=ttk.Combobox(f,textvariable=selected,values=list(JOURNEYS),state='readonly');combo.pack(fill='x');desc=ttk.Label(f,wraplength=540,justify='left');desc.pack(fill='x',pady=6)
        summary=ttk.Label(f,wraplength=540,justify='left',style='Hint.TLabel');summary.pack(fill='x',pady=(0,8));rolebox=ttk.Frame(f);rolebox.pack(fill='x');values={};note=ttk.Label(f,foreground=WARNING,wraplength=540);note.pack(fill='x',pady=5)
        def update(*_):
            name=selected.get();description,xp,caps,rows=JOURNEYS[name];desc.configure(text=f'{len(rows)} objectives • {description}');summary.configure(text='\n'.join(f'{i}. {row[2]}' for i,row in enumerate(rows,1)));values.clear()
            for w in rolebox.winfo_children():w.destroy()
            rolebox.columnconfigure(1,weight=1)
            for i,role in enumerate(roles(name)):
                ttk.Label(rolebox,text=role).grid(row=i,column=0,sticky='w',padx=(0,8),pady=3);v=values[role]=tk.StringVar(win);ttk.Combobox(rolebox,textvariable=v,values=self.target_labels if any(row[0]==DEFEAT and row[1]==role for row in rows) else self.labels,state='readonly').grid(row=i,column=1,sticky='ew',pady=3)
            scroll.bind_children()
        def accept():
            try:self.apply_template(selected.get(),{role:self.npcs.get(v.get()) for role,v in values.items()})
            except ValueError as exc:note.configure(text=str(exc));return
            win.destroy()
        apply.configure(command=accept);combo.bind('<<ComboboxSelected>>',update);update();win.grab_set();win.bind('<Escape>',lambda e:win.destroy());win.bind('<Destroy>',lambda e:self.grab_set() if e.widget is win and self.winfo_exists() else None,add='+');return win
    def apply_template(self,name,contacts):
        tasks,xp,caps=draft(name,self.npcs.get(self.get('giver')),contacts)
        if any(n not in self.baseline['npcs'] for n in contacts.values()):raise ValueError('Choose available project NPCs.')
        if not self.get('name').strip():self.vars['name'].set(name)
        self.steps=tasks;self.vars['xp'].set(str(xp));self.vars['caps'].set(str(caps));self.refresh();self.reset_task();self.show(1)
        unresolved=next((i for i,s in enumerate(self.steps) if missing(s,self.baseline['npcs'],list(self.destinations.values()),self.master_data)),None)
        if unresolved is not None:self.refresh(unresolved)
        self.status.set('Template loaded. Complete the highlighted NPC, destination and item assignments, then review the journey.')
    def npc_label(self,k):return next((label for label,n in self.npcs.items() if n==k),k)
    def contact(self,s):
        if s['mode']==VISIT:return next((k for k,v in self.destinations.items() if v==s.get('destination')),'Choose destination')
        return self.npc_label(s.get('npc')) or 'Choose target'
    def show_item(self):
        mode=self.get('mode')
        hints={MODES[0]:'The player speaks to the selected character to finish this task. Write the dialogue they will see.',MODES[1]:'The player must collect the specified item and hand it to the selected character.',MODES[2]:'The player receives the selected items as this task begins, then delivers them to the selected character.',VISIT:'Entering the chosen interior advances this task automatically. No conversation is required.',DEFEAT:'Choose a placed, nonessential, non-respawning NPC in a project location. Any death counts, even before this objective activates. Configure hostile behavior separately.'};self.task_hint.configure(text=hints.get(mode,''));self.npc_box.configure(values=self.target_labels if mode==DEFEAT else self.labels)
        for w,row in self.task_widgets:
            if row==3:visible=mode!=VISIT
            elif row in (5,6):visible=mode not in AUTOMATIC
            elif row==7:visible=mode in MODES[1:3]
            elif row==8:visible=mode==VISIT
            else:continue
            if visible:w.grid()
            else:w.grid_remove()
    def pick_item(self):
        def chosen(n):self.item=n;self.item_text.set(item_label(n,catalog(self.master_data).get(n)))
        return QuestItemPicker(self,self.master_data,chosen)
    def refresh(self,select=None):
        self.tree.delete(*self.tree.get_children())
        for i,s in enumerate(self.steps):
            issue=missing(s,self.baseline['npcs'],list(self.destinations.values()),self.master_data);self.tree.insert('','end',iid=str(i),text=f'{i+1}. {s["objective"]}',values=(s['mode'],self.contact(s),issue or 'Ready'),tags=('missing' if issue else 'ready',))
        if select is not None:self.tree.selection_set(str(select));self.tree.see(str(select));self.select_step()
    def reset_task(self):
        self.selected_index=None;self.tree.selection_remove(*self.tree.selection());self.vars['mode'].set(MODES[0]);self.vars['npc'].set(next(iter(self.labels),''));self.vars['objective'].set('');self.vars['choice'].set('I have completed the task.');self.vars['answer'].set('Thank you for your help.');self.vars['destination'].set('');self.item=None;self.item_text.set('No item selected');self.qty.set('1');self.add.configure(text='Add task to quest')
    def select_step(self,event=None):
        sel=self.tree.selection()
        if not sel:return
        self.selected_index=int(sel[0]);s=self.steps[self.selected_index]
        for k in ('mode','objective','choice'):self.vars[k].set(s.get(k,''))
        self.vars['npc'].set(self.npc_label(s.get('npc','')));self.vars['answer'].set(s.get('response',''));self.vars['destination'].set(self.contact(s) if s['mode']==VISIT else '');self.item=s.get('item');self.item_text.set(item_label(self.item,catalog(self.master_data).get(self.item)) if self.item is not None else 'No item selected');self.qty.set(str(s.get('count',1)));self.add.configure(text='Update selected task')
    def store_task(self):
        try:
            mode=self.get('mode');npc=self.npcs.get(self.get('npc'));s=dict(mode=mode,npc=npc,objective=self.get('objective').strip(),choice=self.get('choice').strip(),response=self.get('answer').strip())
            if not s['objective']:raise ValueError('Enter the task objective.')
            if mode==VISIT:
                if self.get('destination') not in self.destinations:raise ValueError('Choose an interior destination.')
                s=dict(mode=mode,objective=s['objective'],destination=self.destinations[self.get('destination')])
            elif mode==DEFEAT:
                issue=target_issue(self.baseline['npcs'].get(npc,{}),self.master_data)
                if issue:raise ValueError(issue)
                s=dict(mode=mode,npc=npc,objective=s['objective'])
            elif not npc or not all(s[k] for k in ('choice','response')):raise ValueError('Choose a contact and enter the dialogue.')
            if mode in MODES[1:3]:
                if self.item is None or not 1<=int(self.qty.get())<=16777216:raise ValueError('Choose an item and valid quantity.')
                s.update(item=self.item,count=int(self.qty.get()))
            if self.selected_index is None:
                if len(self.steps)>=9:raise ValueError('Maximum 9 tasks.')
                self.steps.append(s)
            else:self.steps[self.selected_index]=s
            self.refresh();self.reset_task();remaining=sum(bool(missing(t,self.baseline['npcs'],list(self.destinations.values()),self.master_data)) for t in self.steps);self.status.set(f'Task saved. {remaining} task(s) still need assignments.' if remaining else 'All saved tasks are ready for review.');return True
        except ValueError as exc:self.status.set(str(exc));return False
    def add_return(self):
        if self.selected_index is not None or self.get('objective').strip():
            if not self.store_task():return
        giver=self.npcs.get(self.get('giver'))
        if giver is None:self.status.set('Choose a quest giver on the first page.');return
        if len(self.steps)>=9:self.status.set('Maximum 9 tasks.');return
        self.steps.append(dict(mode=MODES[0],npc=giver,objective='Return to '+self.baseline['npcs'][giver]['name']+'.',choice='I have completed the task.',response='Thank you for your help.'))
        self.refresh();self.reset_task();self.status.set('Return conversation added.')
    def move(self,delta):
        if self.selected_index is None:return
        i=self.selected_index;j=i+delta
        if 0<=j<len(self.steps):self.steps[i],self.steps[j]=self.steps[j],self.steps[i];self.refresh(j)
    def remove_step(self):
        if self.selected_index is not None:self.steps.pop(self.selected_index);self.refresh();self.reset_task()
    def refresh_rewards(self):
        self.reward_tree.delete(*self.reward_tree.get_children())
        for i,(n,count) in enumerate(self.rewards):self.reward_tree.insert('','end',iid=str(i),text=item_label(n,catalog(self.master_data).get(n)),values=(count,))
    def pick_reward(self):
        def chosen(n,count):
            if len(self.rewards)>=32:raise ValueError('Maximum 32 item rewards.')
            self.rewards.append((n,count));self.refresh_rewards()
        return QuestItemPicker(self,self.master_data,chosen,with_quantity=True)
    def remove_reward(self):
        sel=self.reward_tree.selection()
        if sel:self.rewards.pop(int(sel[0]));self.refresh_rewards()
    def advance(self):
        try:
            if self.page==0 and (not self.get('name').strip() or self.get('giver') not in self.npcs or not self.get('offer').strip() or not self.get('reply').strip()):raise ValueError('Enter the quest name, giver and dialogue.')
            if self.page==1:
                if not self.get('name').strip() or self.get('giver') not in self.npcs:raise ValueError('Complete quest setup first.')
                if self.selected_index is not None or self.get('objective').strip():
                    if not self.store_task():return
                if not self.steps:raise ValueError('Add at least one task using Add task to quest.')
                for i,step in enumerate(self.steps):
                    issue=missing(step,self.baseline['npcs'],list(self.destinations.values()),self.master_data)
                    if issue:self.refresh(i);raise ValueError(f'Task {i+1}: {issue}.')
                if self.steps[-1]['mode'] in AUTOMATIC:raise ValueError('Add a final conversation or handover after automatic tasks.')
                issue=combat_plan_issue(self.steps,self.npcs.get(self.get('giver')),self.baseline['npcs'],self.master_data)
                if issue:raise ValueError(issue)
            if self.page==2:self.build_draft(validate_result=True)
            if self.page==3:self.save()
            else:self.show(self.page+1)
        except ValueError as exc:self.status.set(str(exc))
    def build_draft(self,validate_result=True):
        if self.world is not self.owner.app.world or self.baseline!=state(self.world):raise ValueError('Project changed. Reopen guided creation.')
        for i,step in enumerate(self.steps):
            issue=missing(step,self.baseline['npcs'],list(self.destinations.values()),self.master_data)
            if issue:raise ValueError(f'Task {i+1}: {issue}.')
        return build_sequence(self.world,self.get('name'),self.npcs.get(self.get('giver')),self.get('offer'),self.get('reply'),self.steps,int(self.get('xp')),int(self.get('caps')),self.rewards,self.master_data,self.markers.get(),validate_result=validate_result)
    @timed("Multi-step quest creation")
    def save(self):
        s,key=self.build_draft(validate_result=False);self.owner.commit(s,'Create multi-step quest',self.world);owner=self.owner;self.draft_controls.committed();self.destroy();owner.trees['quests'].selection_set(key);owner.trees['quests'].see(key)
