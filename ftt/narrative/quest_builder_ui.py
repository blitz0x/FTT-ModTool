"""A guided, single-window quest authoring form and advanced persistent script editor."""
from hitch_monitor import timed
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow
from narrative import state
from design_ui import BG,FG,PANEL,ACC,MUTED,BORDER,SELECT,WARNING,SUCCESS
from ftt.narrative.quest_builder import build
from ftt.narrative.quest_starters import STARTERS,starter,review
from ftt.narrative.persistent_quests import update_script,variables,compile_script
from ftt.narrative.quest_actions import compile_topic

PAGES = (
 ('The task','What is your quest about?','Choose a quest type, name it, and describe what the player needs to do.'),
 ('Acceptance','How does the player accept?','Choose a character to offer the quest. The player selects a dialogue option, then hears the NPC response and receives the objective.'),
 ('Completion','How does the player finish?','Choose who the player reports to. The completion dialogue only becomes available when the required task is satisfied.'),
 ('Rewards','What does the player earn?','Experience, caps and items are optional. Rewards are granted once when the quest is completed.'),
 ('Review','Walk through your quest','Check the player journey below. Go back to make changes, then create the quest in your project.'))
TEMPLATE_HINTS = ('Speak to a character.','Find items and return them.','Receive and deliver a package.','Visit an interior and report back.','Defeat a target and report back.')
HELP = {
 'name':'The title shown in the Pip-Boy quest log.',
 'objective':'An instruction for the player, e.g. Bring three Stimpaks to the doctor.',
 'destination':'The player must enter this interior after accepting the quest.',
 'task_count':'The quantity required at handover.',
 'custom_item':'Optional: give the supplied item a new name. Select a miscellaneous item with a model first.',
 'speaker':'Choose a project character. They must be placed in the game for the player to reach them.',
 'offer':'The dialogue option the player selects to start the quest.',
 'response':'What the character says when the player accepts. Explain the task here.',
 'recipient':'Use the quest giver or another character, such as a delivery recipient.',
 'finish':'The option the player selects to report completion or hand over items.',
 'thanks':'What the character says when the quest ends.',
 'xp':'Experience points. Enter 0 for none.',
 'caps':'Money awarded to the player. Enter 0 for none.',
 'reward_count':'Number of copies of the reward item.'}

def task_hint(target):
    if target=='Collect items':return 'The player finds these items independently. The completion option appears when they have enough; the items are removed at handover.'
    if target=='Deliver supplied items':return 'The player receives these items on acceptance, then hands them over to the completion character.'
    if target=='Visit interior':return 'Entering the selected interior advances the quest. The player then reports back.'
    if target.startswith('Death of ') or target=='Choose defeat target…':return 'Choose a separate, placed, nonessential target NPC. Any cause of death counts. The player then reports back.'
    return 'The player accepts the quest and speaks to the completion character. No item, visit or defeat requirement applies.'

