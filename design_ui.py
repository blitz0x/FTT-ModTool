"""Shared public-facing interface tokens, navigation and action registry.

No game/project data is written here. All actions delegate to existing editors.
"""
from branding import PRODUCT_NAME
from window_policy import EditorWindow
import tkinter as tk
from tkinter import ttk, font
from dataclasses import dataclass
from ui_icons import icon, heading_icon

BG='#171b22'; PANEL='#222831'; FG='#e3e8ef'; MUTED='#a4b2c0'; ACC='#79b7d6'
BORDER='#424c59'; SELECT='#385b74'; HOVER='#364858'; SUCCESS='#93c7a5'; WARNING='#e5c18a'
FONT='Segoe UI'


def configure_theme(root):
    s=ttk.Style(root); s.theme_use('clam')
    s.configure('.', background=PANEL,foreground=FG,fieldbackground=BG,troughcolor=BG,bordercolor=BORDER,lightcolor=PANEL,darkcolor=PANEL,font=(FONT,10))
    s.configure('TFrame',background=BG);s.configure('TLabel',background=BG)
    s.layout('Tool.TRadiobutton',[('Button.border',{'sticky':'nswe','children':[('Button.padding',{'sticky':'nswe','children':[('Radiobutton.label',{'sticky':'nswe'})]})]})]);s.configure('Tool.TRadiobutton',padding=(3,5),indicatorcolor=PANEL);s.map('Tool.TRadiobutton',background=[('disabled',PANEL),('selected',SELECT),('active',HOVER)])
    s.layout('Large.Tool.TRadiobutton',s.layout('Tool.TRadiobutton'));s.configure('Large.Tool.TRadiobutton',padding=(3,3),font=(FONT,9));s.map('Large.Tool.TRadiobutton',background=[('disabled',PANEL),('selected',SELECT),('active',HOVER)],bordercolor=[('selected',ACC),('focus',ACC),('!selected',BORDER)])
    s.configure('TButton',padding=(9,5));s.map('TButton',background=[('active',HOVER),('disabled','#242930')],foreground=[('disabled','#78818a')])
    s.configure('Compact.TButton',padding=(5,3))
    # Visible keyboard focus without changing control geometry or color semantics.
    for control in ('TButton','Accent.TButton','TEntry','TCombobox','TSpinbox'):
        s.map(control,bordercolor=[('disabled',BORDER),('focus',ACC),('!focus',BORDER)])
    s.map('TCombobox',fieldbackground=[('readonly',BG)],foreground=[('readonly',FG)],selectbackground=[('readonly',BG)],selectforeground=[('readonly',FG)])
    s.configure('TNotebook',background=BG,borderwidth=0);s.configure('TNotebook.Tab',background=PANEL,foreground=FG,padding=(10,5))
    s.configure('World.TNotebook.Tab',padding=(5,4),font=(FONT,9))
    s.map('TNotebook.Tab',background=[('selected',SELECT),('active',HOVER)],foreground=[('selected',FG),('active',FG)])
    s.configure('TScrollbar',background='#303b46',troughcolor=BG,arrowcolor=FG,lightcolor='#303b46',darkcolor='#303b46',bordercolor=BORDER);s.map('TScrollbar',background=[('active',HOVER)],arrowcolor=[('disabled',MUTED)])
    for style in ('TCheckbutton','TRadiobutton'):
        s.configure(style,background=BG,foreground=FG);s.map(style,background=[('disabled',BG),('active',PANEL)],foreground=[('disabled',MUTED)],indicatorcolor=[('disabled',PANEL),('selected',SELECT),('!selected',PANEL)])
    s.configure('Treeview.Heading',font=(FONT,10),background=PANEL,foreground=FG);s.map('Treeview.Heading',background=[('active',HOVER)]);s.configure('Treeview',background=BG,fieldbackground=BG,foreground=FG,rowheight=max(24,font.Font(root=root,family=FONT,size=10).metrics('linespace')+4));s.map('Treeview',background=[('selected','#3b596f')])
    s.configure('Title.TLabel',font=(FONT,15,'bold'),foreground=FG)
    s.configure('ProjectFlow.TLabel',font=(FONT,18,'bold'),foreground=FG,background=BG)
    s.configure('Section.TLabel',font=(FONT,11,'bold'),foreground=ACC)
    s.configure('Hint.TLabel',foreground=MUTED)
    s.configure('Accent.TButton',background='#385b74',foreground=FG,padding=(10,5))
    s.map('Accent.TButton',background=[('disabled','#242930'),('active','#48728e')],foreground=[('disabled','#78818a')])
    s.configure('Workspace.TButton',padding=(5,6));s.configure('Current.Workspace.TButton',background=SELECT,padding=(5,6))
    s.map('Current.Workspace.TButton',background=[('active',HOVER)])
    root.option_add('*TCombobox*Listbox.background',BG);root.option_add('*TCombobox*Listbox.foreground',FG)
    # Standard native widgets also occur in older dialogs. Keep their colors
    # coherent, and prevent wheel events from changing form values.
    for cls in ('TCombobox','TSpinbox','Spinbox','Scale','TScale'):
        for seq in ('<MouseWheel>','<Button-4>','<Button-5>'):
            root.bind_class(cls,seq,lambda e:'break')
    for cls in ('Menu','Listbox','Entry','Text','Spinbox'):
        for key,value in [('background',BG),('foreground',FG),('selectBackground',SELECT),('selectForeground',FG)]:
            root.option_add(f'*{cls}.{key}',value)
    for cls in ('Entry','Text','Spinbox'):root.option_add(f'*{cls}.insertBackground',FG)
    root.option_add('*Menu.activeBackground',HOVER);root.option_add('*Menu.activeForeground',FG)
    # All app-owned classic widgets inherit the same palette; explicit preview
    # swatches and rendering canvases keep their intentionally assigned colors.
    root.option_add('*background',BG);root.option_add('*foreground',FG)
    for cls in ('Toplevel','Frame','LabelFrame','Label','Message','Canvas','Checkbutton','Radiobutton','Scale','Button','Scrollbar'):
        root.option_add(f'*{cls}.background',BG)
    for cls in ('Label','LabelFrame','Message','Checkbutton','Radiobutton','Scale','Button'):
        root.option_add(f'*{cls}.foreground',FG)
        root.option_add(f'*{cls}.activeBackground',HOVER);root.option_add(f'*{cls}.activeForeground',FG)
    for cls in ('Checkbutton','Radiobutton'):root.option_add(f'*{cls}.selectColor',PANEL)
    for cls in ('Entry','Text','Listbox','Spinbox','Button','Canvas','Scale'):
        root.option_add(f'*{cls}.highlightBackground',BORDER);root.option_add(f'*{cls}.highlightColor',ACC)
    for cls in ('Entry','Spinbox'):
        root.option_add(f'*{cls}.disabledBackground',PANEL);root.option_add(f'*{cls}.disabledForeground',MUTED);root.option_add(f'*{cls}.readonlyBackground',PANEL)
    root.option_add('*TCombobox*Listbox.selectBackground',SELECT);root.option_add('*TCombobox*Listbox.selectForeground',FG)
    s.configure('TLabelframe',background=BG,bordercolor=BORDER,lightcolor=BORDER,darkcolor=BORDER)
    s.configure('TLabelframe.Label',background=BG,foreground=ACC,font=(FONT,10,'bold'))
    s.map('TEntry',fieldbackground=[('disabled',PANEL),('readonly',PANEL)],foreground=[('disabled',MUTED)])
    s.map('TSpinbox',fieldbackground=[('disabled',PANEL),('readonly',PANEL)],foreground=[('disabled',MUTED)])
    root.bind_all('<Map>',lambda e: decorate_widget(root,e.widget),add='+')
    return s


