"""Single quest creation entry point; existing editors remain authoritative."""
from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow, center_dialog
from narrative import state, story_quests
from guided_workflows import scope
from ftt.narrative.quest_starters import STARTERS
from ftt.narrative.quest_journeys import JOURNEYS
from ftt.narrative.quest_branch_templates import TEMPLATES
from ftt.narrative.quest_visuals import QuestDiagram,template_diagram,open_diagram

@dataclass(frozen=True)
class Template:
    kind: str
    name: str
    category: str
    description: str
    detail: str


def catalog():
    basic = [Template('basic', name, 'Combat' if name.startswith('Bounty') else 'Basic', row[1], 'One main task · acceptance and completion dialogue') for name,row in STARTERS.items()]
    sequence = [Template('sequence', name, 'Combat' if name in ('Bounty trail','Clear the outpost') else 'Multi-step', row[0], f'{len(row[3])} ordered objectives · {row[1]} XP / {row[2]} caps suggested') for name,row in JOURNEYS.items()]
    branch = [Template('branch', name, 'Branching', row[0], f'Two exclusive routes · shared conclusion · {row[1]} XP / {row[2]} caps suggested') for name,row in TEMPLATES.items()]
    return (*basic,*sequence,*branch,Template('custom','Custom multi-step quest','Custom','Design your own sequence of conversations, visits, handovers and defeat objectives.','Start with an empty task list.'),Template('blank','Blank advanced quest','Custom','Create quest records directly without a guided template.','Manual stages and objectives; dialogue and scripts are authored separately.'))


