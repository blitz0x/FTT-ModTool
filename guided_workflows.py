"""Resumable task guidance. The project is authoritative; progress is not a test result."""
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from preferences import read_settings,update_settings
from window_policy import EditorWindow,monitor_work_area
from workspace_navigation import targets,open_target
from narrative import state

@dataclass(frozen=True)
class Step:
    title:str
    help:str
    action:str
    button:str

CREATE=Step('Create or choose your content','Use the real creation editor. Save the new content there; the tutorial will follow it automatically.','create','Create new')
CHECK=Step('Check your project','Review Problems and rehearse a full publish. Fix errors before testing. Warnings may need in-game inspection.','check','Open Problems')
SAVE=Step('Save your project','Save the complete project, including other content you have created.','save','Save project')
TEST=Step('Playtest and publish','Build and launch your full project. Verify the intended behavior in NVForever before distributing it.','test','Playtest / publish')

def step(title,help,action,button):return Step(title,help,action,button)
BUILD=step('Build and furnish','Use World Builder to add floors, walls, doors and lighting. For empty interiors, Build a starter room adds editable floors, walls, an optional ceiling and furnishings. Review the scene and check that the arrival point is on a walkable floor.','edit','Open location')
CONNECT=step('Connect an entrance','Place doors and link them to another project location or an official game location in Travel. Review both arrival points.','travel','Open Travel')
NAV=step('Prepare navigation','Review the generated walkable surface and door landings. Publishing finalizes navigation automatically; verify traversal in game.','nav','Open navigation')
PLACE=step('Place your character','Choose a location and position in the NPC editor. You can also place the actor visually from the NPC roster.','placement','Open placement')
APPEAR=step('Customize appearance','Choose body, hair, face and textures; save the appearance back to this project.','appearance','Open appearance')
EQUIP=step('Choose equipment and behavior','Review outfit, inventory, stats and AI behavior. The existing defaults are a starting point.','equipment','Open equipment')
ROLE=step('Set up your shop','Enable merchant role, choose categories, add stock and purchasing caps, and review the trade dialogue.','role','Open merchant settings')
COMP=step('Configure recruitment','Review recruitment, companion commands and follow settings; save in the companion wizard.','companion','Open companion settings')
QUEST=step('Design objectives and stages','Add objectives, stages and completion conditions in the quest editor.','edit','Open quest')
DIALOGUE=step('Connect dialogue and rewards','Choose your quest and its speakers, review the acceptance and completion conditions, and check that the reward can only be granted as intended.','dialogue','Open dialogue graph')
GRAPH=step('Design your behavior','Use the visual graph to add events, conditions and actions. Try the example library for a starting point; save the graph.','edit','Open gameplay graph')
ITEM=step('Customize your item','Edit supported properties, value, appearance and other settings in Record Studio.','edit','Open item')
STEPS={
 'exterior':(BUILD,CONNECT,NAV), 'interior':(BUILD,CONNECT,NAV), 'home':(CONNECT,NAV),
 'appearance':(APPEAR,), 'npc':(EQUIP,APPEAR,PLACE), 'merchant':(ROLE,EQUIP,PLACE), 'companion':(COMP,EQUIP,PLACE),
 'quest':(QUEST,DIALOGUE), 'gameplay':(GRAPH,), 'item':(ITEM,),
}

def steps_for(key):return (CREATE,*STEPS[key],SAVE,CHECK,TEST)


def observed_completion(app,key,route,action):
    """Only objective authoring facts advance a tutorial; not runtime success."""
    if action=='create':return bool(route)
    if action=='save':
        from multiworld import project_content
        saved=getattr(app,'_saved_project_content',None)
        return saved is not None and project_content(app.world.__dict__)==saved
    if not route:return False
    s=state(app.world)
    if action=='placement' and key in ('npc','merchant','companion'):
        return bool(s['npcs'].get(route[2],{}).get('placement'))
    if action=='role' and key=='merchant':
        return bool((s['npcs'].get(route[2],{}).get('merchant') or {}).get('stock'))
    if action=='companion' and key=='companion':
        return bool(s['npcs'].get(route[2],{}).get('companion'))
    if action=='appearance' and key in ('appearance','npc'):
        identity=route[1].removeprefix('npc:') if key=='appearance' else 'project:'+route[2]
        return identity in app.world.project_characters
    if action=='edit' and key=='gameplay':return route[1] in s['quests']
    if key=='quest':
        q=s['quests'].get(route[2],{})
        if action=='edit':return bool(q.get('objectives') and q.get('stages'))
        # Having dialogue alone does not prove acceptance, rewards, or completion.
    if action=='travel' and key in ('home','interior','exterior'):
        _,slot,cell=route;w=app.world
        v=vars(w) if slot==w.world_slot else w.other_worlds.get(str(slot),{})
        if any(any(l.get(end,[None])[0]==cell for end in ('a','b')) for l in v.get('door_links',[])):return True
        if any(any(tuple(l.get(end,[])[:2])==(slot,cell) for end in ('a','b')) for l in w.cross_links):return True
        return any(c.get('slot')==cell and any(o.get('original_home_link') or o.get('link') for o in c.get('objects',[])) for c in v.get('interiors',[]))
    return False