def decorate_widget(root,w):
    """Apply heading icons and known contextual help once, including late windows."""
    try:
        cls=w.winfo_class()
        if getattr(w,'_nvf_decorated',False):return
        w._nvf_decorated=True
        if isinstance(w,tk.Toplevel):
            from window_policy import dark_titlebar
            dark_titlebar(w)
        if cls=='TLabel' and (w.cget('style') in ('Title.TLabel','Section.TLabel','ProjectFlow.TLabel') or ('bold' in str(w.cget('font')).lower() and w.cget('text'))) and not w.cget('image'):
            text=w.cget('text')
            if not text and w.cget('textvariable'):text=w.getvar(w.cget('textvariable'))
            w.configure(image=icon(root,heading_icon(text)),compound='left',padding=(0,0,3,0))
        elif cls=='TLabelframe' and w.cget('text') and not w.cget('labelwidget'):
            text=w.cget('text'); label=ttk.Label(w,text=text,image=icon(root,heading_icon(text)),compound='left',style='Section.TLabel');w.configure(labelwidget=label)
        if cls in ('TButton','TCheckbutton','TRadiobutton','TMenubutton') and hasattr(root,'tooltips'):
            from tooltips import TIPS
            text=w.cget('text').strip(); tip=TIPS.get(text.rstrip('…')) or TIPS.get(text)
            if tip and not hasattr(w,'tooltip_text'):root.tooltips.attach(w,tip)
    except (tk.TclError,AttributeError,TypeError):pass


