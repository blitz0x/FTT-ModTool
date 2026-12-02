"""Dedicated companion authoring; edits the same NPC draft and uses normal publish.
No new project schema, runtime features, or secondary working files.
"""
import tkinter as tk
from tkinter import ttk
from narrative_ui import EditDialog
from dark_dialogs import messagebox
from ftt.actors.npc_inventory import conflicts
from ftt.actors.npc_companion import DEFAULTS
from ftt.actors.companion_setup import PROFILES, KITS, profile, kit, merge_kit, describe_kit
import math

# Tab indices from EditDialog.npc; stable page names are independent of notebook labels.
PAGES = (
    (0, 'Identity', 'Choose a name and a starting face. Templates create independent characters.'),
    (1, 'Clothing', 'Choose the outfit the companion starts with.'),
    (3, 'Carried equipment', 'Choose weapons, ammunition, healing items and other supplies. Your starting clothing and equipment are copied automatically. Add weapons and supplies here.'),
    (6, 'Personality & combat', 'Apply a companion profile or customize the native combat settings. Faction relationships are configured separately.'),
    (4, 'Attributes & skills', 'Optional: customize level scaling, health, skills and essential status.'),
    (5, 'Factions', 'Optional: assign faction memberships and ranks.'),
    (8, 'Recruitment & commands', 'Customize recruitment, waiting, following, equipment access and dismissal dialogue, plus follow distance and optional recruitment requirements.'),
    (9, 'Services', 'Optional: offer repair, training or appearance services.'),
    (7, 'Life when dismissed', 'Optional: set a normal daily schedule. Without one, the companion returns toward its starting location.'),
    (2, 'Starting location', 'Choose a home or first meeting location, then click the exact NPC position. You can also save unplaced and finish later.'),
    (10, 'Review & create', 'Review the companion before saving. The project generates the native scripts, dialogue and AI packages during publishing.'),
)
OPTIONAL = {4,5,7,9}
# Text presets only, deliberately separate from native AI personality.
DIALOGUE_TONES = {
    'Standard': {k:v[1] for k,v in DEFAULTS.items()},
    'Warm': dict(recruit="I'd love to. Let's go together.",wait="Of course. I'll be here when you get back.",follow="Ready when you are!",trade="Anything you need.",dismiss="Take care of yourself out there."),
    'Reserved': dict(recruit="All right. For now.",wait="Understood.",follow="Ready.",trade="Here.",dismiss="Until next time."),
    'Gruff': dict(recruit="Fine. Try to keep up.",wait="Don't take all day.",follow="About time.",trade="Just don't lose anything.",dismiss="Suit yourself. See you around."),
}


def page_order(detailed=False, custom_inventory=False):
    return tuple(i for i,_,_ in PAGES if (detailed or i not in OPTIONAL) and not (i==1 and custom_inventory))

