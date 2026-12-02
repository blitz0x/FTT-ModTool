"""Project-wide navigation and cross-world door connections."""
from window_policy import EditorWindow
import tkinter as tk
from processing import processing, track_future
from tkinter import ttk
from dark_dialogs import messagebox
from design_ui import BG
from multiworld import worlds,add,connect,resolve
from ftt.travel.door_network import rows,pairs,name,door_name
from asset_visuals import RowVisuals,SelectionVisual,entry_for

class ProjectExplorer(ttk.Frame):
    """Embedded project contents on Home; all actions edit the shared project."""
    def __init__(self,app,parent=None):
        super().__init__(parent if parent is not None else app.workflows.panel,padding=0)
        self.app=app;self.character_job=None;self.character_status_key=None;self.signature=None;self.rebuild_future=None;self.rebuild_cancelled=False
        self.bind('<Destroy>',self.cancel_character_open,add='+')
        from ui_icons import icon
        ttk.Label(self,text='Project contents',image=icon(app,'Folder'),compound='left',style='Section.TLabel').pack(anchor='w')
        self.heading_hint=ttk.Label(self,text='Double-click to open · Include applies on next publish.',style='Hint.TLabel');self.heading_hint.pack(anchor='w',pady=(0,4))
        tabs=self.tabs=ttk.Notebook(self,height=190);tabs.pack(fill='both',expand=True);tabs.enable_traversal()
        loc=ttk.Frame(tabs,padding=6);bodies=ttk.Frame(tabs,padding=6);story=ttk.Frame(tabs,padding=6)
        records=ttk.Frame(tabs,padding=6);self.pages={'Contents':loc,'Globals':bodies,'NPCs & Quests':story,'Records':records}
        for title,frame in self.pages.items():tabs.add(frame,text=title)
        self.char_status=tk.StringVar(self)
        from setup_checklist import ScrollColumn
        environment=ttk.Frame(bodies,padding=(2,2,2,6));environment.pack(fill='x')
        self.sky_button=ttk.Button(environment,text='Sky & Weather…',image=icon(app,'Skybox Studio'),compound='left',command=lambda:app.open_sky());self.sky_button.pack(side='right')
        ttk.Label(environment,text='Environment',style='Section.TLabel').pack(side='left')
        app.tooltips.attach(self.sky_button,'Design skies, clouds, stars and weather in the standalone Sky Studio.')
        ttk.Separator(bodies).pack(fill='x',pady=(0,6))
        self.body_scroll=ScrollColumn(bodies);self.body_scroll.pack(fill='both',expand=True)
        globals_content=self.body_scroll.content
        body_panel=ttk.Frame(globals_content,padding=(0,0,8,0));texture_panel=ttk.Frame(globals_content)
        self.build_bodies(body_panel);self.build_global_textures(texture_panel)
        def arrange_globals(event=None):
            wide=globals_content.winfo_width()>=760
            globals_content.columnconfigure(0,weight=1);globals_content.columnconfigure(1,weight=int(wide))
            body_panel.grid(row=0,column=0,sticky='nsew');texture_panel.grid(row=0 if wide else 1,column=1 if wide else 0,sticky='nsew')
        globals_content.bind('<Configure>',arrange_globals,add='+');arrange_globals();self.body_scroll.connect();self.build_story(story);self.build_records(records)
        bar=ttk.Frame(loc);bar.pack(side='bottom',fill='x',pady=(6,0))
        self.new_btn=ttk.Button(bar,text='+ New location…',command=self.new);self.new_btn.pack(side='left')
        self.remove_btn=ttk.Button(bar,text='Remove…',command=self.remove_selected);self.remove_btn.pack(side='left',padx=4)
        self.open_btn=ttk.Button(bar,text='Open selected',style='Accent.TButton',command=self.open_selected);self.open_btn.pack(side='right')
        self.character_actions=ttk.Frame(loc);self.character_actions.pack(side='bottom',fill='x',pady=(2,0),before=bar)
        self.char_outfit_btn=ttk.Button(self.character_actions,text='Outfit test…',command=self.outfit_playtest)
        self.char_outfit_btn.pack(side='right',padx=(0,4))
        self.rebuild_btn=ttk.Button(self.character_actions,text='Rebuild assets…',command=self.rebuild_selected)
        tools=ttk.Frame(loc);tools.pack(fill='x',pady=(0,4));browse=ttk.Button(tools,text='Browse original locations…',command=self.browse_original);browse.pack(side='left');ttk.Button(tools,text='Check export selection…',command=self.check_export_selection).pack(side='right');app.tooltips.attach(browse,'Find and add existing interiors and Mojave cells to this project; create or assign NPCs and open saved entrance edits.')
        self.loc_hint=tk.StringVar(self);ttk.Label(loc,textvariable=self.loc_hint,style='Hint.TLabel',wraplength=420).pack(side='bottom',anchor='w',pady=(4,0))
        self.tree=ttk.Treeview(loc,columns=('type','detail','include'),show='tree headings',selectmode='browse',height=5)
        for col,title,width,minimum in (('#0','Project item',170,95),('type','Type',90,65),('detail','Details / status',150,85)):
            self.tree.heading(col,text=title);self.tree.column(col,width=width,minwidth=minimum)
        self.tree_with_scroll(loc,self.tree);self.tree.bind('<Double-Button-1>',self.open_clicked);self.tree.bind('<Return>',lambda e:self.open_selected());self.tree.bind('<<TreeviewSelect>>',lambda e:self.update_actions());self.char_status.trace_add('write',lambda *_:self.update_contents_hint())
        for button,tip in ((self.new_btn,'Create an interior or exterior in this project.'),(self.remove_btn,'Remove selected project content. Undo is available; dependent content must be moved or disconnected first.'),(self.open_btn,'Open the selected location, appearance, gameplay script, asset or material in its editor.'),(self.char_outfit_btn,'Inspect the selected character’s outfit fit and playtest commands.')):app.tooltips.attach(button,tip)
        for tree in (self.tree,self.story_tree):
            tree.heading('include',text='Include');tree.column('include',width=66,minwidth=60,stretch=False,anchor='center')
            tree.bind('<Button-1>',lambda e,t=tree:self.click_include(t,e),add='+')
            tree.bind('<space>',lambda e,t=tree:self.toggle_include(t,t.focus()) if t.focus() else 'break',add='+')
        self.asset_rows={};self.owned_materials={};self.script_rows={}
        self.refresh()
    def check_export_selection(self):
        from export_selection import plan
        from background_publish import run_project_check,PublishCancelled
        from preferences import read_settings
        from mo2 import Connection
        from ftt.characters.character_exclusion import inspect_install
        if not self.app.publish_ready():return
        try:
            saved=read_settings(self.app.preferences_path).get('mo2',{})
            c=Connection(**{k:saved[k] for k in ('executable','mods','profile','instance','title') if k in saved})
            def check(w,m):
                _,warnings,errors=plan(w,m) if w.export_exclusions else (None,[],[])
                text='\n\n'.join(errors+warnings) or 'All project content is included. Full project readiness checks are available in NPCs & Quests.'
                if not errors:
                    try:text+='\n\nInstalled build: '+inspect_install(w,c)
                    except Exception as exc:text+='\n\nInstalled build not verified: '+str(exc)
                return text,errors
            text,errors=run_project_check(self,self.app,'Checking export selection and installed assets…',check)
            if errors:messagebox.showerror('Export selection — blocked',text,parent=self)
            else:messagebox.showwarning('Export selection — review',text,parent=self)
        except PublishCancelled:return
        except Exception as e:messagebox.showerror('Export selection',str(e),parent=self)
    def export_key(self,tree,iid):
        if tree is self.tree and iid[0].isdigit():return 'location:'+iid
        return iid
    def click_include(self,tree,event):
        iid=tree.identify_row(event.y)
        if iid and tree.identify_column(event.x)=='#'+str(len(tree['columns'])):
            return self.toggle_include(tree,iid)
    def toggle_include(self,tree,iid):
        if tree is self.tree and iid.startswith(('material:','variant:','global:')):
            self.loc_hint.set('Asset resources are included in mod data. Remove an edit to stop publishing it; required variant textures are protected.');return 'break'
        self.change_include(self.export_key(tree,iid));return 'break'
    def change_include(self,key):
        from export_selection import canonical,excluded,connection_excluded
        key=canonical(key);w=self.app.world;off=set(w.export_exclusions)
        if (excluded(w,key) or connection_excluded(w,key,self.app.game_master)) and key not in off:
            messagebox.showinfo('Export inclusion','Include the parent quest or both connection endpoints first.',parent=self);self.refresh_checks();return
        if key in off:off.remove(key)
        else:
            if not messagebox.askyesno('Exclude from mod?', 'This item stays in your project but will not be published. Interiors and exteriors are independent. Excluding a quest excludes its dialogue. Dependencies may block publishing; connections may be omitted. Removing published records or assets can break existing game saves. Use a disposable save. Continue?',parent=self):self.refresh_checks();return
            off.add(key)
        self.app.commit_export_selection(sorted(off));self.refresh_checks()
    def refresh_checks(self):
        from export_selection import excluded,connection_excluded
        for tree in (self.tree,self.story_tree):
            def rows(parent=''):
                for iid in tree.get_children(parent):
                    if tree is self.tree and iid.startswith(('material:','variant:','global:')):
                        tree.set(iid,'include','Always');rows(iid);continue
                    off=excluded(self.app.world,self.export_key(tree,iid));tree.set(iid,'include','☐' if off else '☑');rows(iid)
            rows()
        for sex,var in self.body_include.items():var.set(not excluded(self.app.world,'shared:'+sex))
    def tree_with_scroll(self,parent,tree):
        scroll=ttk.Scrollbar(parent,command=tree.yview);tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
    def build_records(self,f):
        ttk.Label(f,text='Saved definitions and overrides. All publish with the project.',style='Hint.TLabel').pack(anchor='w')
        bar=ttk.Frame(f);bar.pack(side='bottom',fill='x');ttk.Button(bar,text='Record Studio…',command=self.app.open_records).pack(side='left');ttk.Button(bar,text='Open selected',command=self.open_project_record).pack(side='right')
        self.record_tree=ttk.Treeview(f,columns=('type','kind'),show='tree headings',height=5,selectmode='browse');self.record_tree.heading('#0',text='Project record');self.record_tree.heading('type',text='Type');self.record_tree.heading('kind',text='Change');self.record_tree.column('#0',width=220);self.record_tree.column('type',width=80);self.record_tree.column('kind',width=90);self.tree_with_scroll(f,self.record_tree);self.record_tree.bind('<Double-1>',lambda e:self.open_project_record());self.record_tree.bind('<Return>',lambda e:self.open_project_record());self.record_keys={};self.record_signature=None
    def open_project_record(self):
        sel=self.record_tree.selection()
        if sel and sel[0] in self.record_keys:
            from ftt.projects.project_record_ui import open_record
            return open_record(self.app,self.record_keys[sel[0]])
    def refresh_records(self):
        from ftt.records.record_usage import labels
        studio=getattr(self.app,'record_window',None);index=studio.index if studio is not None and studio.winfo_exists() else None
        rows=tuple(labels(self.app.world.record_registry,index))
        if rows==self.record_signature:return
        self.record_signature=rows;old=self.record_tree.selection();self.record_tree.delete(*self.record_tree.get_children());self.record_keys={}
        for key,name,typ,kind in sorted(rows,key=lambda x:(x[2],x[1].casefold())):
            iid=f'{key[0]}:{key[1]}';self.record_keys[iid]=key;self.record_tree.insert('','end',iid=iid,text=name,values=(typ or '—',kind.title()))
        if old and self.record_tree.exists(old[0]):self.record_tree.selection_set(old[0])
        self.tabs.tab(self.pages['Records'],text=f'Records ({len(rows)})')
    def build_story(self,f):
        ttk.Label(f,text='Project NPCs, quests and dialogue. Open an item in its editor.',style='Hint.TLabel',wraplength=420).pack(anchor='w',pady=(0,4))
        bar=ttk.Frame(f);bar.pack(side='bottom',fill='x',pady=(6,0));ttk.Button(bar,text='Open NPCs & Quests',style='Accent.TButton',command=self.open_story).pack(side='left');self.story_remove=ttk.Button(bar,text='Remove…',command=self.remove_story_item,state='disabled');self.story_remove.pack(side='right')
        self.story_hint=tk.StringVar(self);ttk.Label(f,textvariable=self.story_hint,style='Hint.TLabel',wraplength=420).pack(side='bottom',anchor='w')
        self.story_tree=ttk.Treeview(f,columns=('kind','detail','include'),show='tree headings',selectmode='browse',height=5)
        for col,title,width in (('#0','Name',160),('kind','Type',90),('detail','Details',125)):
            self.story_tree.heading(col,text=title);self.story_tree.column(col,width=width,minwidth=65)
        self.tree_with_scroll(f,self.story_tree);self.story_tree.bind('<Return>',lambda e:self.open_story());self.story_tree.bind('<Double-Button-1>',lambda e:self.open_story() if self.story_tree.identify_row(e.y) and self.story_tree.identify_column(e.x)!='#3' else None)
        self.story_tree.bind('<<TreeviewSelect>>',lambda e:self.story_remove.state(['!disabled'] if self.story_tree.selection() else ['disabled']))
    def remove_story_item(self,iid=None):
        from copy import copy,deepcopy
        from narrative import state
        from ftt.projects.project_npc_characters import key as appearance_key
        sel=self.story_tree.selection()
        iid=iid or (sel[0] if sel else None)
        if not iid:return
        app=self.app;kind,identity=iid.split(':',1);s=deepcopy(state(app.world));drafts=dict(app.world.project_characters)
        if kind=='topics':
            q,t=identity.split(':');item=s['quests'].get(q,{}).get('topics',{}).get(t)
        else:item=s.get(kind,{}).get(identity)
        if not item:return
        extra=' Its dialogue will also be removed.' if kind=='quests' else ' Its saved appearance will also be removed.' if kind=='npcs' else ''
        if not messagebox.askyesno('Remove project item',f"Remove {item['name']} from this project?{extra} You can undo this.",parent=self):return
        try:
            if kind=='topics':
                from ftt.narrative.dialogue_graph import remove_topic
                remove_topic(s['quests'][q]['topics'],t)
            else:del s[kind][identity]
            if kind=='npcs':drafts.pop(appearance_key(identity),None)
            off=[k for k in app.world.export_exclusions if k!=iid and not (kind=='quests' and k.startswith('topics:'+identity+':'))]
            candidate=copy(app.world);candidate.narrative=s;candidate.project_characters=drafts;candidate.export_exclusions=off;candidate.validate()
            app.commit_narrative(s,drafts,'Remove '+item['name'],exclusions=off);self.refresh()
        except Exception as exc:messagebox.showerror('Cannot remove item',str(exc),parent=self)
    def open_story(self):
        sel=self.story_tree.selection();key=sel[0] if sel else None;app=self.app
        if not key:return app.select_workflow('NPCs & Quests')
        from workspace_navigation import open_target
        kind,identity=key.split(':',1)
        return open_target(app,('narrative',kind,identity),edit=False)
    def selected_tab(self):
        return next((name for name,frame in self.pages.items() if str(frame)==self.tabs.select()),'Contents')
    def select_tab(self,name):
        self.tabs.select(self.pages['Globals' if name=='Bodies' else name])
    def selected_character(self):
        selection=self.tree.selection()
        return selection[0][4:] if selection and selection[0].startswith('npc:') else None
    def open_clicked(self,event):
        iid=self.tree.identify_row(event.y)
        if iid and self.tree.identify_column(event.x)!='#3' and 'indicator' not in self.tree.identify_element(event.x,event.y):
            self.tree.selection_set(iid);self.tree.focus(iid);self.open_selected()
    def open_selected(self):
        sel=self.tree.selection()
        if sel and sel[0] in self.script_rows:return self.open_script_row(sel[0])
        if sel and sel[0] in self.asset_rows:return self.open_asset_row(sel[0])
        if self.selected_character() is not None:return self.edit_character()
        return self.open()
    def open_script_row(self,iid):
        from ftt.gameplay.gameplay_studio import open_studio
        return open_studio(self.app,quest_key=iid.split(':',1)[1])
    def remove_selected(self):
        sel=self.tree.selection()
        if sel and sel[0] in self.script_rows:
            from ftt.gameplay.gameplay_studio import remove_background_script
            return remove_background_script(self.app,sel[0].split(':',1)[1],self)
        if sel and sel[0] in self.asset_rows:return self.remove_asset_row(sel[0])
        if self.selected_character() is not None:
            char=self.selected_character()
            if char.startswith('project:'):return self.remove_story_item('npcs:'+char.split(':',1)[1])
            return self.remove_character()
        selected=self.tree.selection()
        row=self.original_items.get(selected[0]) if selected else None
        if row and row.get('included'):
            if row.get('objects') or row.get('scenery_overrides') or row.get('environment') or row.get('landscape'):
                messagebox.showinfo('Original location has edits','Open this location to remove its edits first. The original game location itself cannot be deleted.',parent=self);return
            if not messagebox.askyesno('Remove original location from list','Remove this location from the explicit project list? Saved NPCs and connections will remain.',parent=self):return
            self.app.set_original_area_included(row['cell'],False);self.refresh();return
        if row:
            messagebox.showinfo('Original location','This location is listed because project content uses it. Remove or move that content first.',parent=self);return
        return self.remove()
    def open_asset_row(self,iid):
        kind,key=iid.split(':',1)
        if kind=='global':return self.open_global_texture(path=key)
        if kind=='variant' or key in self.owned_materials:
            from world_asset_edit import open_asset
            win=open_asset(self.app,int(key if kind=='variant' else self.owned_materials[key]))
            if win is not None and kind=='material':win.select_texture_path(self.app.world.pbr_materials[key]['diffuse'])
            return win
        entry=self.app.world.pbr_materials.get(key)
        if not entry:return
        # A legacy paint entry can still be recovered from its exact diffuse path.
        from world_asset_edit import open_saved_texture
        from background_publish import PublishCancelled
        try:
            win=open_saved_texture(self.app,entry)
            if win is not None:return win
        except PublishCancelled:return None
        except Exception as exc:
            messagebox.showerror('Asset Studio',str(exc),parent=self);return None
        from pbr_materials_ui import open_studio
        win=open_studio(self.app);win.tree.selection_set(key);win.tree.see(key);win.select()
        win.status.set('No supported model found for this exact diffuse path. Saved texture maps are still editable here.')
        return win
    def remove_asset_row(self,iid):
        app=self.app;kind,key=iid.split(':',1)
        if getattr(app,'_publish_busy',False):return
        try:
            if kind=='global':
                from ftt.materials.global_textures import commit
                if not messagebox.askyesno('Reset global texture','Remove this replacement from the project? Undo is available.',parent=self):return
                commit(app,key,None,app.world.global_textures)
            elif kind=='variant':
                from asset_variants import remove
                if not messagebox.askyesno('Remove asset variant','Remove this unused variant and its embedded resources? Undo is available.',parent=self):return
                app.finish_edit();app.settings();candidate=remove(app.world,int(key));app.commit_scoped_world('Remove project asset variant',candidate);app.sync()
            else:
                entry=app.world.pbr_materials[key]
                if key in self.owned_materials:
                    messagebox.showinfo('Required variant texture','This texture belongs to a project variant. Edit it in Asset Studio, or remove the unused variant as a whole.',parent=self);return
                if not messagebox.askyesno('Remove texture edits','Remove the saved Base Color and material maps for this texture path? The original game texture will be used after republishing. Undo is available.',parent=self):return
                app.snapshot_fields('Remove project texture edits',shared=('pbr_materials',));new=dict(app.world.pbr_materials);new.pop(key);app.world.pbr_materials=new;app.finish_edit();app.ensure_mesh_library();app.request_redraw()
            self.refresh();app.workflows.refresh()
        except Exception as exc:messagebox.showerror('Remove asset',str(exc),parent=self)
    def build_bodies(self,f):
        ttk.Label(f,text='Global body proportions',style='Section.TLabel').pack(anchor='w')
        ttk.Label(f,text='Shared body edits affect all users of the original body meshes. Individual NPC variants remain separate. Use Save & fit shared outfits in Body Studio to update equipped armor.',wraplength=420,style='Hint.TLabel').pack(anchor='w',pady=(4,6))
        self.body_status={};self.body_reset={};self.body_include={}
        for sex in ('male','female'):
            row=ttk.LabelFrame(f,text=sex.title()+' body',padding=6);row.pack(fill='x',pady=3);v=self.body_status[sex]=tk.StringVar(self);ttk.Label(row,textvariable=v,wraplength=420).pack(anchor='w');bar=ttk.Frame(row);bar.pack(fill='x',pady=(6,0));ttk.Button(bar,text='Edit '+sex+' sliders…',style='Accent.TButton',command=lambda s=sex:self.edit_body(s)).pack(side='left');reset=self.body_reset[sex]=ttk.Button(bar,text='Reset to original',command=lambda s=sex:self.remove_body(s));reset.pack(side='right');inc=self.body_include[sex]=tk.BooleanVar(self,value=True);ttk.Checkbutton(row,text='Include in mod',variable=inc,command=lambda s=sex:self.change_include('shared:'+s)).pack(anchor='w',pady=(4,0))
        ttk.Label(f,textvariable=self.char_status,wraplength=420,style='Hint.TLabel').pack(anchor='w',pady=8)
        self.refresh_bodies()
    def build_global_textures(self,f):
        from ftt.materials.global_textures import GROUPS
        ttk.Label(f,text='Shared game appearance',style='Section.TLabel').pack(anchor='w',pady=(8,4))
        ttk.Label(f,text='Shared texture replacements and material brushes, included in the full mod. Original game files stay untouched.',style='Hint.TLabel',wraplength=420).pack(anchor='w')
        for group in GROUPS:
            ttk.Button(f,text=group+'…',command=lambda g=group:self.open_global_texture(group=g)).pack(fill='x',pady=2)
    def open_global_texture(self,group=None,path=None):
        from ftt.materials.global_texture_ui import open_editor
        return open_editor(self.app,group,path)
    def refresh_bodies(self):
        for sex,v in self.body_status.items():
            d=self.app.world.shared_bodies.get(sex);v.set(f"{len(d['sliders'])} modified sliders • {len(d['assets'])} body meshes • {len(d.get('outfit_assets',{}))} fitted outfit meshes" if d else 'Original game proportions');self.body_reset[sex].state(['!disabled'] if d else ['disabled'])
    def edit_body(self,sex):
        if self.character_job is not None or not self.app.close_direct_character():return
        self.character_status_key='shared:'+sex;self.char_status.set('Preparing shared '+sex+' body…');self.prepare_character('shared:'+sex)
    def remove_body(self,sex):
        if sex not in self.app.world.shared_bodies:return
        if not messagebox.askyesno('Reset shared body','Remove this shared body preset from the project? Republish to remove the generated replacements. This can be undone.',parent=self):return
        self.app.commit_character_entry('shared_bodies',sex,None,'Reset '+sex+' shared body');self.refresh()
    def outfit_playtest(self):
        key=self.selected_character()
        if key is not None:
            from export_selection import excluded
            if not key.startswith('project:') and excluded(self.app.world,'npc:'+key):
                self.check_export_selection();return
            from outfit_playtest import show
            show(self.app,self,key)
    def cancel_pending(self):
        if self.rebuild_future is not None:
            self.rebuild_cancelled=True;self.rebuild_future.cancel();self.rebuild_future=None
        if self.character_job is not None:
            self.after_cancel(self.character_job);self.character_job=None
        if self.winfo_exists():self.char_status.set('');self.update_actions()
    def cancel_character_open(self,event):
        if event.widget is self and self.character_job is not None:
            self.after_cancel(self.character_job);self.character_job=None
    def rebuild_selected(self):
        if self.rebuild_future is not None:
            self.rebuild_cancelled=True;self.rebuild_future.cancel();self.char_status.set('Cancelling rebuild; result will be discarded.');self.update_actions();return
        key=self.selected_character();app=self.app
        if key not in app.world.project_characters or self.character_job is not None:return
        if not app.close_direct_character():return
        if not messagebox.askyesno('Rebuild character assets','Regenerate the saved appearance using current game assets? This keeps the character identity and settings. The installed mod is not changed until you publish.',parent=self):return
        self.character_status_key=key;self.char_status.set('Preparing asset rebuild…')
        self.character_job=self.after(0,lambda:self.prepare_character(key,rebuild=True));self.update_actions()
    def edit_character(self):
        key=self.selected_character()
        if key is None or self.character_job is not None:return
        app=self.app
        if not app.close_direct_character():return
        self.character_status_key=key;self.char_status.set('Preparing saved character…')
        self.character_job=self.after(0,lambda:self.prepare_character(key));self.update_actions()
    def prepare_character(self,key,rebuild=False):
        self.character_job=None;app=self.app
        if app.master_loading:
            self.char_status.set('Loading game data in the background. Character will open automatically…')
            self.character_job=self.after(100,lambda:self.prepare_character(key,rebuild));return
        try:
            if not app.game_master:raise ValueError('Select the game Data folder first.')
            from pathlib import Path
            from ftt.records.record_index_service import default_paths
            root=Path(app.game_master.path).parent
            studio=getattr(app,'record_window',None)
            paths=(studio.pending_paths or studio.paths) if studio is not None and studio.winfo_exists() and studio.root==root else None
            future=track_future(self,'Preparing character record index…',app.record_index_service.request(paths or default_paths(root,app.preferences_path)))
            self.finish_character(key,root,future,app.game_master,app.world,rebuild)
        except Exception as exc:self.character_failed(exc)
    def finish_character(self,key,root,future,master,world,rebuild=False):
        self.character_job=None
        if not future.done():
            self.char_status.set('Indexing game records in the background. Character will open automatically…')
            self.character_job=self.after(75,lambda:self.finish_character(key,root,future,master,world,rebuild));return
        try:
            from types import SimpleNamespace
            from ftt.characters.character_workshop_ui import CharacterWorkshop
            if master is not self.app.game_master or world is not self.app.world:raise ValueError('Project or game data changed. Open the item again.')
            index=future.result()
            if rebuild:
                from ftt.characters.character_rebuild import prepare,start
                detached,saved=prepare(world,key);self.rebuild_cancelled=False
                self.rebuild_future=track_future(self,'Rebuilding character assets…',start(detached,key,saved,index,master,root))
                self.char_status.set('Rebuilding saved appearance in background…');self.poll_rebuild(key,world,master,saved,self.rebuild_future);return
            if key.startswith('shared:'):
                from ftt.characters.shared_bodies import reference
                sex=key.split(':')[1];row=reference(index,root,sex,self.app.world.shared_bodies.get(sex));context=SimpleNamespace(app=self.app,index=index,root=root);win=self.open_workshop(context,row,sex);self.app.direct_character_window=win;self.update_actions();self.char_status.set('Shared body opened.');win.lift();win.focus_set();return
            from ftt.projects.project_npc_characters import is_project,row_for
            if is_project(key):
                context=SimpleNamespace(app=self.app,index=index,root=root);win=self.open_workshop(context,row_for(index,self.app.world,key),project_npc=key);self.app.direct_character_window=win;self.update_actions();self.char_status.set('Project NPC opened.');win.lift();win.focus_set();return
            owner,id=key.rsplit(':',1);row=index.winners.get((owner,int(id,16)))
            saved=self.app.world.project_characters.get(key)
            if not saved:raise ValueError('The saved character was removed.')
            if not row or row.typ!='NPC_':raise ValueError('Saved NPC not found. Load its source plugin in Game Assets and try again.')
            if row.source!=saved['source']:raise ValueError('The winning NPC source changed. Load the original source configuration in Game Assets.')
            context=SimpleNamespace(app=self.app,index=index,root=root)
            win=self.open_workshop(context,row);self.app.direct_character_window=win
            self.update_actions();self.char_status.set('Character opened.');win.lift();win.focus_set()
        except Exception as exc:self.character_failed(exc)
    def poll_rebuild(self,key,world,master,saved,future):
        self.character_job=None
        if not future.done():
            self.character_job=self.after(80,lambda:self.poll_rebuild(key,world,master,saved,future));self.update_actions();return
        from hitch_monitor import interacting,editor_priority
        if not self.rebuild_cancelled and (interacting(self.app) or editor_priority(self.app)):
            self.character_job=self.after(100,lambda:self.poll_rebuild(key,world,master,saved,future));return
        self.rebuild_future=None
        if self.rebuild_cancelled:
            self.char_status.set('Rebuild cancelled. Saved appearance unchanged.');self.update_actions();return
        try:
            from ftt.characters.character_rebuild import commit
            result=future.result();changed=commit(self.app,world,master,key,saved,result)
            self.char_status.set('Assets rebuilt; publish to update installed mod.' if changed else 'Assets already up to date.');self.refresh();self.update_actions()
        except Exception as exc:self.character_failed(exc)
    def open_workshop(self,context,row,shared_body=None,project_npc=None):
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        with processing(self,'Opening saved character…'):
            return CharacterWorkshop(context,row,parent=self.app,shared_body=shared_body,project_npc=project_npc)
    def character_failed(self,exc):
        self.update_actions();self.char_status.set('Could not open character: '+str(exc));messagebox.showerror('Character',str(exc),parent=self)
    def remove_character(self):
        key=self.selected_character()
        if key is None or self.character_job is not None or key not in self.app.world.project_characters or not messagebox.askyesno('Remove character edits','Remove these saved edits from this project? This can be undone.',parent=self):return
        self.app.commit_character_entry('project_characters',key,None,'Remove character appearance');self.refresh()
    def describe(self,k):
        v=worlds(self.app.world)[k[0]];return f'{name(v,k[1])} · Door #{k[2]:03}'
    def update_contents_hint(self):
        sel=self.tree.selection();char=self.selected_character()
        if char is not None:
            d=self.app.world.project_characters.get(char,{})
            from ftt.projects.project_npc_characters import is_project
            hint=(self.char_status.get() if self.character_status_key==char else '') or ('Export blocked — edit this saved draft to resolve the issue.' if d.get('error') else 'Project NPC · edit appearance here; identity and placement in NPCs & Quests.' if is_project(char) else 'Saved appearance · '+d.get('source','')+' · included in the full mod.')
            from export_selection import excluded
            if excluded(self.app.world,'npc:'+char) and not (self.character_status_key==char and self.char_status.get()):
                hint='Excluded on next publish. MO2 restores original appearance and default inventory; enabled global body resources still apply.' if not is_project(char) else 'Excluded on next publish; saved NPC design remains in this project.'
        elif sel and sel[0] in self.script_rows:
            from export_selection import excluded
            hint=('Excluded on next publish. ' if excluded(self.app.world,sel[0]) else 'Included on next publish. ')+('Background script · open in Gameplay Studio or remove here.' if __import__('narrative').is_background_script(__import__('narrative').state(self.app.world)['quests'][sel[0].split(':',1)[1]]) else 'Quest-owned script · open in Gameplay Studio. Manage its quest in NPCs & Quests.')
        elif sel and sel[0] in self.asset_rows:
            hint='Saved mod resource · open to edit. Included in ZIP exports and native publishing, even when no project placement uses it.'
        elif sel and sel[0].startswith('original:'):
            hint='Original-game area · open to place and edit scenery, NPCs and connections where supported. Adding an area alone does not override game records.'
        elif self.character_job is not None:
            hint=self.char_status.get()
        else:
            hint='Open a location to edit it, or Remove to delete it from your project.' if sel else 'Use New location to add an interior or exterior, or create an NPC from Home.'
        self.loc_hint.set(hint)
    def update_actions(self):
        sel=self.tree.selection();char=self.selected_character()
        def enable(button,yes):button.state(['!disabled'] if yes else ['disabled'])
        enable(self.open_btn,bool(sel and (char is None or self.character_job is None)))
        from narrative import state,is_background_script
        removable_script=bool(sel and sel[0] in self.script_rows and is_background_script(state(self.app.world)['quests'].get(sel[0].split(':',1)[1],{})))
        enable(self.remove_btn,bool(sel and (removable_script or (char is not None and (char.startswith('project:') or char in self.app.world.project_characters) and self.character_job is None) or sel[0] in self.original_items or (sel[0] in self.asset_rows and (not sel[0].startswith('material:') or sel[0][9:] not in self.owned_materials)) or sel[0].split(':')[0].isdigit())))
        enable(self.char_outfit_btn,char is not None and self.character_job is None)
        if self.rebuild_future is not None or char in self.app.world.project_characters:
            if not self.rebuild_btn.winfo_manager():self.rebuild_btn.pack(side='right',padx=(0,4))
            self.rebuild_btn.configure(text='Cancel rebuild' if self.rebuild_future is not None else 'Rebuild assets…')
            enable(self.rebuild_btn,not self.rebuild_cancelled if self.rebuild_future is not None else self.character_job is None)
        else:self.rebuild_btn.pack_forget()
        if char is not None:
            if not self.char_outfit_btn.winfo_manager():self.char_outfit_btn.pack(side='right',padx=(0,4))
        else:self.char_outfit_btn.pack_forget()
        if self.char_outfit_btn.winfo_manager() or self.rebuild_btn.winfo_manager():
            if not self.character_actions.winfo_manager():self.character_actions.pack(side='bottom',fill='x',pady=(2,0),before=self.new_btn.master)
        else:self.character_actions.pack_forget()
        self.update_contents_hint()
    def refresh(self):
        if not self.winfo_exists():return
        from narrative import state,is_background_script,story_quests
        w=self.app.world
        self.refresh_records()
        # Inspect only list metadata; do not serialize large textures or meshes.
        locations=sorted([(w.world_slot,vars(w)),*[(int(k),v) for k,v in w.other_worlds.items()]])
        loc_rows=tuple((slot,v['name'],v['size'],bool(v.get('draft_anchor')),tuple((c['slot'],c['name'],len(c['objects'])) for c in v['interiors'])) for slot,v in locations)
        from ftt.projects.project_npc_characters import entries,is_project
        chars=tuple((k,d['name'],d['source'],bool(d.get('error'))) for k,d in reversed(list(w.project_characters.items())) if not is_project(k))+tuple((k,d['name'],('Original override' if d.get('origin')=='override' else 'Project NPC')+(' · customized' if k in w.project_characters else ' · starting appearance'),bool(w.project_characters.get(k,{}).get('error'))) for k,d in entries(w))
        bodies=tuple((k,len(d['sliders']),len(d['assets']),len(d.get('outfit_assets',{}))) for k,d in w.shared_bodies.items())
        links=()  # Travel rows are owned by World Builder.
        story=state(w);story_rows=[]
        script_rows=tuple(('quests:'+k,q['name'],'Gameplay script',q['edid']+' · '+('Starts enabled' if q['start'] else 'Runs when quest starts')) for k,q in story['quests'].items() if 'script' in q)
        self.script_rows={r[0]:r for r in script_rows}
        for k,d in story['npcs'].items():story_rows.append(('npcs:'+k,d['name'],'NPC','New' if d['clone'] else 'Original override' if d.get('origin')=='override' else 'Existing actor'))
        for k,d in story.get('factions',{}).items():story_rows.append(('factions:'+k,d['name'],'Faction',f"{len(d['ranks'])} ranks"))
        for k,q in story['quests'].items():
            story_rows.append(('quests:'+k,q['name'],'Gameplay script' if is_background_script(q) else 'Quest','Background behavior' if is_background_script(q) else f"{len(q['stages'])} stages"))
            for t,d in q['topics'].items():story_rows.append(('topics:'+k+':'+t,d['name'],'Dialogue',q['name']))
        from original_locations import modified
        original=modified(w,self.app.game_master);self.original_items={'original:'+':'.join(map(str,k)):v for k,v in original.items()}
        original_sig=tuple((k,v['name'],v['kind'],tuple(v['gates']),tuple(v['npcs']),v['moves'],v.get('objects',0),v.get('scenery_overrides',0),v.get('environment',0),v.get('landscape',False),v['cell'],v['included']) for k,v in self.original_items.items())
        from ftt.projects.project_asset_contents import rows as asset_contents
        asset_rows,self.owned_materials=asset_contents(w);self.asset_rows={r[0]:r for r in asset_rows}
        sig=(loc_rows,chars,bodies,links,tuple(story_rows),w.world_slot,bool(self.app.game_master),original_sig,tuple(w.export_exclusions),asset_rows,script_rows)
        if sig==self.signature:return
        old=self.signature;self.signature=sig
        if old is None or old[2]!=bodies:self.refresh_bodies()
        if old is None or old[0]!=loc_rows or old[1]!=chars or old[5]!=w.world_slot or old[7]!=original_sig or old[9]!=asset_rows or old[10]!=script_rows:
            location=self.tree.selection();expanded={k for k in self.tree.get_children() if self.tree.item(k,'open')};previous=set(self.tree.get_children());y=self.tree.yview()[0];self.tree.delete(*self.tree.get_children())
            for k,title,source,error in chars:
                self.tree.insert('','end',iid='npc:'+k,text=title,values=('Character','Draft — export blocked' if error else source if is_project(k) else 'Saved appearance'))
            for slot,title,size,anchor,cells in loc_rows:
                iid=str(slot)
                if not anchor:self.tree.insert('','end',iid=iid,text=title,values=('Exterior',f'{size} × {size} cells'+(' · Active' if slot==w.world_slot else '')),open=iid in expanded or iid not in previous)
                for c,n,count in cells:self.tree.insert('','end',iid=f'{slot}:{c}',text=n,values=('Interior',f'{count} objects'))
            for k,v in self.original_items.items():
                from original_locations import has_changes
                edited=has_changes(v);detail=f"{len(v['gates'])} connections · {len(v['npcs'])} NPCs"+(f" · {v['moves']} moved" if v['moves'] else '')+(f" · {v.get('objects',0)} objects" if v.get('objects') else '')+(' · Environment' if v.get('environment') else '')+(' · Landscape' if v.get('landscape') else '') if edited else 'In project · no edits'
                self.tree.insert('','end',iid=k,text=v['name'],values=(('Modified ' if edited else 'Original ')+v['kind'].lower(),detail))
            for iid,title,kind,detail in script_rows:self.tree.insert('','end',iid=iid,text=title,values=(kind,detail))
            for iid,title,kind,detail in asset_rows:self.tree.insert('','end',iid=iid,text=title,values=(kind,detail))
            selected=location[0] if location and self.tree.exists(location[0]) else str(w.world_slot) if self.tree.exists(str(w.world_slot)) else next(iter(self.tree.get_children()),None)
            if selected:self.tree.selection_set(selected);self.tree.focus(selected);self.tree.yview_moveto(y)
            if not location and selected:self.tree.see(selected)
        if old is None or old[4]!=tuple(story_rows):
            selected=self.story_tree.selection();self.story_tree.delete(*self.story_tree.get_children())
            for k,title,kind,detail in story_rows:self.story_tree.insert('','end',iid=k,text=title,values=(kind,detail))
            if selected and self.story_tree.exists(selected[0]):self.story_tree.selection_set(selected[0])
            self.story_remove.state(['!disabled'] if self.story_tree.selection() else ['disabled'])
            self.story_hint.set(f"{len(story['npcs'])} NPCs · {len(story.get('factions',{}))} factions · {len(story_quests(story))} quests · {len(story['quests'])-len(story_quests(story))} background scripts · {sum(len(q['topics']) for q in story['quests'].values())} dialogue options" if story_rows else 'No NPCs or quests yet. Open the editor to get started.')
        self.refresh_checks();self.update_actions()
    def open(self):
        sel=self.tree.selection()
        if not sel or self.selected_character() is not None:return
        if sel[0] in self.script_rows:return self.open_script_row(sel[0])
        if sel[0] in self.asset_rows:return self.open_asset_row(sel[0])
        if sel[0] in self.original_items:
            row=self.original_items[sel[0]]
            if row['cell'] is not None and self.app.locations.open((-1,row['cell'])):return self.app.locations.original_editor
            return self.browse_original(row['cell'])
        parts=sel[0].split(':');slot=int(parts[0]);cell=int(parts[1]) if len(parts)>1 else None
        if self.app.locations.open((slot,-1 if cell is None else cell)):
            if self.winfo_exists():self.refresh()
            self.app.lift()
    def remove(self):
        from ftt.projects.project_content_removal import remove_location
        selected=self.tree.selection()
        if not selected or not selected[0].split(':')[0].isdigit():return
        parts=selected[0].split(':');slot=int(parts[0]);cell=int(parts[1]) if len(parts)>1 else -1
        v=worlds(self.app.world).get(slot)
        if not v:return
        title=v.name if cell==-1 else next((c['name'] for c in v.interiors if c['slot']==cell),None)
        if title is None:return
        detail=' Other indoor locations will remain.' if cell==-1 else ''
        if not messagebox.askyesno('Remove location',f'Remove {title}, its placed objects and travel connections?{detail} You can undo this.',parent=self):return
        try:
            if not self.app.prepare_location_change():return
            self.app.end_stroke();self.app.finish_edit();self.app.settings()
            candidate=remove_location(self.app.world,slot,cell)
            self.app.snapshot('Remove location');self.app.activate_exterior(candidate);self.app.finish_edit();self.app.queue_project_autosave();self.refresh()
        except Exception as exc:messagebox.showerror('Cannot remove location',str(exc),parent=self)
    def browse_original(self,cell=None):
        if not self.app.require_master():return
        from original_location_ui import OriginalLocationBrowser
        return OriginalLocationBrowser(self.app,cell)
    def new(self):
        return self.app.locations.new_location('Exterior',lambda:self.refresh() if self.winfo_exists() else None)