def section(parent,text,**kwargs):
    return ttk.Label(parent,text=text,style='Section.TLabel',**kwargs)


def workspace_heading(parent,title,description):
    ttk.Label(parent,text=title,style='Title.TLabel').pack(anchor='w')
    ttk.Label(parent,text=description,style='Hint.TLabel',wraplength=760).pack(anchor='w',pady=(2,6))


@dataclass(frozen=True)
class Action:
    title: str
    detail: str
    callback: object
    group: str
    shortcut: str=''

    def matches(self, query):
        text=f'{self.title} {self.detail} {self.group} {self.shortcut}'.casefold()
        return all(word in text for word in query.casefold().split())


class PublicShell:
    def __init__(self,app):
        self.app=app; self.palette=None
        from community_license_ui import show_license
        self.actions=[
            Action('New project','Create a new shared project for characters, assets or locations.',app.new,'File'),
            Action('Open project','Open an existing FTT project.',app.open_project,'File'),
            Action('Project library','Organize saved mods and copy content between projects.',lambda:__import__('ftt.projects.saved_projects_ui', fromlist=["*"]).open_library(app),'File'),
            Action('Save project','Save the current project to a named file.',app.save,'File'),
            Action('Save named checkpoint…','Save a verified project backup without replacing the active project.',lambda:__import__('checkpoint_ui').create_checkpoint(app),'File'),
            Action('Recover saved session…','Recover the saved session into a verified new project file.',lambda:__import__('checkpoint_ui').create_checkpoint(app,recovery=True),'File'),
            Action('Compact project storage…','Reclaim disk space occupied by obsolete binary assets.',app.compact_project_storage,'File'),
            Action('Compress project copy…','Create a verified compressed copy of the saved project.',lambda:__import__('storage_stats_ui').compress_copy(app),'File'),
            Action('Share project…','Create a full project ZIP with embedded assets and diagnostic logs for sharing.',lambda:__import__('storage_stats_ui').share_project(app),'File'),
            Action('Game Data folder','Configure game data, native launcher, game executable and diagnostics.',lambda:__import__('game_setup_ui').open_setup(app),'File'),
            Action('Game & NVForever setup','Configure all game and NVForever paths.',lambda:__import__('game_setup_ui').open_setup(app),'Settings'),
            Action('Export mod ZIP','Export the full world project and saved appearances as an installable archive.',app.do_export,'Build'),
            Action('Export loose plugin','Write an uncompressed ESM or ESP.',lambda:app.do_export(False),'Build'),
            Action('Playtest project','Publish and launch the full project through the native NVForever launcher.',app.playtest_dialog,'Build'),
            Action('MO2 compatibility…','Optional Mod Organizer 2 profile, deployment and launch.',app.mo2_dialog,'Settings'),
            Action('Home','Manage project contents and choose a task-focused workflow.',lambda:app.workflows.explorer(app.workflows.home_tab),'Workspace'),
            Action('Character workflow','Appearance, body, hair, painting and remastering.',lambda:app.select_workflow('Characters'),'Workspace'),
            Action('Browse characters','Open the NPC browser directly.',app.open_character_browser,'Workspace'),
            Action('NPCs & Quests','Create NPCs, quests and dialogue.',lambda:app.select_workflow('NPCs & Quests'),'Workspace'),
            Action('Asset workflow','Game assets and plugin records.',lambda:app.select_workflow('Assets & records'),'Workspace'),
            Action('Sound Studio','Record and manage voice lines for the current project.',lambda:__import__('ftt.narrative.sound_studio', fromlist=["*"]).open_studio(app),'Workspace'),
            Action('Gameplay Studio','Author project scripts, explore functions and gameplay systems.',lambda:__import__('ftt.gameplay.gameplay_studio', fromlist=["*"]).open_studio(app),'Workspace'),
            Action('PBR Material Library','Create, preview and share personal materials independently of the current project.',lambda:__import__('pbr_materials_ui').open_studio(app),'Workspace'),
            Action('Export character-only ZIP','Export saved character and shared body changes without a worldspace.',lambda:app.workflows.export_characters(),'Build'),
            Action('World Builder','Open the project location workspace for interiors and exteriors.',self.world,'Workspace'),
            Action('Interiors','Build indoor cells and link entrances.',app.open_interiors,'Workspace'),
            Action('Travel & connections','Connect project doors, manage optional game entrances and explore the location map.',lambda:app.workflows.show_connections(),'Workspace'),
            Action('Game Assets','Browse game assets, duplicate and retexture objects, and export changes.',app.open_records,'Workspace'),
            Action('Skybox Studio','Design skies, clouds, stars and weather.',app.open_sky,'Workspace'),
            Action('Navigation meshes','Generate and edit walkable surfaces for NPCs.',app.open_navigation,'Workspace'),
            Action('Visual asset gallery','Browse rendered game assets.',app.open_gallery,'View'),
            Action('Fit world','Frame the entire world in the viewport.',lambda:self.world_action(app.fit_view),'View'),
            Action('Focus arrival','Center on the player arrival marker.',lambda:self.world_action(app.focus_arrival),'View'),
            Action('Focus object','Center on selected objects.',lambda:self.world_action(app.focus_object),'View'),
            Action('Full screen location','Toggle full screen for the active location.',app.toggle_focus_view,'View','F11'),
            Action('Game Preview','Walk through the world in a first-person perspective; optionally edit objects.',app.open_game_preview,'View'),
            Action('License & attribution','Read the FTT ModTool Community License and third-party notices.',lambda:show_license(app),'Help'),
            Action('Published PBR diagnostics','Inspect or validate the last isolated PBR build.',lambda:__import__('nvforever_playtest_ui').open_diagnostics(app),'Help'),
            Action('NVForever console','Inspect the locally compiled NVForever CLI and its diagnostics.',lambda:__import__('nvforever_console').open_console(app),'Help'),
            Action('Graphics info','Inspect GPU, rendering performance and fallback diagnostics.',app.graphics_details,'Help'),
            Action('Create debug dump…','Capture project settings and diagnostic logs for sharing.',app.create_debug_dump,'Help'),
            Action('Developer Diagnostics','Run regression checks and performance benchmarks; view and export saved results.',lambda:__import__('developer_diagnostics_ui').open_window(app),'Help'),
            Action('Open diagnostics folder','Open the current session logs and crash diagnostics.',app.open_diagnostics,'Help'),
            Action('Graphics settings','Choose application-wide rendering and native presentation.',app.graphics_settings,'Settings'),
            Action('Movement settings','Choose Classic or GECK controls and independent interior/exterior keyboard camera speeds.',app.controls_settings,'Settings'),
            Action('Keyboard and mouse help','Show controls for the selected preset.',app.geck_help,'Help'),
            Action('Shared editing shortcuts','Show the universal tool hotkeys used in all scene editors.',app.shortcut_reference,'Help','F1'),
            Action('Project problems','Check the entire project and open issues in their editors.',lambda:__import__('ftt.projects.project_readiness_ui', fromlist=["*"]).open_window(app),'Build'),
            Action('Project navigator','Browse and favorite project content and open related items from any workspace.',lambda:__import__('ftt.projects.project_navigator', fromlist=["*"]).open_window(app),'View','Ctrl+Shift+K'),
            Action('Find a command','Search project contents and commands by name or purpose.',self.open_palette,'Help','Ctrl+K'),
        ]
        self.by_title={a.title:a for a in self.actions}

    def world(self):
        if self.app.select_workflow('World Builder'):
            self.app.deiconify(); self.app.lift(); (self.app.locations.original_editor.scene.canvas if self.app.locations.visible_original() and self.app.locations.original_editor else self.app.interior_window.canvas if self.app.locations.visible_interior() else self.app.canvas).focus_set();return True
        return False

    def world_action(self,callback):
        if self.world():
            a=self.app
            if a.locations.empty_active():a.status.set('Create or open a location first.');return
            if a.locations.visible_original():
                v=a.locations.original_editor
                if callback==a.fit_view:return v.scene.fit()
                if callback==a.focus_object:return v.scene.focus()
                if callback==a.focus_arrival:a.status.set('Original locations do not have a project arrival marker.');return
            if a.locations.visible_interior():
                d=a.interior_window
                if callback==a.fit_view:return d.fit()
                if callback==a.focus_object:return d.focus_object()
                if callback==a.focus_arrival:
                    c=d.cell()
                    if c:d.camera.x,d.camera.y,d.camera.z=c['spawn'][:3];d.schedule()
                    return
            return callback()

    def menu(self):
        app=self.app; bar=tk.Menu(app,tearoff=False)
        from preferences import read_settings
        self.remember_workflow=tk.BooleanVar(app,value=bool(read_settings(app.preferences_path).get('remember_workflow',True)))
        for title,groups in [('File',('File',)),('Workspaces',('Workspace',)),('View',('View',)),('Build & Publish',('Build',)),('Settings',('Settings',)),('Help',('Help',))]:
            m=tk.Menu(bar,tearoff=False)
            for a in self.actions:
                if a.group in groups:m.add_command(label=a.title,command=a.callback,accelerator=a.shortcut)
            if title=='Settings':
                m.add_separator();m.add_checkbutton(label='Remember last workspace at startup',variable=self.remember_workflow,command=lambda:app.workflows.save_preference())
            bar.add_cascade(label=title,menu=m)
        app.configure(menu=bar);self.menubar=bar

    def build(self):
        a=self.app;self.menu()
        bar=ttk.Frame(a,padding=(10,7));bar.pack(fill='x');self.top_bar=bar
        self.top_left=left=ttk.Frame(bar);self.top_right=right=ttk.Frame(bar);self.top_wrapped=None
        ttk.Label(left,text=PRODUCT_NAME,style='Title.TLabel').pack(side='left',padx=(0,14))
        for text,action in [('New','New project'),('Open','Open project'),('Save','Save project')]:
            a.button(left,text,self.by_title[action].callback).pack(side='left',padx=2)
        a.master_buttons=[]
        for text,action in [('Game setup','Game Data folder'),('Export mod ZIP','Export mod ZIP')]:
            b=a.button(left,text,self.by_title[action].callback);b.pack(side='left',padx=2);a.master_buttons.append(b)
        self.publish_button=a.button(right,'Publish & playtest…',a.playtest_dialog,style='Accent.TButton');self.publish_button.pack(side='right',padx=(4,0))
        self.game_data_button=a.master_buttons[0]
        self.world_export=a.master_buttons[-1];self.world_export.configure(text='Project ZIP')
        self.character_export=a.button(right,'Export characters ZIP',lambda:a.workflows.export_characters(),style='Accent.TButton')
        self.fullscreen_button=a.button(right,'F11',a.toggle_focus_view,width=0);self.fullscreen_button.pack(side='right',padx=4);a.tooltips.attach(self.fullscreen_button,'Full screen active location (F11)')
        self.nav=ttk.Frame(a,padding=(10,0,10,6));self.nav.pack(fill='x');self.workspace_buttons={};self.nav_workspaces=ttk.Frame(self.nav);self.nav_utilities=ttk.Frame(self.nav);self.nav_wrapped=None
        for text,key in [('Home','Home'),('Characters','Character workflow'),('NPCs & Quests','NPCs & Quests'),('Assets & records','Asset workflow'),('World Builder','World Builder'),('PBR Studio','PBR Material Library'),('Gameplay','Gameplay Studio'),('Sound Studio','Sound Studio')]:
            action=self.by_title[key];b=a.button(self.nav_workspaces,text,action.callback,image=icon(a,heading_icon(text)),compound='left',width=0,style='Current.Workspace.TButton' if key=='World Builder' else 'Workspace.TButton');b.pack(side='left',padx=(0,2));a.tooltips.attach(b,action.detail);self.workspace_buttons[key]=b
        self.find_button=a.button(self.nav_utilities,'Find (Ctrl+K)',self.open_palette,width=0);self.find_button.pack(side='right',padx=2)
        self.navigator_button=a.button(self.nav_utilities,'Project',self.by_title['Project navigator'].callback,width=0);self.navigator_button.pack(side='right',padx=2);a.tooltips.attach(self.navigator_button,'Project navigator: favorites, recent items, and related content (Ctrl+Shift+K).')
        self.problems_button=a.button(right,'Problems',self.by_title['Project problems'].callback);self.problems_button.pack(side='right',padx=4);a.tooltips.attach(self.problems_button,'Check the full project for issues and open the relevant editor.')
        left.pack(side='top',fill='x');right.pack(side='top',fill='x');self.top_wrapped=True
        bar.bind('<Configure>',self.layout_top,add='+');left.bind('<Configure>',self.layout_top,add='+');right.bind('<Configure>',self.layout_top,add='+')
        more_menu=tk.Menu(self.nav_utilities,tearoff=False)
        for key in ('Interiors','Travel & connections','Game Assets','Skybox Studio','Navigation meshes','Game Preview','Visual asset gallery'):
            more_menu.add_command(label=key,command=self.by_title[key].callback)
        ttk.Menubutton(self.nav_utilities,text='All tools ▾',menu=more_menu).pack(side='left',padx=3)
        ttk.Label(self.nav_utilities,textvariable=a.master_status,style='Hint.TLabel').pack(side='right',padx=4)
        self.nav_workspaces.pack(side='top',fill='x');self.nav_utilities.pack(side='top',fill='x');self.nav_wrapped=True;self.nav.bind('<Configure>',self.layout_nav,add='+')
        self.separator=ttk.Separator(a);self.separator.pack(fill='x',padx=10,pady=(0,4))
        a.bind('<Control-k>',self.shortcut,add='+')
        a.bind('<Control-Shift-K>',self.navigator_shortcut,add='+')

    def layout_top(self,event=None):
        # Two independent groups prevent pack from starving the final controls.
        # Re-evaluate on width, font and workflow changes; preserve widget identity.
        bar=self.top_bar
        if not bar.winfo_ismapped():return
        wrap=bar.winfo_width()<self.top_left.winfo_reqwidth()+self.top_right.winfo_reqwidth()+20
        if wrap==self.top_wrapped:return
        self.top_wrapped=wrap;self.top_left.pack_forget();self.top_right.pack_forget()
        self.top_left.pack(side='top' if wrap else 'left',fill='x' if wrap else 'none')
        self.top_right.pack(side='top' if wrap else 'right',fill='x' if wrap else 'none',pady=(3,0) if wrap else 0)

    def layout_nav(self,event):
        # Keep all workspace and utility buttons visible at the minimum window size.
        if event.widget is not self.nav:return
        wrap=event.width < self.nav_workspaces.winfo_reqwidth()+self.nav_utilities.winfo_reqwidth()+24
        if wrap==self.nav_wrapped:return
        self.nav_wrapped=wrap;self.nav_workspaces.pack_forget();self.nav_utilities.pack_forget()
        self.nav_workspaces.pack(side='top' if wrap else 'left',fill='x' if wrap else 'none')
        self.nav_utilities.pack(side='top' if wrap else 'right',fill='x' if wrap else 'none',pady=(3,0) if wrap else 0)

    def update_workflow(self,name):
        active={'NPCs & Quests':'NPCs & Quests','Home':'Home','Characters':'Character workflow','Assets & records':'Asset workflow','World Builder':'World Builder'}[name]
        for key,b in self.workspace_buttons.items():b.configure(style='Current.Workspace.TButton' if key==active else 'Workspace.TButton')
        self.character_export.pack_forget()
        # Home already exposes game setup in its setup panel. Keep the toolbar
        # shortcut in the other workspaces and the File menu everywhere.
        if name=='Home':self.game_data_button.pack_forget()
        elif not self.game_data_button.winfo_manager():
            self.game_data_button.pack(side='left',padx=2,**({'before':self.world_export} if self.world_export.winfo_manager() else {}))
        if name=='World Builder':
            self.world_export.pack(side='left',padx=2);self.publish_button.pack(side='right',padx=(4,0));self.fullscreen_button.pack(side='right',padx=4)
        else:
            for widget in (self.world_export,self.fullscreen_button):widget.pack_forget()
            self.publish_button.pack(side='right',padx=(4,0))
            if name=='Characters':self.character_export.pack(side='right',padx=4)
            elif name=='NPCs & Quests':self.world_export.pack(side='left',padx=2)
        self.fullscreen_button.state(['!disabled'] if name=='World Builder' and not self.app.locations.empty_active() else ['disabled'])
        self.layout_top()

    def shortcut(self,event):
        # Root bindings also receive events from child widgets, but not other studios.
        if event.widget.winfo_toplevel() is self.app:
            self.open_palette();return 'break'

    def navigator_shortcut(self,event):
        if event.widget.winfo_toplevel() is self.app:
            self.by_title['Project navigator'].callback();return 'break'

    def open_palette(self):
        if self.palette and self.palette.winfo_exists():
            from workspace_navigation import targets
            self.palette.project_targets=targets(self.app);self.palette.refresh();self.palette.lift();self.palette.entry.focus_set();return self.palette
        self.palette=CommandPalette(self);return self.palette


