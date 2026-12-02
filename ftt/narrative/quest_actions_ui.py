"""Visual and source-based result-action authoring; native compilation inspector."""
from copy import deepcopy,copy
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from design_ui import BG, FG, PANEL
from window_policy import EditorWindow
from narrative import state
from ftt.narrative.quest_actions import KINDS,COMMANDS,source,compile_topic,parse_source,SOURCE_ONLY,CONTROL
from ftt.gameplay.native_script import FUNCTIONS,QUERIES
import re


class ActionEditor(EditorWindow):
    def __init__(self,owner,s,q,topic,apply,context=None,master=None,attached=False,world=None,app=None):
        super().__init__(owner);self.parent_state=s;self.s=copy(s);self.s['script_items']=dict(s.get('script_items',{}));self.master_data=master;self.rows=deepcopy(topic.get('actions',[]));self.apply=apply
        self.app=app;self.context=context;self.attached=attached;self.world=world;self.title('Quest actions • '+topic['name']);self.geometry('780x560');self.minsize(620,430)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text=context or 'Run these actions in order when the NPC finishes speaking.',style='Hint.TLabel',wraplength=700).pack(anchor='w')
        from narrative import is_background_script
        self.quests={v['name']+' ['+v['edid']+']'+(' — Background script' if is_background_script(v) else ''):k for k,v in s['quests'].items()}
        self.kind=tk.StringVar(value=KINDS[1]);self.quest=tk.StringVar(value=next((a for a,b in self.quests.items() if b==q),next(iter(self.quests),'')));self.index=tk.StringVar()
        row=ttk.Frame(f);row.pack(fill='x',pady=8)
        for label,var,values,width in [('Action',self.kind,KINDS,22),('Quest',self.quest,list(self.quests),32),('Stage / objective',self.index,[],12)]:
            col=ttk.Frame(row);col.pack(side='left',padx=(0,6),fill='x',expand=True);ttk.Label(col,text=label).pack(anchor='w');cb=ttk.Combobox(col,textvariable=var,values=values,state='readonly',width=width);cb.pack(fill='x');cb.bind('<MouseWheel>',lambda e:'break')
            if var is self.index:self.index_cb=cb
            else:cb.bind('<<ComboboxSelected>>',self.targets)
        self.add_button=ttk.Button(row,text='Add',command=self.add);self.add_button.pack(side='left',anchor='s')
        self.list=tk.Listbox(f,height=8,bg=PANEL,fg=FG,selectbackground='#39566e',exportselection=False);self.list.pack(fill='both',expand=True)
        row=ttk.Frame(f);row.pack(fill='x',pady=6)
        self.edit_buttons=[]
        for label,fn in [('Move up',lambda:self.move(-1)),('Move down',lambda:self.move(1)),('Remove',self.remove)]:
            b=ttk.Button(row,text=label,command=fn);b.pack(side='left',padx=3);self.edit_buttons.append(b)
        if master is not None:
            for label,kind in [('Give item…','Give item'),('Take item…','Take item')]:
                b=ttk.Button(row,text=label,command=lambda k=kind:self.pick_item(k));b.pack(side='left',padx=3);self.edit_buttons.append(b)
        srcbar=ttk.Frame(f);srcbar.pack(fill='x');self.mode_label=ttk.Label(srcbar,text='Native result script (End)');self.mode_label.pack(side='left');ttk.Button(srcbar,text='Edit source…',command=self.edit_source).pack(side='right');self.preview=tk.Text(f,height=6,bg=PANEL,fg=FG,wrap='none');self.preview.pack(fill='x')
        ttk.Label(f,text='To complete/fail a quest, set a stage marked complete/fail. For a non-start-enabled quest, use a topic in an already active quest to start it.',style='Hint.TLabel',wraplength=700).pack(anchor='w',pady=6)
        row=ttk.Frame(f);row.pack(fill='x');ttk.Button(row,text='Cancel',command=self.destroy).pack(side='right');ttk.Button(row,text='Apply actions',command=self.save,style='Accent.TButton').pack(side='right',padx=6)
        self.targets();self.refresh();self.grab_set()
        self.bind("<Destroy>",lambda e:owner.grab_set() if e.widget is self and owner.winfo_exists() else None,add="+")
    def pick_item(self,kind):
        if self.source_only():return
        from ftt.narrative.quest_item_picker import QuestItemPicker
        from ftt.gameplay.script_inventory import register,project_options
        def apply(n,count):
            previous=dict(self.s['script_items'])
            try:
                register(self.s,n,self.master_data,self.world);row=dict(kind=kind,item=n,count=count);source({'actions':self.rows+[row]},self.s,attached=self.attached)
            except ValueError:self.s['script_items']=previous;raise
            self.rows.append(row);self.refresh(len(self.rows)-1)
        return QuestItemPicker(self,self.master_data,apply,with_quantity=True,project=self.s,registry_items=project_options(self.world) if self.world is not None else None,app=self.app,registry_provider=project_options,creation_types=__import__('ftt.gameplay.script_inventory', fromlist=["*"]).TYPES)
    def edit_source(self):return SourceEditor(self)
    def targets(self,event=None):
        if self.quest.get() not in self.quests:
            self.index_cb.configure(values=[],state='disabled');self.index.set('');return
        coll=COMMANDS[self.kind.get()][1];q=self.s['quests'][self.quests[self.quest.get()]]
        vals=[str(r['index'])+' | '+r['text'] for r in q[coll]] if coll else []
        self.index_cb.configure(values=vals,state='readonly' if vals else 'disabled');self.index.set(vals[0] if vals else '')
    def add(self):
        if self.source_only() or self.quest.get() not in self.quests:return
        try:
            coll=COMMANDS[self.kind.get()][1];idx=int(self.index.get().split(' | ',1)[0]) if coll else None
            row=dict(kind=self.kind.get(),quest=self.quests[self.quest.get()],index=idx);source({'actions':self.rows+[row]},self.s,attached=self.attached);self.rows.append(row);self.refresh(len(self.rows)-1)
        except ValueError as exc:messagebox.showerror('Quest action',str(exc),parent=self)
    def source_only(self):return any(r.get('kind') in SOURCE_ONLY for r in self.rows)
    def refresh(self,sel=None):
        self.list.delete(0,'end')
        locked=self.source_only()
        for b in [self.add_button,*self.edit_buttons]:b.configure(state='disabled' if locked else 'normal')
        if not self.quests:self.add_button.configure(state='disabled')
        self.mode_label.configure(text='Conditional / advanced script • Edit source to modify' if locked else ('Native event script' if self.context else 'Native result script (End)'))
        try:src=source({'actions':self.rows},self.s,attached=self.attached)
        except ValueError as exc:src=str(exc)
        if locked:
            for line in src.splitlines():self.list.insert('end',line)
        else:
            for row in self.rows:
                if row['kind'] in ('Give item','Take item'):
                    from ftt.gameplay.script_inventory import label
                    self.list.insert('end',f'{row["kind"]} — {label(self.s,row["item"])} × {row["count"]}')
                else:self.list.insert('end',row['kind']+' — '+self.s['quests'].get(row['quest'],{}).get('name','Missing quest')+(' / '+str(row['index']) if row['index'] is not None else ''))
        if sel is not None and 0<=sel<len(self.rows):self.list.selection_set(sel)
        self.preview.configure(state='normal');self.preview.delete('1.0','end');self.preview.insert('1.0',src);self.preview.configure(state='disabled')
    def move(self,delta):
        if self.source_only() or not self.list.curselection():return
        i=self.list.curselection()[0];j=i+delta
        if 0<=j<len(self.rows):self.rows[i],self.rows[j]=self.rows[j],self.rows[i];self.refresh(j)
    def remove(self):
        if not self.source_only() and self.list.curselection():i=self.list.curselection()[0];self.rows.pop(i);self.refresh(min(i,len(self.rows)-1))
    def save(self):
        previous=self.parent_state.get('script_items')
        try:
            source({'actions':self.rows},self.s,attached=self.attached)
            if self.s['script_items']:self.parent_state['script_items']=dict(self.s['script_items'])
            self.apply(deepcopy(self.rows));self.destroy()
        except ValueError as exc:
            if previous is None:self.parent_state.pop('script_items',None)
            else:self.parent_state['script_items']=previous
            messagebox.showerror('Quest actions',str(exc),parent=self)