class TravelConnections(ttk.Frame):
    """Project-wide connection list, embedded only in World Builder."""
    def __init__(self,app,parent):
        super().__init__(parent,padding=10);self.app=app;self.signature=None
        from ui_icons import icon
        head=ttk.Frame(self);head.pack(fill='x',pady=(0,6))
        ttk.Label(head,text='Travel & connections',image=icon(app,'Folder'),compound='left',style='Title.TLabel').pack(side='left')
        ttk.Button(head,text='Back to construction',command=lambda:app.select_workflow('World Builder')).pack(side='right')
        links=ttk.Frame(self);links.pack(fill='both',expand=True)
        ttk.Label(links,text='All saved travel connections across this project. Open a connection to edit its doors and arrivals.',style='Hint.TLabel',wraplength=420).pack(anchor='w',pady=(0,6))
        bar=ttk.Frame(links);bar.pack(side='bottom',fill='x',pady=(6,0))
        self.link_new=ttk.Button(bar,text='+ New connection',command=self.new_link);self.link_new.pack(side='left');self.link_edit=ttk.Button(bar,text='Open connection',command=self.edit_link);self.link_edit.pack(side='left',padx=4);self.link_remove=ttk.Button(bar,text='Disconnect',command=self.remove_link);self.link_remove.pack(side='right')
        self.original_link=ttk.Button(bar,text='Connect current original location…',command=self.connect_original)
        self.link_hint=tk.StringVar(self);ttk.Label(links,textvariable=self.link_hint,style='Hint.TLabel',wraplength=420).pack(side='bottom',anchor='w')
        self.link_tree=ttk.Treeview(links,columns=('a','b','kind','include'),show='headings',selectmode='browse',height=5)
        for col,title,width in (('a','From',155),('b','To',155),('kind','Type',100)):self.link_tree.heading(col,text=title);self.link_tree.column(col,width=width,minwidth=70)
        self.link_tools=ttk.Button(links,text='Travel tools & location map…',command=lambda:self.app.open_door_network(use_selection=False));self.link_tools.pack(anchor='w',pady=(0,5))
        self.tree_with_scroll(links,self.link_tree);self.link_tree.bind('<<TreeviewSelect>>',lambda e:self.update_actions());self.link_tree.bind('<Return>',lambda e:self.edit_link());self.link_tree.bind('<Double-Button-1>',lambda e:self.edit_link() if self.link_tree.identify_row(e.y) and self.link_tree.identify_column(e.x)!='#4' else None)
        self.link_tree.heading('include',text='Include');self.link_tree.column('include',width=66,minwidth=60,stretch=False,anchor='center')
        self.link_tree.bind('<Button-1>',lambda e:self.click_include(self.link_tree,e),add='+')
        self.link_tree.bind('<space>',lambda e:self.toggle_include(self.link_tree,self.link_tree.focus()) if self.link_tree.focus() else 'break',add='+')
        for button,tip in ((self.link_new,'Choose two placed project doors.'),(self.link_edit,'Edit the selected connection and its arrivals.'),(self.link_remove,'Remove a connection; placed doors are preserved.')):app.tooltips.attach(button,tip)
        self.refresh()
    tree_with_scroll=ProjectExplorer.tree_with_scroll
    describe=ProjectExplorer.describe
    change_include=ProjectExplorer.change_include
    click_include=ProjectExplorer.click_include
    def toggle_include(self,tree,iid):
        self.change_include(iid);return 'break'
    def refresh_checks(self):
        from export_selection import excluded,connection_excluded
        for iid in self.link_tree.get_children():
            off=excluded(self.app.world,iid) or connection_excluded(self.app.world,iid,self.app.game_master)
            self.link_tree.set(iid,'include','☐' if off else '☑')
    def update_actions(self):
        link=self.selected_link();ready=bool(self.app.game_master)
        for button,enabled in ((self.link_new,ready),(self.link_tools,ready),(self.link_edit,ready and bool(link)),(self.link_remove,bool(link))):button.state(['!disabled'] if enabled else ['disabled'])
        self.link_hint.set('Load game data to edit travel connections.' if not ready else f'{len(self.link_items)} saved connections · double-click to edit.' if self.link_items else 'No connections yet. Place doors, then create a connection or a world entrance.')
    def connect_original(self):
        editor=self.app.locations.original_editor
        if self.app.locations.visible_original() and editor:return editor.new_gate()
    def refresh(self):
        editor=self.app.locations.original_editor
        show=self.app.locations.visible_original() and editor is not None and editor.ready
        if show and not self.original_link.winfo_manager():self.original_link.pack(side='left',padx=4)
        elif not show:self.original_link.pack_forget()
        links=connection_rows(self.app.world,self.app.game_master)
        signature=(links,tuple(self.app.world.export_exclusions),bool(self.app.game_master))
        if signature==self.signature:return
        self.signature=signature;selected=self.link_tree.selection();self.link_tree.delete(*self.link_tree.get_children())
        self.link_items={item[0]:item[1:] for item in links}
        for iid,kind,slot,key,a,b in links:self.link_tree.insert('','end',iid=iid,values=(a,b,kind))
        if selected and self.link_tree.exists(selected[0]):self.link_tree.selection_set(selected[0])
        self.refresh_checks();self.update_actions()
    def new_link(self):
        if not self.app.require_master():return
        return CrossPicker(self)
    def selected_link(self):
        s=self.link_tree.selection();return self.link_items.get(s[0]) if s else None
    def edit_link(self):
        item=self.selected_link()
        if not item or not self.app.require_master():return
        kind,slot,key,_,_=item
        if kind=='Cross-world':key=tuple(self.app.world.cross_links[key]['a'][1:])
        if not self.app.switch_exterior(slot):return
        win=self.app.open_door_network(key if kind in ('Placed doors','Generated door','Player home','Cross-world') else None,use_selection=False)
        if win and kind=='Generated door':win.show_generated(*key)
        if win and kind=='World gate':win.show_vanilla();win.vanilla.choose_slot(key)
        return win
    def remove_link(self):
        item=self.selected_link()
        if not item:return
        kind,slot,key,_,_=item
        if not messagebox.askyesno('Disconnect','Remove this connection? Placed doors remain; any generated doors are removed.',parent=self):return
        if kind!='Cross-world' and not self.app.switch_exterior(slot):return
        self.app.snapshot_scene('Disconnect travel connection')
        if kind=='Cross-world':self.app.world.cross_links.pop(key)
        elif kind=='World gate':
            from world_gates import put,get
            put(self.app.world,key,None,get(self.app.world,key)[1])
        elif kind=='Player home':
            from ftt.travel.door_network import resolve
            resolve(self.app.world,key).pop('original_home_link',None)
        else:
            from ftt.travel.door_network import disconnect
            disconnect(self.app.world,key)
        self.app.finish_edit();self.app.refresh_travel_summary();self.app.refresh_objects();self.app.redraw();self.app.queue_project_autosave();self.refresh()