class CommandPalette(EditorWindow):
    def __init__(self,shell):
        super().__init__(shell.app);self.shell=shell;self.title('Find anything');self.geometry('720x490');self.minsize(430,300);self.configure(bg=BG)
        p=ttk.Frame(self,padding=14);p.pack(fill='both',expand=True)
        workspace_heading(p,'Find anything','Search project locations, actors, quests, assets, records and commands. Press Enter to open.')
        self.query=tk.StringVar();self.entry=ttk.Entry(p,textvariable=self.query);self.entry.pack(fill='x',pady=(2,8))
        f=ttk.Frame(p);f.pack(fill='both',expand=True)
        self.results=tk.Listbox(f,bg=BG,fg=FG,selectbackground=SELECT,selectforeground=FG,exportselection=False,activestyle='none',highlightthickness=1,highlightbackground=BORDER,font=(FONT,10))
        scroll=ttk.Scrollbar(f,command=self.results.yview);scroll.pack(side='right',fill='y');self.results.configure(yscrollcommand=scroll.set);self.results.pack(fill='both',expand=True)
        self.detail=tk.StringVar();ttk.Label(p,textvariable=self.detail,style='Hint.TLabel',wraplength=570).pack(fill='x',pady=8)
        self.run=ttk.Button(p,text='Open selected',style='Accent.TButton',command=self.activate);self.run.pack(anchor='e')
        self.scope=tk.StringVar(self,value='All');scope=ttk.Combobox(p,textvariable=self.scope,values=('All','Project content','Commands'),state='readonly');scope.pack(fill='x',before=f,pady=(0,6));self.scope.trace_add('write',self.refresh)
        from workspace_navigation import targets
        self.project_targets=targets(shell.app)
        self.query.trace_add('write',self.refresh);self.results.bind('<<ListboxSelect>>',self.describe);self.results.bind('<Double-Button-1>',self.activate);self.bind('<Return>',self.activate);self.bind('<Escape>',lambda e:self.destroy());self.entry.bind('<Down>',lambda e:self.move(1));self.entry.bind('<Up>',lambda e:self.move(-1));self.refresh();self.entry.focus_set()
        from window_policy import center_dialog
        center_dialog(self,shell.app)

    def refresh(self,*_):
        from workspace_navigation import open_target,targets
        q=self.query.get();scope=self.scope.get();app=self.shell.app
        def open_current(route):
            if not any(t.route==route for t in targets(app)):
                app.status.set('That item no longer exists in this project. Search again.');return
            result=open_target(app,route)
            if result is not False:
                from ftt.projects.project_navigator import history
                history(app).visit(route)
            return result
        project=[Action(t.title,t.detail or t.kind,lambda route=t.route:open_current(route),t.kind) for t in self.project_targets if t.matches(q)] if scope!='Commands' else []
        commands=[a for a in self.shell.actions if a.title!='Find a command' and a.matches(q)] if scope!='Project content' else []
        self.matches=project+commands;self.results.delete(0,'end')
        for a in self.matches:self.results.insert('end',f'{a.title}  —  {a.group}')
        if self.matches:self.results.selection_set(0)
        self.describe()

    def describe(self,*_):
        sel=self.results.curselection();self.detail.set(self.matches[sel[0]].detail if sel else 'No matching project items or commands. Try another search.')
        self.run.state(['!disabled'] if sel else ['disabled'])

    def move(self,delta):
        if self.matches:
            sel=self.results.curselection();i=max(0,min(len(self.matches)-1,(sel[0] if sel else 0)+delta));self.results.selection_clear(0,'end');self.results.selection_set(i);self.results.see(i);self.describe()
        return 'break'

    def activate(self,event=None):
        sel=self.results.curselection()
        if sel:
            action=self.matches[sel[0]];self.destroy();action.callback()
        return 'break'