class SourceEditor(EditorWindow):
    """Text authoring for the supported native result-script subset."""
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner;self.s=owner.s
        self.title('Native quest action source');self.geometry('780x550');self.minsize(600,420)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Edit quest commands and conditional expressions. Applying stores stable project references; comments and formatting are not retained. Declare variables in Quests > Persistent script, then use QuestEditorID.VariableName here.',style='Hint.TLabel',wraplength=710).pack(anchor='w')
        row=ttk.Frame(f);row.pack(fill='x',pady=6)
        self.command=tk.StringVar(value='SetStage');self.quest=tk.StringVar(value=owner.quest.get())
        for label,var,values in [('Command',self.command,[*FUNCTIONS,'If / EndIf','Stage not done guard','ElseIf','Else','EndIf','Return','RewardXP','Set variable']),('Project quest',self.quest,list(owner.quests))]:
            col=ttk.Frame(row);col.pack(side='left',fill='x',expand=True,padx=(0,6));ttk.Label(col,text=label).pack(anchor='w');cb=ttk.Combobox(col,textvariable=var,values=values,state='readonly');cb.pack(fill='x');cb.bind('<MouseWheel>',lambda e:'break')
        ttk.Button(row,text='Insert command',command=self.insert_command).pack(side='left',anchor='s')
        if owner.master_data is not None:
            items=ttk.Frame(f);items.pack(fill='x',pady=(0,5))
            for label,cmd in [('Insert give item…','AddItem'),('Insert take item…','RemoveItem')]:ttk.Button(items,text=label,command=lambda c=cmd:self.pick_item(c)).pack(side='left',padx=(0,5))
        self.editor=tk.Text(f,bg=PANEL,fg=FG,insertbackground=FG,wrap='none',undo=True);self.editor.pack(fill='both',expand=True)
        self.editor.tag_configure('command',foreground='#78b9ff');self.editor.tag_configure('number',foreground='#d5b573');self.editor.tag_configure('comment',foreground='#86a58c')
        self.editor.insert('1.0',source({'actions':owner.rows},self.s,attached=owner.attached) if self._valid_owner() else '');self.editor.bind('<KeyRelease>',self.highlight);self.highlight()
        self.status=tk.StringVar(value='Queries: GetStage, GetStageDone, GetQuestRunning, GetQuestCompleted, GetObjectiveCompleted / Displayed. Use If / ElseIf / Else / EndIf, arithmetic and comparisons. Player.AddItem / RemoveItem / GetItemCount accept registered quest items by Editor ID (including Caps001). Rewards repeat unless guarded.')
        ttk.Label(f,textvariable=self.status,wraplength=710,style='Hint.TLabel').pack(fill='x',pady=6)
        row=ttk.Frame(f);row.pack(fill='x');ttk.Button(row,text='Validate',command=self.check).pack(side='left');ttk.Button(row,text='Cancel',command=self.destroy).pack(side='right');ttk.Button(row,text='Apply source',command=self.apply,style='Accent.TButton').pack(side='right',padx=6)
        self.grab_set();self.bind('<Destroy>',lambda e:owner.grab_set() if e.widget is self and owner.winfo_exists() else None,add='+')
    def pick_item(self,cmd):
        from ftt.narrative.quest_item_picker import QuestItemPicker
        from ftt.gameplay.script_inventory import register,label,project_options
        def apply(n,count):
            previous=dict(self.s['script_items'])
            try:register(self.s,n,self.owner.master_data,self.owner.world)
            except ValueError:self.s['script_items']=previous;raise
            self.editor.insert('insert',f'Player.{cmd} {label(self.s,n)} {count}\n');self.highlight()
        return QuestItemPicker(self,self.owner.master_data,apply,with_quantity=True,project=self.s,registry_items=project_options(self.owner.world) if self.owner.world is not None else None,app=self.owner.app,registry_provider=project_options,creation_types=__import__('ftt.gameplay.script_inventory', fromlist=["*"]).TYPES)
    def _valid_owner(self):
        try:source({'actions':self.owner.rows},self.s,attached=self.owner.attached);return True
        except ValueError:return False
    def highlight(self,event=None):
        for tag in ('command','number','comment'):self.editor.tag_remove(tag,'1.0','end')
        for i,line in enumerate(self.editor.get('1.0','end-1c').splitlines(),1):
            text,sep,comment=line.partition(';')
            for m in re.finditer(r'\b[A-Za-z][A-Za-z0-9_]*\b|\b[0-9]+\b',text):
                word=m.group();tag='command' if word.casefold() in {k.casefold() for k in (*FUNCTIONS,*QUERIES,*CONTROL,'RewardXP','Set','to','AddItem','RemoveItem','GetItemCount','Player')} else 'number' if word.isdecimal() else None
                if tag:self.editor.tag_add(tag,f'{i}.{m.start()}',f'{i}.{m.end()}')
            if sep:self.editor.tag_add('comment',f'{i}.{len(text)}',f'{i}.end')
    def insert_command(self):
        cmd=self.command.get();args=[];q=self.s['quests'].get(self.owner.quests.get(self.quest.get()))
        if q is None and cmd not in ('Else','EndIf','Return','RewardXP'):
            self.status.set('This command requires a project quest. Create one or enter an inventory or player action directly.');return
        if cmd=='If / EndIf':line=f'If GetQuestRunning {q["edid"]} == 1\n    ; insert actions here\nEndIf'
        elif cmd=='Stage not done guard':
            stages=q['stages']
            if not stages:self.status.set('Create a quest stage first.');return
            n=stages[0]['index'];line=f'If GetStageDone {q["edid"]} {n} == 0\n    SetStage {q["edid"]} {n}\n    ; insert one-time actions here; choose the correct stage\nEndIf'
        elif cmd=='ElseIf':line=f'ElseIf GetQuestRunning {q["edid"]} == 0'
        elif cmd in ('Else','EndIf','Return'):line=cmd
        elif cmd=='Set variable':
            from ftt.narrative.persistent_quests import variables
            rows=variables(q)
            if not rows:self.status.set('Declare a variable in this quest’s Persistent script first.');return
            line=f'Set {q["edid"]}.{rows[0]["name"]} to 1'
        elif cmd=='RewardXP':line='RewardXP 100 ; guard against repeat rewards'
        else:line=None
        if line is not None:self.editor.insert('insert',line+'\n');self.highlight();return
        n=FUNCTIONS[cmd][1]
        if n:
            rows=q['stages' if n==1 else 'objectives']
            if not rows:self.status.set('Create the target stage or objective first.');return
            args=[str(rows[0]['index'])]+(['1'] if n==2 else [])
        line=' '.join([cmd,q['edid'],*args]);self.editor.insert('insert',line+'\n');self.highlight()
    def check(self):
        try:
            rows=parse_source(self.editor.get('1.0','end-1c'),self.s,attached=self.owner.attached);_,result=compile_topic({'actions':rows},self.s,attached=self.owner.attached);self.status.set(f'Valid: {len(rows)} actions, {len(result.code)} native bytes, {len(result.refs)} references.'+(' XP rewards repeat unless protected by quest state; review your guard.' if any(r['kind']=='Award XP' for r in rows) else ''));return rows
        except ValueError as exc:self.status.set(str(exc));return None
    def apply(self):
        rows=self.check()
        if rows is not None:self.owner.rows=rows;self.owner.refresh();self.destroy()