def connection_rows(w,master):
    """Project-wide list independent of the active exterior; no asset scans."""
    from world_gates import gates,gate_view
    from ftt.travel.door_network import vanilla_name
    ws=worlds(w);result=[]
    def location(slot,key):
        v=ws[slot];return f'{name(v,key[0])} · #{key[1]:03}'
    for slot,v in sorted(ws.items()):
        for l in v.door_links:
            a,b=tuple(l['a']),tuple(l['b']);iid=f'pair:{slot}:{a[0]}:{a[1]}'
            result.append((iid,'Placed doors',slot,a,location(slot,a),location(slot,b)))
        for c in v.interiors:
            for o in c['objects']:
                if o.get('original_home_link'):
                    from ftt.travel.travel_endpoints import home_name
                    k=(c['slot'],o['slot']);result.append((f'home:{slot}:{k[0]}:{k[1]}','Player home',slot,k,location(slot,k),home_name(w,master,o['original_home_link'])))
                elif o.get('link'):
                    k=(c['slot'],o['slot']);result.append((f'generated:{slot}:{k[0]}:{k[1]}','Generated door',slot,k,location(slot,k),v.name+' / Exterior'))
        for g,q,arr in gates(v):result.append((f'gate:{slot}:{g}','World gate',slot,g,vanilla_name(gate_view(v,q,arr),master),v.name+' / Exterior'))
    for i,l in enumerate(w.cross_links):
        a,b=l['a'],l['b'];result.append((f'cross:{a[0]}:{a[1]}:{a[2]}','Cross-world',a[0],i,location(a[0],a[1:]),location(b[0],b[1:])))
    return tuple(result)