class ScrollPanel(ttk.Frame):
    """Vertically scrollable inspector; action bars belong outside this panel."""
    def __init__(self,parent,*,width=300,padding=0):
        super().__init__(parent)
        self.canvas=tk.Canvas(self,bg=BG,width=width,height=1,highlightthickness=0)
        self.scroll=ttk.Scrollbar(self,orient='vertical',command=self.canvas.yview)
        self.scroll.pack(side='right',fill='y');self.canvas.pack(side='left',fill='both',expand=True)
        self.canvas.configure(yscrollcommand=self.scroll.set)
        self.content=ttk.Frame(self.canvas,padding=padding)
        self.item=self.canvas.create_window(0,0,anchor='nw',window=self.content)
        self.canvas.bind('<Configure>',self.layout)
        self.content.bind('<Configure>',self.layout)
        self.tag='ScrollPanel'+str(self);self.layout_job=None
        for seq in ('<MouseWheel>','<Button-4>','<Button-5>'):
            self.bind_class(self.tag,seq,self.wheel)
        # Only explicit keyboard traversal may reveal a focused control. A
        # FocusIn event can occur during mouse press, window activation or
        # programmatic focus, and must never move a click target.
        self.focus_window=self.winfo_toplevel();self.focus_job=None
        self.focus_bindings={seq:self.focus_window.bind(seq,self.keyboard_traversal,add='+')
                             for seq in ('<<NextWindow>>','<<PrevWindow>>')}
        self.bind('<Destroy>',self.cleanup,add='+')
    def layout(self,event=None):
        w=max(1,self.canvas.winfo_width());h=max(self.canvas.winfo_height(),self.content.winfo_reqheight())
        self.canvas.itemconfigure(self.item,width=w,height=h)
        self.canvas.configure(scrollregion=(0,0,w,h))
    def request_layout(self):
        if self.layout_job is None:self.layout_job=self.after_idle(self.flush_layout)
    def flush_layout(self):
        self.layout_job=None;self.layout()
    def bind_children(self):
        def visit(w):
            # Keep interactive preview canvases' own zoom/orbit bindings.
            tags=w.bindtags()
            if self.tag not in tags:w.bindtags((tags[0],self.tag,*tags[1:]))
            for child in w.winfo_children():visit(child)
        visit(self.canvas);self.request_layout()
    def owns_scroll(self,widget):
        # Nested inspectors handle their own events, even after an outer panel
        # rebinds its descendants.
        while widget is not None:
            if isinstance(widget,ScrollPanel):return widget is self
            widget=getattr(widget,'master',None)
        return False
    def keyboard_traversal(self,e):
        if self.focus_job is not None:self.after_cancel(self.focus_job)
        previous=self.focus_get()
        self.focus_job=self.after_idle(self.finish_keyboard_traversal,previous)
    def finish_keyboard_traversal(self,previous):
        self.focus_job=None
        w=self.focus_get()
        if w is not None and w is not previous:self.reveal_focus(w)
    def reveal_focus(self,w):
        if not self.owns_scroll(w) or w in (self,self.canvas,self.content) or not w.winfo_viewable():return
        total=max(self.canvas.winfo_height(),self.content.winfo_reqheight())
        visible=self.canvas.winfo_height()
        if total<=visible:return
        start=w.winfo_rooty()-self.content.winfo_rooty();end=start+w.winfo_height()
        offset=self.canvas.canvasy(0)
        if start<offset:self.canvas.yview_moveto(max(0,start-4)/total)
        elif end>offset+visible:self.canvas.yview_moveto(min(total-visible,end-visible+4)/total)
    def wheel(self,e):
        w=e.widget
        if not self.owns_scroll(w):return
        # Lists and text retain native scrolling; custom preview widgets can
        # consume wheel input in their own widget binding before this tag.
        if w.winfo_class() in ('Listbox','Treeview','Text','TScrollbar','Scrollbar'):return
        delta=getattr(e,'delta',0);num=getattr(e,'num',0)
        if not delta and num not in (4,5):return
        self.canvas.yview_scroll(-1 if num==4 or delta>0 else 1,'units');return 'break'
    def cleanup(self,e):
        if e.widget is self:
            if self.layout_job is not None:self.after_cancel(self.layout_job);self.layout_job=None
            if self.focus_job is not None:self.after_cancel(self.focus_job);self.focus_job=None
            for seq,ident in self.focus_bindings.items():
                try:self.focus_window.unbind(seq,ident)
                except tk.TclError:pass
            for seq in ('<MouseWheel>','<Button-4>','<Button-5>'):self.unbind_class(self.tag,seq)