def scope(app):
    if not app.project:return None
    w=app.world
    root=w.edid if w.world_slot==0 else w.other_worlds.get('0',{}).get('edid')
    return str(Path(app.project).resolve())+'|'+str(root)

def choices(app,key):
    s=state(app.world);out={}
    for t in targets(app):
        r=t.route
        if key=='exterior':ok=r[0]=='location' and t.kind=='Exterior'
        elif key in ('interior','home'):ok=r[0]=='location' and t.kind=='Interior'
        elif key=='appearance':ok=t.kind=='Appearance' and r[0]=='contents'
        elif key in ('npc','merchant','companion'):
            d=s['npcs'].get(r[2],{}) if r[:2]==('narrative','npcs') else {}
            ok=bool(d.get('clone')) and (key=='npc' or bool(d.get(key)))
        elif key=='quest':ok=r[:2]==('narrative','quests')
        elif key=='gameplay':ok=r[0]=='script'
        else:ok=r[:2]==('record','project')
        if ok:out[r]=t
    return out

def evidence(app,key,route):
    """Cheap, factual observations, never inferred runtime completion."""
    if not route:return 'No saved content selected. Create something or choose an existing item.'
    w=app.world;s=state(w)
    if key in ('home','interior','exterior'):
        _,slot,cell=route;v=vars(w) if slot==w.world_slot else w.other_worlds.get(str(slot),{})
        objects=v.get('objects',[]) if cell==-1 else next((c.get('objects',[]) for c in v.get('interiors',[]) if c['slot']==cell),[])
        return f'{len(objects)} placed objects. Entrance connections, navigation and visual quality still need review.'
    if key in ('npc','companion','merchant'):
        d=s['npcs'][route[2]];p=d.get('placement');text='Placement saved.' if p else 'Not placed yet.'
        if key=='merchant':n=len(d['merchant'].get('stock',[]));text+=f" {n} stock {'entry' if n==1 else 'entries'}."
        if key=='companion':text+=' Companion role enabled.'
        return text+' Verify behavior in game.'
    if key=='quest':
        q=s['quests'][route[2]];return f"{len(q['objectives'])} objectives, {len(q['stages'])} stages, {len(q['topics'])} dialogue options saved."
    return 'Saved project content selected. Review its settings and test in game.'

