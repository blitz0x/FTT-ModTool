"""Task-oriented launcher. Workflows are views of one project, never project types."""
from branding import PRODUCT_NAME, CURRENT_GAME
from pathlib import Path
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog
from dark_dialogs import messagebox
from preferences import read_settings, update_settings
from processing import track_future, processing
from design_ui import workspace_heading
from ui_icons import icon, heading_icon
from setup_checklist import ScrollColumn
from game_setup_ui import GameSetupPanel, open_setup
from storage_stats_ui import StorageStats

HOME='Home'
CHARACTERS='Characters'
ASSETS='Assets & records'
WORLD='World Builder'
NARRATIVE='NPCs & Quests'
WORKFLOWS=(HOME,CHARACTERS,ASSETS,WORLD,NARRATIVE)
PROJECT_FLOW='Create & Edit  →  Publish Seamlessly  →  Play'
PROJECT_SUBTITLE=f'One Project = One Mod * Currently Supporting: {CURRENT_GAME.label}'

class Workflows:
    def __init__(self,app,pan):
        self.app=app;self.pan=pan;self.active=WORLD;self.timer=None;self.browser=None;self.request=None;self.sashes=None;self.resume_tree=None;self.resume_signature=None;self.home_explorer=None;self.home_tab="Contents";self.built_name=None;self.travel_panel=None;self.travel_connections=None
        self.panel=ttk.Frame(app,padding=(28,20));self.panel.columnconfigure(0,weight=1)
        self.project_status=tk.StringVar(app);self.status=tk.StringVar(app);self.status_label=None
        self.status.trace_add('write',self.refresh_status_label)
        self.remember=app.shell.remember_workflow
        self.panel.bind('<Destroy>',self.destroyed,add='+')

    def refresh_status_label(self,*_):
        label=self.status_label
        if label is None or not label.winfo_exists():return
        if self.active!=HOME or self.status.get():
            if not label.winfo_manager():label.pack(anchor='w',pady=(0,4),after=self.project_status_label)
        elif label.winfo_manager():label.pack_forget()

    def save_preference(self):
        try:update_settings(self.app.preferences_path,remember_workflow=self.remember.get(),startup_workflow=self.active)
        except OSError as exc:self.app.status.set('Could not save workflow preference: '+str(exc))

    def select(self,name,remember=True):
        if name not in WORKFLOWS:raise ValueError('Unknown workflow')
        a=self.app
        if name==self.active and (name==WORLD or self.panel.winfo_manager()):
            if name==WORLD and self.travel_visible():
                if not self.leave_travel():return False
                a.locations.resume();a.update_idletasks()
                if self.sashes and not (a.locations.visible_interior() or a.locations.visible_original()):
                    for i,pos in enumerate(self.sashes):self.pan.sashpos(i,pos)
                a.shell.update_workflow(WORLD)
            if remember:a.deiconify();a.lift()
            return True
        if self.active==WORLD and name!=WORLD and self.travel_visible():
            if not self.leave_travel():return False
        if a.focus_view.active:a.focus_view.exit()
        if self.active==WORLD:
            # Finish real pending edits, but do not reload/reset project or camera.
            if a.locations.busy():a.status.set('Finish the active world gesture before switching workflows.');return False
            if a.locations.visible_original() and a.locations.original_editor and not a.locations.original_editor.confirm_leave():return False
            a.end_stroke();a.finish_edit();a.camera_keys.stop()
            if self.pan.winfo_ismapped():self.sashes=[self.pan.sashpos(i) for i in range(2)]
            if a.view.direct:a.view.direct.hide()
            a.locations.hide()
        if self.active==HOME and self.home_explorer is not None and self.home_explorer.winfo_exists():
            self.home_tab=self.home_explorer.selected_tab();self.home_explorer.cancel_pending()
        self.active=name
        a.title(f'{PRODUCT_NAME} {__import__("diagnostics").VERSION} | {name}')
        if name==WORLD:
            self.panel.pack_forget();a.locations.resume();a.update_idletasks()
            if self.sashes and not (a.locations.visible_interior() or a.locations.visible_original()):
                for i,pos in enumerate(self.sashes):self.pan.sashpos(i,pos)
            a.request_redraw()
            if not (a.locations.visible_interior() or a.locations.visible_original()):a.canvas.focus_set()
        else:
            self.pan.pack_forget();
            if self.built_name!=name or (name==HOME and (self.home_explorer is None or not self.home_explorer.winfo_exists())):self.build()
            self.panel.pack(fill='both',expand=True);self.refresh();self.panel.focus_set()
        a.shell.update_workflow(name)
        if remember:self.save_preference()
        return True

    def card(self,parent,title,desc,actions,row,col):
        card=ttk.LabelFrame(parent,text=title,padding=14);card.grid(row=row,column=col,sticky='nsew',padx=6,pady=6)
        ttk.Label(card,text=desc,style='Hint.TLabel',wraplength=400,justify='left').pack(anchor='w',fill='x',pady=(0,10))
        for label,fn in actions:
            b=ttk.Button(card,text=label,command=fn,style='Accent.TButton' if label==actions[0][0] else 'TButton');b.pack(fill='x',pady=3)
        return card

    def build(self):
        self.resume_tree=None;self.resume_signature=None;self.narrative_panel=None;self.setup=None;self.storage_stats=None;self.resume_hint=None;self.home_explorer=None;self.built_name=self.active
        for w in self.panel.winfo_children():w.destroy()
        a=self.app;name=self.active
        self.panel.configure(padding=(28,12 if name==CHARACTERS else 20))
        heading={NARRATIVE:('NPCs & Quests','Create actors and dialogue-driven quest content.'),HOME:('Project home',PROJECT_SUBTITLE),CHARACTERS:('Character Studio','Edit NPC appearances and shared bodies. Save changes to the full project.'),ASSETS:('Assets & records','Browse game resources, create variants, remaster textures and edit plugin records.')}
        if name==HOME:
            flow=ttk.Frame(self.panel);flow.pack(pady=(0,4))
            for i,(text,key) in enumerate(zip(PROJECT_FLOW.split('  →  '),('New','Publish','Play'))):
                if i:ttk.Label(flow,text='→',style='Hint.TLabel').pack(side='left',padx=8)
                ttk.Label(flow,text=text,image=icon(a,key),compound='left',style='ProjectFlow.TLabel',padding=(3,0)).pack(side='left')
            ttk.Label(self.panel,text=PROJECT_SUBTITLE,style='Hint.TLabel',anchor='center').pack(fill='x',pady=(0,6))
        else:
            workspace_heading(self.panel,*heading[name])
        self.project_status_label=ttk.Label(self.panel,textvariable=self.project_status,style='Section.TLabel');self.project_status_label.pack(anchor='w',pady=(3,4))
        self.status_label=ttk.Label(self.panel,textvariable=self.status,style='Hint.TLabel',wraplength=900);self.refresh_status_label()
        if name==HOME:
            # Project actions stay in view even when the creation column scrolls.
            bottom=ttk.Frame(self.panel);bottom.pack(side='bottom',fill='x',pady=(8,0))
            self.home_open_button=ttk.Button(bottom,text='Project library…',image=icon(a,'Folder'),compound='left',command=self.open_project_library);self.home_open_button.pack(side='left')
            a.tooltips.attach(self.home_open_button,'Browse, organize and open saved mods, or copy content between projects.')
        if name==NARRATIVE:
            from narrative_ui import NarrativePanel
            self.narrative_panel=NarrativePanel(self.panel,a);self.narrative_panel.pack(fill='both',expand=True)
        elif name in (HOME,CHARACTERS):
            body=ttk.Frame(self.panel);body.pack(fill='both',expand=True);body.columnconfigure(0,weight=3);body.columnconfigure(1,weight=2);body.rowconfigure(0,weight=1)
            if name==HOME:
                self.home_body=body
                from ftt.projects.project_explorer import ProjectExplorer
                self.home_explorer=ProjectExplorer(a,body);self.home_explorer.grid(row=0,column=0,sticky='nsew');self.home_explorer.select_tab(self.home_tab)
                body.columnconfigure(1,minsize=390)
                self.home_scroll=ScrollColumn(body);self.home_scroll.grid(row=0,column=1,sticky='nsew',padx=(20,0));right=self.home_right=self.home_scroll.content;parent=right
                self.home_actions_heading=ttk.Label(parent,text='Create something',image=icon(a,'Publish'),compound='left',style='Section.TLabel');self.home_actions_heading.pack(anchor='w')
                self.home_actions_hint=ttk.Label(parent,text='Choose a starting point. Everything belongs to this project.',style='Hint.TLabel');self.home_actions_hint.pack(anchor='w',pady=(0,4))
                actions=self.home_actions=ttk.Frame(parent,padding=(6,4),style='HomeActions.TFrame');ttk.Style(a).configure('HomeActions.TFrame',relief='solid',borderwidth=1);actions.pack(fill='x')
            else:
                self.build_resume(body)
                actions=ttk.LabelFrame(body,text='Start or publish',padding=8);actions.grid(row=0,column=1,sticky='nsew',padx=(8,0))
            if name==HOME:
                from workflow_wizards import TASKS,open_task
                tasks={t.key:t for t in TASKS}
                # Related options remain direct actions, not hidden in menus.
                groups=(('Locations',('home','exterior','interior')),
                        ('Characters',('npc','companion','merchant','appearance')),
                        ('Quests, items & gameplay',('quest','item','gameplay')))
                actions.columnconfigure(tuple(range(6)),weight=1,uniform='home_actions')
                self.creation_buttons={};self.creation_headers=[];row=0
                names={'home':'Player home','exterior':'Outdoor','interior':'Indoor','npc':'NPC','companion':'Companion','merchant':'Merchant','appearance':'Edit appearance','quest':'Quest','item':'Item or object','gameplay':'Gameplay'}
                for group,keys in groups:
                    title=ttk.Label(actions,text=group,style='Section.TLabel');title.grid(row=row,column=0,columnspan=6,sticky='w',padx=3,pady=(5,2));self.creation_headers.append(title);row+=1
                    cols=3 if len(keys)==3 else 2;span=6//cols
                    for i,key in enumerate(keys):
                        task=tasks[key];button=ttk.Button(actions,text=names[key]+'…',command=lambda k=key:open_task(a,k),image=icon(a,heading_icon(task.title)),compound='left')
                        button.grid(row=row+i//cols,column=(i%cols)*span,columnspan=span,sticky='ew',padx=3,pady=3)
                        self.creation_buttons[key]=button;a.tooltips.attach(button,task.description,title=task.title)
                    row+=(len(keys)+cols-1)//cols
            else:
                items=[('Browse game NPCs…',self.browse_characters),('NPCs & Quests',lambda:self.select(NARRATIVE)),('Global body presets…',lambda:self.explorer("Globals")),('Game Assets / sources…',a.open_records)]
                from tooltips import TIPS
                for i,(label,fn) in enumerate(items):
                    button=ttk.Button(actions,text=label,command=fn,image=icon(a,heading_icon(label)),compound='left',style='Accent.TButton' if i==0 else 'TButton')
                    a.tooltips.attach(button,TIPS.get(label.rstrip('…'),label.rstrip('…')),title=label.rstrip('…'));button.pack(fill='x',pady=3)
                ttk.Label(actions,text='Publish the full project using the top toolbar. Character-only export remains available in Build & Publish.',style='Hint.TLabel',wraplength=320,justify='left').pack(fill='x',pady=(8,0))
            if name==HOME:
                tutorial_menu=tk.Menu(parent,tearoff=False)
                for task in TASKS:tutorial_menu.add_command(label=task.title,command=lambda k=task.key:open_task(a,k,tutorial=True))
                ttk.Menubutton(parent,text='Optional tutorials…',menu=tutorial_menu).pack(anchor='e',pady=(5,0))
                self.setup=GameSetupPanel(parent,a);self.setup.pack(fill='x',pady=(20,0))
                self.recovery_notice=ttk.Label(parent,style='Hint.TLabel',wraplength=380,justify='left')
                self.recovery_notice.bind('<Configure>',lambda e:self.recovery_notice.configure(wraplength=max(100,e.width-4)),add='+')
                self.storage_stats=StorageStats(parent,a);self.storage_stats.expanded=False;self.storage_stats.render();self.storage_stats.pack(fill='x',pady=(8,0))
                self.home_scroll.connect()
                self.home_scroll.canvas.bind('<Configure>',self.layout_home_right,add='+')
                right.bind('<Configure>',self.layout_home_right,add='+')
                # Match the actual notebook client edge, not the top of its tabs.
                self.home_explorer.tabs.bind('<Configure>',self.layout_home_right,add='+')
                self.home_explorer.tabs.bind('<<NotebookTabChanged>>',self.layout_home_right,add='+')
                for page in self.home_explorer.pages.values():
                    page.bind('<Configure>',self.layout_home_right,add='+')
                    page.bind('<Map>',self.layout_home_right,add='+')
                right.bind('<Map>',self.layout_home_right,add='+')
        else:
            grid=ttk.Frame(self.panel);grid.pack(fill='both',expand=True);grid.columnconfigure((0,1),weight=1,uniform='workflow')
            self.card(grid,'Record Studio','Create and edit project records, browse game definitions, inspect models and make variants.', [('Open Record Studio…',a.open_records),('Visual asset gallery…',a.open_gallery)],0,0)
            self.card(grid,'Project assets','Manage custom records and all project content.', [('Save project…',a.save)],0,1)
    def open_project_library(self):
        from ftt.projects.saved_projects_ui import open_library
        return open_library(self.app)
    def open_project_menu(self):
        from startup_paths import recent_projects
        from design_ui import PANEL,FG,ACC
        a=self.app;paths=recent_projects(a.preferences_path)
        if not paths:return a.open_project()
        b=self.home_open_button
        previous=getattr(self,'home_recent_menu',None)
        if previous is not None and previous.winfo_exists():previous.destroy()
        menu=self.home_recent_menu=tk.Menu(b,tearoff=False,bg=PANEL,fg=FG,activebackground=ACC,activeforeground='#101820')
        menu.add_command(label='Browse for a project…',command=a.open_project)
        menu.add_separator()
        for path in paths:
            try:exists=path.is_file()
            except (OSError,ValueError):exists=False
            label=str(path)
            if len(label)>92:label=label[:35]+'…'+label[-56:]
            if not exists:label+=' (missing)'
            elif a.project and path==a.project:label+=' (current)'
            menu.add_command(label=label,state='normal' if exists and path!=a.project else 'disabled',command=lambda p=path:a.open_project(p))
        try:menu.tk_popup(b.winfo_rootx(),b.winfo_rooty()+b.winfo_height())
        finally:menu.grab_release()

    def layout_home_right(self,event=None):
        """Align both panel edges to the live notebook geometry, including DPI."""
        if self.active!=HOME or self.home_explorer is None or self.setup is None:return
        right=self.home_right
        if not right.winfo_exists() or not right.winfo_ismapped():return
        explorer=self.home_explorer
        tabs=explorer.tabs
        # Use the outer viewport for the breakpoint. The content height changes
        # when compact mode hides secondary hints, so it cannot be the trigger.
        compact=self.panel.winfo_height()<940
        if getattr(right,'compact',None)!=compact:
            right.compact=compact
            self.panel.configure(padding=(28,12 if compact else 20))
            if compact:
                explorer.heading_hint.pack_forget()
                self.home_actions_hint.pack_forget()
            else:
                explorer.heading_hint.pack(anchor='w',pady=(0,4),before=tabs)
                self.home_actions_hint.pack(anchor='w',pady=(0,4),before=self.home_actions)
            self.home_actions.configure(padding=(6,2 if compact else 8))
            for button in self.creation_buttons.values():
                button.configure(style='Compact.TButton' if compact else 'TButton');button.grid_configure(pady=1 if compact else 3)
            for title in self.creation_headers:title.grid_configure(pady=(3,0) if compact else (5,2))
            self.setup.pack_configure(pady=(6 if compact else 24,0))
            self.setup.set_compact(compact)
            self.storage_stats.pack_configure(pady=(5 if compact else 10,0))
        stats_compact=self.panel.winfo_height()<670
        if self.storage_stats.compact!=stats_compact:self.storage_stats.set_compact(stats_compact)
        selected=tabs.select()
        if not selected or not tabs.winfo_ismapped():return
        page=tabs.nametowidget(selected)
        anchor=self.home_actions_heading if compact else self.home_actions_hint
        if not page.winfo_ismapped() or not anchor.winfo_ismapped():return
        # The notebook client has a symmetric themed border inset. Its
        # left inset gives the top border thickness without hardcoding pixels.
        border_top=page.winfo_rooty()-page.winfo_x()
        gap=max(0,border_top-anchor.winfo_rooty()-self.home_scroll.canvas.canvasy(0)-anchor.winfo_height()-(0 if compact else 4))
        if getattr(right,'tab_gap',None)!=gap:
            right.tab_gap=gap
            self.home_actions.pack_configure(pady=(gap,0))

    def build_resume(self,parent):
        frame=ttk.LabelFrame(parent,text='Continue your work',padding=6);frame.grid(row=0,column=0,sticky='nsew')
        bar=ttk.Frame(frame);bar.pack(side='bottom',fill='x',pady=(4,0))
        self.resume_hint=ttk.Label(frame,text='No saved items yet. Choose a workflow to begin editing.',style='Hint.TLabel',wraplength=350,justify='left');self.resume_hint.pack(fill='x',pady=(2,4))
        ttk.Button(bar,text='Open selected',style='Accent.TButton',command=self.resume_selected).pack(side='left')
        t=self.resume_tree=ttk.Treeview(frame,columns=('kind','state'),show='tree headings',height=5,selectmode='browse')
        t.heading('#0',text='Saved item');t.heading('kind',text='Type / source');t.heading('state',text='Status');t.column('#0',width=160,minwidth=100);t.column('kind',width=125,minwidth=80);t.column('state',width=100,minwidth=75)
        scroll=ttk.Scrollbar(frame,orient='vertical',command=t.yview);t.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');t.pack(fill='both',expand=True)
        t.bind('<Double-Button-1>',lambda e:self.resume_selected());t.bind('<Return>',lambda e:self.resume_selected())
    def resume_rows(self):
        w=self.app.world;rows=[]
        from ftt.projects.project_npc_characters import entries,is_project
        for key,d in reversed(list(w.project_characters.items())):
            if not is_project(key):rows.append(('npc:'+key,d['name'],d['source'],'Draft — export blocked' if d.get('error') else 'Saved'))
        for key,d in entries(w):rows.append(('npc:'+key,d['name'],'Original override' if d.get('origin')=='override' else 'Project NPC','Draft — export blocked' if w.project_characters.get(key,{}).get('error') else 'Customized' if key in w.project_characters else 'Starting appearance'))
        for sex in w.shared_bodies:rows.append(('shared:'+sex,sex.title()+' shared body','Body preset','Saved'))
        return rows
    def refresh_resume(self):
        t=self.resume_tree
        if t is None:return
        rows=self.resume_rows()
        if rows==self.resume_signature:return
        self.resume_signature=rows;selected=t.selection();t.delete(*t.get_children())
        if self.resume_hint is not None:
            self.resume_hint.configure(text='Select an item and press Enter to open it.' if rows else 'No saved items yet. Choose a workflow to begin editing.')
        for key,name,kind,status in rows:t.insert('','end',iid=key,text=name,values=(kind,status))
        if selected and t.exists(selected[0]):t.selection_set(selected[0])
        elif rows:t.selection_set(rows[0][0])
    def resume_selected(self):
        sel=self.resume_tree.selection() if self.resume_tree is not None else ()
        if not sel:return
        key=sel[0]
        if key=='story:open':self.select(NARRATIVE);return
        if key.startswith('loc:'):
            parts=key.split(':');a=self.app
            a.locations.open((int(parts[1]),int(parts[2]) if len(parts)>2 else -1))
            return
        self.resume_character(key[4:] if key.startswith('npc:') else key)
    def resume_character(self,key):
        a=self.app;win=a.direct_character_window
        if win is not None and win.winfo_exists() and (getattr(win,'project_key',None)==key or (key.startswith('shared:') and getattr(win,'shared_body',None)==key.split(':')[1])):win.lift();win.focus_set();return win
        if self.request is not None:return
        if not a.master_loading and not a.game_master:
            a.load_master()
            if not a.master_loading:return
        self.request=('saved_wait',key);self.status.set('Preparing saved character…');self.advance_browser()
    def refresh(self):
        a=self.app;w=a.world
        label=f'{a.project.stem if a.project else "No named project yet"}  •  '+('Unsaved changes' if a.dirty else 'Project saved' if a.project else 'Create or open a project')
        if self.project_status.get()!=label:self.project_status.set(label)
        self.refresh_resume()
        if self.active==HOME:
            if self.setup is not None:self.setup.refresh()
            note=getattr(a,'startup_recovery_note','')
            if note:
                if self.recovery_notice.cget('text')!=note:self.recovery_notice.configure(text=note)
                if not self.recovery_notice.winfo_manager():self.recovery_notice.pack(fill='x',pady=(5,0),before=self.storage_stats)
            elif self.recovery_notice.winfo_manager():self.recovery_notice.pack_forget()
            if self.storage_stats is not None:self.storage_stats.refresh()
            if self.home_explorer is not None and self.home_explorer.winfo_exists():self.home_explorer.refresh()
        if self.active==NARRATIVE and getattr(self,'narrative_panel',None):self.narrative_panel.refresh()
        if self.travel_visible():self.travel_connections.refresh()

    def travel_visible(self):
        return bool(self.travel_panel is not None and self.travel_panel.winfo_exists() and self.travel_panel.winfo_manager())
    def leave_travel(self):
        travel=self.app.travel_window
        if travel and travel.winfo_exists() and not travel.close():return False
        if self.travel_panel is not None:self.travel_panel.pack_forget()
        return True
    def restore_travel_connections(self):
        if self.travel_visible():
            self.travel_connections.pack(fill='both',expand=True);self.travel_connections.refresh();self.travel_connections.link_tree.focus_set()
    def show_connections(self):
        a=self.app
        if self.active!=WORLD and not self.select(WORLD):return None
        if self.travel_visible():
            travel=a.travel_window
            if travel and travel.winfo_exists() and not travel.close():return None
            self.restore_travel_connections();return self.travel_connections
        if a.locations.busy():a.status.set('Finish the active world gesture before opening Travel.');return None
        if a.locations.visible_original() and a.locations.original_editor and not a.locations.original_editor.confirm_leave():return None
        if a.focus_view.active:a.focus_view.exit()
        a.end_stroke();a.finish_edit();a.camera_keys.stop()
        if self.pan.winfo_ismapped():self.sashes=[self.pan.sashpos(i) for i in range(2)]
        a.locations.hide()
        if self.travel_panel is None:
            from ftt.projects.project_explorer import TravelConnections
            self.travel_panel=ttk.Frame(a,padding=(8,4));self.travel_connections=TravelConnections(a,self.travel_panel)
        self.travel_panel.pack(fill='both',expand=True);self.restore_travel_connections();a.shell.fullscreen_button.state(['disabled'])
        return self.travel_connections
    def show_travel(self,source=None,parent=None):
        if not self.show_connections():return None
        from ftt.travel.door_network_ui import DoorNetwork
        self.travel_connections.pack_forget()
        try:
            self.app.travel_window=DoorNetwork(self.app,source,parent);self.app.travel_window.pack(fill='both',expand=True);return self.app.travel_window
        except Exception:
            self.restore_travel_connections();raise
    def explorer(self,tab):
        if tab=='Connections':return self.show_connections()
        if not self.select(HOME):return None
        panel=self.home_explorer
        if panel is not None and panel.winfo_exists():panel.refresh();panel.select_tab(tab);return panel
        return None

    def paths(self):
        from ftt.records.record_index_service import default_paths
        a=self.app;root=Path(a.game_master.path).parent
        studio=getattr(a,'record_window',None)
        paths=(studio.pending_paths or studio.paths) if studio is not None and studio.winfo_exists() and studio.root==root else None
        return root,paths or default_paths(root,a.preferences_path)

    def browse_characters(self):
        a=self.app
        if self.browser is not None and self.browser.winfo_exists():self.browser.lift();return self.browser
        if self.request is not None:return
        if not a.master_loading and not a.game_master:
            a.load_master()
            if not a.master_loading:return
        self.request=('waiting',None);self.status.set('Preparing character browser…');self.advance_browser()

    def advance_browser(self):
        self.timer=None;a=self.app
        if self.request is None:return
        try:
            if a.master_loading:self.timer=a.after(100,self.advance_browser);return
            if not a.game_master:raise ValueError('Game data is not available. Select Data folder and try again.')
            if self.request[0] in ('waiting','saved_wait'):
                key=self.request[1] if self.request[0]=='saved_wait' else None
                root,paths=self.paths();future=track_future(a,'Indexing character records…',a.record_index_service.request(paths));self.request=('index',(root,future,a.game_master,key))
            root,future,master,key=self.request[1]
            if not future.done():self.status.set('Indexing character records — browser opens automatically.');self.timer=a.after(100,self.advance_browser);return
            if master is not a.game_master:raise ValueError('Game data changed. Open the character browser again.')
            from ftt.characters.character_browser import CharacterBrowser
            context=SimpleNamespace(app=a,root=root,index=future.result(),busy=False,err=a.error)
            self.request=None;self.status.set('')
            if key is not None:
                if key.startswith('shared:'):
                    from ftt.characters.shared_bodies import reference
                    sex=key.split(':')[1];row=reference(context.index,root,sex,a.world.shared_bodies.get(sex))
                    if not a.close_direct_character():return
                    from ftt.characters.character_workshop_ui import CharacterWorkshop
                    a.direct_character_window=CharacterWorkshop(context,row,parent=a,shared_body=sex);a.direct_character_window.lift()
                else:
                    from ftt.projects.project_npc_characters import is_project,row_for
                    if is_project(key):win=self.open_character(context,row_for(context.index,a.world,key),project_npc=key)
                    else:
                        owner,id=key.rsplit(':',1);row=context.index.winners.get((owner,int(id,16)));saved=a.world.project_characters.get(key)
                        if not saved or not row or row.typ!='NPC_' or row.source!=saved['source']:raise ValueError('Saved NPC source is unavailable or changed. Reload its original sources in Game Assets.')
                        win=self.open_character(context,row)
                    if win:win.lift();win.focus_set()
            else:self.browser=CharacterBrowser(context,parent=a,open_character=self.open_character);self.browser.lift()
        except Exception as exc:self.request=None;self.status.set(str(exc));a.error(exc)

    def open_character(self,context,row,project_npc=None):
        a=self.app
        if a.master_loading or not a.game_master or Path(a.game_master.path).parent!=context.root:
            a.error('Game data changed. Reopen the character browser.');return None
        if project_npc is None and row.owner=='falloutnv.esm':
            from original_npcs import override
            from narrative import state
            from ftt.projects.project_npc_characters import key,row_for
            existing=next((key(k) for k,d in state(a.world)['npcs'].items() if override(d) and d['base']==row.object_id),None)
            if existing is not None:
                project_npc=existing;row=row_for(context.index,a.world,existing)
        key=project_npc or f'{row.owner}:{row.object_id:06X}'
        current=a.direct_character_window
        if current is not None and current.winfo_exists() and not current.shared_body and current.project_key==key:
            current.lift();current.focus_set();return current
        if not a.close_direct_character():return None
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        win=CharacterWorkshop(context,row,parent=a,project_npc=project_npc);a.direct_character_window=win;return win

    def export_characters(self):
        a=self.app
        if not a.require_master():return
        if not a.world.project_characters and not a.world.shared_bodies:a.error('Save a character appearance or shared body to the project first.');return
        p=filedialog.asksaveasfilename(parent=a,title='Export saved characters only (no worldspace)',initialfile='NVFMT_Characters.zip',defaultextension='.zip',filetypes=[('Mod ZIP','*.zip')])
        if not p:return
        try:
            from ftt.characters.character_package import export_characters
            _,paths=self.paths()
            with processing(a,'Exporting saved character appearances…'):result=export_characters(a.world,paths,p)
            a.status.set(f'Character-only mod exported: {result["characters"]} NPC(s), {result["assets"]} resources. No world records.')
            messagebox.showinfo('Character-only mod exported','Install the ZIP with the NVForever launcher or a compatible mod manager. No exterior or interior locations are included. Only saved character and shared-body changes are exported.',parent=a)
        except Exception as exc:a.error(exc)

    def cancel_browser(self):
        if self.timer is not None:self.app.after_cancel(self.timer);self.timer=None
        self.request=None
        if self.browser is not None and self.browser.winfo_exists():self.browser.destroy()
        self.browser=None

    def destroyed(self,event):
        if event.widget is self.panel:self.cancel_browser()