class QuestBuilder(EditorWindow):
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner;self.world=owner.app.world;self.baseline=deepcopy(state(self.world));self.title('Create a quest • Guided');self.geometry('980x760');self.minsize(670,540);self.configure(bg=BG)
        top=ttk.Frame(self,padding=(16,12,16,8));top.pack(fill='x')
        ttk.Label(top,text='Create a quest',style='Title.TLabel').pack(anchor='w');ttk.Label(top,text='Build a playable adventure without writing scripts.',style='Hint.TLabel').pack(anchor='w',pady=(2,8))
        from wizard_steps import WizardSteps
        self.steps_ui=WizardSteps(top,[p[0] for p in PAGES]);self.steps_ui.pack(fill='x');self.step_tabs=self.steps_ui.labels;self.progress=self.steps_ui.progress
        bar=ttk.Frame(self,padding=12);bar.pack(side='bottom',fill='x')
        self.status=tk.StringVar(self);self.status_label=tk.Label(self,textvariable=self.status,bg=BG,fg=WARNING,anchor='w',justify='left',wraplength=700,padx=16,pady=5);self.status_label.pack(side='bottom',fill='x')
        body=ttk.Frame(self,padding=(8,0));body.pack(fill='both',expand=True)
        self.summary_panel=tk.Frame(body,bg=PANEL,highlightthickness=1,highlightbackground=BORDER,width=220);self.summary_panel.pack_propagate(False)
        tk.Label(self.summary_panel,text='PLAYER JOURNEY',bg=PANEL,fg=ACC,font=('TkDefaultFont',10,'bold'),anchor='w').pack(fill='x',padx=12,pady=(14,8));self.summary_labels={}
        for key,title in [('name','QUEST'),('accept','01  ACCEPT'),('task','02  DO THE TASK'),('finish','03  REPORT BACK'),('reward','04  RECEIVE REWARDS')]:
            tk.Label(self.summary_panel,text=title,bg=PANEL,fg=MUTED,font=('TkDefaultFont',9),anchor='w').pack(fill='x',padx=12,pady=(8,2));lab=tk.Label(self.summary_panel,bg=PANEL,fg=FG,justify='left',anchor='w',wraplength=190);lab.pack(fill='x',padx=12);self.summary_labels[key]=lab
        self.form_shell=ttk.Frame(body);self.form_shell.pack(side='left',fill='both',expand=True)
        canvas=tk.Canvas(self.form_shell,bg=BG,highlightthickness=0);scroll=ttk.Scrollbar(self.form_shell,orient='vertical',command=canvas.yview);scroll.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True);canvas.configure(yscrollcommand=scroll.set)
        f=ttk.Frame(canvas,padding=12);win=canvas.create_window(0,0,window=f,anchor='nw');f.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')));canvas.bind('<Configure>',lambda e:self.resize_form(canvas,win,e.width));f.columnconfigure(1,weight=1);self.fields={};self.row=0;self.item_ids={};self.page=0;self.boundaries=[];self.form=f;self.canvas=canvas;self.field_rows={};self.hints=[]
        def heading(text):
            index=len(self.boundaries);self.boundaries.append(self.row);ttk.Label(f,text=PAGES[index][1],style='Title.TLabel').grid(row=self.row,column=0,columnspan=2,sticky='w',pady=(4,5));self.row+=1
            hint=ttk.Label(f,text=PAGES[index][2],wraplength=500,style='Hint.TLabel',justify='left');hint.grid(row=self.row,column=0,columnspan=2,sticky='ew',pady=(0,10));self.hints.append((hint,0));self.row+=1
        def field(key,label,value='',choices=None,multi=False):
            self.field_rows[key]=self.row;ttk.Label(f,text=label,wraplength=140,justify='left').grid(row=self.row,column=0,sticky='nw',padx=(0,10),pady=5)
            box=ttk.Frame(f);box.grid(row=self.row,column=1,sticky='ew',pady=(4,8))
            if multi:
                w=tk.Text(box,height=3,wrap='word',bg=PANEL,fg=FG,insertbackground=FG,undo=True,padx=6,pady=5,highlightthickness=1,highlightbackground=BORDER);w.insert('1.0',value);self.fields[key]=w
            else:
                v=self.fields[key]=tk.StringVar(self,value=value);w=ttk.Entry(box,textvariable=v) if choices is None else ttk.Combobox(box,textvariable=v,values=choices,state='readonly');w.bind('<MouseWheel>',lambda e:'break') if choices is not None else None
            w.pack(fill='x')
            if key in HELP:
                hint=ttk.Label(box,text=HELP[key],style='Hint.TLabel',wraplength=350,justify='left');hint.pack(fill='x',pady=(3,0));self.hints.append((hint,170))
            self.row+=1
        heading('1   Quest and objective')
        self.fields['starter']=tk.StringVar(self,value=next(iter(STARTERS)));self.applied_starter=self.fields['starter'].get()
        ttk.Label(f,text='Choose a starting point',style='Section.TLabel').grid(row=self.row,column=0,columnspan=2,sticky='w',pady=(0,5));self.row+=1
        gallery=self.gallery=ttk.Frame(f);gallery.grid(row=self.row,column=0,columnspan=2,sticky='ew',pady=(0,6));self.row+=1;self.cards=[]
        for i,(name,hint) in enumerate(zip(STARTERS,TEMPLATE_HINTS)):
            gallery.columnconfigure(i%2,weight=1,uniform='questtypes');card=tk.Frame(gallery,bg=PANEL,highlightthickness=1,highlightbackground=BORDER,cursor='hand2',takefocus=True);card.grid(row=i//2,column=i%2,sticky='nsew',padx=(0,5),pady=(0,5));title=tk.Label(card,text=name.split(' / ')[0],bg=PANEL,fg=FG,font=('TkDefaultFont',10,'bold'),anchor='w');title.pack(fill='x',padx=8,pady=(5,1));desc=tk.Label(card,text=hint,bg=PANEL,fg=MUTED,wraplength=200,justify='left',anchor='w');desc.pack(fill='x',padx=8,pady=(0,5));self.cards.append((name,card,title,desc))
            for widget in (card,title,desc):widget.bind('<Button-1>',lambda e,n=name:self.choose_starter(n))
            card.bind('<Return>',lambda e,n=name:self.choose_starter(n));card.bind('<space>',lambda e,n=name:self.choose_starter(n))
        ttk.Label(f,text='Selecting a card fills in editable starter dialogue and objectives.',style='Hint.TLabel',wraplength=500).grid(row=self.row,column=0,columnspan=2,sticky='w',pady=(0,5));self.row+=1
        ttk.Button(f,text='Explore multi-step quest templates…',command=lambda:self.sequence(templates=True),style='Accent.TButton').grid(row=self.row,column=0,columnspan=2,sticky='ew',pady=(4,8));self.row+=1
        ttk.Button(f,text='Explore branching quest templates…',command=self.branch_templates,style='Accent.TButton').grid(row=self.row,column=0,columnspan=2,sticky='ew',pady=(0,8));self.row+=1
        field('name','Quest name');field('objective','Pip-Boy objective','Speak to the contact.')
        self.npcs={f'{d["name"]} [{d["edid"]}]':k for k,d in self.baseline['npcs'].items()};labels=list(self.npcs);first=labels[0] if labels else ''
        self.targets={'Conversation only':None,'Collect items':None,'Deliver supplied items':None,'Visit interior':None};self.rewards=[]
        from narrative import clone_parts
        from core import U
        m=owner.app.game_master
        for label,k in self.npcs.items():
            d=self.baseline['npcs'][k]
            if not d.get('clone') or not d.get('placement') or d.get('events',{}).get('OnDeath'):continue
            try:
                r=m.npc_records[d['base']];flags=U('<I',dict(clone_parts(r,d,m))['ACBS'])[0]
            except (AttributeError,KeyError,ValueError):continue
            if not flags&2:self.targets['Death of '+label]=k
        field('target','Required action','Conversation only',list(self.targets));self.target_hint=ttk.Label(f,style='Hint.TLabel',wraplength=500,justify='left');self.target_hint.grid(row=self.row,column=0,columnspan=2,sticky='ew',pady=(0,8));self.hints.append((self.target_hint,0));self.row+=1
        from ftt.narrative.quest_targets import locations
        self.destinations=locations(self.world,m);field('destination','Visit destination','',list(self.destinations))
        self.fields['markers']=tk.BooleanVar(self,value=True);ttk.Checkbutton(f,text='Guide the player with quest markers (when available)',variable=self.fields['markers']).grid(row=self.row,column=1,sticky='w');self.row+=1
        def item_field(key,label):
            self.field_rows[key]=self.row
            ttk.Label(f,text=label).grid(row=self.row,column=0,sticky='w',pady=3);r=ttk.Frame(f);r.grid(row=self.row,column=1,sticky='ew');v=self.fields[key]=tk.StringVar(self,value='None selected');ttk.Label(r,textvariable=v,wraplength=400).pack(side='left',fill='x',expand=True)
            def select(n):
                from ftt.actors.npc_inventory import item_label,catalog
                self.item_ids[key]=n;v.set(item_label(n,catalog(m).get(n)) if n is not None else 'None selected')
            def browse():
                from ftt.narrative.quest_item_picker import QuestItemPicker
                QuestItemPicker(self,m,select)
            ttk.Button(r,text='Browse…',command=browse).pack(side='right');ttk.Button(r,text='Clear',command=lambda:select(None)).pack(side='right',padx=4);self.row+=1
        item_field('task_item','Required item');field('task_count','Required quantity','1');field('custom_item','Custom delivery item name (optional)')
        heading('2   Accept the task');field('speaker','Quest giver',first,labels);field('offer','Player choice','Do you need help?');field('response','NPC response','Yes. I have a task for you.',multi=True)
        heading('3   Complete the task');field('recipient','Completion NPC','Same as quest giver',['Same as quest giver',*labels]);field('finish','Player choice','I have completed the task.');field('thanks','NPC response','Thank you for your help.',multi=True);heading('4   Rewards');field('xp','Experience reward (0 = none)','100');field('caps','Caps reward (0 = none)','0');item_field('reward_item','Optional reward item');field('reward_count','Reward quantity','1')
        ttk.Label(f,text='Additional reward items').grid(row=self.row,column=0,sticky='nw');r=ttk.Frame(f);r.grid(row=self.row,column=1,sticky='ew');self.reward_tree=ttk.Treeview(r,columns=('count',),show='tree headings',height=3,selectmode='browse');self.reward_tree.heading('#0',text='Item');self.reward_tree.heading('count',text='Quantity');self.reward_tree.column('count',width=75,stretch=False);self.reward_tree.pack(fill='x');buttons=ttk.Frame(r);buttons.pack(fill='x');
        def add_reward(n,count):
            from ftt.actors.npc_inventory import item_label,catalog
            if len(self.rewards)>=32:raise ValueError('Maximum 32 extra rewards')
            self.rewards.append((n,count));self.reward_tree.insert('','end',values=(count,),text=item_label(n,catalog(m).get(n)));self.refresh_summary()
        def remove_reward():
            sel=self.reward_tree.selection()
            if sel:self.rewards.pop(self.reward_tree.index(sel[0]));self.reward_tree.delete(sel[0]);self.refresh_summary()
        def pick_reward():
            from ftt.narrative.quest_item_picker import QuestItemPicker
            QuestItemPicker(self,m,add_reward,with_quantity=True)
        ttk.Button(buttons,text='+ Add reward',command=pick_reward).pack(side='left');ttk.Button(buttons,text='Remove',command=remove_reward).pack(side='left',padx=6);self.row+=1
        self.open_after=tk.BooleanVar(self,value=False)
        heading('5   Review and create');self.review_text=tk.Text(f,height=21,wrap='word',bg=PANEL,fg=FG,state='disabled',padx=12,pady=10,highlightthickness=1,highlightbackground=BORDER);self.review_text.grid(row=self.row,column=0,columnspan=2,sticky='ew');self.row+=1
        ttk.Checkbutton(f,text='Open the dialogue graph after creation',variable=self.open_after).grid(row=self.row,column=0,columnspan=2,sticky='w',pady=8);self.row+=1
        self.boundaries.append(self.row)
        ttk.Button(bar,text='Multi-step quest…',command=self.sequence).pack(side='left');ttk.Button(bar,text='Advanced / blank…',command=self.blank).pack(side='left',padx=5);ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');self.next_button=ttk.Button(bar,text='Next',command=self.next_page,style='Accent.TButton');self.next_button.pack(side='right',padx=6);self.back_button=ttk.Button(bar,text='Back',command=lambda:self.show_page(self.page-1));self.back_button.pack(side='right');self.step_label=ttk.Label(bar,text='');self.step_label.pack(side='right',padx=5)
        self.widgets=[(w,int(w.grid_info()['row'])) for w in f.grid_slaves()];self.template_snapshot={k:self.get(k) for k in ('target','objective','offer','response','finish','thanks')}
        for v in self.fields.values():
            if not isinstance(v,tk.Text):v.trace_add('write',lambda *a:self.refresh_summary())
        self.fields['target'].trace_add('write',lambda *a:self.show_page(self.page));self.bind('<Configure>',self.resize_layout,add='+');self.bind('<MouseWheel>',self.scroll_form,add='+');self.bind('<Button-4>',self.scroll_form,add='+');self.bind('<Button-5>',self.scroll_form,add='+')
        if not labels:self.status.set('No characters in this project. Create or link an NPC in the character roster first, then reopen this wizard.')
        from wizard_drafts import DraftControls
        self.draft_controls=DraftControls(self,top,'basic_quest',self.capture_fields,self.restore_fields,lambda:dict(npcs=self.npcs,destinations=self.destinations,targets=self.targets))
        self.show_page(0);self.grab_set()
    def capture_fields(self):
        return dict(fields={k:self.get(k) for k in self.fields},items=self.item_ids,rewards=self.rewards,open_after=self.open_after.get(),starter=self.applied_starter)
    def restore_fields(self,data):
        from ftt.actors.npc_inventory import catalog,item_label
        self.item_ids=dict(data['items']);self.rewards=[tuple(r) for r in data['rewards']]
        for k,v in data['fields'].items():
            w=self.fields[k]
            if isinstance(w,tk.Text):w.delete('1.0','end');w.insert('1.0',v)
            else:w.set(v)
        self.applied_starter=data['starter'];self.open_after.set(data['open_after'])
        self.template_snapshot={k:self.get(k) for k in ('target','objective','offer','response','finish','thanks')}
        self.reward_tree.delete(*self.reward_tree.get_children())
        for n,count in self.rewards:self.reward_tree.insert('','end',text=item_label(n,catalog(self.owner.app.game_master).get(n)),values=(count,))
        self.show_page(0)

    def resize_layout(self,event):
        if event.widget is not self:return
        visible=bool(self.summary_panel.winfo_manager())
        if event.width>=900 and event.height>=620 and not visible:self.summary_panel.pack(side='right',fill='y',padx=(8,4),before=self.form_shell)
        elif (event.width<900 or event.height<620) and visible:self.summary_panel.pack_forget()
        self.status_label.configure(wraplength=max(300,event.width-40))
    def resize_form(self,canvas,win,width):
        canvas.itemconfigure(win,width=width)
        for label,offset in self.hints:label.configure(wraplength=max(160,width-35-offset))
        columns=3 if width>=690 else 2
        for i in range(3):self.gallery.columnconfigure(i,weight=1 if i<columns else 0,uniform='questtypes' if i<columns else '')
        for i,(_,card,_,desc) in enumerate(self.cards):
            card.grid_configure(row=i//columns,column=i%columns);desc.configure(wraplength=max(130,(width-45)//columns-20))
    def scroll_form(self,event):
        if isinstance(event.widget,(tk.Text,ttk.Combobox,ttk.Treeview)):return
        self.canvas.yview_scroll((-1 if getattr(event,'num',None)==4 or getattr(event,'delta',0)>0 else 1)*3,'units');return 'break'
    def refresh_summary(self):
        def short(s,limit=100):return s if len(s)<=limit else s[:limit-1]+'…'
        def name(label):return self.baseline['npcs'].get(self.npcs.get(label),{}).get('name',label or 'Choose a character')
        giver=name(self.get('speaker'));recipient=self.get('recipient');recipient=giver if recipient=='Same as quest giver' else name(recipient)
        task=self.get('objective').strip() or 'Describe the task'
        if self.get('target') in ('Collect items','Deliver supplied items'):task+='\n'+self.get('task_count')+' × '+self.get('task_item')
        elif self.get('target')=='Visit interior':task+='\n'+(self.get('destination') or 'Choose a destination')
        elif self.get('target').startswith('Death of '):task+='\n'+self.get('target')[9:]
        reward=f"{self.get('xp') or '0'} XP  ·  {self.get('caps') or '0'} caps";count=len(self.rewards)+int(self.item_ids.get('reward_item') is not None)
        if count:reward+=f'\n{count} item reward(s)'
        for key,value in [('name',self.get('name') or 'Untitled quest'),('accept',giver),('task',task),('finish',recipient),('reward',reward)]:self.summary_labels[key].configure(text=short(value))
    def choose_starter(self,name):
        if name==self.applied_starter:return
        previous=self.applied_starter;self.fields['starter'].set(name)
        if not self.apply_starter(confirm=any(self.get(k)!=v for k,v in self.template_snapshot.items())):self.fields['starter'].set(previous)
    def update_cards(self):
        for name,card,title,desc in self.cards:
            active=name==self.applied_starter;bg=SELECT if active else PANEL;card.configure(bg=bg,highlightbackground=ACC if active else BORDER);title.configure(bg=bg);desc.configure(bg=bg,fg=FG if active else MUTED)
    def show_page(self,page):
        if page!=self.page and self.npcs:self.status.set('')
        self.page=max(0,min(4,page));start,end=self.boundaries[self.page:self.page+2];target=self.get('target');hidden=set()
        if target!='Visit interior':hidden.add(self.field_rows['destination'])
        if target not in ('Collect items','Deliver supplied items'):hidden.update(self.field_rows[k] for k in ('task_item','task_count','custom_item'))
        elif target!='Deliver supplied items':hidden.add(self.field_rows['custom_item'])
        for w,row in self.widgets:
            if (start<=row<end and row not in hidden) or row==self.boundaries[-1]:w.grid()
            else:w.grid_remove()
        self.target_hint.configure(text=task_hint(target));self.update_cards();self.refresh_summary();self.canvas.yview_moveto(0);self.step_label.configure(text=f'{self.page+1} / 5');self.progress.configure(value=self.page+1);self.back_button.configure(state='normal' if self.page else 'disabled');self.next_button.configure(text='Create quest' if self.page==4 else 'Next: '+PAGES[self.page+1][0],state='normal' if self.npcs else 'disabled')
        self.steps_ui.show(self.page)
    def next_page(self):
        if self.page==4:self.save(open_graph=self.open_after.get())
        else:
            if self.page==0:
                if self.get('target') not in self.targets:self.status.set('Choose a specific completion target.');return
                if not self.get('name').strip() or not self.get('objective').strip():self.status.set('Enter a quest name and objective.');return
                if self.get('target')=='Visit interior' and self.get('destination') not in self.destinations:self.status.set('Choose an interior to visit.');return
                if self.get('target') in ('Collect items','Deliver supplied items'):
                    if self.item_ids.get('task_item') is None:self.status.set('Choose the required task item.');return
                    try:
                        if not 1<=int(self.get('task_count'))<=16777216:raise ValueError()
                    except ValueError:self.status.set('Enter a whole number of required items (at least 1).');return
            if self.page==1 and (self.get('speaker') not in self.npcs or not self.get('offer').strip() or not self.get('response').strip()):self.status.set('Choose the quest giver and enter both dialogue lines.');return
            if self.page==2:
                if not self.get('finish').strip() or not self.get('thanks').strip():self.status.set('Enter both completion dialogue lines.');return
                if self.get('recipient')!='Same as quest giver' and self.get('recipient') not in self.npcs:self.status.set('Choose who completes the quest.');return
                if self.get('target').startswith('Death of ') and self.targets[self.get('target')] in (self.npcs.get(self.get('speaker')),self.npcs.get(self.get('recipient'))):self.status.set('The bounty target cannot also offer or complete the quest. Choose another character.');return
            if self.page==3:
                try:self.prepare_review()
                except ValueError as exc:self.status.set(str(exc));return
            self.status.set('');self.show_page(self.page+1)
    def apply_starter(self,confirm=True):
        try:values=starter(self.get('starter'),self.targets)
        except ValueError as exc:self.status.set(str(exc));return False
        from tkinter import messagebox
        if confirm and not messagebox.askyesno('Change quest template?', 'Replace the objective and dialogue text with this template? Your quest name, characters, selected items and rewards are kept.',parent=self):return False
        for k,v in values.items():
            w=self.fields[k]
            if isinstance(w,tk.Text):w.delete('1.0','end');w.insert('1.0',v)
            else:w.set(v)
        self.applied_starter=self.get('starter');self.template_snapshot={k:self.get(k) for k in values};self.update_cards();self.refresh_summary();self.status.set('');return True
    def prepare_review(self):
        s,key=self.build_draft(validate_result=True)
        target=self.get('target');item=''
        if target in ('Collect items','Deliver supplied items'):
            from ftt.actors.npc_inventory import catalog,item_label
            n=self.item_ids['task_item'];label=item_label(n,catalog(self.owner.app.game_master).get(n))
            item=self.get('task_count')+' × '+((self.get('custom_item').strip() if target=='Deliver supplied items' else '') or label)
        rewards=self.get('xp')+' XP, '+self.get('caps')+' caps'
        from ftt.actors.npc_inventory import catalog,item_label
        n=self.item_ids.get('reward_item')
        if n is not None:rewards+='; '+self.get('reward_count')+' × '+item_label(n,catalog(self.owner.app.game_master).get(n))
        for n,count in self.rewards:rewards+='; '+str(count)+' × '+item_label(n,catalog(self.owner.app.game_master).get(n))
        text=review(s,key,self.npcs[self.get('speaker')],self.npcs.get(self.get('recipient')),target,item,self.get('destination') if target=='Visit interior' else '',rewards)
        self.review_text.configure(state='normal');self.review_text.delete('1.0','end');self.review_text.insert('1.0',text);self.review_text.tag_configure('section',foreground=ACC,font=('TkDefaultFont',11,'bold'));self.review_text.tag_configure('warn',foreground=WARNING);self.review_text.tag_configure('ok',foreground=SUCCESS);
        for i,line in enumerate(text.splitlines(),1):
            tag='section' if i==1 or line.startswith(('ACCEPT','TASK','COMPLETE','REWARD')) else 'warn' if line.startswith('WARNING') else 'ok' if line.startswith('Validation passed') else None
            if tag:self.review_text.tag_add(tag,f'{i}.0',f'{i}.end')
        self.review_text.configure(state='disabled')
    def branch_templates(self):
        from ftt.narrative.quest_branch_templates_ui import BranchWizard
        return BranchWizard(self.owner,self)

    def sequence(self,templates=False):
        from ftt.narrative.quest_sequence_ui import SequenceWizard
        owner=self.owner;values={k:self.get(k) for k in ('name','speaker','offer','response','xp','caps')};rewards=list(self.rewards);markers=self.get('markers');item=self.item_ids.get('reward_item')
        if item is not None:
            try:
                count=int(self.get('reward_count'))
                if not 1<=count<=2147483647:raise ValueError()
                rewards.insert(0,(item,count))
            except ValueError:self.status.set('Enter a valid reward quantity before switching.');return
        if len(rewards)>32:self.status.set('Multi-step quests support up to 32 item reward rows.');return
        self.destroy();w=SequenceWizard(owner)
        for source,dest in [('name','name'),('speaker','giver'),('offer','offer'),('response','reply'),('xp','xp'),('caps','caps')]:w.vars[dest].set(values[source])
        w.rewards=rewards;w.refresh_rewards();w.markers.set(markers);w.status.set('Quest setup and rewards copied. Add your tasks in order on the next page.');
        if templates:w.open_templates()
        return w

    def get(self,key):
        w=self.fields[key];return w.get('1.0','end-1c') if isinstance(w,tk.Text) else w.get()
    def blank(self):
        from narrative_ui import EditDialog
        owner=self.owner;self.destroy();EditDialog(owner,'quests',None)
    def build_draft(self,validate_result=True):
        if self.world is not self.owner.app.world or self.baseline!=state(self.world):raise ValueError('Project changed. Reopen guided creation.')
        if self.get('target') not in self.targets:raise ValueError('Choose a specific completion target.')
        if self.get('target')=='Visit interior' and self.get('destination') not in self.destinations:raise ValueError('Choose an interior to visit')
        if self.get('recipient')!='Same as quest giver' and self.get('recipient') not in self.npcs:raise ValueError('Choose the completion NPC.')
        for key,label,minimum in [('xp','Experience reward',0),('caps','Caps reward',0),('reward_count','Reward quantity',1)]:
            if key=='reward_count' and self.item_ids.get('reward_item') is None:continue
            try:
                if not minimum<=int(self.get(key))<=2147483647:raise ValueError()
            except ValueError:raise ValueError(label+' must be a whole number of '+('at least 1.' if minimum else '0 or more.'))
        return build(self.world,self.get('name'),self.npcs.get(self.get('speaker')),self.get('objective'),self.get('offer'),self.get('response'),self.get('finish'),self.get('thanks'),int(self.get('xp')),self.npcs.get(self.get('recipient')),self.targets.get(self.get('target')),item_mode=self.get('target') if self.get('target') in ('Collect items','Deliver supplied items') else None,task_item=self.item_ids.get('task_item'),task_count=int(self.get('task_count')) if self.get('target') in ('Collect items','Deliver supplied items') else 1,caps=int(self.get('caps')),reward_item=self.item_ids.get('reward_item'),reward_count=int(self.get('reward_count')) if self.item_ids.get('reward_item') is not None else 1,master=self.owner.app.game_master,rewards=self.rewards,custom_item_name=self.get('custom_item').strip() if self.get('target')=='Deliver supplied items' else None,visit_target=self.destinations.get(self.get('destination')) if self.get('target')=='Visit interior' else None,markers=self.get('markers'),validate_result=validate_result)
    @timed("Guided quest creation")
    def save(self,open_graph=True):
        try:
            s,key=self.build_draft(validate_result=False)
            self.owner.commit(s,'Create guided quest',self.world)
        except ValueError as exc:self.status.set(str(exc));return
        owner=self.owner;self.draft_controls.committed();self.destroy();owner.trees['quests'].selection_set(key);owner.trees['quests'].see(key)
        if open_graph:owner.open_graph('quests')

class PersistentScriptEditor(EditorWindow):
    def __init__(self,owner,key):
        super().__init__(owner);self.owner=owner;self.world=owner.app.world;self.baseline=deepcopy(state(self.world));self.key=key;q=self.baseline['quests'][key];self.title('Persistent quest script • '+q['name']);self.geometry('800x650');self.minsize(640,510)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Persistent variables (short, long, float, string_var, array_var)',font=('TkDefaultFont',11,'bold')).pack(anchor='w');ttk.Label(f,text='Append declarations; existing slots are fixed for save compatibility. Variables start at zero.').pack(anchor='w',pady=4)
        self.decl=tk.Text(f,height=5,bg=PANEL,fg=FG,insertbackground=FG,undo=True);self.decl.pack(fill='x');self.decl.insert('1.0','\n'.join(r['type']+' '+r['name'] for r in variables(q)))
        ttk.Label(f,text='GameMode body (runs repeatedly while quest is active)',font=('TkDefaultFont',11,'bold')).pack(anchor='w',pady=(12,0));ttk.Label(f,text='Use Set, If / EndIf and quest commands. Experimental NVForever Let supports Ar_List, Ar_Size and sv_Length. See Gameplay Studio for examples.',wraplength=730).pack(anchor='w',pady=4)
        self.body=tk.Text(f,bg=PANEL,fg=FG,insertbackground=FG,undo=True,height=12);self.body.pack(fill='both',expand=True);self.body.insert('1.0',compile_topic(q.get('script',{}),self.baseline,scope=key)[0]);self.status=tk.StringVar(self);ttk.Label(f,textvariable=self.status,style='Hint.TLabel',wraplength=740).pack(fill='x',pady=6)
        bar=ttk.Frame(self,padding=10);bar.pack(side='bottom',fill='x');ttk.Button(bar,text='Validate',command=self.check).pack(side='left');ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');ttk.Button(bar,text='Save to project',command=self.save,style='Accent.TButton').pack(side='right',padx=6);self.grab_set()
    def check(self):
        try:
            if self.world is not self.owner.app.world or self.baseline!=state(self.world):raise ValueError('Project changed. Reopen the script editor.')
            s=deepcopy(self.baseline);update_script(s,self.key,self.decl.get('1.0','end-1c'),self.body.get('1.0','end-1c'));p=dict(compile_script(self.key,s));self.status.set(__import__("native_quest_source").status(s["quests"][self.key],len(p["SCDA"])));return s
        except ValueError as exc:self.status.set(str(exc));return None
    def save(self):
        s=self.check()
        if s is not None:
            try:self.owner.commit(s,'Save persistent quest script',self.world);self.destroy()
            except ValueError as exc:self.status.set(str(exc))