class GuideWindow(EditorWindow):
    STEP_COLORS={'done':'#7bd88f','current':'#6ec1ff','future':'#9aa6b2'}
    def __init__(self,app,task):
        super().__init__(app);self.app=app;self.task=task;self.scope=scope(app);self.initial_root=__import__('multiworld').project_edid(app.world);self.steps=steps_for(task.key);self.timer=None;self.signature=None;self.pending=None;self.creation_editor=None;self.appearance_before={};self.catalog={};self.mapping={};self.route=None;self.page=0
        data=read_settings(app.preferences_path).get('guided_workflows',{});saved=data.get(self.scope,{}) if isinstance(data,dict) else {};saved=saved.get(task.key,{}) if isinstance(saved,dict) else {};saved=saved if isinstance(saved,dict) else {}
        route=saved.get('route');self.route=tuple(route) if isinstance(route,list) and all(type(x) in (str,int) for x in route) else None
        page=saved.get('page');self.page=max(0,min(len(self.steps)-1,page)) if type(page) is int else 0
        # Old checklist page numbers are not proof of completed work.
        if saved.get('tutorial_version')!=1:self.page=0
        self.title('Tutorial • '+task.title);self.resizable(True,False)
        self.attributes('-topmost',True)
        p=ttk.Frame(self,padding=12);p.pack(fill='both',expand=True)
        self._configure_step_styles()
        head=ttk.Frame(p);head.pack(fill='x');self.progress=tk.StringVar(self)
        ttk.Label(head,textvariable=self.progress,style='Hint.TLabel').pack(side='left')
        ttk.Button(head,text='Close tutorial',command=self.destroy).pack(side='right')
        self.step_labels=[];steps_panel=ttk.Frame(p);steps_panel.pack(fill='x',pady=(5,2))
        for i,_ in enumerate(self.steps,1):
            lbl=ttk.Label(steps_panel,anchor='w')
            lbl.pack(fill='x')
            self.step_labels.append(lbl)
        self.heading=tk.StringVar(self);ttk.Label(p,textvariable=self.heading,style='Section.TLabel',wraplength=360).pack(anchor='w',pady=(3,3))
        self.instruction=tk.StringVar(self);ttk.Label(p,textvariable=self.instruction,wraplength=360,justify='left').pack(fill='x',pady=(0,6))
        row=ttk.Frame(p);row.pack(fill='x');self.chosen=tk.StringVar(self);self.choice=ttk.Combobox(row,textvariable=self.chosen,state='readonly',width=28);self.choice.pack(side='left',fill='x',expand=True);self.choice.bind('<<ComboboxSelected>>',self.choose)
        self.observed=tk.StringVar(self);ttk.Label(p,textvariable=self.observed,style='Hint.TLabel',wraplength=360,justify='left').pack(fill='x',pady=(5,3))
        self.notice=tk.StringVar(self);ttk.Label(p,textvariable=self.notice,style='Hint.TLabel',wraplength=360,justify='left').pack(fill='x')
        row=ttk.Frame(p);row.pack(fill='x',pady=(6,0));self.back=ttk.Button(row,text='Back',command=lambda:self.go(self.page-1));self.back.pack(side='left');self.next=ttk.Button(row,text='Reviewed →',command=self.confirm_step);self.next.pack(side='right');self.primary=ttk.Button(row,style='Accent.TButton',command=self.start);self.primary.pack(side='right',padx=5)
        self.bind('<Destroy>',self.cleanup,add='+');self.bind('<FocusIn>',lambda e:self.refresh() if e.widget is self else None,add='+');self.bind('<Escape>',lambda e:self.destroy());self.refresh(force=True);self.render()
        self.update_idletasks();left,top,right,bottom=monitor_work_area(app);self.geometry(f'+{max(left,right-self.winfo_reqwidth()-30)}+{top+65}');self.tick()
    def advance_observed(self):
        old=self.page
        # Revalidate earlier objective milestones after undo or changed content.
        for i in range(self.page):
            action=self.steps[i].action
            required=action in ('create','placement','save') or (action=='edit' and self.task.key in ('quest','gameplay'))
            if required and not observed_completion(self.app,self.task.key,self.route,action):
                self.page=i;break
        while self.page<len(self.steps)-1 and observed_completion(self.app,self.task.key,self.route,self.steps[self.page].action):
            self.page+=1
        if self.page!=old:self.persist()
    def _configure_step_styles(self):
        style=ttk.Style(self);hint_font=style.lookup('Hint.TLabel','font')
        for key,color in self.STEP_COLORS.items():
            style.configure(f'GuideStep.{key}.TLabel',foreground=color,font=hint_font)
    def _apply_step_list(self):
        prefixes={'done':'✓','current':'▶','future':'○'}
        for i,(label,step) in enumerate(zip(self.step_labels,self.steps),1):
            if i-1<self.page:state='done'
            elif i-1==self.page:state='current'
            else:state='future'
            label.configure(text=f'{prefixes[state]} {i}. {step.title}',style=f'GuideStep.{state}.TLabel')
    def requires_observation(self):
        action=self.steps[self.page].action
        return action in ('create','save','placement') or (action=='edit' and self.task.key in ('quest','gameplay'))
    def confirm_step(self):
        if self.page==len(self.steps)-1:self.destroy();return
        if self.requires_observation() or not self.route:return
        self.go(self.page+1);self.advance_observed();self.render()
    def same_project(self):
        current=scope(self.app)
        if self.scope is None:
            if __import__('multiworld').project_edid(self.app.world)!=self.initial_root:return False
            # The first explicit Save names the same in-memory project.
            if current is not None:self.scope=current
        return self.scope==current
    def persist(self):
        if not self.same_project() or not self.scope:return
        data=read_settings(self.app.preferences_path).get('guided_workflows',{});data=data if isinstance(data,dict) else {};saved=data.pop(self.scope,{});saved=saved if isinstance(saved,dict) else {};saved[self.task.key]={'route':list(self.route) if self.route else None,'page':self.page,'tutorial_version':1};data[self.scope]=saved
        try:update_settings(self.app.preferences_path,guided_workflows=dict(list(data.items())[-50:]))
        except OSError as e:self.notice.set('Could not remember guide: '+str(e))
    def cleanup(self,event):
        if event.widget is self and self.timer is not None:self.after_cancel(self.timer);self.timer=None
    def tick(self):
        self.timer=None
        if not self.winfo_exists():return
        if not self.same_project():self.destroy();return
        self.refresh()
        if self.active_creation() is not None:self.render()
        self.timer=self.after(600,self.tick)
    def refresh(self,force=False,advance=True):
        if not self.same_project():return
        a=self.app;sig=(id(a.world),getattr(a,'workspace_revision',0),id(a.game_master),getattr(a,'project_stamp',None))
        if not force and self.signature==sig:return
        self.signature=sig;self.catalog=choices(a,self.task.key)
        if self.pending is not None:
            added=set(self.catalog)-self.pending
            if self.task.key=='appearance':
                current=a.world.project_characters
                added={r for r in self.catalog if r[1].removeprefix('npc:') in current and current[r[1].removeprefix('npc:')]!=self.appearance_before.get(r[1].removeprefix('npc:'))}
            if len(added)==1:
                self.route=added.pop();self.pending=None;self.page=0;self.notice.set("Content saved in project.");self.persist()
            elif len(added)>1:self.pending=None;self.notice.set('More than one new item exists. Choose the one to guide.')
        if self.route is not None and self.route not in self.catalog:
            self.route=None;self.page=0;self.persist()
        self.mapping={f'{t.title} · {t.kind} [{i}]':r for i,(r,t) in enumerate(self.catalog.items(),1)}
        self.choice.configure(values=['Choose saved content…',*self.mapping]);self.chosen.set(next((k for k,v in self.mapping.items() if v==self.route),'Choose saved content…'))
        self.observed.set(evidence(a,self.task.key,self.route));
        if advance:self.advance_observed()
        self.render()
    def choose(self,event=None):
        if not self.same_project():self.destroy();return
        self.pending=None;self.route=self.mapping.get(self.chosen.get());self.page=0;self.observed.set(evidence(self.app,self.task.key,self.route));self.advance_observed();self.persist();self.render()
    def active_creation(self):
        editor=self.creation_editor
        if editor is None or not editor.winfo_exists() or self.page!=0:return None
        child=getattr(editor,'active_editor',None)
        return child if child is not None and child.winfo_exists() else editor
    def creation_tip(self,editor):
        key=self.task.key
        if key=='quest' and hasattr(editor,'entries') and hasattr(editor,'active_editor'):
            return 'Choose a quest template','Choose a basic, multi-step, branching or combat template to begin.'
        if key=='quest' and hasattr(editor,'steps') and hasattr(editor,'vars') and hasattr(editor,'page'):
            return f'Multi-step quest wizard · {editor.page+1}/4',editor.subtitle.cget('text')
        if key=='quest' and hasattr(editor,'page') and hasattr(editor,'fields'):
            hints=('Choose a quest template, enter the name and objective, and select the completion trigger.',
                   'Choose who gives the quest and what the player and NPC say.',
                   'Choose the completion contact and write the completion dialogue.',
                   'Set optional XP, caps and item rewards.',
                   'Review the generated quest. Click Create quest to commit it.')
            i=max(0,min(4,editor.page));return f'Quest wizard · {i+1}/5',hints[i]
        if hasattr(editor,'guide_title') and hasattr(editor,'guide_note'):
            return editor.guide_title.cget('text'),editor.guide_note.cget('text')
        if key=='home' and hasattr(editor,'house_pose'):
            if editor.slot is None and getattr(editor,'original_cell',None) is None:return 'Choose a location','Select an outdoor area or an original Mojave location.'
            if not editor.house_pose:return 'Place the house','Choose a house model and place it in the exterior.'
            if not editor.door_pose:return 'Place the front door','Choose and position the door against the entrance.'
            if not editor.finish_btn.instate(['!disabled']):return 'Choose the interior','Select an indoor layout and confirm the indoor entrance.'
            return 'Create connected home','Review the choices, then create the home. Travel and navigation will be available in World Builder.'
        return 'Finish the creation editor','Complete the fields in the open editor and save. Your draft is not complete until committed.'
    def focus_creation(self):
        editor=self.active_creation()
        if editor is not None:
            editor.lift()
            # Do not steal a grab from an editor's modal child.
            if self.grab_current() in (None,editor):editor.focus_set()
        else:return self.create_new()
        return editor
    def render(self):
        st=self.steps[self.page];self.heading.set(st.title);self.progress.set(f'{self.task.title} · {self.page+1}/{len(self.steps)}');self.instruction.set(st.help);self.primary.configure(text=st.button);self.primary.state(['disabled'] if st.action not in ('create','check','save','test') and not self.route else ['!disabled']);self.back.state(['!disabled'] if self.page else ['disabled'])
        self.next.configure(text='Finish tutorial' if st.action=='test' else 'Reviewed →');self.next.state(['disabled'] if self.requires_observation() or not self.route else ['!disabled'])
        self._apply_step_list()
        editor=self.active_creation()
        if editor is not None:
            title,tip=self.creation_tip(editor);self.heading.set(title);self.instruction.set(tip);self.primary.configure(text='Show editor')
    def go(self,page,remember=True):
        self.page=max(0,min(len(self.steps)-1,page));self.render()
        if remember:self.persist()
    def open_templates(self):
        if not self.same_project():self.destroy();return
        self.refresh(force=True);a=self.app;key=self.task.key
        if key in ('home','interior'):
            if not self.route:self.notice.set('Create or choose an empty interior first.');return
            from ftt.construction.starter_templates_ui import FurnishingDialog
            return FurnishingDialog(self)
        if key=='quest':
            if not state(a.world)['npcs']:
                self.notice.set('Create or link a project NPC first. Use the Create an NPC workflow on Home.');return
            from ftt.construction.starter_templates_ui import QuestTemplateDialog
            return QuestTemplateDialog(self)
        if key=='gameplay':
            from ftt.gameplay.gameplay_studio import open_studio
            studio=open_studio(a);before=studio.draft();self.pending=set(self.catalog)
            win=studio.open_examples()
            if win is None:self.pending=None;return
            def library_closed(event):
                if event.widget is win and self.winfo_exists() and self.same_project():
                    if not studio.winfo_exists() or studio.draft()==before:self.pending=None
            def studio_closed(event):
                if event.widget is studio and self.winfo_exists() and self.same_project():
                    self.refresh(force=True);self.pending=None
            win.bind('<Destroy>',library_closed,add='+');studio.bind('<Destroy>',studio_closed,add='+')
            self.notice.set('Choose an example, review its graph, and save it to your project.')
            return win
    def create_new(self):
        if not self.same_project():self.destroy();return
        a=self.app;key=self.task.key
        if self.task.needs_game and not a.game_master:
            from game_setup_ui import open_setup
            self.notice.set('Connect game data first. Return here when it has loaded.');return open_setup(a)
        self.refresh(force=True);self.route=None;self.page=0;self.pending=set(self.catalog);self.appearance_before=dict(a.world.project_characters) if key=='appearance' else {};self.notice.set('Save in the editor. This tutorial advances when it sees your changes.')
        self.persist();self.render()
        from workflow_wizards import launch_direct
        result=launch_direct(a,key)
        if result is False or getattr(result,'creation_task',key)!=key:self.pending=None
        elif isinstance(result,tk.Toplevel):
            self.creation_editor=result;self.render()
            def closed(event):
                if event.widget is result and self.winfo_exists() and self.same_project():
                    self.creation_editor=None;self.refresh(force=True);self.pending=None
            result.bind('<Destroy>',closed,add='+')
        return result
    def start(self):
        if not self.same_project():self.destroy();return
        self.refresh(force=True,advance=False);a=self.app;st=self.steps[self.page];action=st.action;r=self.route
        if action=='create':return self.focus_creation()
        if action=='save':
            if a.save():self.notice.set('Project saved.');self.refresh(force=True);return True
            return False
        if action=='check':
            from ftt.projects.project_readiness_ui import open_window
            return open_window(a)
        if action=='test':return a.playtest_dialog()
        if not r:return
        if action=='nav':
            from workspace_navigation import open_location_navigation
            return open_location_navigation(a,r[1:])
        if action=='travel':
            if not a.locations.open(r[1:]):return False
            return a.open_door_network(use_selection=False)
        if action=='appearance' and r[0]=='narrative':return open_target(a,('contents','npc:project:'+r[2]))
        if action=='companion':
            if not a.select_workflow('NPCs & Quests'):return False
            from ftt.actors.companion_wizard_ui import CompanionWizard
            return CompanionWizard(a.workflows.narrative_panel,r[2])
        if action=='dialogue':
            if not a.select_workflow('NPCs & Quests'):return False
            from ftt.narrative.dialogue_graph_ui import DialogueGraph
            if not state(a.world)['npcs']:
                self.notice.set('Create an NPC before adding dialogue. Use Home → Create an NPC.');return None
            return DialogueGraph(a.workflows.narrative_panel,r[2],None)
        win=open_target(a,r)
        if action in ('equipment','placement','role') and hasattr(win,'npc_tabs'):
            panel={'equipment':win.inventory_panel,'role':win.roles_panel}.get(action)
            win.npc_tabs.select(panel if panel is not None else win.npc_tabs.tabs()[2])
        return win