class CrossPicker(EditorWindow):
    def __init__(self,owner,source=None):
        super().__init__(owner);self.owner=owner;self.app=owner.app;self.first=tuple(source) if source is not None else None;self.items={};self.title('Connect project doors');self.geometry('850x530');self.minsize(650,400);self.configure(bg=BG);self.protocol('WM_DELETE_WINDOW',self.close)
        f=ttk.Frame(self,padding=10);f.pack(fill='both',expand=True);self.prompt=tk.StringVar(self,value='2. Choose destination for '+owner.describe(self.first) if self.first else '1. Choose a placed door');ttk.Label(f,textvariable=self.prompt,style='Title.TLabel').pack(anchor='w');self.q=tk.StringVar(self);ttk.Entry(f,textvariable=self.q).pack(fill='x',pady=6);footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=(8,0));ttk.Button(footer,text='Cancel',command=self.close).pack(side='right');self.use=ttk.Button(footer,text='Connect doors' if self.first else 'Choose door',style='Accent.TButton',command=self.accept);self.use.pack(side='right',padx=5);self.back=ttk.Button(footer,text='Back',command=self.reset);self.back.pack(side='left');self.status=tk.StringVar(self);ttk.Label(footer,textvariable=self.status,style='Hint.TLabel').pack(side='left',padx=8)
        content=ttk.Frame(f);content.pack(fill='both',expand=True);left=ttk.Frame(content);left.pack(side='left',fill='both',expand=True);self.tree=ttk.Treeview(left,columns=('loc',),show='tree headings',selectmode='browse');self.tree.heading('#0',text='Door');self.tree.heading('loc',text='Location');self.tree.column('#0',width=190);self.tree.column('loc',width=230);sc=ttk.Scrollbar(left,command=self.tree.yview);self.tree.configure(yscrollcommand=sc.set);sc.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True);self.tree.visuals=RowVisuals(self.tree,self.app,self.asset)
        right=ttk.Frame(content,width=205);right.pack(side='right',fill='y',padx=8);right.pack_propagate(False);ttk.Label(right,text='Selected door',style='Section.TLabel').pack(anchor='w');SelectionVisual(right,self.app,lambda:self.asset(self.selected()),height=180).pack(fill='both',expand=True);self.q.trace_add('write',lambda *_:self.refresh());self.tree.bind('<<TreeviewSelect>>',lambda e:self.update_button());self.tree.bind('<Double-Button-1>',lambda e:self.accept());self.refresh();self.grab_set()
    def selected(self):
        s=self.tree.selection();return s[0] if s else None
    def asset(self,iid):
        key=self.items.get(iid);o=resolve(self.app.world,key) if key else None;return entry_for(self.app,o['base']) if o else None
    def refresh(self):
        w=self.app.world;m=self.app.game_master;used={tuple(l[s]) for l in w.cross_links for s in ('a','b')};self.tree.delete(*self.tree.get_children());self.items={};q=self.q.get().casefold().split()
        for slot,v in sorted(worlds(w).items()):
            linked=pairs(v)
            for k,o in rows(v,m):
                key=(slot,*k);title=door_name(m,o)+f' #{k[1]:03}';loc=self.owner.describe(key)
                if key==self.first or key in used or k in linked or o.get('link') or o.get('original_home_link') or not all(t in (title+' '+loc).casefold() for t in q):continue
                iid=':'.join(map(str,key));self.items[iid]=key;self.tree.insert('','end',iid=iid,text=title,values=(loc,))
        if len(self.items)==1:self.tree.selection_set(next(iter(self.items)))
        self.back.state(['!disabled'] if self.first else ['disabled']);self.status.set(f'{len(self.items)} available doors');self.update_button()
    def update_button(self):self.use.state(['!disabled'] if self.selected() in self.items else ['disabled'])
    def reset(self):self.first=None;self.prompt.set('1. Choose a placed door');self.use.configure(text='Choose door');self.refresh()
    def accept(self):
        key=self.items.get(self.selected())
        if key is None:return
        if not self.first:self.first=key;self.prompt.set('2. Choose destination for '+self.owner.describe(key));self.use.configure(text='Connect doors');self.q.set('');self.refresh();return
        # Offer the arrival options before committing, including edge cases near cell boundaries.
        CrossSettings(self.owner,None,(self.first,key),self)
    def close(self):self.destroy()