class CompilationWindow(EditorWindow):
    def __init__(self,owner):
        super().__init__(owner);self.baseline=deepcopy(state(owner.app.world))
        self.title('Quest scripts • Native compiler');self.geometry('880x620');self.minsize(680,500)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Integrated quest script compiler',font=('TkDefaultFont',13,'bold')).pack(anchor='w')
        ttk.Label(f,text='Quest actions compile automatically during ordinary publishing. No external editor or compilation file is needed. Inspect generated source and native bytecode here. Edit actions through the Dialogue Graph or Quest stage editor.',wraplength=790,justify='left').pack(fill='x',pady=8)
        self.items=[(qk,t,q,d) for qk,q in self.baseline['quests'].items() for t,d in q['topics'].items() if d.get('actions')]
        self.items.extend((qk,str(r['index']),q,{**r,'edid':f"Stage {r['index']}",'name':r['text']}) for qk,q in self.baseline['quests'].items() for r in q['stages'] if r.get('actions'));self.list=tk.Listbox(f,height=8,bg=PANEL,fg=FG,selectbackground='#39566e',exportselection=False);self.list.pack(fill='both',expand=True)
        self.preview=tk.Text(f,height=10,bg=PANEL,fg=FG,wrap='word');self.preview.pack(fill='both',expand=True,pady=6);self.list.bind('<<ListboxSelect>>',self.select)
        self.status=tk.StringVar();ttk.Label(f,textvariable=self.status,style='Hint.TLabel',wraplength=790).pack(anchor='w')
        bar=ttk.Frame(f);bar.pack(fill='x',pady=6);ttk.Button(bar,text='Copy selected source',command=self.copy_source).pack(side='left');ttk.Button(bar,text='Close',command=self.destroy).pack(side='right')
        good=0
        for qk,t,q,d in self.items:
            try:compile_topic(d,self.baseline);label='Ready';good+=1
            except ValueError:label='Error'
            self.list.insert('end',label+' • '+q['edid']+' / '+d['edid']+' — '+d['name'])
        self.status.set(f'{good}/{len(self.items)} scripts ready for automatic compilation.');
        if self.items:self.list.selection_set(0)
        self.select();self.grab_set()
    def selected_source(self):
        return source(self.items[self.list.curselection()[0]][3],self.baseline) if self.list.curselection() else ''
    def select(self,event=None):
        self.preview.configure(state='normal');self.preview.delete('1.0','end')
        if self.list.curselection():
            try:
                src,r=compile_topic(self.items[self.list.curselection()[0]][3],self.baseline)
                refs='\n'.join(f'{i}: {((self.baseline["quests"].get(k) or self.baseline.get("quest_items",{}).get(k) or {}).get("edid",k) if isinstance(k,str) else f"{k:08X}")}' for i,k in enumerate(r.refs,1))
                self.preview.insert('1.0',src+'\n\nNative bytecode ('+str(len(r.code))+' bytes):\n'+r.code.hex(' ')+'\n\nReference table (resolved on publish):\n'+refs)
            except ValueError as exc:self.preview.insert('1.0',str(exc))
        self.preview.configure(state='disabled')
    def copy_source(self):
        try:src=self.selected_source()
        except ValueError as exc:self.status.set(str(exc));return
        if src:self.clipboard_clear();self.clipboard_append(src);self.status.set('Selected result script copied.')
