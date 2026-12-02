"""One draft, one beginner-facing NPC creation flow. Advanced tabs share that draft."""
import tkinter as tk
from tkinter import ttk
from narrative_ui import EditDialog
from dark_dialogs import messagebox
from window_policy import center_dialog

PAGES={
 0:('Who is your character?', 'Give your character a name and choose how they should look to start with.'),
 1:('What will they wear?', 'Choose clothing or armor in the 3D browser. You can change their outfit later.'),
 3:('What will they carry?', 'Optional. Add weapons, ammunition, medicine or other items. Keep the outfit you just chose.'),
 8:('How should they behave?', 'Choose how your character reacts to danger and other people. You can also give them a job or let them join the player.'),
 9:('What can the player say to them?', 'Optional. Write what the player says and how your character answers. Record the answer with your microphone, listen to it, then add the conversation. Voice is optional.'),
 2:('Where will the player meet them?', 'Choose a location, then click the exact spot where the character should stand. You can also place them later.'),
 11:('Ready to create your character?', 'Review your choices. Create saves the character to this project; it does not launch the game.'),
}

class NPCCreationWizard(EditDialog):
    def __init__(self,owner,role=None,location=None):
        self.initial_role=role
        super().__init__(owner,'npcs',None,location=location,guided=True)
        self.geometry('1000x750');self.minsize(820,620)
        center_dialog(self,self.app)
        from ftt.actors.actor_wizard_drafts import install
        install(self,"merchant" if role=="merchant" else "npc")
        self.name_entry.focus_set()

    def setup_guided_npc(self):
        self.bar.pack_configure(before=self.f)
        self.title('Create an NPC' if self.initial_role!='merchant' else 'Create a shopkeeper')
        self.guided=False
        # Show names rather than technical record IDs. The maps still resolve
        # to the original numeric record identities.
        def friendly(names):
            out={}
            for name,n in names.items():
                base=name.split(' | ',1)[0] or name;display=base;i=2
                while display in out:display=f'{base} ({i})';i+=1
                out[display]=n
            return out
        self.base_labels=friendly(self.base_labels);self.races=friendly(self.races)
        self.race_names={**self.race_names,**{n:name for name,n in self.races.items()}}
        # Generic starts are independent of original actors and don't inherit random gear.
        if self.seeds:
            self.vars['origin'].set('Generic race / gender');self.update_npc_origin()
        if not self.seeds:self.update_npc_origin()
        self.review=ttk.Frame(self.npc_tabs,padding=18);self.npc_tabs.add(self.review,text='Review')
        self.summary=tk.StringVar(self)
        ttk.Label(self.review,textvariable=self.summary,justify='left',wraplength=820).pack(anchor='w',fill='x')
        ttk.Label(self.review,text='Want to sculpt the face or body, change hair or paint textures? Choose Create & customize appearance. This saves your character first and opens Character Studio.',style='Hint.TLabel',wraplength=820,justify='left').pack(anchor='w',fill='x',pady=16)
        self.guided_tabs=list(self.npc_tabs.tabs());self.guide_page=0;self.guide_indices=tuple(PAGES)
        # Put the question above the controls, rather than below hidden tabs.
        self.npc_tabs.grid_configure(row=1);self.f.rowconfigure(0,weight=0);self.f.rowconfigure(1,weight=1)
        self.guide_head=ttk.Frame(self.f);self.guide_head.grid(row=0,column=0,columnspan=2,sticky='ew',pady=(0,12))
        from wizard_steps import WizardSteps
        self.steps_ui=WizardSteps(self.guide_head,('Identity','Clothing','Equipment','Behavior','Dialogue','Placement','Review'));self.steps_ui.pack(fill='x',pady=(0,5))
        self.step_label=ttk.Label(self.guide_head,style='Hint.TLabel');self.step_label.pack(anchor='w')
        self.guide_title=ttk.Label(self.guide_head,style='Title.TLabel');self.guide_title.pack(anchor='w',pady=(4,4))
        self.guide_note=ttk.Label(self.guide_head,style='Hint.TLabel',wraplength=820,justify='left');self.guide_note.pack(anchor='w',fill='x')
        self.guide_error=tk.StringVar(self);ttk.Label(self.guide_head,textvariable=self.guide_error,foreground='#e5a3a3',wraplength=820).pack(anchor='w')
        self.cancel_button=next(w for w in self.bar.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='Cancel');self.cancel_button.pack_forget();self.cancel_button.pack(side='left')
        self.guide_toggle=ttk.Button(self.bar,text='Advanced settings…',command=self.toggle_guide);self.guide_toggle.pack(side='left')
        self.guide_back=ttk.Button(self.bar,text='Back',command=lambda:self.guide_show(self.guide_page-1));self.guide_back.pack(side='right',padx=5)
        self.guide_next=ttk.Button(self.bar,text='Next',style='Accent.TButton',command=self.next_page);self.guide_next.pack(side='right',padx=5)
        self.save_button.configure(text='Create character');self.appearance_save_button.configure(text='Create & customize appearance…')
        self.appearance_save_button.pack_forget();self.save_button.pack_forget()
        # Guided identity uses a plain-language choice while the original editor
        # retains all modes when explicitly opened in Advanced settings.
        self.identity=self.name_entry.master
        self.origin_widgets=self.row_widgets(self.origin_combo)
        self.template_widgets=self.row_widgets(self.search)+self.row_widgets(self.base_combo)
        self.guide_id_widgets=self.row_widgets(self.edid_entry)
        self.identity_seed=[w for w in self.identity.grid_slaves() if isinstance(w,ttk.Label) and str(w.cget('textvariable'))==str(self.seed_info)]
        self.identity_note=[w for w in self.identity.grid_slaves(row=0) if isinstance(w,ttk.Label)]
        for w in self.row_widgets(self.name_entry):
            if isinstance(w,ttk.Label):w.configure(text='Name shown in the game')
        for w in self.row_widgets(self.search):
            if isinstance(w,ttk.Label):w.configure(text='Find a character')
        for w in self.row_widgets(self.base_combo):
            if isinstance(w,ttk.Label):w.configure(text='Copy appearance from')
        self.identity_choice=ttk.Frame(self.identity);self.identity_choice.grid(row=int(self.origin_combo.grid_info()['row']),column=0,columnspan=2,sticky='ew',pady=8)
        ttk.Label(self.identity_choice,text='Starting appearance').pack(anchor='w')
        for label,value in [('Start with a new face','Generic race / gender'),('Use the look of a character from the game','Existing NPC template')]:
            b=ttk.Radiobutton(self.identity_choice,text=label,value=value,variable=self.vars['origin'],command=self.update_npc_origin);b.pack(anchor='w',pady=3)
            if value.startswith('Generic') and not self.seeds:b.state(['disabled'])
        self.identity_hint=ttk.Label(self.identity,text='This creates a separate character. It will not change the original character in the game. You can edit the face, hair and body in Character Studio after creation.',style='Hint.TLabel',wraplength=760,justify='left');self.identity_hint.grid(row=8,column=0,columnspan=2,sticky='ew',pady=10)
        # A placement is only assigned once the visual picker confirms it.
        self.place_frame=self.placement_widgets[0].master
        self.place_rows=self.row_widgets(self.placement_widgets[0]);self.place_notes=[w for w in self.place_frame.grid_slaves() if isinstance(w,ttk.Label) and w.cget('style')=='Hint.TLabel']
        self.placement_status=tk.StringVar(self)
        self.place_summary=ttk.Label(self.place_frame,textvariable=self.placement_status,style='Hint.TLabel',wraplength=760,justify='left');self.place_summary.grid(row=0,column=0,columnspan=2,sticky='ew',pady=(0,10))
        self.project_place=ttk.Button(self.place_tools,text='My project locations…',command=self.pick_project_location,style='Accent.TButton');self.project_place.pack(side='left',before=self.map_place_btn,padx=(0,5))
        self.map_place_btn.configure(text='Game map · outdoors…');self.interior_place_btn.configure(text='Game locations · indoors…')
        self.visual_original_btn.configure(text='Adjust chosen position…')
        self.clear_place=ttk.Button(self.place_frame,text='Leave unplaced',command=self.unplace);self.clear_place.grid(row=10,column=1,sticky='w',pady=8)
        # Entering the carried-items page copies the current outfit and starting items once.
        self.inventory_source=self.inventory_panel.grid_slaves(row=0)[0]
        self.gear_hint=ttk.Label(self.inventory_panel,text='Choose an item on the left, enter a quantity, then click Add (or double-click the item). Clothing already chosen is included on the right.',style='Hint.TLabel',wraplength=760,justify='left');self.gear_hint.grid(row=0,column=0,columnspan=2,sticky='ew',pady=4)
        self.gear_copy=self.inventory_panel.copy
        self.clothing_page=self.outfit_tree.master
        self.clothing_details=[w for w in self.visual_clothing_bar.winfo_children() if isinstance(w,ttk.Checkbutton)]
        self.clothing_mode_widgets=self.row_widgets(self.outfit_mode)
        self.clothing_notes=[w for w in self.clothing_page.grid_slaves(row=0) if isinstance(w,ttk.Label)]
        self.clothing_project=[w for w in self.clothing_page.grid_slaves() if isinstance(w,ttk.Button) and w.cget('text').startswith('Use project equipment')]
        self.coordinate_check=[w for w in self.place_frame.grid_slaves() if isinstance(w,ttk.Checkbutton)]
        self.service_tabs=next(w for w in self.services_panel.winfo_children() if isinstance(w,ttk.Notebook))
        self.service_tabs.select(self.service_tabs.tabs()[-1]);self.service_tabs.tab(self.service_tabs.tabs()[-1],text='Conversation')
        self.service_tabs.insert(0,self.service_tabs.tabs()[-1])
        service_children=self.services_panel.winfo_children()
        service_children[0].configure(text='Conversation and optional services');service_children[1].configure(text='Choose Conversation to write something the player can ask, or choose a service to enable it. Leave everything blank if you do not need dialogue or services.')
        self.roles_panel.role_heading.configure(text='Optional roles (leave unchecked for an ordinary NPC)')
        self.personality=tk.StringVar(self,value='Peaceful resident');self.personality_box=ttk.Frame(self.roles_panel);self.personality_box.pack(fill='x',before=self.roles_panel.role_choices,pady=6)
        self.personality_presets={'Peaceful resident':'Civilian','Friendly traveler':'Friendly traveler','Protective guard':'Guard','Hostile raider':'Hostile raider','Use starting character behavior':None}
        self.personality_descriptions={
            'Peaceful resident':'Avoids starting fights and is cautious when threatened. Does not normally join other people’s fights. Generally law-abiding, with a neutral mood. Good for townspeople or shopkeepers.',
            'Friendly traveler':'Avoids starting fights but can defend themselves. Will help friends and allies in combat. Has a pleasant mood and generally respects the law. Good for friendly residents or potential companions.',
            'Protective guard':'Willing to start fights with enemies, brave in combat, and willing to help friends and allies. Generally law-abiding. Good for guards; patrols and who counts as an enemy are separate settings.',
            'Hostile raider':'Very aggressive: can start fights with neutral as well as hostile characters. Brave, angry, less law-abiding, and helps allies in combat. Good for enemies, not a safe shopkeeper.',
            'Use starting character behavior':'Keeps the combat and personality values from the chosen starting character. Does not copy that character’s daily routine, faction memberships or scripted behavior.',
        }
        choice=ttk.Frame(self.personality_box);choice.pack(fill='x')
        # Keep the choice and description together, above optional job settings.
        ttk.Label(choice,text='Personality').pack(side='left')
        self.personality_combo=ttk.Combobox(choice,textvariable=self.personality,state='readonly',values=list(self.personality_presets),width=32);self.personality_combo.pack(side='left',padx=8);self.personality_combo.bind('<<ComboboxSelected>>',lambda e:self.apply_personality());self.personality_combo.bind('<MouseWheel>',lambda e:'break')
        self.personality_detail=tk.StringVar(self);ttk.Label(self.personality_box,textvariable=self.personality_detail,wraplength=760,justify='left').pack(fill='x',pady=(6,4))
        ttk.Label(self.personality_box,text='Personality sets combat tendencies and mood, not friendships, dialogue, patrols or daily routines. Those depend on other settings and the game.',style='Hint.TLabel',wraplength=760,justify='left').pack(fill='x',pady=(0,4))
        self.life_summary=tk.StringVar(self)
        life=ttk.Frame(self.personality_box);life.pack(fill='x',pady=(4,0))
        ttk.Button(life,text='Daily routine…',command=lambda:self.open_life('routine')).pack(side='left')
        ttk.Button(life,text='Friends & factions…',command=lambda:self.open_life('factions')).pack(side='left',padx=5)
        ttk.Label(self.personality_box,textvariable=self.life_summary,style='Hint.TLabel',wraplength=760).pack(anchor='w',pady=(3,0))
        self.refresh_life_summary()
        self.roles_panel.role_presets.pack_forget()
        if self.behavior_panel.available:self.apply_personality()
        else:self.refresh_personality()
        for w in self.roles_panel.role_choices.winfo_children():
            if isinstance(w,ttk.Checkbutton):w.configure(text='Sells items to the player' if 'merchant' in w.cget('text') else 'Can join the player as a companion')
        if self.initial_role=='merchant':self.roles_panel.enabled.set(True);self.roles_panel.choose_merchant()
        # Preserve daily schedule shortcuts for advanced settings.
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
        for w in self.roles_panel.companion_body.winfo_children():
            if isinstance(w,ttk.Button) and w.cget('text')=='Friendly companion personality':
                w.configure(command=lambda:(self.roles_panel.companion_personality(),self.refresh_personality()))
        self.guided=True;self.guide_show(0)

    @staticmethod
    def row_widgets(widget):
        return list(widget.master.grid_slaves(row=int(widget.grid_info()['row'])))

    def update_npc_origin(self,event=None):
        super().update_npc_origin(event)
        if getattr(self,'guided',False) and hasattr(self,'identity_choice'):
            self.identity_visibility()
            if hasattr(self,'personality') and self.personality.get() in self.personality_presets:self.apply_personality()

    def apply_personality(self):
        p=self.behavior_panel;name=self.personality.get()
        if p.available and name in self.personality_presets:
            preset=self.personality_presets[name]
            if preset is None:p.mode.set('Use starting behavior');p.change_mode()
            else:p.preset.set(preset);p.apply_preset()
        self.refresh_personality()

    def refresh_personality(self):
        from ftt.actors.npc_behavior import PRESETS
        p=self.behavior_panel
        if not p.available:
            self.personality_detail.set('Choose a supported starting appearance to change personality.');return
        if not p.custom():name='Use starting character behavior'
        else:
            try:
                behavior=p.value()
                name=next((label for label,preset in self.personality_presets.items() if preset and all(behavior[k]==v for k,v in PRESETS[preset].items())), 'Custom behavior (Advanced settings)')
            except ValueError:name='Custom behavior (Advanced settings)'
        self.personality.set(name)
        self.personality_detail.set(self.personality_descriptions.get(name,'Uses your custom combat, mood and assistance settings from Advanced settings. Choose a preset to replace those personality values.'))

    def open_life(self,kind):
        from ftt.actors.npc_life_ui import LifeWindow
        return LifeWindow(self,kind)

    def refresh_life_summary(self):
        self.life_summary.set(f'Daily activities: {len(self.schedule_panel.rows)} · Group memberships: {len(self.faction_panel.rows)} (both optional)')

    def identity_visibility(self):
        for w in self.origin_widgets+self.guide_id_widgets+self.identity_seed+self.identity_note:w.grid_remove()
        self.identity_choice.grid();self.identity_hint.grid()
        for w in self.template_widgets:
            if self.current_origin()=='generic':w.grid_remove()
            else:w.grid()

    def pick_project_location(self):
        from ftt.actors.npc_guided_ui import SearchChoice
        from multiworld import worlds
        ws=worlds(self.world);rows=[]
        for label,loc in self.project_locations.items():
            if loc is None:continue
            slot,cell=loc
            if slot==-1:display=self.original_catalog.get(cell,(label,))[0]+' (original game)'
            elif cell==-1:display=ws[slot].name+' (outdoors)'
            else:display=next(c['name'] for c in ws[slot].interiors if c['slot']==cell)+' (indoors)'
            rows.append((display,loc))
        if not rows:
            self.guide_error.set('You have not created a location yet. Choose a game location or place this character later.');return
        self.guide_error.set('');return SearchChoice(self,'Choose one of your locations',rows,lambda loc,label:self.visual_location(loc,label))

    def update_visual_original(self):
        super().update_visual_original()
        if hasattr(self,'placement_status'):
            loc=self.locations.get(self.get('location'))
            self.placement_status.set('Starting position: '+self.friendly_location()+'\n'+self.placement_summary() if loc else 'No starting position yet. Choose where the player will meet this character.')

    def friendly_location(self):
        from multiworld import worlds
        loc=self.locations.get(self.get('location'))
        if not loc:return 'Not placed — choose a location later'
        slot,cell=loc
        if slot==-1:return self.original_catalog.get(cell,(self.get('location'),))[0]
        w=worlds(self.world).get(slot)
        if w is None:return self.get('location')
        return w.name+' (outdoors)' if cell==-1 else next((c['name'] for c in w.interiors if c['slot']==cell),self.get('location'))

    def unplace(self):
        self.vars['location'].set('Not placed');self.confirmed_visual_location=None;self.pending_location_choice=None;self.update_visual_original();self.guide_error.set('')

    def enable_gear(self):
        p=self.inventory_panel
        if not p.custom():p.rows=p.starting();p.mode.set('Custom inventory');p.change_mode()
        p.show_catalog()

    def refresh_outfit(self,event=None):
        super().refresh_outfit(event)
        if not getattr(self,'guided',False):return
        if not self.inventory_panel.custom():
            self.outfit_hint.set('No clothing selected. Choose clothing or armor so the character is not left unclothed.' if not self.outfit_tree.get_children() else 'The character starts with the clothing listed above. Choose different clothing to replace it.')
            return
        from ftt.actors.npc_design import slot_description
        self.browse_armor_btn.configure(state='normal');self.remove_outfit_btn.configure(state='normal')
        self.outfit_tree.delete(*self.outfit_tree.get_children())
        for row in self.inventory_panel.rows:
            n=row['item'];rec=self.outfit_catalog.get(n)
            if rec is not None:
                from core import string
                self.outfit_tree.insert('','end',iid=str(n),text=string(rec.fields().get('FULL',b'')),values=(slot_description(rec),))
        self.outfit_hint.set('Clothing changes also update the items this character carries.' if self.outfit_tree.get_children() else 'No clothing selected. Choose clothing or armor so the character is not left unclothed.')

    def wear_armor(self,n):
        if not getattr(self,'guided',False) or not self.inventory_panel.custom():return super().wear_armor(n)
        from ftt.actors.npc_design import armor_flags
        if n not in self.outfit_catalog:return
        mask=armor_flags(self.outfit_catalog[n]);p=self.inventory_panel
        p.rows=[r for r in p.rows if r['item']!=n and (r['item'] not in self.outfit_catalog or not armor_flags(self.outfit_catalog[r['item']])&mask)]+[dict(item=n,count=1)]
        p.refresh();self.refresh_outfit();self.outfit_tree.selection_set(str(n))

    def remove_outfit(self):
        if not getattr(self,'guided',False) or not self.inventory_panel.custom():return super().remove_outfit()
        selected=self.outfit_tree.selection()
        if selected:
            p=self.inventory_panel;p.rows=[r for r in p.rows if r['item']!=int(selected[0])];p.refresh();self.refresh_outfit()

    def project_equipment(self):
        if getattr(self,'guided',False):
            self.enable_gear();self.guide_show(self.guide_indices.index(3));return
        super().project_equipment()

    def update_inventory_mode(self):
        super().update_inventory_mode()
        if getattr(self,'guided',False) and self.current_origin()!='existing':
            # Do not unhide tabs managed by guide_show; clothing remains editable on its own step.
            if getattr(self,'guide_indices',()) and self.guide_indices[self.guide_page]==1:self.npc_tabs.tab(1,state='normal')

    def next_page(self):
        if self.guide_indices[self.guide_page]==0:
            if not self.get('name').strip():self.guide_error.set('Enter a name for your character.');self.name_entry.focus_set();return
            if self.current_base() is None:self.guide_error.set('Choose a starting appearance before continuing.');return
        if self.guide_indices[self.guide_page]==9:
            try:self.services_panel.finish_custom()
            except ValueError as e:self.guide_error.set(str(e));return
        self.guide_show(self.guide_page+1)

    def guide_show(self,page):
        if not hasattr(self,'guide_head'):return
        self.guide_indices=tuple(PAGES)
        self.guide_page=max(0,min(page,len(self.guide_indices)-1));idx=self.guide_indices[self.guide_page];tab=self.guided_tabs[idx]
        self.npc_tabs.tab(tab,state='normal');self.npc_tabs.select(tab)
        for t in self.guided_tabs:
            if t!=tab:self.npc_tabs.hide(t)
        title,tip=PAGES[idx];self.step_label.configure(text=f'Step {self.guide_page+1} of {len(self.guide_indices)}');self.guide_title.configure(text=title);self.guide_note.configure(text=tip);self.guide_error.set('')
        self.steps_ui.pack(fill='x',before=self.step_label,pady=(0,5));self.steps_ui.show(self.guide_page)
        self.identity_visibility()
        for w in self.place_rows+self.place_notes:w.grid_remove()
        self.place_summary.grid();self.project_place.pack(side='left',before=self.map_place_btn,padx=(0,5));self.clear_place.grid();self.show_coordinates.set(False);self.toggle_coordinates();self.update_visual_original()
        self.guide_back.state(['!disabled'] if self.guide_page else ['disabled'])
        self.inventory_source.grid_remove();self.gear_copy.pack_forget();self.gear_hint.grid()
        for w in self.clothing_mode_widgets+self.clothing_notes+self.clothing_project+self.coordinate_check:w.grid_remove()
        for w in self.clothing_details:w.pack_forget()
        self.show_advanced_clothing.set(False);self.toggle_clothing_details()
        self.guide_next.configure(text='Next: '+{0:'Clothing',1:'Carried items',3:'Role & personality',8:'Dialogue & services',9:'Starting location',2:'Review',11:'Review'}[idx])
        self.save_button.pack_forget();self.appearance_save_button.pack_forget();self.guide_next.pack_forget();self.guide_back.pack_forget()
        if idx==11:
            self.save_button.pack(side='right',padx=6);self.appearance_save_button.pack(side='left',padx=6);self.refresh_summary()
        else:self.guide_next.pack(side='right',padx=5)
        self.guide_back.pack(side='right',padx=5)
        if idx==1:self.refresh_outfit()
        if idx==3:self.enable_gear()
        if idx==8:self.refresh_personality();self.refresh_life_summary()

    def refresh_summary(self):
        self.refresh_personality()
        p=self.roles_panel;roles=[]
        if p.enabled.get():roles.append('Shopkeeper')
        if p.companion_enabled.get():roles.append('Recruitable companion')
        if not roles:roles=['Ordinary character']
        gear=self.inventory_panel.rows if self.inventory_panel.custom() else self.inventory_panel.starting()
        recorded=sum((k=='merchant' and p.enabled.get()) or (k.startswith('companion:') and p.companion_enabled.get()) for k in p.recordings)
        recorded+=sum('service:'+k in self.services_panel.recordings for k,v in self.services_panel.enabled.items() if v.get())
        recorded+=sum('voice_audio' in r for r in self.services_panel.custom_rows)
        lines=[f"Name: {self.get('name')}",f"Starting appearance: {self.get('race')} / {self.get('gender')}",f"Clothing and carried items: {len(gear)} item types",'Role: '+', '.join(roles),'Personality: '+self.personality.get(),f'Daily activities: {len(self.schedule_panel.rows)} · Group memberships: {len(self.faction_panel.rows)}',f"Extra conversation choices: {len(self.services_panel.custom_rows)}",f'Voice recordings: {recorded}', 'Services: '+(', '.join(k.title() for k,v in self.services_panel.enabled.items() if v.get()) or 'None'),'Starting location: '+self.friendly_location()]
        if p.enabled.get():
            hours='Always open' if p.hours is None else f'{p.hours[0]:02}:00–{p.hours[1]:02}:00'
            lines.append(f'Shop: {len(p.rows)} stock types · {hours}')
            if not p.rows:lines.append('Shop stock is empty. Return to Role & personality and open Shop setup to add stock and purchasing funds.')
            loc=self.locations.get(self.get('location'))
            if loc and (loc[0]!=-1 and loc[1]==-1 or loc[0]==-1 and loc[1] not in getattr(self.app.game_master,'interiors',{})):lines.append('Merchants need an indoor starting position before publishing.')
        if not any(r['item'] in self.outfit_catalog for r in gear):lines.append('No clothing selected; the character may appear unclothed.')
        if not self.locations.get(self.get('location')):lines.append('\nYou can create this character now. They will need a starting position before they can appear in the game.')
        lines.append(self.placement_summary());self.summary.set('\n\n'.join(lines))

    def toggle_guide(self):
        if self.guided:
            self.guided=False
            for t in self.guided_tabs:self.npc_tabs.tab(t,state='normal')
            for w in self.origin_widgets+self.guide_id_widgets+self.identity_seed+self.identity_note+self.template_widgets+self.place_rows+self.place_notes:w.grid()
            self.identity_choice.grid_remove();self.identity_hint.grid_remove();self.place_summary.grid_remove();self.project_place.pack_forget();self.clear_place.grid_remove()
            self.roles_panel.role_presets.pack(fill='x',before=self.roles_panel.role_choices,pady=5);self.personality_box.pack_forget()
            self.gear_hint.grid_remove();self.inventory_source.grid();self.gear_copy.pack(side='left',before=self.inventory_panel.create)
            for w in self.clothing_mode_widgets+self.clothing_notes+self.clothing_project+self.coordinate_check:w.grid()
            for w in self.clothing_details:w.pack(side='right')
            self.update_npc_origin();self.npc_tabs.select(self.guided_tabs[self.guide_indices[self.guide_page]])
            self.steps_ui.pack_forget();self.step_label.configure(text='Advanced settings');self.guide_title.configure(text='Fine-tune your character');self.guide_note.configure(text='These settings are optional. Return to the guided steps when finished.');self.guide_toggle.configure(text='Return to creation steps');self.guide_next.pack_forget();self.guide_back.state(['disabled']);self.save_button.pack(side='right',padx=6);self.appearance_save_button.pack(side='left',padx=6)
        else:
            if self.current_origin() not in ('generic','template'):
                messagebox.showinfo('Starting appearance','Linked or original game characters use the advanced editor. Choose a new starting appearance to return to this wizard.',parent=self);return
            self.roles_panel.role_presets.pack_forget();self.personality_box.pack(fill='x',before=self.roles_panel.role_choices,pady=6)
            self.guided=True;self.guide_toggle.configure(text='Advanced settings…');self.guide_show(self.guide_page)