class CrossSettings(EditorWindow):
    def __init__(self,owner,index,keys=None,picker=None):
        from ftt.projects.project_landing_ui import InlineArrivalPane
        from copy import deepcopy
        super().__init__(picker or owner);self.owner=owner;self.app=owner.app;self.index=index;self.picker=picker;self.title('Set both player arrivals');self.geometry('1200x780');self.minsize(850,620);self.configure(bg=BG);self.protocol('WM_DELETE_WINDOW',self.close);w=self.app.world;old=w.cross_links[index] if index is not None else {};self.keys=keys or (tuple(old['a']),tuple(old['b']));f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True);self.rev=[];self.turn=[];self.manual=[deepcopy(old.get('landing_'+s)) for s in ('a','b')];self.controls=[]
        footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=(8,0));ttk.Button(footer,text='Cancel',command=self.close).pack(side='right');ttk.Button(footer,text='Save connection',style='Accent.TButton',command=self.save).pack(side='right',padx=5)
        top=ttk.Frame(f);top.pack(fill='x');ttk.Label(top,text='Automatic landing distance:').pack(side='left');self.distance=tk.StringVar(self,value=str(old.get('distance',160)));ttk.Entry(top,textvariable=self.distance,width=9).pack(side='left',padx=5);ttk.Label(top,text='Move or aim independently at either door.',style='Hint.TLabel').pack(side='left')
        scenes=ttk.Frame(f);scenes.pack(fill='both',expand=True);scenes.columnconfigure(0,weight=1,uniform='ends');scenes.columnconfigure(1,weight=1,uniform='ends');scenes.rowconfigure(0,weight=1)
        for i,(side,key) in enumerate(zip(('a','b'),self.keys)):
            card=ttk.Frame(scenes,padding=6,relief='solid');card.grid(row=0,column=i,sticky='nsew',padx=3,pady=(5,0));ttk.Label(card,text='Player arrives in '+owner.describe(key),style='Section.TLabel').pack(anchor='w');v=tk.BooleanVar(self,value=old.get('reverse_'+side,False));t=tk.BooleanVar(self,value=bool(old.get('turn_'+side,0)));self.rev.append(v);self.turn.append(t)
            row=ttk.Frame(card);row.pack(fill='x');ttk.Checkbutton(row,text='Automatic other side',variable=v).pack(side='left');ttk.Checkbutton(row,text='Automatic turn 180°',variable=t).pack(side='left',padx=5)
            c=InlineArrivalPane(card,self.app,lambda p,j=i:self.set_landing(j,p));c.pack(fill='both',expand=True);self.controls.append(c)
        for v in (self.distance,*self.rev,*self.turn):v.trace_add('write',lambda *_:self.refresh_arrivals())
        self.refresh_arrivals();self.grab_set()
    def arrival_data(self,i):
        from ftt.travel.travel_endpoints import project_endpoint
        from ftt.travel.door_network import arrival
        from ftt.travel.arrival import explicit_landing
        k=self.keys[i];v=worlds(self.app.world)[k[0]];e=project_endpoint(v,self.app.game_master,k[1:]);d=float(self.distance.get())
        if not 16<=d<=2048:raise ValueError('Arrival distance must be 16–2048 units.')
        auto=arrival(v,k[1:],-d if self.rev[i].get() else d,180 if self.turn[i].get() else 0)
        return e,auto,explicit_landing({'landing':self.manual[i]}) or auto
    def refresh_arrivals(self):
        for i,c in enumerate(self.controls):
            try:e,auto,pose=self.arrival_data(i);e['automatic']=auto;c.set_endpoint(e,pose,self.manual[i])
            except (ValueError,TypeError,KeyError):c.set_endpoint(None)
    def set_landing(self,i,p):
        self.manual[i]=p;self.refresh_arrivals()
    def edit_landing(self,i):
        return self.controls[i].focus_view()
    def close(self):
        self.destroy()
        if self.picker and self.picker.winfo_exists():self.picker.grab_set()
    def save(self):
        from ftt.projects.project_door_links import connect_project
        for pane in self.controls:
            if pane.view:
                pane.view.commit_fields()
                if pane.view.fields_dirty:return
        w=self.app.world
        try:
            values=dict(distance=float(self.distance.get()),reverse_a=self.rev[0].get(),reverse_b=self.rev[1].get(),turn_a=180 if self.turn[0].get() else 0,turn_b=180 if self.turn[1].get() else 0,landing_a=self.manual[0],landing_b=self.manual[1])
            self.app.snapshot_scene('Save project door connection',slot=self.keys[0][0])
            connect_project(w,self.app.game_master,*self.keys,existing_index=self.index,**values)
            self.app.finish_edit();self.app.queue_project_autosave()
        except Exception as exc:
            self.app.history_pending=None;messagebox.showerror('Door arrival',str(exc),parent=self);return
        self.close()
        if self.picker:self.picker.close()
        self.owner.refresh();self.app.refresh_travel_summary();self.app.refresh_objects();self.app.request_redraw()
        travel=self.app.travel_window
        if travel is not None and travel.winfo_exists():travel.reconcile_workspace()