class CompanionWizard(EditDialog):
    def __init__(self, owner, key=None):
        self.initial_personality_applied=False
        super().__init__(owner,'npcs',key,guided=True)
        self.geometry('1020x770');self.minsize(800,600)
        from ftt.actors.actor_wizard_drafts import install
        install(self,'companion')

    def npc(self):
        super().npc()
        self.origin_labels={k:v for k,v in self.origin_labels.items() if v in ('template','generic')}
        self.origin_combo.configure(values=list(self.origin_labels))
        if self.key is None and self.seeds:
            self.vars['origin'].set('Generic race / gender')
            self.update_npc_origin()
        self.roles_panel.enabled.set(False)
        self.roles_panel.companion_enabled.set(True)
        for w in (self.roles_panel.role_heading,self.roles_panel.role_presets,self.roles_panel.role_choices):w.pack_forget()
        tone_bar=ttk.Frame(self.roles_panel);tone_bar.pack(fill='x',before=self.roles_panel.companion_body if self.roles_panel.companion_body.winfo_manager() else None,pady=(0,8))
        ttk.Label(tone_bar,text='Response style').pack(side='left')
        self.tone=tk.StringVar(self,value='Standard');ttk.Combobox(tone_bar,values=list(DIALOGUE_TONES),textvariable=self.tone,state='readonly',width=18).pack(side='left',padx=6)
        ttk.Button(tone_bar,text='Apply to all five responses',command=self.apply_tone).pack(side='left')
        self.roles_panel.refresh()
        # Friendly starting behavior only for a newly created companion, once a
        # compatible seed is selected. Never overwrite an existing companion.
        self.apply_initial_personality()
        self.setup_quick_controls()

    def setup_quick_controls(self):
        b=self.behavior_panel
        profiles=ttk.LabelFrame(b,text='Companion combat profile',padding=6)
        profiles.pack(fill='x',before=b.winfo_children()[0],pady=(0,5))
        self.profile_name=tk.StringVar(self,value='Friendly traveler')
        ttk.Combobox(profiles,textvariable=self.profile_name,values=list(PROFILES),state='readonly',width=25).pack(side='left')
        ttk.Button(profiles,text='Apply profile',command=self.apply_profile).pack(side='left',padx=6)
        ttk.Label(profiles,text='Sets behavior, combat style (if available) and follow distance.',style='Hint.TLabel',wraplength=380).pack(side='left',fill='x',expand=True)
        self.profile_status=tk.StringVar(self)
        ttk.Label(b,textvariable=self.profile_status,style='Hint.TLabel',wraplength=700).pack(fill='x')
        p=self.inventory_panel
        kitbar=ttk.LabelFrame(p,text='Starter equipment • keeps existing clothing and items',padding=6)
        kitbar.grid(row=6,column=0,columnspan=3,sticky='ew',pady=5)
        self.kit_name=tk.StringVar(self,value=KITS[0]);self.kit_status=tk.StringVar(self)
        ttk.Combobox(kitbar,textvariable=self.kit_name,values=KITS,state='readonly',width=24).pack(side='left')
        ttk.Button(kitbar,text='Add starter kit…',command=self.apply_kit).pack(side='left',padx=5)
        ttk.Label(kitbar,textvariable=self.kit_status,style='Hint.TLabel',wraplength=420).pack(side='left',fill='x',expand=True)
        p=self.roles_panel
        follow=ttk.Frame(p.companion_body);follow.grid(row=9,column=0,columnspan=4,sticky='ew',pady=4)
        ttk.Label(follow,text='Follow distance:').pack(side='left')
        for label,n in (('Close',128),('Normal',256),('Far',512)):
            ttk.Button(follow,text=label,command=lambda n=n:p.distance.set(str(n))).pack(side='left',padx=3)

    def apply_profile(self):
        from ftt.actors.npc_behavior import ENUMS
        b=self.behavior_panel
        if not b.available:
            self.profile_status.set('Choose a supported starting actor first.');return
        values,style,distance,missing=profile(self.profile_name.get(),getattr(self.app.game_master,'npc_combat_styles',{}))
        b.mode.set('Custom behavior')
        for k,v in values.items():b.vars[k].set(ENUMS[k][v] if k in ENUMS else str(v))
        # Disable inherited aggression-radius behavior; do not silently retain a hostile seed radius.
        b.vars['radius_enabled'].set(False)
        label=next((k for k,v in b.style_labels.items() if v==style),None)
        if label is not None and not missing:b.vars['style'].set(label)
        b.update_controls();self.roles_panel.distance.set(str(distance))
        self.profile_status.set('Profile applied.'+(' Requested combat style is missing; existing style retained.' if missing else ''))

    def apply_kit(self):
        p=self.inventory_panel
        if self.current_base() is None:
            self.kit_status.set('Choose a starting actor first.');return
        rows,notes=kit(self.app.game_master,self.kit_name.get())
        if not rows:
            self.kit_status.set('No matching items in loaded game data.');return
        if not messagebox.askyesno('Add starter equipment?',describe_kit(self.app.game_master,rows,notes)+'\n\nExisting clothing and supplies are kept. Continue?',parent=self):return
        p.rows=merge_kit(p.rows if p.custom() else p.starting(),rows)
        p.mode.set('Custom inventory');p.change_mode()
        self.kit_status.set('Kit added. '+('Some items were unavailable.' if notes else 'You can adjust quantities above.'))

    def apply_tone(self):
        for kind,response in DIALOGUE_TONES[self.tone.get()].items():
            self.roles_panel.companion_lines[kind][1].set(response)

    def update_npc_origin(self,event=None):
        super().update_npc_origin(event)
        self.apply_initial_personality()

    def apply_initial_personality(self):
        if self.key is None and not self.initial_personality_applied and self.behavior_panel.available:
            self.initial_personality_applied=True
            self.roles_panel.companion_personality()

    def setup_guided_npc(self):
        # Reserve the bottom action bar before the expanding notebook.
        # Otherwise a tall requested tab can consume the entire window.
        self.bar.pack_configure(before=self.f)
        self.title('Edit Companion • Guided' if self.key else 'Create Companion • Guided')
        from design_ui import ScrollPanel
        review_tab=ttk.Frame(self.npc_tabs,padding=8);self.npc_tabs.insert(10,review_tab,text='Review')  # Records is an advanced tab, not the review page.
        shortcuts=ttk.Frame(review_tab);shortcuts.pack(side='bottom',fill='x',pady=4)
        self.review_scroll=ScrollPanel(review_tab,padding=8);self.review_scroll.pack(fill='both',expand=True);review=self.review_scroll.content
        ttk.Label(review,text='Your companion',style='Title.TLabel').pack(anchor='w',pady=(0,10))
        self.summary=tk.StringVar(self);ttk.Label(review,textvariable=self.summary,justify='left',wraplength=830).pack(fill='x',anchor='w')
        self.readiness=tk.StringVar(self);ttk.Label(review,textvariable=self.readiness,style='Hint.TLabel',justify='left',wraplength=830).pack(fill='x',pady=8)
        for label,idx in (('Identity',0),('Equipment',3),('Combat',6),('Commands',8),('Placement',2)):
            ttk.Button(shortcuts,text=label,command=lambda idx=idx:self.jump_to(idx)).pack(side='left',padx=(0,5))
        ttk.Button(shortcuts,text='Daily routine…',command=self.plan_dismissed_routine).pack(side='left',padx=(0,5))
        ttk.Label(review,text='After saving, use Character Workshop for body sliders, face painting, hair and textures. Create a quest with the quest wizard, then select its completion stage under Recruitment requirements. Personal quests remain independently editable.',style='Hint.TLabel',wraplength=830,justify='left').pack(anchor='w',pady=12)
        self.review_scroll.bind_children()
        def resize_review(event):
            for w in review.winfo_children():
                if isinstance(w,ttk.Label):w.configure(wraplength=max(280,event.width-24))
        self.review_scroll.canvas.bind('<Configure>',resize_review,add='+')
        self.guided_tabs=list(self.npc_tabs.tabs());self.guide_page=0;self.guided=True;self.guide_indices=page_order()
        self.detailed=tk.BooleanVar(self,value=False)
        from wizard_steps import WizardSteps
        self.npc_tabs.grid_configure(row=1);self.f.rowconfigure(0,weight=0);self.f.rowconfigure(1,weight=1)
        self.steps_ui=WizardSteps(self.f);self.steps_ui.grid(row=0,column=0,columnspan=2,sticky='ew',pady=(0,8))
        self.guide_note=ttk.Label(self.f,text='',style='Hint.TLabel',wraplength=850,justify='left');self.guide_note.grid(row=2,column=0,columnspan=2,sticky='ew',pady=8)
        self.guide_bar=ttk.Frame(self.f);self.guide_bar.grid(row=3,column=0,columnspan=2,sticky='ew',pady=4)
        self.detail_check=ttk.Checkbutton(self.guide_bar,text='Include optional configuration pages',variable=self.detailed,command=self.change_detail);self.detail_check.pack(side='left')
        self.guide_toggle=ttk.Button(self.guide_bar,text='Show all tabs',command=self.toggle_guide);self.guide_toggle.pack(side='left',padx=8)
        self.cancel_button=next(w for w in self.bar.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='Cancel')
        self.cancel_button.pack_forget();self.cancel_button.pack(side='left')
        self.guide_next=ttk.Button(self.bar,text='Next',style='Accent.TButton',command=self.next_page)
        self.guide_back=ttk.Button(self.bar,text='Back',command=lambda:self.guide_show(self.guide_page-1))
        self.guide_id_widgets=[w for w in self.edid_entry.master.grid_slaves() if w.grid_info()['row']==self.edid_entry.grid_info()['row']]
        for w in self.guide_id_widgets:w.grid_remove()
        self.save_button.configure(text='Save companion' if self.key else 'Create companion')
        self.appearance_save_button.configure(text='Save & customize appearance…')
        self.npc_tabs.bind('<<NotebookTabChanged>>',self.on_companion_tab,add='+')
        self.guide_show(0)

    def plan_dismissed_routine(self):
        from ftt.actors.daily_routine_ui import RoutineWindow
        return RoutineWindow(self.schedule_panel,on_apply=self.refresh_summary)

    def jump_to(self,idx):
        if self.guided:self.guide_show(self.guide_indices.index(idx))
        else:self.npc_tabs.select(self.guided_tabs[idx])

    def on_companion_tab(self,event=None):
        if self.npc_tabs.select()==self.guided_tabs[10]:self.refresh_summary()

    def change_detail(self):
        idx=self.guide_indices[self.guide_page];order=page_order(self.detailed.get(),self.inventory_panel.custom())
        self.guide_show(order.index(idx) if idx in order else max(0,min(self.guide_page,len(order)-1)))

    def update_inventory_mode(self):
        super().update_inventory_mode()
        if getattr(self,'guided',False):self.change_detail()

    def next_page(self):
        if self.guide_indices[self.guide_page]==0:
            if not self.get('name').strip():
                self.guide_note.configure(text='Enter a name for your companion before continuing.');self.name_entry.focus_set();return
            if self.current_base() is None or self.current_origin() not in ('template','generic'):
                self.guide_note.configure(text='Choose an independent starting appearance before continuing.');return
        self.guide_show(self.guide_page+1)

    def guide_show(self,page):
        self.guide_indices=page_order(self.detailed.get(),self.inventory_panel.custom())
        self.guide_page=max(0,min(len(self.guide_indices)-1,page));idx=self.guide_indices[self.guide_page];tab=self.guided_tabs[idx]
        self.npc_tabs.tab(tab,state='normal');self.npc_tabs.select(tab)
        for t in self.guided_tabs:
            if t!=tab:self.npc_tabs.hide(t)
        short={0:'Identity',1:'Clothing',3:'Equipment',6:'Combat',4:'Stats',5:'Factions',8:'Commands',9:'Services',7:'Routine',2:'Placement',10:'Review'}
        self.steps_ui.set_names(short[i] for i in self.guide_indices);self.steps_ui.grid();self.steps_ui.show(self.guide_page)
        _,title,tip=next(p for p in PAGES if p[0]==idx)
        self.guide_note.configure(text=f'{self.guide_page+1} / {len(self.guide_indices)} • {title}\n{tip}')
        self.guide_back.configure(state='normal' if self.guide_page else 'disabled')
        final=idx==10
        self._show_actions(final)
        if not final:
            next_title=next(p[1] for p in PAGES if p[0]==self.guide_indices[self.guide_page+1])
            self.guide_next.configure(text='Next: '+next_title)
        if idx==3:
            p=self.inventory_panel
            if not p.custom() and self.current_base() is not None:
                # Seed custom inventory once, preserving the chosen clothing.
                # change_mode recalculates the page order and retains this page.
                p.rows=p.starting();p.mode.set('Custom inventory');p.change_mode();return
            p.show_catalog()
        if final:self.refresh_summary()

    def _show_actions(self,final,advanced=False):
        # One reserved action row. On review, replace Next with the actual
        # commit button (not a disabled Next and a second hidden footer).
        for widget in (self.save_button,self.appearance_save_button,self.guide_next,self.guide_back):
            widget.pack_forget()
        self.guide_next.configure(state='disabled' if final or advanced else 'normal')
        for widget in (self.save_button,self.appearance_save_button):
            widget.configure(state='normal' if final or advanced else 'disabled')
        if final or advanced:
            self.save_button.pack(side='right',padx=6)
            self.appearance_save_button.pack(side='left',padx=6)
        else:self.guide_next.pack(side='right',padx=6)
        if not advanced:self.guide_back.pack(side='right',padx=6)

    def toggle_guide(self):
        self.guided=not self.guided
        if self.guided:
            self.guide_toggle.configure(text='Show all tabs');self.detail_check.configure(state='normal')
            for w in self.guide_id_widgets:w.grid_remove()
            self.guide_show(self.guide_page)
        else:
            for t in self.guided_tabs:self.npc_tabs.tab(t,state='normal')
            for w in self.guide_id_widgets:w.grid()
            self.update_npc_origin();self.npc_tabs.select(self.guided_tabs[self.guide_indices[self.guide_page]])
            self.steps_ui.grid_remove();self.guide_toggle.configure(text='Return to wizard');self.detail_check.configure(state='disabled');self.guide_note.configure(text='Advanced view: all companion configuration tabs are available.');self.guide_back.configure(state='disabled');self._show_actions(True,advanced=True)
            self.refresh_summary()

    def refresh_summary(self):
        p=self.roles_panel;rows=self.inventory_panel.rows if self.inventory_panel.custom() else self.inventory_panel.starting()
        lines=[f"Name: {self.get('name') or '(enter a name)'}",f"Starting appearance: {self.get('race') or 'Not selected'} / {self.get('gender') or 'Not selected'}",f"Carried equipment: {len(rows)} item types ({'custom inventory' if self.inventory_panel.custom() else self.get('outfit_mode')})",f"Behavior: {self.behavior_panel.mode.get()}",f"Attributes: {self.stats_panel.mode.get()}",f"Factions: {len(self.faction_panel.rows)} memberships",f"Follow distance: {p.distance.get()} units",f"Recruitment: {p.companion_lines['recruit'][0].get()}",f"Response: {p.companion_lines['recruit'][1].get()}",f"Dismissed schedule: {len(self.schedule_panel.rows)} packages (home behavior if empty)",f"Starting location: {self.get('location')}"]
        lines.insert(-1,'Recruitment requirements: '+p.recruit_summary.get())
        service_labels={'repair':'Repair','barber':'Barber','surgery':'Plastic surgery','training':'Training'}
        services=[service_labels.get(k,k.title()) for k,v in self.services_panel.enabled.items() if v.get()]
        lines.insert(-1,'Services: '+(', '.join(services) if services else 'None'))
        if self.get('location')=='Not placed':lines.append('Needs placement before publishing.')
        lines.append(f'Voice recordings: {sum(k.startswith("companion:") for k in p.recordings)+sum("service:"+k in self.services_panel.recordings for k,v in self.services_panel.enabled.items() if v.get())+sum("voice_audio" in r for r in self.services_panel.custom_rows)}')
        lines.append(self.placement_summary());self.summary.set("\n".join(lines))
        issues=self.review_issues(rows)
        self.readiness.set('Review before playtesting:\n'+'\n'.join('• '+x for x in issues) if issues else 'Basic setup complete. Click '+('Save companion' if self.key else 'Create companion')+' below to commit this draft, including recordings. Then publish and verify behavior in game.')

    def review_issues(self,rows):
        from ftt.actors.npc_inventory import catalog, project_options
        from core import U
        issues=[];p=self.roles_panel;items=catalog(self.app.game_master);project=project_options(self.world)
        if not self.get('name').strip() or self.current_base() is None:issues.append('Identity: enter a name and choose a starting actor.')
        try:
            if not 64<=int(p.distance.get())<=1024:raise ValueError()
        except ValueError:issues.append('Commands: follow distance must be 64–1024.')
        if any(not v.get().strip() for vs in p.companion_lines.values() for v in vs):issues.append('Commands: complete all five prompts and responses.')
        if self.locations.get(self.get('location')) is None:issues.append('Placement: choose a location before publishing; saving an unplaced draft is allowed.')
        else:
            loc=self.locations.get(self.get('location'))
            if getattr(self,'pending_location_choice',None)==(loc,tuple(self.get(k) for k in ('x','y','z'))):issues.append('Placement: confirm a floor or terrain position before creation.')
            try:
                if not all(math.isfinite(float(self.get(k))) for k in ('x','y','z','angle')):raise ValueError()
            except ValueError:issues.append('Placement: enter finite coordinates or place visually.')
        if any(r['item'] not in items and r['item'] not in project for r in rows):issues.append('Equipment: some items are missing from the loaded game data.')
        types={items[r['item']].typ if r['item'] in items else project.get(r['item'],('',None))[1] for r in rows}
        if 'WEAP' not in types and 'LVLI' not in types:issues.append('Equipment: no starting weapon; the companion may fight unarmed.')
        if 'ARMO' not in types and 'LVLI' not in types:issues.append('Equipment: no starting clothing or armor.')
        ids={r['item'] for r in rows}
        for n in ids:
            r=items.get(n)
            if r is not None and r.typ=='WEAP':
                raw=r.fields().get('AMMO',b'');ammo=U('<I',raw)[0] if len(raw)==4 else 0
                if ammo and ammo in items and items[ammo].typ=='AMMO' and ammo not in ids:
                    issues.append('Equipment: a carried weapon has no matching direct ammunition stack.');break
        overlaps=conflicts(rows,self.app.game_master)
        if overlaps:issues.append('Equipment: overlapping armor slots: '+'; '.join(overlaps[:3]))
        from ftt.narrative.dialogue_conditions import validate
        try:validate({'conditions':p.recruit_conditions},self.s)
        except ValueError as exc:issues.append('Commands: '+str(exc))
        return issues

    def save(self,open_appearance=False):
        # Even advanced view must remain a companion, not silently create a merchant or override.
        if self.current_origin() not in ('template','generic'):
            messagebox.showerror('Companion','Choose an independent NPC template or generic starting point.',parent=self);return
        self.roles_panel.enabled.set(False);self.roles_panel.companion_enabled.set(True)
        super().save(open_appearance=open_appearance)