class QuestGallery(EditorWindow):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner=owner; self.app=owner.app; self.world=self.app.world; self.project_scope=scope(self.app)
        self.creation_task='quest'; self.active_editor=None; self.closing=False; self.after_token=None
        self.title('Quest Studio • Create a quest'); self.geometry('880x580'); self.minsize(680,480)
        self.entries={str(i):row for i,row in enumerate(catalog())}
        outer=ttk.Frame(self,padding=14);outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='Create a quest',style='Title.TLabel').pack(anchor='w')
        ttk.Label(outer,text='Choose a starting template. Every objective, contact and reward can be edited before creation.',style='Hint.TLabel',wraplength=640).pack(fill='x',pady=(3,10))
        bar=ttk.Frame(outer);bar.pack(side='bottom',fill='x',pady=(8,0))
        ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');self.launch_button=ttk.Button(bar,text='Use template',style='Accent.TButton',command=self.launch);self.launch_button.pack(side='right',padx=6)
        self.status=tk.StringVar(self);ttk.Label(outer,textvariable=self.status,style='Hint.TLabel',wraplength=630).pack(side='bottom',fill='x',pady=4)
        filters=ttk.Frame(outer);filters.pack(fill='x',pady=(0,8));self.category=tk.StringVar(self,value='All templates');self.search=tk.StringVar(self)
        ttk.Label(filters,text='Type').pack(side='left');ttk.Combobox(filters,textvariable=self.category,values=('All templates','Basic','Multi-step','Branching','Combat','Custom'),state='readonly',width=17).pack(side='left',padx=(5,12));ttk.Label(filters,text='Search').pack(side='left');ttk.Entry(filters,textvariable=self.search).pack(side='left',fill='x',expand=True,padx=5)
        self.count=tk.StringVar(self);ttk.Label(filters,textvariable=self.count,style='Hint.TLabel').pack(side='right')
        body=ttk.Frame(outer);body.pack(fill='both',expand=True)
        left=ttk.Frame(body);left.pack(side='left',fill='both',expand=True)
        self.tree=ttk.Treeview(left,columns=('category',),show='tree headings',selectmode='browse');self.tree.heading('#0',text='Template');self.tree.heading('category',text='Type');self.tree.column('#0',width=225,minwidth=140);self.tree.column('category',width=85,minwidth=70,stretch=False)
        scroll=ttk.Scrollbar(left,orient='vertical',command=self.tree.yview);scroll.pack(side='right',fill='y');self.tree.configure(yscrollcommand=scroll.set);self.tree.pack(fill='both',expand=True)
        right=ttk.Frame(body,padding=(14,4,0,0),width=260);right.pack(side='right',fill='y');right.pack_propagate(False)
        self.title_text=tk.StringVar(self);self.description=tk.StringVar(self);self.detail=tk.StringVar(self)
        ttk.Label(right,text='TEMPLATE DETAILS',style='Hint.TLabel').pack(anchor='w',pady=(0,8))
        ttk.Label(right,textvariable=self.title_text,style='Section.TLabel',wraplength=240).pack(anchor='w',fill='x')
        ttk.Label(right,textvariable=self.description,wraplength=240,justify='left').pack(anchor='w',fill='x',pady=8)
        ttk.Label(right,textvariable=self.detail,style='Hint.TLabel',wraplength=240,justify='left').pack(anchor='w',fill='x')
        ttk.Label(right,text='PLAYER JOURNEY',style='Hint.TLabel').pack(anchor='w',pady=(7,2))
        self.preview_button=ttk.Button(right,text='View full quest flow…',command=self.preview);self.preview_button.pack(fill='x',pady=(0,4))
        self.diagram=QuestDiagram(right,height=110,vertical=True);self.diagram.pack(fill='both',expand=True)
        for v in (self.category,self.search):v.trace_add('write',self.refresh)
        self.tree.bind('<<TreeviewSelect>>',self.select);self.tree.bind('<Return>',lambda e:self.launch());self.tree.bind('<Double-Button-1>',lambda e:self.launch() if self.tree.identify_row(e.y) else None)
        self.bind('<Escape>',lambda e:self.destroy());self.refresh();center_dialog(self,owner);self.grab_set()
    def refresh(self,*_):
        old=self.tree.selection();q=self.search.get().strip().casefold();cat=self.category.get();ids=[]
        self.tree.delete(*self.tree.get_children())
        for key,row in self.entries.items():
            if cat!='All templates' and row.category!=cat:continue
            if q and q not in (' '.join((row.name,row.description,row.category))).casefold():continue
            self.tree.insert('','end',iid=key,text=row.name,values=(row.category,));ids.append(key)
        self.count.set(f'{len(ids)} shown')
        if ids:self.tree.selection_set(old[0] if old and old[0] in ids else ids[0])
        self.select()
    def select(self,event=None):
        sel=self.tree.selection();row=self.entries[sel[0]] if sel else None
        self.title_text.set(row.name if row else 'No matching templates');self.description.set(row.description if row else 'Change the search or template type.');self.detail.set(row.detail if row else '')
        self.launch_button.configure(state='normal' if row else 'disabled',text='Open editor' if row and row.kind in ('custom','blank') else 'Use template')
        self.preview_button.configure(state='normal' if row else 'disabled');self.diagram.show(template_diagram(row) if row else None,'No template selected.')
    def preview(self):
        sel=self.tree.selection()
        if sel:
            row=self.entries[sel[0]];return open_diagram(self,row.name,template_diagram(row),'Template example: assign characters, locations and items in the next editor. Scroll to see the entire journey.')
    def launch(self):
        sel=self.tree.selection()
        if not sel:return
        if self.world is not self.app.world or self.project_scope!=scope(self.app):self.status.set('Project changed. Close and reopen Quest Studio.');return
        row=self.entries[sel[0]]
        if self.active_editor is not None and self.active_editor.winfo_exists():self.active_editor.lift();return self.active_editor
        self.before=set(story_quests(state(self.world)));self.previous=set(self.owner.winfo_children());self.grab_release()
        if row.kind=='basic':
            from ftt.narrative.quest_builder_ui import QuestBuilder
            w=QuestBuilder(self.owner);w.fields['starter'].set(row.name)
            if not w.apply_starter(confirm=False):
                # A bounty without an eligible actor must not silently become a conversation quest.
                note=w.status.get();w.destroy();self.status.set(note);self.grab_set();return
        elif row.kind in ('sequence','custom'):
            from ftt.narrative.quest_sequence_ui import SequenceWizard
            w=SequenceWizard(self.owner)
        elif row.kind=='branch':
            from ftt.narrative.quest_branch_templates_ui import BranchWizard
            w=BranchWizard(self.owner,initial_template=row.name)
        else:
            from narrative_ui import EditDialog
            w=EditDialog(self.owner,'quests',None)
        self.withdraw();self.track(w)
        if row.kind=='sequence':w.open_templates(initial=row.name)
        return w
    def track(self,w):
        self.active_editor=w
        def closed(e):
            if e.widget is w and self.winfo_exists() and not self.closing:
                self.after_token=self.after_idle(self.child_closed)
        w.bind('<Destroy>',closed,add='+')
    def child_closed(self):
        self.after_token=None;self.active_editor=None
        if self.closing or not self.winfo_exists():return
        if self.world is not self.app.world or self.project_scope!=scope(self.app) or set(story_quests(state(self.world)))!=self.before:self.destroy();return
        # Basic wizard can hand off to another wizard without creating a record.
        from ftt.narrative.quest_builder_ui import QuestBuilder
        from ftt.narrative.quest_sequence_ui import SequenceWizard
        from ftt.narrative.quest_branch_templates_ui import BranchWizard
        from narrative_ui import EditDialog
        for w in self.owner.winfo_children():
            if w not in self.previous and isinstance(w,(QuestBuilder,SequenceWizard,BranchWizard,EditDialog)):
                self.track(w);return
        self.deiconify();self.lift();self.grab_set()
    def destroy(self):
        self.closing=True
        if self.after_token is not None:
            self.after_cancel(self.after_token);self.after_token=None
        if self.active_editor is not None and self.active_editor.winfo_exists():self.active_editor.destroy()
        super().destroy()
