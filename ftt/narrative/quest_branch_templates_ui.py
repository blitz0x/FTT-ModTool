"""Guided branch template authoring with a fixed action bar and editable route fields."""
import tkinter as tk
from tkinter import ttk
from ftt.narrative.quest_visuals import QuestDiagram,native_diagram
from copy import deepcopy
from window_policy import EditorWindow, center_dialog
from design_ui import ScrollPanel
from narrative import state
from dark_dialogs import messagebox
from ftt.narrative.quest_branch_templates import TEMPLATES, template, build_branch

class BranchWizard(EditorWindow):
    def __init__(self,owner,parent=None,initial_template=None):
        super().__init__(owner);self.owner=owner;self.parent=parent;self.world=owner.app.world;self.baseline=deepcopy(state(self.world));self.master_data=owner.app.game_master
        self.title('Create a branching quest');self.geometry('940x720');self.minsize(680,500)
        self.npcs={f'{n["name"]} [{n["edid"]}]':k for k,n in self.baseline['npcs'].items()};self.labels={v:k for k,v in self.npcs.items()}
        outer=ttk.Frame(self,padding=12);outer.pack(fill='both',expand=True)
        ttk.Label(outer,text='Create a branching quest',style='Title.TLabel').pack(anchor='w')
        ttk.Label(outer,text='Two exclusive routes, each with two tasks, followed by a shared conclusion.',style='Hint.TLabel',wraplength=640).pack(anchor='w',pady=(3,8))
        row=ttk.Frame(outer);row.pack(fill='x',pady=(0,8));self.selection=tk.StringVar(self,value=initial_template if initial_template in TEMPLATES else next(iter(TEMPLATES)));ttk.Label(row,text='Template').pack(side='left');ttk.Combobox(row,textvariable=self.selection,values=list(TEMPLATES),state='readonly').pack(side='left',fill='x',expand=True,padx=8);ttk.Button(row,text='Load template',command=self.load_selected).pack(side='right')
        bar=ttk.Frame(outer);bar.pack(side='bottom',fill='x',pady=(8,0));ttk.Button(bar,text='Cancel',command=self.close).pack(side='left');ttk.Button(bar,text='Review paths',command=self.review_paths).pack(side='right',padx=6);self.create=ttk.Button(bar,text='Create quest',style='Accent.TButton',command=self.submit);self.create.pack(side='right')
        self.status=tk.StringVar(self);ttk.Label(outer,textvariable=self.status,style='Hint.TLabel',wraplength=620,justify='left').pack(side='bottom',fill='x')
        self.book=ttk.Notebook(outer);self.book.pack(fill='both',expand=True);self.pages=[];self.vars={};self.task_vars=[];self.branch_vars=[];self.markers=tk.BooleanVar(self,value=True)
        from wizard_steps import WizardSteps
        self.steps_ui=WizardSteps(outer,('Setup','Route A','Route B','Conclusion','Review'));self.steps_ui.pack(fill='x',before=self.book,pady=(0,6))
        from wizard_drafts import DraftControls
        self.draft_controls=DraftControls(self,outer,'branch_quest',self.capture_fields,self.restore_fields,lambda:dict(npcs=self.npcs))
        # Keep the recovery actions above the scrolling form.
        self.draft_controls.save_button.master.pack_configure(before=self.book)
        self.book.bind('<<NotebookTabChanged>>',self.update_steps,add='+')
        self.load(self.selection.get());self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Escape>',lambda e:self.close());center_dialog(self,parent or owner);self.grab_set()
    def update_steps(self,event=None):
        if not self.pages or not self.book.select():return
        # Tabs can be visited in any order, so visiting is not completion.
        ready=set()
        if self.vars and all(self.vars[k].get().strip() for k in ('name','offer','response','decision')) and self.vars['giver'].get() in self.npcs:ready.add(0)
        def valid(t):return t['npc'].get() in self.npcs and all(t[k].get().strip() for k in ('objective','choice','response'))
        if len(self.task_vars)==5:
            for i in range(2):
                if all(valid(t) for t in self.task_vars[2*i:2*i+2]) and all(v.get().strip() for v in self.branch_vars[i].values()):ready.add(i+1)
            if self.branch_vars[0]['choice'].get().strip().casefold()==self.branch_vars[1]['choice'].get().strip().casefold():ready.difference_update((1,2))
            if valid(self.task_vars[4]):
                try:
                    if all(0<=int(self.vars[k].get())<=2147483647 for k in ('xp','caps')):ready.add(3)
                except ValueError:pass
        current=self.book.index(self.book.select());self.steps_ui.show(current,completed=ready-{current},value=len(ready))
    def capture_fields(self):
        return dict(template=self.loaded_template,fields={k:v.get() for k,v in self.vars.items()},tasks=[{k:v.get() for k,v in t.items()} for t in self.task_vars],branches=[{k:v.get() for k,v in b.items()} for b in self.branch_vars],markers=self.markers.get())
    def restore_fields(self,data):
        self.selection.set(data['template']);self.load(data['template'])
        for k,v in data['fields'].items():self.vars[k].set(v)
        for rows,saved in ((self.task_vars,data['tasks']),(self.branch_vars,data['branches'])):
            for row,values in zip(rows,saved):
                for k,v in values.items():row[k].set(v)
        self.markers.set(data['markers']);self.update_steps()
    def close(self):
        self.destroy()
        if self.parent is not None and self.parent.winfo_exists():self.parent.grab_set()
    def load_selected(self):
        if messagebox.askyesno('Load quest template','Replace the current unsaved branching quest fields?',parent=self):self.load(self.selection.get())
    def field(self,parent,label,value='',choices=None):
        ttk.Label(parent,text=label).pack(anchor='w',pady=(6,2));v=tk.StringVar(self,value=value);w=ttk.Entry(parent,textvariable=v) if choices is None else ttk.Combobox(parent,textvariable=v,values=choices,state='readonly');w.pack(fill='x');return v
    def page(self,title):
        panel=ScrollPanel(self.book,width=800,padding=12);self.book.add(panel,text=title);self.pages.append(panel);return panel.content
    def load(self,name):
        p=template(name);self.plan=p;self.loaded_template=name
        for page in self.pages:page.destroy()
        self.pages=[];self.vars={};self.task_vars=[];self.branch_vars=[]
        f=self.page('1. Setup');ttk.Label(f,text=p['description'],style='Hint.TLabel',wraplength=620).pack(anchor='w')
        for key,label in [('name','Quest name'),('giver','Quest giver'),('offer','Player accepts'),('response','NPC response'),('decision','Decision objective')]:self.vars[key]=self.field(f,label,p[key] or '',list(self.npcs) if key=='giver' else None)
        ttk.Checkbutton(f,text='Add compass markers where supported',variable=self.markers).pack(anchor='w',pady=8)
        for i in range(2):
            f=self.page(f'{i+2}. Route {"AB"[i]}');ttk.Label(f,text=f'Route {"AB"[i]} — player chooses this path',style='Section.TLabel').pack(anchor='w');self.branch_vars.append({k:self.field(f,label,p['branches'][i][k]) for k,label in [('choice','Player choice'),('response','Quest giver response')]})
            for j in range(2):self.task_fields(f,p['tasks'][i*2+j],j+1)
        f=self.page('4. Conclusion');self.task_fields(f,p['tasks'][-1],1)
        self.vars['xp']=self.field(f,'Experience reward',str(p['xp']));self.vars['caps']=self.field(f,'Caps reward',str(p['caps']))
        ttk.Label(f,text='Both routes converge here. The common reward is granted only on completion.',style='Hint.TLabel',wraplength=620).pack(anchor='w',pady=10)
        f=self.page('5. Review');self.review_diagram=QuestDiagram(f,height=240);self.review_diagram.pack(fill='x',pady=(0,8));self.review=ttk.Label(f,text='Select Review paths to validate and show both player journeys.',wraplength=620,justify='left');self.review.pack(anchor='w')
        for page in self.pages:page.bind_children()
        for v in [*self.vars.values(),*(v for r in self.task_vars+self.branch_vars for v in r.values())]:v.trace_add('write',lambda *_:self.update_steps())
        self.book.select(self.pages[0]);self.update_steps();self.status.set('Assign the quest giver and each route’s contacts. All dialogue is editable.')
    def task_fields(self,f,t,i):
        ttk.Separator(f).pack(fill='x',pady=(12,8));ttk.Label(f,text=f'Task {i} — {t["role"]}',style='Section.TLabel').pack(anchor='w');self.task_vars.append({k:self.field(f,label,t[k] or '',list(self.npcs) if k=='npc' else None) for k,label in [('npc','Contact'),('objective','Pip-Boy objective'),('choice','Player dialogue'),('response','NPC response')]})
    def draft(self):
        if self.world is not self.owner.app.world or self.baseline!=state(self.world) or self.master_data is not self.owner.app.game_master:raise ValueError('Project changed. Reopen the branching quest wizard.')
        p=deepcopy(self.plan);p.update({k:v.get() for k,v in self.vars.items()});p['giver']=self.npcs.get(p['giver'])
        for k in ('xp','caps'):
            try:p[k]=int(p[k])
            except ValueError:raise ValueError('XP and caps must be whole numbers.')
        for t,vs in zip(p['tasks'],self.task_vars):t.update({k:v.get() for k,v in vs.items()});t['npc']=self.npcs.get(t['npc'])
        p['branches']=[{k:v.get() for k,v in vs.items()} for vs in self.branch_vars]
        return p
    def review_paths(self):
        try:p=self.draft();s,key=build_branch(self.world,p,self.master_data,self.markers.get())
        except (ValueError,KeyError) as exc:self.status.set(str(exc));return False
        lines=[p['name'], '', 'ACCEPT — '+self.labels[p['giver']], p['decision']]
        for i,b in enumerate(p['branches']):
            lines.extend(['',f'ROUTE {"AB"[i]} — {b["choice"]}',*[f'• {t["objective"]} ({self.labels[t["npc"]]})' for t in p['tasks'][2*i:2*i+2]]])
        lines.extend(['','SHARED CONCLUSION',p['tasks'][-1]['objective'],f'{p["xp"]} XP / {p["caps"]} caps','Only the chosen route is displayed.']);self.review_diagram.show(native_diagram(s,key));self.review.configure(text='\n'.join(lines));self.book.select(self.pages[-1]);self.status.set('Validation passed. Review both routes before creating the quest.');return True
    def submit(self):
        try:p=self.draft();s,k=build_branch(self.world,p,self.master_data,self.markers.get());self.owner.commit(s,'Create branching quest',self.world)
        except (ValueError,KeyError) as exc:self.status.set(str(exc));return False
        self.draft_controls.committed();self.destroy()
        if self.parent is not None and self.parent.winfo_exists():self.parent.destroy()
        self.owner.trees['quests'].selection_set(k);self.owner.trees['quests'].see(k);self.owner.stage_graph();return True
