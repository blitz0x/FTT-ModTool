"""Project-wide NPC / quest editor using explicit commit dialogs."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from core import string
from narrative import state,allocate,validate,clone_parts,story_quests,is_background_script
from original_npcs import editable,override,guard,source_key,parts as original_parts
from multiworld import worlds
from window_policy import EditorWindow
from design_ui import BG,FG,PANEL
from hitch_monitor import timed

def sync_rows(tree, rows):
    """Update only changed rows; avoid selection events and full tree rebuilds."""
    desired={key:(name,tuple(str(v) for v in vals)) for key,name,vals in rows}
    current=list(tree.get_children());removed=[key for key in current if key not in desired]
    if removed:tree.delete(*removed)
    current=[key for key in current if key in desired]
    for key,(name,vals) in desired.items():
        if not tree.exists(key):tree.insert('','end',iid=key,text=name,values=vals);current.append(key)
        else:
            item=tree.item(key)
            if item['text']!=name or tuple(map(str,item['values']))!=vals:tree.item(key,text=name,values=vals)
    order=list(desired)
    if current!=order:
        for i,key in enumerate(order):tree.move(key,'',i)

class NarrativePanel(ttk.Frame):
    def __init__(self,parent,app):
        super().__init__(parent);self.app=app;self.signature=None;self._diagnostic_state=None;self._pending_count=None;self._graph_issues=None
        ttk.Label(self,text='Create characters and quests, write their conversations, and decide what happens as the player progresses. Everything belongs to this project.',style='Hint.TLabel',wraplength=880).pack(anchor='w',pady=(0,8))
        tools=ttk.Frame(self);tools.pack(fill='x',pady=(0,6))
        app.button(tools,'Project readiness…',self.readiness).pack(side='left')
        app.button(tools,'Edit original quests & dialogue…',self.original_records).pack(side='left',padx=6)
        self.tabs=ttk.Notebook(self);self.tabs.pack(fill='both',expand=True);self.tabs.enable_traversal();self.trees={};self.actions={};self.hints={}
        labels={'npcs':'NPC','quests':'quest','topics':'dialogue','factions':'faction'}
        for kind,title,cols in [('npcs','NPC roster',('editor','type','location','factions')),('quests','Quests',('editor','stages','objectives','topics')),('topics','Dialogue',('quest','speaker','stage')),('factions','Factions',('editor','ranks','members','relations'))]:
            f=ttk.Frame(self.tabs,padding=8);self.tabs.add(f,text=title)
            bar=ttk.Frame(f);bar.pack(side='bottom',fill='x',pady=(6,0))
            new=app.button(bar,'+ New '+labels[kind],lambda k=kind:self.new_quest() if k=='quests' else self.edit(k),style='Accent.TButton');new.pack(side='left')
            edit=app.button(bar,'Quest details & rewards…' if kind=='quests' else 'Edit selected',lambda k=kind:self.edit_selected(k));edit.pack(side='left',padx=5)
            remove=app.button(bar,'Remove selected',lambda k=kind:self.remove(k));remove.pack(side='right')
            self.actions[kind]=(new,edit,remove)
            if kind=="topics":
                app.button(bar,"Dialogue graph…",lambda k=kind:self.open_graph(k)).pack(side="left",padx=5)
            if kind=="quests":
                studio=ttk.Frame(f);studio.pack(side='top',fill='x',pady=(0,6))
                ttk.Label(studio,text='Quest Studio',style='Title.TLabel').pack(anchor='w')
                self.quest_summary=tk.StringVar(self);ttk.Label(studio,textvariable=self.quest_summary,style='Hint.TLabel',wraplength=750,justify='left').pack(anchor='w',fill='x',pady=(2,6))
                actions=ttk.Frame(studio);actions.pack(fill='x')
                self.stage_graph_button=app.button(actions,"Edit quest flow…",self.stage_graph);self.stage_graph_button.pack(side='left')
                self.quest_dialogue_button=app.button(actions,"Edit conversations…",lambda:self.open_graph('quests'));self.quest_dialogue_button.pack(side='left',padx=5)
                self.quest_advanced=ttk.Menubutton(actions,text='Advanced…');self.quest_advanced.pack(side='left',padx=5)
                self.quest_advanced_menu=tk.Menu(self.quest_advanced,tearoff=False);self.quest_advanced.configure(menu=self.quest_advanced_menu)
                self.quest_advanced_menu.add_command(label='Persistent script…',command=self.persistent_script)
                self.quest_advanced_menu.add_command(label='Quest script diagnostics…',command=self.quest_scripts)
                from ftt.narrative.quest_visuals import QuestDiagram
                ttk.Label(studio,text='PLAYER JOURNEY • click a card to edit that step',style='Hint.TLabel').pack(anchor='w',pady=(7,2))
                self.quest_preview=QuestDiagram(studio,on_select=self.stage_graph,height=116);self.quest_preview.pack(fill='x')
                self._quest_preview_data=None
                self.quest_path_status=tk.StringVar(self);ttk.Label(studio,textvariable=self.quest_path_status,style='Hint.TLabel',wraplength=760).pack(anchor='w',pady=(3,0))
            if kind=="npcs":
                self.appearance_button=app.button(bar,'Edit appearance…',self.edit_appearance);self.appearance_button.pack(side='left',padx=5);app.tooltips.attach(self.appearance_button,'Open this independent project NPC in Character Workshop.')
                self.event_button=app.button(bar,"NPC events…",self.edit_events);self.event_button.pack(side="left",padx=5)
                self.place_button=app.button(bar,"Place / locate in world…",self.visual_place);self.place_button.pack(side="left",padx=5);app.tooltips.attach(self.place_button,"Open the selected new NPC in World Builder. Place, move or face the actor using the viewport.")
            for b,tip in ((new,'Create a project '+labels[kind]+'.'),(edit,'Edit the selected project item. You can also press Enter in the list.'),(remove,'Remove the selected item from the project. This can be undone.')):app.tooltips.attach(b,tip)
            if kind=='npcs':
                companion_bar=ttk.Frame(f);companion_bar.pack(side='top',fill='x',pady=(0,6))
                self.companion_button=app.button(companion_bar,'+ New Companion…',self.new_companion,style='Accent.TButton');self.companion_button.pack(side='left')
                self.companion_edit_button=app.button(companion_bar,'Edit companion…',self.edit_companion);self.companion_edit_button.pack(side='left',padx=6)
                app.tooltips.attach(self.companion_button,'Build a recruitable follower using the dedicated Companion Wizard.')
                app.tooltips.attach(self.companion_edit_button,'Reopen the selected companion in the guided wizard.')
            self.hints[kind]=tk.StringVar(self);ttk.Label(f,textvariable=self.hints[kind],style='Hint.TLabel',wraplength=800).pack(side='top',anchor='w',fill='x',pady=(0,6))
            t=ttk.Treeview(f,columns=cols,show='tree headings',selectmode='browse');self.trees[kind]=t;t.heading('#0',text={'npcs':'NPC name','quests':'Quest name','topics':'Player dialogue option','factions':'Faction name'}[kind]);t.column('#0',width=220,minwidth=120)
            for c in cols:t.heading(c,text={'editor':'Editor ID','topics':'Dialogue options','stage':'Quest stage'}.get(c,c.title()));t.column(c,width=130,minwidth=65)
            scroll=ttk.Scrollbar(f,orient='vertical',command=t.yview);t.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');t.pack(fill='both',expand=True)
            t.bind('<Double-Button-1>',lambda e,k=kind:self.edit_selected(k) if e.widget.identify_row(e.y) else None)
            t.bind('<Return>',lambda e,k=kind:self.edit_selected(k));t.bind('<<TreeviewSelect>>',lambda e,k=kind:self.update_actions(k))
        self.refresh()
    def original_records(self):
        win=self.app.open_records()
        if win is not None:
            win.typ.set('Narrative');win.query.set('');win.source.set('All sources');win.focus_search()
    def new_quest(self):
        from ftt.narrative.quest_studio_ui import QuestGallery
        old=getattr(self,'quest_gallery',None)
        if old is not None and old.winfo_exists():
            child=old.active_editor
            (child if child is not None and child.winfo_exists() else old).lift();return old
        self.tabs.select(self.trees['quests'].master)
        self.quest_gallery=QuestGallery(self);return self.quest_gallery
    def new_companion(self):
        if not self.app.game_master:
            self.app.error('Load the Game Data folder before creating a companion.');return
        from ftt.actors.companion_wizard_ui import CompanionWizard
        return CompanionWizard(self)
    def edit_companion(self):
        key=self.selected('npcs')
        if key and state(self.app.world)['npcs'][key].get('companion') and self.app.game_master:
            from ftt.actors.companion_wizard_ui import CompanionWizard
            return CompanionWizard(self,key)
    def readiness(self):
        from ftt.projects.project_readiness_ui import open_window
        return open_window(self.app)
    def open_graph(self,kind):
        s=state(self.app.world)
        if not story_quests(s) or not s["npcs"]:
            self.app.error("Create a quest and add an NPC first.");return
        key=self.selected(kind);q,t=(key.split(":",1) if kind=="topics" and key else (key if kind=="quests" else None,None))
        from ftt.narrative.dialogue_graph_ui import DialogueGraph
        return DialogueGraph(self,q,t)
    def stage_graph(self,step=None):
        key=self.selected("quests")
        if key in story_quests(state(self.app.world)):
            from ftt.narrative.quest_stage_graph_ui import StageGraph
            return StageGraph(self,key,step=step)
    def persistent_script(self):
        key=self.selected("quests")
        if key:
            from ftt.narrative.quest_builder_ui import PersistentScriptEditor
            return PersistentScriptEditor(self,key)
    def quest_scripts(self):
        from ftt.narrative.quest_actions_ui import CompilationWindow
        return CompilationWindow(self)
    def edit_selected(self,kind):
        key=self.selected(kind)
        if key is not None:self.edit(kind,key)
    def update_actions(self,kind):
        s=state(self.app.world);new,edit,remove=self.actions[kind];selected=self.selected(kind) is not None
        reason=('Load game data to choose an NPC template.' if kind=='npcs' and not self.app.game_master else
                'Add at least one NPC and create a quest before adding dialogue.' if kind=='topics' and (not s['npcs'] or not story_quests(s)) else '')
        new.state(['disabled'] if reason else ['!disabled']);edit.state(['!disabled'] if selected and not reason else ['disabled']);remove.state(['!disabled'] if selected else ['disabled'])
        if kind=="npcs":
            d=s["npcs"].get(self.selected(kind),{});self.companion_button.state(['disabled'] if reason else ['!disabled']);self.companion_edit_button.state(['!disabled'] if d.get('companion') and not reason else ['disabled']);self.event_button.state(["!disabled"] if d.get("clone") and s["quests"] else ["disabled"]);self.place_button.state(["!disabled"] if d.get("clone") and not reason else ["disabled"]);self.appearance_button.state(["!disabled"] if editable(d) and not reason else ["disabled"])
        count=len(self.trees[kind].get_children());label={'npcs':'NPCs','quests':'quests','topics':'dialogue options','factions':'project factions'}[kind]
        hint=reason or (f'{count} {label} in this project. Select a row to edit it; press Enter or double-click.' if count else f'No {label} yet. Use the New button below to get started.')
        if kind=='npcs' and selected and not reason:
            from ftt.actors.npc_factions import warnings
            ws=warnings(s['npcs'][self.selected(kind)].get('factions',[]),s,self.app.game_master)
            if ws:hint='Faction warning: '+ws[0]+(f' (+{len(ws)-1} more; open Factions)' if len(ws)>1 else '')
            if d.get('companion'):hint+=' | Companion role enabled.'
            if d.get('merchant'):hint+=' | Merchant role enabled (private stock).'
            if d.get('schedule'):hint+=f' | {len(d["schedule"])} AI packages (open Schedule to validate).'
        if kind in ('quests','topics') and self._diagnostic_state!=s:
            self._diagnostic_state=deepcopy(s);self._pending_count=None;self._graph_issues=None
        if kind=='quests':
            self.stage_graph_button.state(['!disabled'] if selected else ['disabled'])
            self.quest_dialogue_button.state(['!disabled'] if selected and s['npcs'] else ['disabled'])
            self.quest_advanced_menu.entryconfigure(0,state='normal' if selected else 'disabled')
            q=story_quests(s).get(self.selected(kind))
            if q:
                from ftt.narrative.quest_rewards import payment
                pay=payment(q,self.selected(kind));reward=f' · {pay[0]} XP / {pay[1]} caps completion reward' if pay is not None else ''
                self.quest_summary.set(f"{q['name']} — {len(q['objectives'])} objectives · {len(q['stages'])} stages · {len(q['topics'])} dialogue options{reward}")
            else:self.quest_summary.set('Select a quest to see its player journey, or create one using a template.')
            from ftt.narrative.quest_visuals import native_diagram
            from ftt.narrative.quest_stage_graph import edges,warnings
            key=self.selected(kind);preview=native_diagram(s,key) if q else None
            if preview!=self._quest_preview_data or self._quest_preview_data is None:
                self.quest_preview.show(preview);self._quest_preview_data=preview
            if q:
                es=edges(s,key);unknown=sum(e.source is None for e in es);ws=warnings(s,key)
                self.quest_path_status.set(f'{len(es)-unknown} known connections • {unknown} with an unknown starting step • {len(ws)} review notes. Open Edit quest flow to inspect.' if ws or unknown else 'Known connections shown above. Playtest to verify the actual quest.')
            else:self.quest_path_status.set('Arrows show detected connections, not the order of stage numbers.')
            from ftt.narrative.quest_actions import pending
            if self._pending_count is None:self._pending_count=len(pending(s))
            count_pending=self._pending_count
            if count_pending:hint+=f' | {count_pending} quest script(s) contain errors. Open Advanced → Quest script diagnostics.'
        if kind=='topics' and not reason:
            from ftt.narrative.dialogue_graph import warnings as graph_warnings
            if self._graph_issues is None:self._graph_issues=[issue for qk,q in s['quests'].items() for issue in graph_warnings(q['topics'],qk)]
            issues=self._graph_issues
            if issues:hint=f'{len(issues)} dialogue graph warning(s): {issues[0]}. Open Dialogue graph to review.'
        if self.hints[kind].get()!=hint:self.hints[kind].set(hint)
    def edit_events(self):
        key=self.selected("npcs")
        if key and state(self.app.world)["npcs"][key].get("clone"):
            from ftt.actors.npc_events_ui import EventEditor
            return EventEditor(self,key)
    def edit_appearance(self):
        from ftt.projects.project_npc_characters import key
        n=self.selected('npcs')
        if n and editable(state(self.app.world)['npcs'][n]):return self.app.workflows.resume_character(key(n))
    def visual_place(self):
        key=self.selected("npcs");d=state(self.app.world)["npcs"].get(key,{})
        if not d.get("clone"):return
        p=d.get("placement");a=self.app;loc=(p["world"],p["cell"]) if p else a.locations.active
        if loc not in a.locations.labels():loc=(a.world.world_slot,-1)
        if a.locations.open(loc):
            a.locations.npcs.open(key)
            if p:a.locations.npcs.focus()
            else:a.locations.npcs.set_mode("Place / Move")
    def selected(self,k):
        sel=self.trees[k].selection();return sel[0] if sel else None
    def refresh(self):
        s=state(self.app.world);ws=worlds(self.app.world);locations=tuple((k,v.name,tuple((c['slot'],c['name']) for c in v.interiors)) for k,v in ws.items());sig=(s,locations,id(self.app.world),id(self.app.game_master))
        if sig==self.signature:return
        self.signature=(deepcopy(s),*sig[1:])
        rows={'npcs':[],'quests':[],'topics':[],'factions':[]}
        for k,d in s['npcs'].items():
            p=d.get('placement');loc='Not placed'
            if p:
                if p['world']==-1:
                    from original_locations import title
                    loc=title(self.app.game_master,p['cell'])+' (original)'
                else:
                    v=ws.get(p['world']);loc=(v.name if v else 'Missing world') if p['cell']==-1 else (next((c['name'] for c in v.interiors if c['slot']==p['cell']),'Missing cell') if v else 'Missing world')
            members=d.get('factions',[]);rows['npcs'].append((k,d['name'],(d['edid'],'Companion' if d.get('companion') else 'New NPC' if d['clone'] else 'Original override' if override(d) else 'Existing actor',loc if d['clone'] else 'Original game',len(members) if d['clone'] or 'factions' in d else 'Preserved' if override(d) else 'Linked')))
        for k,q in story_quests(s).items():
            rows['quests'].append((k,q['name'],(q['edid'],len(q['stages']),len(q['objectives']),len(q['topics']))))
            for t,d in q['topics'].items():rows['topics'].append((k+':'+t,d['name'],(q['name'],s['npcs'].get(d['speaker'],{}).get('name','Missing'),d['stage'] if d['stage'] is not None else 'Any')))
        for k,d in s.get('factions',{}).items():
            count=sum(any(r['faction']==k for r in n.get('factions',[])) for n in s['npcs'].values());rows['factions'].append((k,d['name'],(d['edid'],len(d['ranks']),count,len(d['relations']))))
        for kind,t in self.trees.items():
            sync_rows(t,rows[kind])
            self.update_actions(kind)
    @timed("NPC/quest validation and commit")
    def commit(self,s,label,world):
        if world is not self.app.world:raise ValueError('Project changed; reopen this editor')
        from copy import copy
        candidate=copy(world);candidate.narrative=s;validate(candidate)
        from ftt.projects.project_npc_characters import is_project,design,change_design
        drafts=dict(world.project_characters)
        # Adopt an existing direct appearance draft without changing its token or source.
        for nkey,n in s['npcs'].items():
            if override(n):
                sk=source_key(n);pk='project:'+nkey
                if sk in drafts:
                    if pk in drafts:raise ValueError('Two appearance drafts target this original NPC. Remove the duplicate before saving.')
                    direct=drafts.pop(sk)
                    old=design(dict(n,inventory=None,outfit=None))
                    direct=dict(direct,project_design=old)
                    updated=change_design(direct,n)
                    drafts[pk]=updated if updated is not None else direct
        for k,d in list(drafts.items()):
            if not is_project(k):continue
            n=s['npcs'].get(k.split(':',1)[1])
            if not n or not editable(n):del drafts[k];continue
            if design(n)!=d.get('project_design'):
                updated=change_design(d,n)
                if updated is not None:drafts[k]=updated;continue
                if not messagebox.askyesno('Reset customized appearance?',f"{n['name']} has saved appearance edits. Changing the starting model, race or gender requires resetting those edits. Continue?",parent=self):raise ValueError('Change cancelled; appearance retained.')
                del drafts[k]
        candidate.project_characters=drafts
        from ftt.projects.project_characters import validate as validate_appearance
        validate_appearance(candidate)
        self.app.commit_narrative(s,drafts,label)
        # Full commit validation already compiled every dialogue action successfully.
        # Do not compile them again merely to display the pending-script count.
        self._diagnostic_state=deepcopy(s);self._pending_count=0;self._graph_issues=None
        self.refresh()
    def edit(self,kind,key=None):
        if kind=='npcs' and not self.app.game_master:
            self.app.error('Load the Game Data folder before choosing an NPC template.');return
        s=state(self.app.world)
        if kind=='quests' and key is not None and is_background_script(s['quests'].get(key,{})):
            from ftt.gameplay.gameplay_studio import open_studio
            return open_studio(self.app,quest_key=key)
        if kind=='topics' and (not story_quests(s) or not s['npcs']):self.app.error('Create a quest and add an NPC to the roster first.');return
        if kind=='quests' and key is None:
            from ftt.narrative.quest_builder_ui import QuestBuilder
            return QuestBuilder(self)
        if kind=='npcs' and key is None:
            from ftt.actors.npc_creation_wizard import NPCCreationWizard
            return NPCCreationWizard(self)
        return EditDialog(self,kind,key)
    def remove(self,kind):
        key=self.selected(kind)
        if not key:return
        s=deepcopy(state(self.app.world))
        label=self.trees[kind].item(key,'text');extra=' Its dialogue will also be removed.' if kind=='quests' else ''
        if not messagebox.askyesno('Remove project item',f'Remove {label} from the project?{extra} This can be undone.',parent=self):return
        try:
            if kind=='topics':
                from ftt.narrative.dialogue_graph import remove_topic
                q,t=key.split(':');remove_topic(s['quests'][q]['topics'],t)
            else:del s[kind][key]
            self.commit(s,'Remove narrative item',self.app.world)
        except Exception as exc:self.app.error(exc)

class EditDialog(EditorWindow):
    def __init__(self,owner,kind,key,location=None,guided=False):
        super().__init__(owner);self.owner=owner;self.app=owner.app;self.world=self.app.world;self.kind=kind;self.key=key;self.initial_location=location;self.s=deepcopy(state(self.world));self.vars={};self.title({'npcs':'NPC editor','quests':'Quest editor','topics':'Dialogue editor','factions':'Faction editor'}[kind]);self.configure(bg=BG);self.geometry('850x690' if kind=='npcs' else '790x740' if kind=='quests' else '690x690');self.minsize(720 if kind=='npcs' else 560,540)
        self.f=ttk.Frame(self,padding=14);self.f.pack(fill='both',expand=True);self.f.columnconfigure(1,weight=1);self.row=0
        bar=ttk.Frame(self,padding=10);bar.pack(side='bottom',fill='x');ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');self.save_button=ttk.Button(bar,text='Create NPC' if kind=='npcs' and key is None else 'Save to project',style='Accent.TButton',command=self.save);self.save_button.pack(side='right',padx=6)
        if kind=='npcs':
            self.appearance_save_button=ttk.Button(bar,text='Save & edit appearance…',command=lambda:self.save(open_appearance=True));self.appearance_save_button.pack(side='left')
        bar.pack_configure(before=self.f)  # Reserve the commit/cancel row before expanding content.
        self.bar=bar;self.protocol('WM_DELETE_WINDOW',self.destroy);self.bind('<Escape>',lambda e:self.destroy())
        if kind=='npcs':
            self.npc()
            if guided:
                self.setup_guided_npc();self.show_advanced_clothing.set(False);self.toggle_clothing_details();self.show_coordinates.set(False);self.toggle_coordinates()
        elif kind=='quests':self.quest()
        elif kind=='factions':self.faction()
        else:self.topic()
        self.grab_set()
    def setup_guided_npc(self):
        self.title('Create NPC • Guided');self.guided_tabs=list(self.npc_tabs.tabs());self.guide_indices=(0,1,8,9,2);self.guide_page=0;self.guided=True
        self.guide_note=ttk.Label(self.f,text='',style='Hint.TLabel',wraplength=690);self.guide_note.grid(row=1,column=0,columnspan=2,sticky='ew',pady=5)
        self.guide_bar=ttk.Frame(self.f);self.guide_bar.grid(row=2,column=0,columnspan=2,sticky='ew',pady=4)
        self.guide_toggle=ttk.Button(self.guide_bar,text='Show all advanced tabs',command=self.toggle_guide);self.guide_toggle.pack(side='left')
        self.guide_next=ttk.Button(self.guide_bar,text='Next',command=lambda:self.guide_show(self.guide_page+1));self.guide_next.pack(side='right');self.guide_back=ttk.Button(self.guide_bar,text='Back',command=lambda:self.guide_show(self.guide_page-1));self.guide_back.pack(side='right',padx=5)
        # Role shortcuts can lead to advanced behavior and schedule controls.
        def visit(parent):
            for w in parent.winfo_children():
                if isinstance(w,ttk.Button):
                    fn={'Guard personality':'guard','Shop schedule…':'shop_schedule'}.get(w.cget('text'))
                    if fn:
                        def wrapped(original=getattr(self.roles_panel,fn)):
                            if self.guided:self.toggle_guide()
                            original()
                        w.configure(command=wrapped)
                visit(w)
        visit(self.roles_panel)
        self.guide_id_widgets=[w for w in self.edid_entry.master.grid_slaves() if w.grid_info()['row']==self.edid_entry.grid_info()['row']]
        for w in self.guide_id_widgets:w.grid_remove()
        self.guide_show(0)
    def guide_show(self,page):
        mode=self.current_origin();self.guide_indices=(0,) if mode=='existing' else (0,1) if mode=='override' else (0,1,8,9,2)
        if self.inventory_panel.custom():self.guide_indices=tuple(i for i in self.guide_indices if i!=1)
        self.guide_page=max(0,min(len(self.guide_indices)-1,page));idx=self.guide_indices[self.guide_page];tab=self.guided_tabs[idx]
        self.npc_tabs.tab(tab,state='normal');self.npc_tabs.select(tab)
        for t in self.guided_tabs:
            if t!=tab:self.npc_tabs.hide(t)
        tips={0:'Choose a name and starting appearance.',1:'Choose an outfit, or keep the starting clothing.',8:'Optional: configure a merchant or companion, or keep a normal NPC.',9:'Optional: enable repair, training or appearance services.',2:'Choose a project location or browse the original game, then click the NPC position in the scene.'}
        self.guide_note.configure(text=f'{self.guide_page+1} / {len(self.guide_indices)} • '+tips[idx]);self.guide_back.configure(state='normal' if self.guide_page else 'disabled');self.guide_next.configure(state='disabled' if self.guide_page==len(self.guide_indices)-1 else 'normal')
    def toggle_guide(self):
        self.guided=not self.guided
        if self.guided:
            self.guide_toggle.configure(text='Show all advanced tabs')
            for w in self.guide_id_widgets:w.grid_remove()
            self.guide_show(self.guide_page)
        else:
            for t in self.guided_tabs:self.npc_tabs.tab(t,state='normal')
            for w in self.guide_id_widgets:w.grid()
            self.update_npc_origin()
            self.guide_note.configure(text='Advanced mode: all NPC settings are available.');self.guide_toggle.configure(text='Return to guided setup');self.guide_back.configure(state='disabled');self.guide_next.configure(state='disabled')
    def field(self,key,label,value='',choices=None):
        ttk.Label(self.f,text=label).grid(row=self.row,column=0,sticky='nw',pady=3,padx=(0,8));v=self.vars[key]=tk.StringVar(self,value=str(value));e=ttk.Entry(self.f,textvariable=v) if choices is None else ttk.Combobox(self.f,textvariable=v,values=list(choices),state='readonly');e.grid(row=self.row,column=1,sticky='ew',pady=3);self.row+=1
        if choices is not None:e.bind('<MouseWheel>',lambda e:'break')
        return e
    def flag(self,key,label,value):
        v=self.vars[key]=tk.BooleanVar(self,value=value);ttk.Checkbutton(self.f,text=label,variable=v).grid(row=self.row,column=1,sticky='w',pady=3);self.row+=1
    def note(self,text):
        ttk.Label(self.f,text=text,style='Hint.TLabel',wraplength=620,justify='left').grid(row=self.row,column=0,columnspan=2,sticky='ew',pady=5);self.row+=1
    def text(self,key,label,value,height=4):
        ttk.Label(self.f,text=label).grid(row=self.row,column=0,sticky='nw',padx=(0,8),pady=3);t=self.vars[key]=tk.Text(self.f,height=height,wrap='word',background=PANEL,foreground=FG,insertbackground=FG,undo=True);t.insert('1.0',value);t.grid(row=self.row,column=1,sticky='ew',pady=3);self.row+=1
    def get(self,k):
        v=self.vars[k];return v.get('1.0','end-1c') if isinstance(v,tk.Text) else v.get()
    @timed("NPC wizard initialization")
    def npc(self):
        from narrative import template_records
        from ftt.actors.npc_design import chooser_metadata
        d=self.s['npcs'].get(self.key,{});self.templates=template_records(self.app.game_master);self.base_labels,self.seeds,self.race_names,self.independent_templates=chooser_metadata(self.app.game_master)
        self.races={name:n for n,name in self.race_names.items() if any(t[0]==n for t in self.seeds)}
        self.races=dict(sorted(self.races.items()));self.npc_tabs=ttk.Notebook(self.f);self.npc_tabs.grid(row=0,column=0,columnspan=2,sticky='nsew');self.f.rowconfigure(0,weight=1);self.npc_tabs.enable_traversal();outer=self.f
        def tab(name):
            self.f=ttk.Frame(self.npc_tabs,padding=12);self.f.columnconfigure(1,weight=1);self.npc_tabs.add(self.f,text=name);self.row=0;return self.f
        tab('Identity');self.note('Name your NPC, then choose a starting appearance. Changes are saved to the current project.')
        self.name_entry=self.field('name','NPC name (in game)',d.get('name',''));self.auto_name=None
        self.app.tooltips.attach(self.name_entry,'This is the name shown in game for a new NPC. For linked actors it is only a project label.')
        self.origin_labels={'Existing NPC template':'template','Generic race / gender':'generic','Link existing actor':'existing','Edit original NPC (override)':'override'}
        origin=d.get('origin','template' if d.get('clone',True) else 'existing');self.origin_combo=self.field('origin','Starting point',next(k for k,v in self.origin_labels.items() if v==origin),self.origin_labels);self.origin_combo.bind('<<ComboboxSelected>>',self.update_npc_origin)
        self.search=self.field('search','Filter NPC templates','');self.search.bind('<KeyRelease>',self.filter_templates)
        current=next((a for a,b in self.base_labels.items() if b==d.get('base')),'');self.base_combo=self.field('base','NPC template',current,self.base_labels);self.base_combo.bind('<<ComboboxSelected>>',self.fill_npc)
        self.race_combo=self.field('race','Race',next((k for k,v in self.races.items() if v==d.get('race')),''),self.races);self.race_combo.bind('<<ComboboxSelected>>',self.change_npc_traits)
        self.gender_combo=self.field('gender','Gender',('Female' if d['female'] else 'Male') if 'female' in d else '',('Male','Female'));self.gender_combo.bind('<<ComboboxSelected>>',self.change_npc_traits)
        self.edid_entry=self.field('edid','Project Editor ID',d.get('edid',f'NVFMT_NPC_{self.s["next"]:06X}'))
        self.original_faction_seed=None;self.seed_info=tk.StringVar(self);ttk.Label(self.f,textvariable=self.seed_info,style='Hint.TLabel',wraplength=520,justify='left').grid(row=self.row,column=0,columnspan=2,sticky='ew',pady=8)
        tab('Clothing');self.note('Choose the clothes and armor this NPC carries. New Vegas automatically equips items from its inventory; overlapping slots are not allowed.')
        self.visual_clothing_bar=ttk.Frame(self.f);self.visual_clothing_bar.grid(row=self.row,column=0,columnspan=2,sticky='ew',pady=(4,6));self.row+=1
        self.browse_armor_btn=ttk.Button(self.visual_clothing_bar,text='Browse clothing & armor visually…',command=self.browse_armor,style='Accent.TButton');self.browse_armor_btn.pack(side='left')
        self.show_advanced_clothing=tk.BooleanVar(self,value=True);ttk.Checkbutton(self.visual_clothing_bar,text='Manual item selection',variable=self.show_advanced_clothing,command=self.toggle_clothing_details).pack(side='right')
        self.outfit_mode=self.field('outfit_mode','Clothing','Custom outfit' if d.get('outfit') is not None else 'Use starting outfit',('Use starting outfit','Custom outfit'));self.outfit_mode.bind('<<ComboboxSelected>>',self.refresh_outfit)
        clothing_first=self.row
        self.outfit_search=self.field('outfit_search','Search clothing','');self.outfit_search.bind('<KeyRelease>',self.refresh_outfit)
        self.outfit_ids=list(d.get('outfit') or []);self.outfit_catalog={};self.outfit_labels={}
        self.outfit_combo=self.field('outfit_item','Available clothing','',());self.outfit_combo.configure(state='readonly');self.outfit_combo.bind('<MouseWheel>',lambda e:'break')
        self.add_outfit_btn=ttk.Button(self.f,text='+ Add clothing',command=self.add_outfit);self.add_outfit_btn.grid(row=self.row,column=1,sticky='w',pady=4);self.row+=1
        self.manual_clothing_widgets=[w for w in self.f.grid_slaves() if clothing_first<=int(w.grid_info()['row'])<self.row]
        self.outfit_tree=ttk.Treeview(self.f,columns=('slots',),show='tree headings',height=8,selectmode='browse');self.outfit_tree.heading('#0',text='Clothing');self.outfit_tree.heading('slots',text='Equipment slots');self.outfit_tree.column('slots',width=115);self.outfit_tree.column('#0',width=360);self.outfit_tree.grid(row=self.row,column=0,columnspan=2,sticky='nsew');self.f.rowconfigure(self.row,weight=1);self.row+=1
        self.remove_outfit_btn=ttk.Button(self.f,text='Remove selected clothing',command=self.remove_outfit);self.remove_outfit_btn.grid(row=self.row,column=1,sticky='w',pady=4);self.row+=1
        ttk.Button(self.f,text='Use project equipment in inventory…',command=self.project_equipment).grid(row=self.row,column=1,sticky='w',pady=4);self.row+=1
        self.outfit_hint=tk.StringVar(self);ttk.Label(self.f,textvariable=self.outfit_hint,style='Hint.TLabel',wraplength=530,justify='left').grid(row=self.row,column=0,columnspan=2,sticky='ew',pady=6)
        tab('Placement');self.locations={'Not placed':None}
        for n,w in sorted(worlds(self.world).items()):
            if not w.draft_anchor:self.locations[f'{w.name} [{n}] / Exterior']=(n,-1)
            for c in w.interiors:self.locations[f'{w.name} [{n}] / {c["name"]} [{c["slot"]}]']=(n,c['slot'])
        from original_locations import catalog,modified
        self.original_catalog=catalog(self.app.game_master)
        rows=modified(self.world,self.app.game_master)
        included={r['cell']:r for r in rows.values() if r.get('cell') is not None}
        p=d.get('placement') or {};wanted=self.initial_location or (p.get('world'),p.get('cell'))
        if wanted[0]==-1:included.setdefault(wanted[1],{'name':f'CELL {wanted[1]:08X}','kind':'Location'})
        for cid,r in sorted(included.items(),key=lambda item:item[1]['name'].casefold()):
            v=self.original_catalog.get(cid)
            label,typ=(v[0],v[1]) if v else (r['name'],r['kind'])
            self.locations[f'Project · Original {typ.lower()} · {label} [{cid:08X}]' if v else f'Missing original CELL [{cid:08X}]'] = (-1,cid)
        self.project_locations=dict(self.locations)
        loc=next((k for k,v in self.locations.items() if v==wanted),'Not placed');self.placement_widgets=[self.field('location','Project locations',loc,self.locations)]
        self.all_locations=tk.BooleanVar(self,value=False)
        self.place_tools=ttk.Frame(self.f);self.place_tools.grid(row=self.row,column=0,columnspan=2,sticky='ew',pady=6);self.row+=1
        self.map_place_btn=ttk.Button(self.place_tools,text='Original outdoors · Mojave map…',command=self.pick_original_map);self.map_place_btn.pack(side='left',padx=(0,5))
        self.interior_place_btn=ttk.Button(self.place_tools,text='Original indoors · Search…',command=self.pick_original_interior);self.interior_place_btn.pack(side='left')
        self.note('Choose a project location above and click Place visually, or browse the original game using either button. You can leave the actor unplaced for now.')
        self.visual_original_btn=ttk.Button(self.f,text='Place visually in selected location…',command=self.visual_original,style='Accent.TButton');self.visual_original_btn.grid(row=self.row,column=1,sticky='w',pady=6);self.row+=1
        self.show_coordinates=tk.BooleanVar(self,value=True);ttk.Checkbutton(self.f,text='Manual position / facing coordinates',variable=self.show_coordinates,command=self.toggle_coordinates).grid(row=self.row,column=1,sticky='w',pady=4);self.row+=1
        coordinate_first=self.row
        for k,l,default in [('x','X',2048),('y','Y',2048),('z','Z / height',0),('angle','Facing (degrees)',0)]:self.placement_widgets.append(self.field(k,l,p.get(k,default)))
        self.coordinate_widgets=[w for w in self.f.grid_slaves() if coordinate_first<=int(w.grid_info()['row'])<self.row]
        self.note('New exteriors use Z relative to terrain. Original locations and interiors use absolute game coordinates. Project locations are listed first, including original areas added to Home. Coordinates are available for precise adjustments.')
        self.placement_widgets[0].bind('<<ComboboxSelected>>',self.location_changed)
        if self.initial_location and self.initial_location!=(p.get('world'),p.get('cell')):self.location_changed()
        from ftt.actors.npc_inventory_ui import InventoryPanel
        self.inventory_panel=InventoryPanel(self.npc_tabs,self,d);self.npc_tabs.add(self.inventory_panel,text='Inventory');self.npc_tabs.bind('<<NotebookTabChanged>>',lambda e:self.inventory_panel.show_catalog() if self.npc_tabs.index('current')==3 else None)
        from ftt.actors.npc_stats_ui import StatsPanel
        self.stats_panel=StatsPanel(self.npc_tabs,self,d);self.npc_tabs.add(self.stats_panel,text='Stats')
        from ftt.actors.npc_factions_ui import FactionRows
        self.faction_panel=FactionRows(self.npc_tabs,self.s,self.app.game_master,d.get('factions',[]),seed=lambda:self.templates.get(self.current_base()));self.npc_tabs.add(self.faction_panel,text='Factions');self.replace_factions=tk.BooleanVar(self,value='factions' in d);self.faction_override_check=ttk.Checkbutton(self.faction_panel,text='Replace original faction list (unchecked = preserve original memberships)',variable=self.replace_factions);self.faction_override_check.pack(anchor='w',before=self.faction_panel.winfo_children()[0])
        from ftt.actors.npc_behavior_ui import BehaviorPanel
        self.behavior_panel=BehaviorPanel(self.npc_tabs,self,d);self.npc_tabs.add(self.behavior_panel,text='Behavior')
        from ftt.actors.npc_schedule_ui import SchedulePanel
        self.schedule_panel=SchedulePanel(self.npc_tabs,self,d);self.npc_tabs.add(self.schedule_panel,text='Schedule')
        from ftt.actors.npc_roles_ui import RolesPanel
        self.roles_panel=RolesPanel(self.npc_tabs,self,d);self.npc_tabs.add(self.roles_panel,text='Roles')
        from ftt.actors.npc_services_ui import ServicesPanel
        self.services_panel=ServicesPanel(self.npc_tabs,d,dialog=self);self.npc_tabs.add(self.services_panel,text='Services')
        from ftt.actors.npc_record_links_ui import ActorLinksPanel
        self.actor_links_panel=ActorLinksPanel(self.npc_tabs,self,d);self.npc_tabs.add(self.actor_links_panel,text='Records')
        self.f=outer;self.update_npc_origin();self.name_entry.focus_set()
    def toggle_clothing_details(self):
        for w in self.manual_clothing_widgets:
            if self.show_advanced_clothing.get():w.grid()
            else:w.grid_remove()
    def toggle_coordinates(self):
        for w in self.coordinate_widgets:
            if self.show_coordinates.get():w.grid()
            else:w.grid_remove()
    def refresh_placement_locations(self):
        selected=self.get('location');loc=self.locations.get(selected)
        self.locations=dict(self.project_locations)
        if self.all_locations.get():
            known=set(self.locations.values())
            for cid,(label,typ,xy,_) in sorted(self.original_catalog.items(),key=lambda item:item[1][0].casefold()):
                if (-1,cid) not in known:self.locations[f'Original {typ.lower()} · {label} [{cid:08X}]']=(-1,cid)
        # Hiding non-project areas must never silently unplace the actor.
        if loc is not None and loc not in self.locations.values():self.locations[selected]=loc
        self.placement_widgets[0]['values']=list(self.locations)
        self.vars['location'].set(next((k for k,v in self.locations.items() if v==loc),'Not placed'))
        self.update_visual_original()
    def location_changed(self,event=None):
        loc=self.locations.get(self.get('location'))
        if loc and loc[0]==-1 and loc[1] in self.original_catalog:
            xy=self.original_catalog[loc[1]][2]
            if xy:
                self.vars['x'].set(str(xy[0]*4096+2048));self.vars['y'].set(str(xy[1]*4096+2048))
            else:self.vars['x'].set('0');self.vars['y'].set('0')
            self.vars['z'].set('0')
        elif loc:
            for k,v in (('x',2048),('y',2048),('z',0)):self.vars[k].set(str(v))
        self.confirmed_visual_location=None
        self.pending_location_choice=(loc,tuple(self.get(k) for k in ('x','y','z'))) if loc else None
        self.update_visual_original()
    def placement_summary(self):
        loc=self.locations.get(self.get('location'))
        if loc is None:return 'Not placed — choose a location before playtesting.'
        pending=getattr(self,'pending_location_choice',None)==(loc,tuple(self.get(k) for k in ('x','y','z')))
        return ('Location selected — position not confirmed. Open visual placement.' if pending else 'Position: '+', '.join(k.upper()+' '+self.get(k) for k in ('x','y','z'))+(' (terrain-relative Z)' if loc[0]!=-1 and loc[1]==-1 else ' (absolute Z)'))
    def update_visual_original(self):
        loc=self.locations.get(self.get('location'));enabled=self.current_origin() not in ('existing','override')
        self.visual_original_btn.state(['!disabled'] if enabled and loc and (loc[0]!=-1 or loc[1] in self.original_catalog) else ['disabled'])
        for btn in (self.map_place_btn,self.interior_place_btn):btn.state(['!disabled'] if enabled else ['disabled'])
    def pick_original_map(self):
        from ftt.actors.npc_guided_ui import original_map
        return original_map(self)
    def pick_original_interior(self):
        from ftt.actors.npc_guided_ui import original_interiors
        return original_interiors(self)
    def visual_location(self,loc,label):
        from ftt.actors.npc_guided_ui import placement
        try:return placement(self,loc,label)
        except (ValueError,OSError,TypeError,KeyError) as exc:messagebox.showerror('NPC placement',str(exc),parent=self)
    def visual_original(self):
        loc=self.locations.get(self.get('location'))
        if loc:return self.visual_location(loc,self.get('location'))
    def current_origin(self):return self.origin_labels[self.get('origin')]
    def current_base(self):
        if self.current_origin()=='generic':return self.seeds.get((self.races.get(self.get('race')),self.get('gender')=='Female'))
        return self.base_labels.get(self.get('base'))
    def update_npc_origin(self,event=None):
        from ftt.actors.npc_design import label,traits,independent
        mode=self.current_origin();generic=mode=='generic';linked=mode=='existing';original=mode=='override';fixed=linked or original
        self.search.configure(state='disabled' if generic else 'normal');self.base_combo.configure(state='disabled' if generic else 'readonly')
        self.filter_templates()
        if generic:
            self.race_combo.configure(values=list(self.races),state='readonly')
            if self.get('race') not in self.races:self.vars['race'].set(next(iter(self.races),''))
            genders=[g for g in ('Male','Female') if (self.races.get(self.get('race')),g=='Female') in self.seeds];self.gender_combo.configure(values=genders,state='readonly')
            if self.get('gender') not in genders:self.vars['gender'].set(genders[0] if genders else '')
        else:
            r=self.templates.get(self.current_base());t=traits(r) if r else None
            race=self.race_names.get(t[0],f'Unknown race [{t[0]:06X}]') if t else 'Unknown / inherited' if r else ''
            gender=('Female' if t[1] else 'Male') if t else 'Unknown / inherited' if r else ''
            self.vars['race'].set(race);self.vars['gender'].set(gender)
            choices=list(self.races)
            if race and race not in choices:choices.append(race)
            genders=[g for g in ('Male','Female') if (self.races.get(race),g=='Female') in self.seeds]
            if gender and gender not in genders:genders.append(gender)
            self.race_combo.configure(values=choices,state='readonly' if r and not fixed and self.races else 'disabled')
            self.gender_combo.configure(values=genders,state='readonly' if r and not fixed and len(genders)>1 else 'disabled')
        n=self.current_base();r=self.templates.get(n)
        self.edid_entry.configure(state='normal')
        if original and r:
            self.vars['edid'].set(string(r.fields()['EDID']))
            from original_npcs import warnings
            try:guard(self.app.game_master,n);self.seed_info.set(warnings(r))
            except ValueError as exc:self.seed_info.set(str(exc))
            self.edid_entry.configure(state='disabled')
        if generic:self.seed_info.set('Generic starting face: '+label(r)+' — race and gender matched; starting inventory cleared.' if r else 'No independent starting actor is available for this race and gender.')
        elif r and not original:self.seed_info.set(('Linked actor; the game record is unchanged. NPC name is a project label only.' if linked else 'Copies the selected actor’s appearance and basic AI, not scripts, factions or packages. Changing race or gender switches to a compatible generic starting face.') if linked or independent(r) else 'This actor uses an inherited template. Choose a different NPC to clone.')
        elif not r:self.seed_info.set('Choose a starting NPC from the list, or select Generic race / gender.')
        for i,w in enumerate(self.placement_widgets):w.configure(state='disabled' if fixed else 'readonly' if i==0 else 'normal')
        self.npc_tabs.tab(2,state='disabled' if fixed else 'normal');self.npc_tabs.tab(3,state='disabled' if linked else 'normal');self.update_inventory_mode();self.refresh_outfit();self.inventory_panel.refresh();self.npc_tabs.tab(4,state='disabled' if linked else 'normal');self.stats_panel.refresh();self.npc_tabs.tab(5,state='disabled' if linked else 'normal');self.npc_tabs.tab(6,state='disabled' if linked else 'normal');self.behavior_panel.refresh();self.npc_tabs.tab(7,state='disabled' if fixed else 'normal');self.npc_tabs.tab(8,state='disabled' if fixed else 'normal');self.npc_tabs.tab(9,state='disabled' if fixed else 'normal');self.npc_tabs.tab(self.actor_links_panel,state='disabled' if fixed else 'normal');self.update_visual_original()
        if original:
            if not self.faction_override_check.winfo_manager():self.faction_override_check.pack(anchor='w',before=self.faction_panel.winfo_children()[0])
            if self.original_faction_seed!=n and not self.replace_factions.get():
                from ftt.actors.npc_factions import seed_rows
                self.faction_panel.rows=seed_rows(r);self.faction_panel.refresh()
                self.original_faction_seed=n
            self.faction_panel.hint.set('Unchecked: original faction data is preserved exactly. Check Replace to use the list above; this can change quest and combat behavior.')
        else:self.faction_override_check.pack_forget()
        old=self.s['npcs'].get(self.key,{})
        if override(old):
            self.origin_combo.configure(state='disabled');self.base_combo.configure(state='disabled');self.search.configure(state='disabled')
        if getattr(self,'guided',False):self.guide_show(self.guide_page)
    def update_inventory_mode(self):
        self.npc_tabs.tab(1,state='disabled' if self.current_origin()=='existing' or self.inventory_panel.custom() else 'normal')
    def change_npc_traits(self,event=None):
        from ftt.actors.npc_design import traits
        if self.current_origin()=='template':
            r=self.templates.get(self.current_base());t=traits(r) if r else None
            race=self.races.get(self.get('race'));female=self.get('gender')=='Female'
            if race is None or (t and t==(race,female)):
                self.update_npc_origin();return
            # Do not splice race/sex into an incompatible FaceGen record. Make
            # the conversion explicit; the name, placement and custom outfit stay.
            if not messagebox.askyesno('Change starting appearance','Changing race or gender replaces the selected template with a compatible generic character. Its original face and inherited outfit/AI will not be retained. Your NPC name, placement and custom clothing stay. Continue?',parent=self):
                self.update_npc_origin();return
            self.vars['origin'].set('Generic race / gender')
        self.update_npc_origin()
    def filter_templates(self,event=None):
        from ftt.actors.npc_design import independent
        words=self.get('search').casefold().split();self.base_combo.configure(values=[k for k,n in self.base_labels.items() if (self.current_origin()=='existing' or n in self.independent_templates) and all(w in k.casefold() for w in words)])
    def fill_npc(self,event=None):
        n=self.current_base()
        if n is not None and (not self.get('name').strip() or self.get('name')==self.auto_name):
            self.auto_name=string(self.templates[n].fields()['FULL']);self.vars['name'].set(self.auto_name)
        self.update_npc_origin()
    def project_equipment(self):
        # Preserve the currently configured starting clothing and items when
        # transitioning to explicit inventory; no new equipment is added here.
        panel=self.inventory_panel
        if getattr(self,'guided',False):self.toggle_guide()
        if not panel.custom():
            panel.rows=panel.starting();panel.mode.set('Custom inventory');panel.change_mode()
        self.npc_tabs.select(panel);panel.show_catalog()
    def refresh_outfit(self,event=None):
        from ftt.actors.npc_design import armor_browse_metadata,label,traits,slot_description
        from core import fields,U
        r=self.templates.get(self.current_base());t=traits(r) if r else None;self.outfit_catalog,labels=armor_browse_metadata(self.app.game_master,t[1] if t else None);custom=self.get('outfit_mode')=='Custom outfit';words=self.get('outfit_search').casefold().split()
        self.outfit_labels={name:n for name,n in labels if all(w in name.casefold() for w in words)};self.outfit_combo.configure(values=list(self.outfit_labels),state='readonly' if custom else 'disabled')
        if self.get('outfit_item') not in self.outfit_labels:self.vars['outfit_item'].set(next(iter(self.outfit_labels),''))
        self.browse_armor_btn.configure(state='disabled' if self.current_origin()=='existing' or self.inventory_panel.custom() else 'normal');self.add_outfit_btn.configure(state='normal' if custom else 'disabled');self.remove_outfit_btn.configure(state='normal' if custom else 'disabled')
        ids=self.outfit_ids if custom else [U('<I',b)[0] for k,b in fields(r.data()) if k=='CNTO' and len(b)>=8 and U('<I',b)[0] in getattr(self.app.game_master,'npc_armor',{})] if r and self.current_origin()!='generic' else []
        self.outfit_tree.delete(*self.outfit_tree.get_children())
        for n in dict.fromkeys(ids):
            rec=getattr(self.app.game_master,'npc_armor',{}).get(n);self.outfit_tree.insert('','end',iid=str(n),text=label(rec) if rec else f'Missing item [{n:06X}]',values=(slot_description(rec) if rec else 'Missing',))
        self.outfit_hint.set('Custom outfit replaces direct clothing and randomized leveled inventory; other direct items are retained. Original actor changes can affect quests.' if self.current_origin()=='override' and custom else 'Custom outfit replaces direct clothing and randomized leveled inventory; other direct items are retained.' if custom and self.current_origin()!='generic' else 'Generic NPCs start with an empty inventory; add clothing using Custom outfit.' if self.current_origin()=='generic' else 'Inherited clothing is shown here. Select Custom outfit to choose your own.')
    def browse_armor(self):
        from ftt.actors.npc_guided_ui import ArmorBrowser
        return ArmorBrowser(self)
    def wear_armor(self,n):
        from ftt.actors.npc_design import armor_flags
        from core import fields,U
        if n not in self.outfit_catalog:return
        if self.get('outfit_mode')!='Custom outfit':
            r=self.templates.get(self.current_base());self.outfit_ids=[U('<I',b)[0] for k,b in fields(r.data()) if k=='CNTO' and len(b)>=8 and U('<I',b)[0] in self.outfit_catalog] if r and self.current_origin()!='generic' else []
        mask=armor_flags(self.outfit_catalog[n]);self.outfit_ids=[i for i in self.outfit_ids if i!=n and (i not in self.outfit_catalog or not armor_flags(self.outfit_catalog[i])&mask)]+[n]
        self.vars['outfit_mode'].set('Custom outfit');self.refresh_outfit();self.outfit_tree.selection_set(str(n))
    def add_outfit(self):
        from ftt.actors.npc_design import armor_flags
        n=self.outfit_labels.get(self.get('outfit_item'))
        if n is None or n in self.outfit_ids:return
        mask=armor_flags(self.outfit_catalog[n]);conflicts=[i for i in self.outfit_ids if i in self.outfit_catalog and armor_flags(self.outfit_catalog[i])&mask]
        if conflicts:
            messagebox.showerror('Clothing conflict','Remove the overlapping clothing item first.',parent=self);return
        self.outfit_ids.append(n);self.refresh_outfit();self.outfit_tree.selection_set(str(n))
    def remove_outfit(self):
        selected=self.outfit_tree.selection()
        if selected and int(selected[0]) in self.outfit_ids:self.outfit_ids.remove(int(selected[0]));self.refresh_outfit()
    def faction(self):
        from ftt.actors.npc_factions_ui import Ranks,FactionRows
        from ftt.actors.npc_factions import FLAGS
        d=self.s.get('factions',{}).get(self.key,{})
        self.field('name','Faction name',d.get('name',''));self.field('edid','Project Editor ID',d.get('edid',f'NVFMT_Faction_{self.s["next"]:06X}'))
        tabs=ttk.Notebook(self.f);tabs.grid(row=self.row,column=0,columnspan=2,sticky='nsew',pady=8);self.f.rowconfigure(self.row,weight=1)
        outer=self.f;old=self.row;self.f=ttk.Frame(tabs,padding=12);tabs.add(self.f,text='Flags');self.row=0
        for k,title in zip(FLAGS,('Hidden from player','Evil','Special combat','Track crime','Allow sell')):self.flag(k,title,d.get(k,False))
        self.note('These are native faction flags. Vendor services and player reputation records are separate systems, not generated by these flags.');self.f=outer;self.row=old+1
        self.rank_panel=Ranks(tabs,d.get('ranks',[dict(rank=0,male='Member',female='Member')]));tabs.add(self.rank_panel,text='Ranks')
        self.relation_panel=FactionRows(tabs,self.s,self.app.game_master,d.get('relations',[]),relations=True,exclude=self.key);tabs.add(self.relation_panel,text='Relationships')
    def quest(self):
        d=self.s['quests'].get(self.key,{})
        self.field('edid','Quest Editor ID',d.get('edid','NVFMT_Quest'));self.field('name','Quest name',d.get('name',''));self.field('priority','Priority (0–100)',d.get('priority',50));self.flag('start','Enable quest when game starts',d.get('start',True))
        self.note('Objectives are the tasks shown in the Pip-Boy. Stages track progress behind the scenes. To control how the player moves between steps, use Edit quest flow. Add or Update selected saves a row in this draft.')
        from ftt.narrative.quest_rewards import summary,payment
        self.guided_payment=payment(d,self.key) if self.key else None
        if self.guided_payment is not None:
            pay=ttk.Frame(self.f);pay.grid(row=self.row,column=0,columnspan=2,sticky='ew',pady=3);self.row+=1
            for k,label,n in [('reward_xp','Completion XP',self.guided_payment[0]),('reward_caps','Completion caps',self.guided_payment[1])]:
                ttk.Label(pay,text=label).pack(side='left',padx=(0,5));self.vars[k]=tk.StringVar(self,value=str(n));ttk.Entry(pay,textvariable=self.vars[k],width=9).pack(side='left',padx=(0,12))
            ttk.Label(pay,text='0 = no reward',style='Hint.TLabel').pack(side='left')
        else:self.note(summary(d))
        from ftt.narrative.quest_rows_ui import QuestRows
        from ftt.narrative.quest_targets import marker_choices
        for name,label in [('stages','Progress stages'),('objectives','Player objectives')]:
            ttk.Label(self.f,text=label).grid(row=self.row,column=0,sticky='nw',pady=3)
            widget=QuestRows(self.f,d.get(name,[]),name=='stages',marker_choices(self.s) if name=='objectives' else None);setattr(self,name+'_editor',widget);widget.grid(row=self.row,column=1,sticky='ew',pady=3);self.row+=1
            if name=='stages':
                ttk.Button(self.f,text='What happens at this stage…',command=self.stage_actions).grid(row=self.row,column=1,sticky='w',pady=3);self.row+=1
    def stage_actions(self):
        if not self.key:
            messagebox.showinfo('Stage actions','Save this new quest before authoring stage scripts.',parent=self);return
        n=self.stages_editor.selected()
        if n is None:
            self.stages_editor.status.set('Select a quest stage first.');return
        from ftt.narrative.quest_actions_ui import ActionEditor
        row=next(r for r in self.stages_editor.rows if r['index']==n)
        draft=deepcopy(self.s);draft['quests'][self.key]['stages']=self.stages_editor.value();draft['quests'][self.key]['objectives']=self.objectives_editor.value()
        def apply(actions):
            if actions:row['actions']=actions
            else:row.pop('actions',None)
            self.s['script_items']=draft.get('script_items',{});self.stages_editor.status.set(f'Stage {n}: {len(actions)} actions saved in draft.');self.stages_editor.refresh();self.stages_editor.tree.selection_set(str(n))
        return ActionEditor(self,draft,self.key,{'name':f'Stage {n}','actions':row.get('actions',[])},apply,context='Runs when this quest stage is set. Save the quest to commit.',master=self.app.game_master,world=self.world,app=self.app)
    def topic(self):
        q,t=self.key.split(':') if self.key else (None,None);d=self.s['quests'][q]['topics'][t] if q else {};self.quests={f"{v['name']} [{v['edid']}]":k for k,v in story_quests(self.s).items()};self.speakers={f"{v['name']} [{v['edid']}]":k for k,v in self.s['npcs'].items()}
        self.field('quest','Quest',next((a for a,b in self.quests.items() if b==q),next(iter(self.quests))),self.quests);self.field('speaker','Speaker',next((a for a,b in self.speakers.items() if b==d.get('speaker')),next(iter(self.speakers))),self.speakers);self.field('edid','Topic Editor ID',d.get('edid','NVFMT_Topic'));self.field('name','Player dialogue option',d.get('name',''));self.text('response','NPC response',d.get('response',''),7);self.field('stage','Exact quest stage (blank = any)',d['stage'] if d.get('stage') is not None else '');self.flag('goodbye','End conversation after response',d.get('goodbye',False));self.flag('once','Say once',d.get('once',False));self.note('Dialogue appears for the selected actor and optional stage. Use Dialogue graph to manage entry topics and linked choices. Use Dialogue graph to edit quest actions. Use Voice in Dialogue graph to attach a recording. Custom greetings are not yet implemented.')
    @timed("NPC/quest editor save")
    def save(self,open_appearance=False):
        try:
            s=deepcopy(self.s);key=self.key;d={k:self.get(k).strip() for k in ('edid','name')}
            if self.kind=='npcs':
                if any(c.recorder is not None for panel in (self.roles_panel,self.services_panel) for c in panel.voice_controls.values()):raise ValueError('Stop recording your voice line before creating or saving the character.')
                self.services_panel.finish_custom()
                mode=self.current_origin();base=self.current_base()
                if base is None:raise ValueError('Choose an available starting NPC, race and gender first.')
                d.update(base=base,clone=mode not in ('existing','override'),origin=mode,placement=None)
                if override(d):
                    r=guard(self.app.game_master,base);d['edid']=string(r.fields()['EDID'])
                    old=s['npcs'].get(key,{})
                    if old.get('clone'):raise ValueError('Create a separate original NPC override rather than converting a new NPC. Existing placements and dialogue must retain their identity.')
                    if not override(old):
                        from original_npcs import warnings
                        if not messagebox.askyesno('Edit original game actor?',warnings(r)+'\n\nUse a disposable game save for testing. Continue?',parent=self):return
                    if any(k!=key and v['base']==base and not v['clone'] for k,v in s['npcs'].items()):raise ValueError('This original NPC is already in the roster. Edit its existing entry instead.')
                if mode=='generic':d.update(race=self.races[self.get('race')],female=self.get('gender')=='Female')
                if editable(d):
                    if self.get('outfit_mode')=='Custom outfit':d['outfit']=list(self.outfit_ids)
                    if self.inventory_panel.custom():d['inventory']=[dict(r) for r in self.inventory_panel.rows]
                    stats=self.stats_panel.value()
                    if stats is not None:d['stats']=stats
                    behavior=self.behavior_panel.value()
                    if behavior is not None:d['behavior']=behavior
                    if d['clone']:
                        links=self.actor_links_panel.value()
                        if links:
                            d['record_links']=links
                            from ftt.actors.npc_record_links import check_race
                            check_race(self.world,d,self.templates[base])
                        schedule=self.schedule_panel.value(s)
                        if schedule:d['schedule']=schedule
                    if (d['clone'] and self.faction_panel.rows) or (override(d) and self.replace_factions.get()):d['factions']=deepcopy(self.faction_panel.rows)
                    loc=self.locations[self.get('location')] if d['clone'] else None
                    if loc is not None:
                        from ftt.actors.npc_placement import placement_record
                        d['placement']=placement_record(self.world,loc,[self.get(k) for k in ('x','y','z')],self.get('angle'),self.app.game_master)
                        if getattr(self,'pending_location_choice',None)==(loc,tuple(self.get(k) for k in ('x','y','z'))):raise ValueError('Starting location is selected but the position is not confirmed. Open Placement and click a floor or terrain surface, or set the coordinates deliberately.')
                    (original_parts if override(d) else clone_parts)(self.templates[base],d,self.app.game_master)
                if open_appearance and not editable(d):raise ValueError('Linked game actors are not new project NPCs. Open the original actor in Characters to edit it.')
                old=s['npcs'].get(key,{})
                for field in ('events','event_script_id','companion_slots','cloned_voice','patrol'):
                    if field in old:d[field]=deepcopy(old[field])
                if old.get('private_voice'):
                    if d['base']!=old['base'] or d['clone']!=old['clone']:raise ValueError('Restore original game voice in Sound Studio before changing the character template.')
                    d['private_voice']=deepcopy(old['private_voice'])
                if old.get('inherited_voice'):
                    if not d['clone'] or d['base']!=old['base']:raise ValueError('Restore original voice lines in Sound Studio before changing the character template.')
                    d['inherited_voice']=deepcopy(old['inherited_voice'])
                if not d['clone'] and ('events' in d or d.get('companion_slots')):raise ValueError('Remove NPC event actions before changing its origin.')
                key=key or allocate(s)
                from ftt.actors.npc_roles import configure as configure_merchant
                if 'merchant' in old:d['merchant']=deepcopy(old['merchant'])
                configure_merchant(d,s,self.roles_panel.value() if d['clone'] else None)
                from ftt.actors.npc_companion import configure as configure_companion
                if 'companion' in old:d['companion']=deepcopy(old['companion'])
                configure_companion(d,s,self.roles_panel.companion_value() if d['clone'] else None)
                from ftt.actors.npc_services import configure as configure_services
                if 'services' in old:d['services']=deepcopy(old['services'])
                configure_services(d,s,self.services_panel.value() if d['clone'] else None)
                if d['clone']:
                    from ftt.actors.npc_role_voice import merge_recordings
                    merge_recordings(d,self.roles_panel.recordings,self.services_panel.recordings)
                s['npcs'][key]=d
                if d['clone']:self.services_panel.commit_custom(s,key,d['name'])
            elif self.kind=='factions':
                from ftt.actors.npc_factions import FLAGS
                d.update({k:self.get(k) for k in FLAGS});d.update(ranks=deepcopy(self.rank_panel.rows),relations=deepcopy(self.relation_panel.rows));s.setdefault('factions',{})[key or allocate(s)]=d
            elif self.kind=='quests':
                if self.guided_payment is not None:
                    from ftt.narrative.quest_rewards import configure_payment
                    xp,caps=int(self.get('reward_xp')),int(self.get('reward_caps'))
                    if (xp,caps)!=self.guided_payment:configure_payment(s['quests'][key],key,xp,caps,s,self.app.game_master)
                d.update(priority=int(self.get('priority')),start=self.get('start'),stages=[],objectives=[],topics=s['quests'].get(key,{}).get('topics',{}))
                d['stages']=self.stages_editor.value();d['objectives']=self.objectives_editor.value()
                if key and 'script' in s['quests'][key]:d['script']=deepcopy(s['quests'][key]['script'])
                s['quests'][key or allocate(s)]=d
            else:
                q=self.quests[self.get('quest')];old,t=key.split(':') if key else (None,allocate(s));stage=self.get('stage').strip();d.update(speaker=self.speakers[self.get('speaker')],response=self.get('response').strip(),stage=int(stage) if stage else None,goodbye=self.get('goodbye'),once=self.get('once'))
                if old:
                    original=s['quests'][old]['topics'][t]
                    for field in ('choices','top_level','graph_pos','conditions','actions','compiled_actions','voice_audio'):
                        if field in original:d[field]=deepcopy(original[field])
                    del s['quests'][old]['topics'][t]
                s['quests'][q]['topics'][t]=d
            self.owner.commit(s,'Save '+self.kind,self.world)
            if getattr(self,'draft_controls',None):self.draft_controls.committed()
            self.destroy()
            if open_appearance and self.kind=='npcs':
                from ftt.projects.project_npc_characters import key as character_key
                self.app.workflows.resume_character(character_key(key))
        except Exception as exc:messagebox.showerror('Cannot save',str(exc),parent=self)
