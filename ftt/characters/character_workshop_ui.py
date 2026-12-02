"""Character appearance resource browser, body/face preview and isolated variants."""
from window_policy import EditorWindow, hold_owner
from hitch_monitor import timed
from processing import processing, busy, track_future
from mesh_view import PREVIEW_BACKGROUNDS
from preview_lighting import PRESETS,DIRECTIONS,BRIGHTNESSES,DEFAULT,validated
from preferences import read_settings, update_settings
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog
from dark_dialogs import messagebox
from pathlib import Path
from ftt.characters.character_workshop import Character
from sculpt import active as sculpt_active
from ftt.characters.outfit_correction import corrections as outfit_corrections
from ftt.materials.texture_import import import_texture,dimensions
from ftt.materials.texture_export_ui import ExportMenu
from picker_visual import image_bytes
from mesh_view import Preview
from meshes import MeshLibrary
from ftt.characters.character_preview import load_pieces, load_comparison, combine, outfits, preview_outfits, CHARACTER_FRONT_YAW
from ftt.characters.hair_studio import changed as hair_changed
from ftt.characters.native_facegen import changed as native_changed
from dataclasses import replace as copy_camera
from ftt.characters.character_camera import mesh_front, offset_value


def pan_character_camera(camera, dx, dy):
    """Move in the view plane, including vertical translation at front view."""
    c,s,sp,cp=camera.axes();k=max(1e-9,camera.scale)
    r=-dx/k;u=dy/k
    camera.x+=r*c-u*sp*s;camera.y+=r*s+u*sp*c;camera.z+=u*cp/camera.exaggeration


def resource_scope(character,r):
    if r.editable:return "NPC only"
    if character.private_allowed(r) or character.body_mesh_allowed(r):return "NPC variant"
    if character.shared_allowed(r):return "Shared texture"
    return "Read-only"


def resource_label(r):
    return r.label.replace(" (shared race)", "")


def resource_region(r):
    label=resource_label(r)
    if label.startswith(('Upper body','Left hand','Right hand','Body skin')):return 'Body'
    if label.startswith(('Head','Hair','Eyes','Left eye','Right eye','Ears','Mouth','Lower teeth','Upper teeth','Tongue')):return 'Face'
    return 'Other'

class CharacterModelView(Preview):
    """Always inspect diffuse textures, independent of world terrain display mode."""
    presentation_label="Character model"
    show_render_details=False
    def __init__(self,canvas,renderer=None):
        super().__init__(canvas,renderer);self.visible_only=True;self._redraw_job=None
        canvas.bind('<Map>',lambda e:self.draw(),add='+')
        canvas.bind('<Destroy>',self._dispose,add='+')
    def _dispose(self,event):
        if event.widget is not self.canvas:return
        if self._redraw_job is not None:
            try:self.canvas.after_cancel(self._redraw_job)
            except tk.TclError:pass
            self._redraw_job=None
        if self.renderer and hasattr(self.renderer,'forget_mesh'):self.renderer.forget_mesh(self.mesh)
        self.mesh=None;self.photo=None
    def set(self,mesh=None,message='Select an asset'):
        if mesh is not self.mesh and self.renderer and hasattr(self.renderer,'forget_mesh'):self.renderer.forget_mesh(self.mesh)
        super().set(mesh,message)
    def draw(self):
        # Collapse camera/resize/slider events to one render per idle turn.
        if self._redraw_job is None and self.canvas.winfo_exists():self._redraw_job=self.canvas.after_idle(self._draw_now)
    @timed("Character comparison redraw")
    def _draw_now(self):
        self._redraw_job=None
        if not self.canvas.winfo_exists() or not self.canvas.winfo_ismapped():return
        renderer=self.presentation.effective_renderer(self.renderer);self.renderer=renderer
        if renderer is None:super().draw()
        else:
            textured=renderer.textured
            try:renderer.textured=True;super().draw()
            finally:renderer.textured=textured
    def draw_model_overlays(self):
        if self.mesh:
            for vertex,color in getattr(self,'fit_points',[]):
                x,y,_=self.camera.project(*vertex)
                if 0<=x<=self.camera.width and 0<=y<=self.camera.height:
                    self.canvas.create_oval(x-3,y-3,x+3,y+3,fill=color,outline='')
        points=getattr(self,'region_points',[])
        for vertex,weight in getattr(self,'mask_points',[]):
            x,y,_=self.camera.project(*vertex);r=1+weight*2;self.canvas.create_oval(x-r,y-r,x+r,y+r,fill='#a47fe0',outline='')
        if points and self.mesh:
            for vertex,weight in points:
                x,y,_=self.camera.project(*vertex)
                if 0<=x<=self.camera.width and 0<=y<=self.camera.height:
                    radius=1+weight*2;self.canvas.create_oval(x-radius,y-radius,x+radius,y+radius,fill='#%02x%02x%02x'%(int(75+160*weight),int(115+65*weight),int(165-100*weight)),outline='')
            self.canvas.create_text(8,27,anchor='nw',text='Influence • x-ray points (brighter = stronger)',fill='#775019' if self.background_mode=='White' else '#e8c081')

class MenuAction:
    """Expose the existing enable/disable contract for a menu command."""
    def __init__(self,menu,label,command):
        self.menu=menu;menu.add_command(label=label,command=command,state='disabled');self.index=menu.index('end')
    def state(self,flags):
        self.menu.entryconfigure(self.index,state='disabled' if 'disabled' in flags else 'normal')
    def instate(self,flags):
        disabled=self.menu.entrycget(self.index,'state')=='disabled'
        return all(disabled if flag=='disabled' else not disabled if flag=='!disabled' else False for flag in flags)


class CharacterWorkshop(EditorWindow):
    def __init__(self,studio,row,parent=None,shared_body=None,project_npc=None):
        self.shared_body=shared_body
        character=Character(studio.index,row,MeshLibrary(studio.root),project_template=bool(project_npc))
        self.project_npc=project_npc
        if project_npc:
            from ftt.projects.project_npc_characters import configure
            configure(character,studio.app.world,studio.app.game_master,project_npc)
        character.facegen_preview=not bool(shared_body)
        character.facegen_color_preview=False
        character.facegen_basis_preview='Race + NIF'
        from ftt.projects.project_characters import key,restore
        self.project_key=key(character)
        pref_path=getattr(studio.app,'preferences_path',None)
        fits=read_settings(pref_path).get('character_hair_preview_fits',{}) if pref_path else {}
        stored=fits.get(self.project_key,{}) if isinstance(fits,dict) else {}
        orientations=read_settings(pref_path).get('character_camera_offsets',{}) if pref_path else {}
        self.front_offset=offset_value(orientations.get(self.project_key,0) if isinstance(orientations,dict) else 0)
        character.hair_preview_fits=dict(stored) if isinstance(stored,dict) else {}
        saved=getattr(studio.app.world,'project_characters',{}).get(self.project_key)
        if shared_body:
            from ftt.characters.shared_bodies import restore as restore_body,settings
            shared_saved=studio.app.world.shared_bodies.get(shared_body)
            if shared_saved:restore_body(character,shared_saved)
        else:
            if saved:restore(character,saved)
        from ftt.characters.character_save import state
        self.saved_state=state(character,shared_body);self.save_job=None;self.save_poll=None;self.save_cancelled=False;self.close_after_save=False
        super().__init__(parent if parent is not None else studio);self.studio=studio;self.character=character;self.title('Character Studio — '+(getattr(character,'project_name',None) or row.name or row.edid));self.geometry('1340x820');self.minsize(1100,700);self.configure(bg='#171b22');self.photos=[];self.future=None;self.poll=None;self.model_future=None;self.model_poll=None;self.pieces=[];self.original_pieces=[];self.model_notes=[];self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Destroy>',self.destroyed,add='+')
        f=ttk.Frame(self,padding=8);f.pack(fill='both',expand=True)
        self.fullscreen=False;self.previous_geometry=None;self.previous_state='normal';self.bind('<F11>',self.toggle_fullscreen);self.bind('<Escape>',self.exit_fullscreen)
        header=ttk.Frame(f);header.pack(fill='x');ttk.Label(header,text=getattr(character,'project_name',None) or row.name or row.edid,style='Section.TLabel').pack(side='left');self.fullscreen_btn=ttk.Button(header,text='Full screen (F11)',command=self.toggle_fullscreen);self.fullscreen_btn.pack(side='right');self.diagnostic_menu=ttk.Menubutton(header,text='Diagnostics');menu=tk.Menu(self.diagnostic_menu,tearoff=False,bg='#222832',fg='#dce4ed',activebackground='#385b74',activeforeground='#ffffff');menu.add_command(label='Inspect published outfit…',command=self.outfit_playtest);menu.add_command(label='Debug dump…',command=self.create_debug_dump);menu.add_command(label='Share neck repro…',command=self.share_neck_repro);menu.add_separator();menu.add_command(label='Preview details…',command=self.model_details);self.diagnostic_menu.configure(menu=menu);self.diagnostic_menu.pack(side='right',padx=4);race=character.race;self.header_meta=ttk.Label(f,text=f'{"Female" if character.female else "Male"} • {race.name or race.edid if race else "Unresolved race"} • {('Project NPC · '+project_npc.split(':')[1]) if project_npc else row.source+' · '+format(row.id,'08X')}');self.header_meta.pack(anchor='w')
        original_override=bool(project_npc and character.project_design.get('origin')=='override')
        self.header_hint=ttk.Label(f,text='Edit Face, Body or Textures & meshes. Save to project when ready.',style='Hint.TLabel',wraplength=950);self.header_hint.pack(anchor='w',pady=(2,4));self.header_context='Changes apply to existing game references.' if original_override else 'This NPC is independent of its starting model.' if project_npc else 'Edits normally affect this NPC; shared assets affect every character using them.'
        bottom=ttk.Frame(f);bottom.pack(side='bottom',fill='x');self.status=tk.StringVar(self,value='Character loaded from game data. Select an editing tab to begin.' if not character.notes else 'Character data has notes — see Diagnostics → Preview details.');self.status_label=ttk.Label(bottom,textvariable=self.status,style='Hint.TLabel',wraplength=1000);self.status_label.pack(fill='x',pady=(0,2));bottom.bind('<Configure>',lambda e:self.status_label.configure(wraplength=max(200,e.width-8)));footer=ttk.Frame(bottom);footer.pack(fill='x');ttk.Button(footer,text='Close',command=self.close).pack(side='right',padx=(4,0));self.export_menu_btn=ttk.Menubutton(footer,text='Export…');self.export_menu=tk.Menu(self.export_menu_btn,tearoff=False,bg='#222832',fg='#dce4ed',activebackground='#385b74',activeforeground='#ffffff');self.export_menu_btn.configure(menu=self.export_menu);self.export_menu_btn.pack(side='left');self.export_btn=MenuAction(self.export_menu,'Export this NPC only…',self.export);self.shared_btn=MenuAction(self.export_menu,'Export shared assets…',self.export_shared);self.project_btn=ttk.Button(footer,text='Save to project',style='Accent.TButton',command=self.save_project);self.project_btn.pack(side='right',padx=4);self.playtest_btn=ttk.Button(footer,text='Save & playtest project…',command=self.save_playtest);self.playtest_btn.pack(side='right',padx=4);self.cancel_save_btn=ttk.Button(footer,text='Cancel save',command=self.cancel_save);self.draft_status=tk.StringVar(self,value='No unsaved edits');ttk.Label(footer,textvariable=self.draft_status,style='Hint.TLabel').pack(side='right',padx=6)
        from ftt.projects.project_characters import retired_model
        if not shared_body and retired_model(saved):self.status.set('Retired experimental appearance ignored. Save to project to clear it or replace it with your normal edits.')
        pan=ttk.Panedwindow(f,orient='horizontal');pan.pack(fill='both',expand=True,pady=(0,8));left=ttk.Frame(pan,padding=5);right=ttk.Frame(pan,padding=5);pan.add(left,weight=1);pan.add(right,weight=3)
        self.edit_tabs=ttk.Notebook(left);self.edit_tabs.pack(fill='both',expand=True)
        self.appearance_tab=ttk.Frame(self.edit_tabs);self.shape_tab=ttk.Frame(self.edit_tabs);self.face_tab=ttk.Frame(self.edit_tabs)
        self.edit_tabs.add(self.face_tab,text='Face');self.edit_tabs.add(self.shape_tab,text='Body');self.edit_tabs.add(self.appearance_tab,text='Textures & meshes');self.edit_tabs.select(self.appearance_tab);self._active_section=None;left=self.appearance_tab
        ttk.Label(left,text='1  Choose edit scope',style='Section.TLabel').pack(anchor='w',pady=(2,0));self.scope_filter=tk.StringVar(self,value='This NPC only');filter_box=ttk.Combobox(left,textvariable=self.scope_filter,state='readonly',values=('This NPC only','Shared textures','Shared meshes','All components'));filter_box.pack(fill='x',pady=(4,2));filter_box.bind('<<ComboboxSelected>>',lambda e:self.fill_resources());filter_box.bind('<MouseWheel>',lambda e:'break');filter_box.bind('<Button-4>',lambda e:'break');filter_box.bind('<Button-5>',lambda e:'break');self.scope_hint=tk.StringVar(self);self.scope_label=ttk.Label(left,textvariable=self.scope_hint,style='Hint.TLabel',wraplength=280,justify='left');self.scope_label.pack(fill='x');left.bind('<Configure>',lambda e:self.scope_label.configure(wraplength=max(180,e.width-10)),add='+')
        self.resource_area=tk.StringVar(self,value='All');area=ttk.Frame(left);area.pack(fill='x',pady=(4,0));ttk.Label(area,text='Body area').pack(side='left');area_box=ttk.Combobox(area,textvariable=self.resource_area,values=('All','Face','Body'),state='readonly',width=10);area_box.pack(side='right');area_box.bind('<<ComboboxSelected>>',lambda e:self.fill_resources())
        for event in ('<MouseWheel>','<Button-4>','<Button-5>'):area_box.bind(event,lambda e:'break')
        table=ttk.Frame(left);self.resource_table=table;table.pack(fill='both',expand=True,pady=4);self.tree=ttk.Treeview(table,columns=('scope',),show='tree headings',selectmode='browse');self.tree.heading('#0',text='Asset (select one)');self.tree.heading('scope',text='Who is affected');self.tree.column('#0',width=200);self.tree.column('scope',width=123,minwidth=105,stretch=False);sb=ttk.Scrollbar(table,command=self.tree.yview);sb.pack(side='right',fill='y');self.tree.configure(yscrollcommand=sb.set);self.tree.pack(fill='both',expand=True);self.tree.bind('<<TreeviewSelect>>',self.inspect);self.tree.bind('<Double-Button-1>',lambda e:self.views.select(self.body))
        self.detail=tk.StringVar(self);self.edit_scope=tk.StringVar(self)
        self.views=ttk.Notebook(right);self.compare_tab=ttk.Frame(self.views);self.views.add(self.compare_tab,text='Character preview');self.body=ttk.Frame(self.views);self.views.add(self.body,text='Selected asset details');self.views.bind('<<NotebookTabChanged>>',lambda e:self.inspect());ttk.Label(self.body,textvariable=self.detail,wraplength=500).pack(fill='x',anchor='w',pady=3);ttk.Label(self.body,textvariable=self.edit_scope,style='Hint.TLabel',wraplength=500).pack(fill='x',pady=(0,4));self.images=ttk.Frame(self.body);self.images.columnconfigure((0,1),weight=1);self.images.rowconfigure(1,weight=1);self.labels=[];self.sizes=[]
        for i,title in enumerate(('Original texture','Edited texture')):
            ttk.Label(self.images,text=title,style='Section.TLabel').grid(row=0,column=i,sticky='w',padx=4);label=tk.Label(self.images,bg='#10151b',fg='#dce4ed',text='Select a texture',wraplength=210);label.grid(row=1,column=i,sticky='nsew',padx=4,pady=4);self.labels.append(label);v=tk.StringVar(self);self.sizes.append(v);ttk.Label(self.images,textvariable=v).grid(row=2,column=i,sticky='w',padx=4)
        self.canvas=tk.Canvas(self.body,bg='#10151b',highlightthickness=0);self.preview=Preview(self.canvas,getattr(studio.app.view,'renderer',None));self.preview.visible_only=True;self.canvas.bind('<Map>',lambda e:self.preview.draw(),add='+');self.images.pack(fill='both',expand=True)
        self.build_compare()
        from ftt.characters.body_studio_ui import BodyStudio
        # One shape editor owns every slider, preset and sculpt undo stack; move its
        # container between sibling pages instead of creating competing drafts.
        self.shape_window=BodyStudio(self.edit_tabs,self)
        if not self.shared_body:
            face_tools=ttk.Frame(self.face_tab);face_tools.pack(fill='x',pady=3)
            self.hair_btn=ttk.Button(face_tools,text='Hair Studio…',command=self.open_hair);self.hair_btn.pack(side='left',fill='x',expand=True)
            ttk.Button(face_tools,text='Face textures…',command=lambda:self.open_textures('Face')).pack(side='left',fill='x',expand=True,padx=(4,0))
            face_actions=ttk.Frame(self.face_tab);face_actions.pack(fill='x',pady=(0,3))
            self.face_paint_btn=ttk.Button(face_actions,text='Paint face (3D)…',style='Accent.TButton',command=self.paint_face);self.face_paint_btn.pack(side='left',fill='x',expand=True)
            self.face_options_btn=ttk.Button(face_actions,text='Face settings…',command=self.toggle_face_options);self.face_options_btn.pack(side='left',fill='x',expand=True,padx=(4,0))
            self.face_options=ttk.Frame(self.face_tab,padding=4);self.face_options_open=False
            ttk.Label(self.face_options,text='Face settings',style='Section.TLabel').pack(anchor='w',pady=(0,5))
            native_row=ttk.Frame(self.face_options);native_row.pack(fill='x',pady=(0,3))
            self.native_btn=ttk.Button(native_row,text='Game face shape…',command=self.open_native_facegen);self.native_btn.pack(side='left',fill='x',expand=True)
            self.native_color_btn=ttk.Button(native_row,text='Game face colors…',command=lambda:self.open_native_facegen(True));self.native_color_btn.pack(side='left',fill='x',expand=True,padx=(4,0))
            tint=ttk.Frame(self.face_options);tint.pack(fill='x',pady=(0,3))
            self.texture_only_var=tk.BooleanVar(self,value=character.texture_only)
            self.texture_only_btn=ttk.Checkbutton(tint,text='Use custom texture colors only',variable=self.texture_only_var,command=self.toggle_texture_only);self.texture_only_btn.pack(anchor='w')
            self.brows_var=tk.BooleanVar(self,value=character.remove_eyebrows)
            self.brows_btn=ttk.Checkbutton(tint,text='Remove separate eyebrow add-ons',variable=self.brows_var,command=self.toggle_eyebrows);self.brows_btn.pack(anchor='w')
            from ftt.characters.eyebrow_parts import candidates
            found=list(dict.fromkeys(r.name or r.edid for r in candidates(character).values()))
            ttk.Label(tint,text=('Detected: '+', '.join(found) if found else 'No explicit eyebrow add-on detected. Hair/mesh may contain brows.'),style='Hint.TLabel',wraplength=360).pack(anchor='w')
            gaze=ttk.Frame(self.face_options);gaze.pack(fill='x',pady=(0,3));ttk.Label(gaze,text='Preview gaze').pack(side='left');self.gaze=tk.StringVar(self,value='0°');self.gaze_box=ttk.Combobox(gaze,textvariable=self.gaze,values=tuple(f'{a}°' for a in range(-45,46,5)),state='readonly',width=6);self.gaze_box.pack(side='left',padx=4);self.gaze_box.bind('<<ComboboxSelected>>',self.change_gaze)
            for event in ('<MouseWheel>','<Button-4>','<Button-5>'):self.gaze_box.bind(event,lambda e:'break')
            ttk.Button(gaze,text='Reset',command=lambda:self.change_gaze(reset=True)).pack(side='left')
            body_tools=ttk.Frame(self.shape_tab);body_tools.pack(fill='x',pady=3)
            ttk.Button(body_tools,text='Body textures…',command=lambda:self.open_textures('Body')).pack(fill='x')
            self.individual_body_var=tk.BooleanVar(self,value=character.individual_body)
            def individual_body_toggle():
                character.individual_body=self.individual_body_var.get();self.update_project_buttons()
            ttk.Checkbutton(body_tools,text='Give this NPC a unique body and armor',variable=self.individual_body_var,command=individual_body_toggle).pack(anchor='w',pady=(3,0))
            ttk.Label(body_tools,text='Body shape edits enable this automatically.',style='Hint.TLabel',wraplength=320).pack(anchor='w')
        self.edit_tabs.bind('<<NotebookTabChanged>>',self.change_edit_tab)
        edit_footer=ttk.Frame(self.appearance_tab);edit_footer.pack(side='bottom',fill='x',before=self.resource_table,pady=(2,0))
        self.action_target=tk.StringVar(self,value='2  Select an asset above');ttk.Label(edit_footer,textvariable=self.action_target,style='Section.TLabel',wraplength=280).pack(anchor='w');self.action_scope_label=ttk.Label(edit_footer,textvariable=self.edit_scope,style='Hint.TLabel',wraplength=280,justify='left');self.action_scope_label.pack(fill='x');edit_footer.bind('<Configure>',lambda e:self.action_scope_label.configure(wraplength=max(180,e.width-8)),add='+')
        controls=ttk.Frame(edit_footer);controls.pack(fill='x',pady=2);controls.columnconfigure((0,1),weight=1,uniform='resource_actions')
        self.remaster_btn=ttk.Button(controls,text='AI remaster (optional)…',command=self.remaster_texture);self.remaster_btn.grid(row=2,column=0,columnspan=2,sticky='ew',pady=(2,0))
        self.import_btn=ttk.Button(controls,text='Import texture…',command=self.replace);self.import_btn.grid(row=0,column=0,sticky='ew',pady=2)
        self.save_btn=ExportMenu(controls,self,self.export_selection,self.read_export_resource,self.character.library.root,self.status);self.save_btn.grid(row=0,column=1,sticky='ew',padx=(4,0),pady=2);self.reset_btn=ttk.Button(controls,text='Revert selected asset',command=self.reset);self.reset_btn.grid(row=1,column=1,sticky='ew',padx=(4,0),pady=2)
        inspect_row=ttk.Frame(edit_footer);inspect_row.pack(fill='x',before=controls,pady=2);inspect_row.columnconfigure((0,1),weight=1,uniform='resource_actions')
        self.paint_btn=ttk.Button(inspect_row,text='Paint texture (2D)…',command=self.paint_selected_texture);self.paint_btn.grid(row=0,column=0,sticky='ew')
        if not self.shared_body:
            self.paint_3d_btn=ttk.Button(inspect_row,text='Paint face (3D)…',command=self.paint_face);self.paint_3d_btn.grid(row=0,column=1,sticky='ew',padx=(4,0))
        self.inspect_btn=ttk.Button(controls,text='View asset details',command=lambda:self.views.select(self.body));self.inspect_btn.grid(row=1,column=0,sticky='ew',pady=2)
        self.attach_workflow_tips(filter_box,area_box)
        if project_npc:
            self.export_menu.entryconfigure(self.export_btn.index,label='NPC-only export unavailable — publish project')
        self.views.pack(fill='both',expand=True)
        self.fill_resources()
        if self.shared_body:self.setup_shared_body(header,f,edit_footer)
        else:self._active_section=str(self.appearance_tab)
        self.load_model()
    def attach_workflow_tips(self,scope_box,area_box):
        tips=getattr(self.studio.app,'tooltips',None)
        if not tips:return
        for widget,description in (
            (self.header_hint,self.header_context),
            (scope_box,'This NPC only creates a private appearance change. Shared textures or meshes change every character using that file. All components shows editable and view-only assets.'),
            (area_box,'Filter the asset list to face or body parts.'),
            (self.tree,'Select an asset before editing. A dot marks a changed asset. Double-click to view its details.'),
            (self.import_btn,'Replace the selected asset from a file. Nothing is committed until you save to the project.'),
            (self.save_btn,'Save a copy of the selected original or edited asset to a file, not to the project.'),
            (self.reset_btn,'Discard changes to the selected asset and restore its original version.'),
            (self.paint_btn,'Paint directly on the selected texture as a flat image.'),
            (self.remaster_btn,'Optional local AI download for enhancing textures. Requires compatible hardware; ordinary editing works without AI.'),
            (self.inspect_btn,'See the original and edited texture, or inspect the selected mesh.'),
            (self.outfit_box,'Preview clothing only. This does not change the NPC inventory.'),
            (self.browse_outfit_btn,'Choose a different outfit to preview. No inventory changes are made.'),
            (self.facegen_toggle,'Approximate the NPC’s individual game face; turn off to see the generic reference head. The preview is not an exact game render.'),
            (self.outfit_tools,'Inspect and correct the fit of outfits. Corrections are saved with the NPC.'),
            (self.diagnostic_menu,'See model-loading warnings, preview limitations, and technical diagnostics.'),
            (self.compare_toggle,'Switch between side-by-side comparison and a larger edited-only viewport.'),
            (self.preview_settings_btn,'Show lighting, materials and playback options.'),
            (self.front_btn,'Face the camera. Right-click to calibrate the front direction.'),
            (self.material_btn,'Adjust how materials are rendered in the preview, not in the game.'),
            (self.project_btn,'Save appearance changes into the current project.'),
            (self.playtest_btn,'Save, then open the full-project playtest workflow.'),
            (self.export_menu_btn,'Optional standalone exports; does not publish the full project.')):
            tips.attach(widget,description)
        if hasattr(self,'paint_3d_btn'):tips.attach(self.paint_3d_btn,'Paint the NPC’s head texture directly on its 3D face. Select the Head texture in This NPC only.')
    def update_preview_status(self,*_):
        raw=self.model_status.get()
        if raw.startswith('FaceGen:'):
            if self.shared_body:message='Shared body preview — verify fitted outfits in game.'
            elif 'reference fallback' in raw:message='NPC face unavailable — showing the reference head.'
            elif 'FaceGen: off' in raw:message='Showing the reference head (NPC face off).'
            else:message='NPC face preview is approximate; verify in game.'
            if not raw.endswith('0 warning(s)'):message+=' See Diagnostics → Preview details for notes.'
        else:message=raw
        self.preview_status.set(message)
    def setup_shared_body(self,header,f,edit_footer):
        from ftt.characters.shared_bodies import resources
        sex=self.shared_body.title();self.title('Character Studio — '+sex+' global body')
        for child in header.winfo_children():
            if isinstance(child,ttk.Label):child.configure(text=sex+' global body')
            elif child is not self.fullscreen_btn:child.pack_forget()
        self.header_meta.configure(text='Global body preset • Reference: '+(self.character.row.name or self.character.row.edid))
        self.header_hint.configure(text='Changes affect characters using these body meshes. Fit shared outfits to apply proportions to equipped armor.')
        self.edit_tabs.select(self.shape_tab);self.edit_tabs.hide(self.appearance_tab);self.edit_tabs.hide(self.face_tab);self.edit_tabs.tab(self.shape_tab,text='Body');self.change_edit_tab();self.views.hide(self.body);self.outfit.set('Reference body (no outfit)')
        for child in self.compare_tab.winfo_children():
            if isinstance(child,ttk.Frame):
                for widget in child.winfo_children():
                    if isinstance(widget,ttk.Checkbutton) and widget.cget('text') in ('Head only','Hide hair','NPC face'):widget.pack_forget()
                    if isinstance(widget,ttk.Button) and widget.cget('text') in ('Body sliders','Face Studio'):widget.pack_forget()
            elif isinstance(child,ttk.Label) and ('outfit' in child.cget('text') or 'inventory' in child.cget('text')):child.configure(text='Shared reference body + optional batch outfit fitting. Try outfits above; fit them before publishing.' if 'Reference pose' in child.cget('text') else 'Drag to orbit • Middle / Shift+left to pan • Wheel to zoom • Cameras linked.')
        self.export_menu_btn.pack_forget();self.project_btn.configure(text='Save body only',style='TButton');self.fit_shared_btn=ttk.Button(self.project_btn.master,text='Save & fit shared outfits…',style='Accent.TButton',command=self.fit_shared_dialog);self.fit_shared_btn.pack(side='right',padx=4);edit_footer.pack_forget()
        ttk.Label(self.compare_tab,textvariable=self.detail,style='Hint.TLabel',wraplength=650).pack(side='bottom',fill='x');self.detail.set('Shared mesh paths:\n'+'\n'.join(r.path for r in resources(self.character)));self.edit_scope.set('Applies to all NPCs and players using these exact resources. NPC-specific body meshes remain independent.')
        self.status.set('Save & fit shared outfits to change armor already worn in-game. Body-only saving does not fit new outfits.');self.shared_ready=True
        self.update_project_buttons()
    def create_debug_dump(self):
        from debug_dump import capture
        return capture(self,self.studio.app,self)
    def share_neck_repro(self):
        from debug_dump import capture
        return capture(self,self.studio.app,self,mode='neck')
    def outfit_playtest(self):
        if not self.studio.app.character_save_ready():return
        from outfit_playtest import show
        show(self.studio.app,self,self.project_key)
    def build_compare(self):
        f=self.compare_tab;top=ttk.Frame(f);top.pack(fill='x',pady=4)
        self.outfits=outfits(self.character);self.outfit=tk.StringVar(self,value=self.outfits[0].label if self.outfits and self.outfits[0].flags&4 else 'Reference body (no outfit)');self.outfit_values={'Reference body (no outfit)':None};self.outfit_values.update({o.label:o for o in self.outfits})
        for o in preview_outfits(self.character,common=True):self.register_preview_outfit(o)
        ttk.Label(top,text='Outfit',style='Section.TLabel',width=5).pack(side='left');self.outfit_box=ttk.Combobox(top,textvariable=self.outfit,values=list(self.outfit_values),state='readonly',width=12);self.outfit_box.pack(side='left',padx=3,fill='x',expand=True);self.outfit_box.bind('<<ComboboxSelected>>',lambda e:self.load_model());self.outfit_box.bind('<MouseWheel>',lambda e:'break');self.outfit_box.bind('<Button-4>',lambda e:'break');self.outfit_box.bind('<Button-5>',lambda e:'break')
        self.browse_outfit_btn=ttk.Button(top,text='Browse…',width=8,command=self.browse_outfits);self.browse_outfit_btn.pack(side='left',padx=2)
        self.head_only=tk.BooleanVar(self,value=False);self.hide_hair=tk.BooleanVar(self,value=False);ttk.Checkbutton(top,text='Head only',variable=self.head_only,command=lambda:self.refresh_models(True)).pack(side='left',padx=4);ttk.Checkbutton(top,text='Hide hair',variable=self.hide_hair,command=lambda:self.refresh_models()).pack(side='left',padx=4);camera_tools=ttk.Frame(f);camera_tools.pack(fill='x',pady=(2,0));ttk.Label(camera_tools,text='View',style='Section.TLabel',width=7).pack(side='left');ttk.Button(camera_tools,text='Frame',width=6,command=self.fit_models).pack(side='right');self.front_btn=ttk.Button(camera_tools,text='Front',width=6,command=self.front_models);self.front_btn.pack(side='right',padx=4);self.front_btn.bind('<Button-3>',self.front_menu);ttk.Button(camera_tools,text='Side',width=6,command=self.side_models).pack(side='right');self.compare_enabled=tk.BooleanVar(self,value=True);self.compare_toggle=ttk.Checkbutton(camera_tools,text='Compare',variable=self.compare_enabled,command=self.change_comparison);self.compare_toggle.pack(side='left',padx=2);self.preview_settings_btn=ttk.Button(camera_tools,text='Preview settings…',command=self.toggle_preview_settings);self.preview_settings_btn.pack(side='left',padx=2)
        pref_path=getattr(self.studio.app,'preferences_path',None)
        mode=read_settings(pref_path).get('character_preview_background','Default') if pref_path else 'Default'
        self.background_mode=tk.StringVar(self,value=mode if isinstance(mode,str) and mode in PREVIEW_BACKGROUNDS else 'Default')
        settings=validated(read_settings(pref_path).get('character_preview_light',DEFAULT) if pref_path else DEFAULT)
        from preview_materials import validated as material_validated
        self.material_settings=material_validated(read_settings(pref_path).get('character_preview_materials') if pref_path else None)
        self.material_dialog=None
        self.light_preset=tk.StringVar(self,value=settings[0]);self.light_brightness=tk.StringVar(self,value=settings[1]);self.light_direction=tk.StringVar(self,value=settings[2])
        lighting=self.lighting_row=ttk.Frame(f);ttk.Label(lighting,text='Lighting',style='Section.TLabel',width=7).pack(side='left')
        self.light_controls=[]
        for label,var,values,width in (('',self.light_preset,PRESETS,11),('Level',self.light_brightness,BRIGHTNESSES,6),('Direction',self.light_direction,tuple(DIRECTIONS),9)):
            if label:ttk.Label(lighting,text=label).pack(side='left',padx=(8,2))
            control=ttk.Combobox(lighting,textvariable=var,values=values,state='readonly',width=width);control.pack(side='left',padx=2);self.light_controls.append(control)
            control.bind('<<ComboboxSelected>>',self.change_lighting)
            for event in ('<MouseWheel>','<Button-4>','<Button-5>'):control.bind(event,lambda e:'break')
        self.light_reset=ttk.Button(lighting,text='Reset',width=6,command=self.reset_lighting);self.light_reset.pack(side='left',padx=4)
        self.material_btn=ttk.Button(lighting,text='Materials…',width=10,command=self.open_materials);self.material_btn.pack(side='left',padx=2)
        self.outfit_tools=ttk.Menubutton(top,text='Outfit fit',width=8);fit=tk.Menu(self.outfit_tools,tearoff=False,bg='#222832',fg='#dce4ed',activebackground='#385b74',activeforeground='#ffffff');fit.add_command(label='Inspect outfit fit…',command=self.inspect_outfit)
        if not self.shared_body:fit.add_command(label='Correct carried outfit…',command=self.correct_outfit)
        self.outfit_tools.configure(menu=fit);self.outfit_tools.pack(side='right',padx=2)
        self.update_light_controls()
        self.facegen_mode=tk.BooleanVar(self,value=self.character.facegen_preview)
        self.facegen_toggle=ttk.Checkbutton(top,text='NPC face',variable=self.facegen_mode,command=self.toggle_facegen)
        if not self.shared_body:self.facegen_toggle.pack(side='left',padx=3)
        from animation_ui import AnimationPreview
        self.animation=AnimationPreview(self,f,compact=True);self.preview_settings_open=False
        self.model_status=tk.StringVar(self,value='Loading character preview…');self.preview_status=tk.StringVar(self);self.model_status.trace_add('write',self.update_preview_status);self.update_preview_status();self.preview_status_label=ttk.Label(f,textvariable=self.preview_status,wraplength=650,style='Hint.TLabel');self.preview_status_label.pack(fill='x',pady=2)
        pair=self.model_pair=ttk.Frame(f);self.model_headings=[];pair.columnconfigure((0,1),weight=1,uniform='compare');pair.rowconfigure(1,weight=1);self.models=[]
        for i,title in enumerate(('Original','Edited')):
            heading=ttk.Frame(pair);self.model_headings.append(heading);heading.grid(row=0,column=i,sticky='ew',padx=3);ttk.Label(heading,text=title,style='Section.TLabel').pack(side='left');ttk.Label(heading,text='Before edits' if i==0 else 'Your working changes',style='Hint.TLabel').pack(side='left',padx=5)
            if i==0:
                bgrow=ttk.Frame(f);bgrow.pack(side='bottom',anchor='e',pady=(0,2))
                ttk.Label(bgrow,text='Background').pack(side='left')
                self.background_swatches={}
                for name,(bg,fg,_) in PREVIEW_BACKGROUNDS.items():
                    button=tk.Button(bgrow,bg=bg,fg=fg,activebackground=bg,activeforeground=fg,width=2,height=1,padx=0,pady=0,borderwidth=0,highlightthickness=2,highlightbackground='#46515f',highlightcolor='#83c6ec',takefocus=True,cursor='hand2',command=lambda m=name:self.select_background(m))
                    button.pack(side='left',padx=(4,0));self.background_swatches[name]=button
                    tips=getattr(self.studio.app,'tooltips',None)
                    if tips:tips.attach(button,name+' background')
                self.update_background_swatches()
            c=tk.Canvas(pair,bg='#10151b',highlightthickness=0,width=260,height=260);c.grid(row=1,column=i,sticky='nsew',padx=3,pady=3);p=CharacterModelView(c,getattr(self.studio.app.view,'renderer',None));self.models.append(p);p.set_background(self.background_mode.get(),False);p.set_lighting(self.lighting_settings(),False);p.set_materials(self.material_settings,False);c.bind('<B1-Motion>',lambda e,i=i:self.orbit_compare(i,e));c.bind('<MouseWheel>',lambda e,i=i:self.zoom_compare(i,e));c.bind('<Button-4>',lambda e,i=i:self.zoom_compare(i,e));c.bind('<Button-5>',lambda e,i=i:self.zoom_compare(i,e));self.bind_model_controls(c,i)
        ttk.Label(bgrow,text='Drag to rotate · Shift+drag to pan · Scroll to zoom',style='Hint.TLabel').pack(side='left',before=bgrow.winfo_children()[0],padx=(0,10))
        pair.pack(fill='both',expand=True)
        self.preview.set_background(self.background_mode.get(),False)
        self.preview.set_lighting(self.lighting_settings(),False)
        self.preview.set_materials(self.material_settings,False)
    def toggle_preview_settings(self):
        self.preview_settings_open=not self.preview_settings_open
        if self.preview_settings_open:
            self.lighting_row.pack(fill='x',pady=(3,0),before=self.animation.bar)
        else:self.lighting_row.pack_forget()
        self.animation.show_options(self.preview_settings_open)
        self.preview_settings_btn.configure(text='Hide settings' if self.preview_settings_open else 'Preview settings…')
    def change_comparison(self):
        # Only change layout: keep the comparison models, pose and camera in memory.
        if self.compare_enabled.get():
            self.model_pair.columnconfigure(0,weight=1,uniform='compare')
            self.model_headings[0].grid();self.models[0].canvas.grid()
        else:
            self.model_headings[0].grid_remove();self.models[0].canvas.grid_remove()
            self.model_pair.columnconfigure(0,weight=0,uniform='')
        for v in self.models:v.draw()
    def inspect_outfit(self):
        from ftt.characters.outfit_inspection_ui import open_inspection
        return open_inspection(self)
    def correct_outfit(self):
        from ftt.characters.outfit_correction_ui import open_corrections
        return open_corrections(self)
    def invalidate_fit(self,reason='Geometry changed — scan again.'):
        d=getattr(self,'fit_inspector',None)
        if d is not None and d.winfo_exists():d.invalidate(reason)
        brush=getattr(self,'outfit_brushes',None)
        if brush is not None and brush.winfo_exists():brush.cancel()
    def open_materials(self):
        from ftt.materials.material_ui import open_materials
        return open_materials(self)
    def change_materials(self,settings):
        from preview_materials import validated
        from dataclasses import asdict
        settings=validated(settings)
        if settings==self.material_settings:return
        self.material_settings=settings
        for view in self.models:view.set_materials(settings)
        self.preview.set_materials(settings,redraw=self.canvas.winfo_ismapped())
        path=getattr(self.studio.app,'preferences_path',None)
        if path:
            try:update_settings(path,character_preview_materials=asdict(settings))
            except OSError as exc:self.status.set('Material preference could not be saved: '+str(exc))
    def lighting_settings(self):
        return validated((self.light_preset.get(),self.light_brightness.get(),self.light_direction.get()))
    def update_light_controls(self):
        self.light_controls[2].configure(state='disabled' if self.light_preset.get() in ('Default','Flat') else 'readonly')
    def change_lighting(self,event=None):
        self.update_light_controls();settings=self.lighting_settings()
        for view in self.models:view.set_lighting(settings)
        self.preview.set_lighting(settings,redraw=self.canvas.winfo_ismapped())
        path=getattr(self.studio.app,'preferences_path',None)
        if path:
            try:update_settings(path,character_preview_light=list(settings))
            except OSError as exc:self.status.set('Lighting changed; preference could not be saved: '+str(exc))
    def reset_lighting(self):
        for var,value in zip((self.light_preset,self.light_brightness,self.light_direction),DEFAULT):var.set(value)
        self.change_lighting()
    def update_background_swatches(self):
        for name,button in self.background_swatches.items():
            selected=name==self.background_mode.get();button.configure(text='✓' if selected else ' ',highlightbackground='#83c6ec' if selected else '#46515f')
    def select_background(self,mode):
        if mode not in PREVIEW_BACKGROUNDS:return
        self.background_mode.set(mode);self.change_background()
    def change_background(self,event=None):
        mode=self.background_mode.get();self.update_background_swatches()
        for view in self.models:view.set_background(mode)
        self.preview.set_background(mode,redraw=self.canvas.winfo_ismapped())
        path=getattr(self.studio.app,'preferences_path',None)
        if path:
            try:update_settings(path,character_preview_background=mode)
            except OSError as exc:self.status.set('Background changed; preference could not be saved: '+str(exc))
    def open_native_facegen(self,color=False):
        if not self.model_future and not self.future:self.shape_window.flush()
        from ftt.characters.native_facegen_ui import open_native
        return open_native(self,color)
    def open_hair(self):
        from ftt.characters.hair_studio_ui import open_hair
        return open_hair(self)
    def register_preview_outfit(self,o):
        for label,existing in self.outfit_values.items():
            if existing and (existing.path,existing.flags)==(o.path,o.flags):return label
        label='Try on: '+o.label;name=label;n=2
        while name in self.outfit_values:name=f'{label} [{n}]';n+=1
        self.outfit_values[name]=o;return name
    def choose_preview_outfit(self,o):
        if self.model_future or self.future:return
        label=self.register_preview_outfit(o);self.outfit_box.configure(values=list(self.outfit_values));self.outfit.set(label);self.load_model()
    def browse_outfits(self):
        if self.model_future or self.future:return
        d=EditorWindow(self);d.title('Choose preview armor or clothing');d.geometry('680x480');d.minsize(450,300);hold_owner(d,self)
        frame=ttk.Frame(d,padding=10);frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='Try on armor or clothing from loaded game plugins. Preview only; inventory is not changed.',wraplength=620).pack(anchor='w')
        q=tk.StringVar(d);entry=ttk.Entry(frame,textvariable=q);entry.pack(fill='x',pady=6);entry.focus_set()
        all_items=preview_outfits(self.character);shown=[];count=tk.StringVar(d);ttk.Label(frame,textvariable=count,style='Hint.TLabel').pack(anchor='w')
        footer=ttk.Frame(frame);footer.pack(side='bottom',fill='x',pady=(6,0));table=ttk.Frame(frame);table.pack(fill='both',expand=True)
        tree=ttk.Treeview(table,columns=('model',),show='tree headings',selectmode='browse');tree.heading('#0',text='Armor / clothing');tree.heading('model',text='Equipped mesh');tree.column('#0',width=235);tree.column('model',width=350);sb=ttk.Scrollbar(table,command=tree.yview);tree.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
        def refresh(*_):
            words=q.get().casefold().split();shown[:]=[o for o in all_items if all(w in (o.label+' '+o.path).casefold() for w in words)];tree.delete(*tree.get_children())
            for i,o in enumerate(shown):tree.insert('','end',iid=str(i),text=o.label,values=(o.path,))
            count.set(f'{len(shown)} compatible body outfit(s)')
            if shown:tree.selection_set('0');tree.focus('0')
            use.state(['!disabled'] if shown else ['disabled'])
        def accept(*_):
            selection=tree.selection()
            if selection:
                o=shown[int(selection[0])];d.destroy();self.choose_preview_outfit(o)
        ttk.Button(footer,text='Cancel',command=d.destroy).pack(side='right');use=ttk.Button(footer,text='Try on',style='Accent.TButton',command=accept);use.pack(side='right',padx=5);q.trace_add('write',refresh);tree.bind('<Double-Button-1>',accept);tree.bind('<Return>',accept);entry.bind('<Return>',accept);refresh();return d
    def toggle_fullscreen(self,event=None):
        if not self.fullscreen:
            self.previous_state=self.state();self.previous_geometry=self.geometry()
            self.attributes('-fullscreen',True);self.fullscreen=True
        else:
            self.attributes('-fullscreen',False);self.fullscreen=False
            if self.previous_geometry:self.geometry(self.previous_geometry)
            if self.previous_state=='zoomed':
                try:self.state('zoomed')
                except tk.TclError:pass
        self.fullscreen_btn.configure(text='Exit full screen (F11)' if self.fullscreen else 'Full screen (F11)')
        return 'break'
    def exit_fullscreen(self,event=None):
        if self.fullscreen:return self.toggle_fullscreen()
    def fill_resources(self):
        previous=self.tree.selection();mode=self.scope_filter.get();self.tree.delete(*self.tree.get_children())
        name=getattr(self.character,'project_name',None) or self.character.row.name or self.character.row.edid
        hints={'This NPC only':f'Edit {name} only.', 'Shared textures':'Changes affect every character using these textures.', 'Shared meshes':'Changes affect every character using these meshes.', 'All components':'Browse all assets. Check who is affected before editing.'}
        self.scope_hint.set(hints[mode])
        for i,r in sorted(enumerate(self.character.resources),key=lambda pair:pair[1].kind!='texture'):
            area=resource_region(r)
            if self.resource_area.get()!='All' and area!=self.resource_area.get():continue
            scope=resource_scope(self.character,r)
            if mode=='Shared textures' and self.character.shared_allowed(r):scope='Shared texture'
            if mode=='Shared meshes' and self.character.body_mesh_allowed(r):scope='Shared mesh'
            if mode=='This NPC only' and scope not in ('NPC only','NPC variant') or mode=='Shared textures' and scope!='Shared texture' or mode=='Shared meshes' and scope!='Shared mesh':continue
            modified=r.path in self.character.shared_replacements if mode=='Shared textures' else r in self.character.shared_meshes if mode=='Shared meshes' else r in self.character.replacements or r in self.character.private_replacements or r in self.character.private_meshes
            self.tree.insert('','end',iid=str(i),text=resource_label(r)+(' •' if modified else ''),values=('Shared' if self.shared_mode(r) else {'NPC only':'This NPC','NPC variant':'This NPC','Shared texture':'Shared','Shared mesh':'Shared','Read-only':'View only'}[scope],))
        rows=self.tree.get_children()
        if rows:self.tree.selection_set(previous[0] if previous and previous[0] in rows else rows[0])
        self.inspect()
    def bind_model_controls(self,c,i):
        c.bind('<Button-1>',lambda e:self.start_model(i,e));c.bind('<Button-3>',lambda e:self.start_model(i,e));c.bind('<B3-Motion>',lambda e:self.orbit_compare(i,e));c.bind('<ButtonRelease-3>',lambda e:self.stop_model(i));c.bind('<Button-2>',lambda e:self.start_model(i,e));c.bind('<B2-Motion>',lambda e:self.pan_compare(i,e));c.bind('<ButtonRelease-2>',lambda e:self.stop_model(i));c.bind('<Shift-Button-1>',lambda e:self.start_model(i,e));c.bind('<Shift-B1-Motion>',lambda e:self.pan_compare(i,e));c.bind('<ButtonRelease-1>',lambda e:self.release_left(i,e));c.bind('<Button-1>',lambda e:self.press_left(i,e));c.bind('<B1-Motion>',lambda e:self.drag_left(i,e))
        for key,dx,dy in [('Left',-30,0),('Right',30,0),('Up',0,-30),('Down',0,30)]:c.bind('<'+key+'>',lambda e,dx=dx,dy=dy:self.nudge_camera(i,dx,dy))
    def sculpt_panel(self,i):
        brush=getattr(self,'outfit_brushes',None)
        if i==1 and brush and brush.winfo_exists() and brush.enabled():return brush
        panel=getattr(getattr(self,'shape_window',None),'sculpt',None)
        return panel if i==1 and panel and panel.enabled() else None
    def press_left(self,i,e):
        panel=self.sculpt_panel(i)
        if panel:
            if hasattr(self,'animation'):self.animation.stop()
            self.models[i].canvas.focus_set();panel.start(e);return 'break'
        return self.start_model(i,e)
    def drag_left(self,i,e):
        panel=self.sculpt_panel(i)
        if panel:panel.drag(e);return 'break'
        return self.orbit_compare(i,e)
    def release_left(self,i,e):
        brush=getattr(self,'outfit_brushes',None)
        panel=getattr(getattr(self,'shape_window',None),'sculpt',None)
        if i==1 and brush and brush.stroke:brush.finish(e)
        elif i==1 and panel and panel.stroke:panel.finish(e)
        self.stop_model(i);return 'break'
    def start_model(self,i,e):
        self.models[i].canvas.focus_set();self.models[i].start(e);return 'break'
    def stop_model(self,i):self.models[i].origin=None
    def nudge_camera(self,i,dx,dy):
        p=self.models[i];pan_character_camera(p.camera,dx,dy);p.draw();self.sync_camera(i);return 'break'
    def pan_compare(self,i,e):
        p=self.models[i]
        if p.origin is not None:
            x,y=p.origin;p.origin=(e.x,e.y);self.nudge_camera(i,e.x-x,e.y-y)
        return 'break'
    def model_details(self):
        from ftt.characters.body_studio import calibrated_chin
        from ftt.characters.character_preview import resolved_pieces
        head=next((p.mesh for p in resolved_pieces(self.character,self.pieces,True) if p.label=='Head'),None)
        calibration='No head loaded'
        if head:
            chin,method=calibrated_chin(head);lo,hi=head.bounds[2]
            calibration=f'{method} • origin Z {chin:.2f} • crown Z {hi:.2f} • {(chin-lo)/max(hi-lo,1e-6)*100:.1f}% above lower head bound'
        hair_report='\n'.join(f'{name}: {line}' for name,view in zip(('Original','Edited'),self.models) for line in getattr(view.mesh,'hair_material_report',[]))
        report=('\n'.join(self.character.notes)+'\n'+self.model_status.get()+'\n'+self.animation.status.get()+'\n'+'\n'.join(f'{name}: {getattr(view,"render_details","")}' for name,view in zip(('Original','Edited'),self.models))+'\n\nFace region alignment:\n'+calibration+'\n\nLoaded components:\n'+('\n'.join(p.label for p in self.pieces) or '(none)')+'\n\nVisible diffuse materials:\n'+('\n'.join(sorted({path for p in self.pieces for _,_,path in p.mesh.parts if path})) or '(none)')+'\n\nNormal / gloss maps (authored NIF slots):\n'+('\n'.join(sorted({path for p in self.pieces for path in p.mesh.normal_paths.values()})) or '(none)')+'\n\nHair material opacity:\n'+(hair_report or '(none)')+'\n\nLimitations / missing assets:\n'+('\n'.join(self.model_notes) or '(none reported)')+'\nFaceGen geometry is a game approximation using the authored NIF base with the selected sex\'s RACE and NPC geometry coefficients when available. Reference mode is a generic head, not the NPC face. Eye depth is fitted to verified eyelid boundaries when possible. Runtime clamps, EGT coloration and game shaders are not fully reproduced. Cached game face textures may differ. Optional skeletal playback uses reference-space skinning, not the full game animation engine. Statistical morphs and preview-repositioned attachments are not baked into slider NIFs.')
        d=EditorWindow(self);d.title('Character preview details');d.geometry('960x650');d.minsize(600,350)
        panel=ttk.Frame(d,padding=10);panel.pack(fill='both',expand=True)
        buttons=ttk.Frame(panel);buttons.pack(side='bottom',fill='x',pady=(6,0))
        def copy_report():
            d.clipboard_clear();d.clipboard_append(report);status.set('Report copied.')
        def save_report():
            path=filedialog.asksaveasfilename(parent=d,defaultextension='.txt',filetypes=[('Text report','*.txt')],initialfile='FaceGen-diagnostics.txt')
            if path:
                try:Path(path).write_text(report,encoding='utf-8');status.set('Report saved.')
                except OSError as exc:status.set(str(exc))
        def save_geometry():
            path=filedialog.asksaveasfilename(parent=d,defaultextension='.json',filetypes=[('FaceGen diagnostic','*.json')],initialfile='FaceGen-geometry.json')
            if not path:return
            try:
                import json
                from ftt.characters.facegen_preview import diagnostic_data
                with processing(d,'Collecting FaceGen correspondence data…'):
                    data=diagnostic_data(self.character)
                    data['preview_attachments']=[{'label':p.label,'vertices':p.mesh.vertices,'faces':p.mesh.faces,'uvs':p.mesh.uvs,'preview_placement':p.preview_placement} for p in self.original_pieces if p.label in ('Head','Left eye','Right eye')]
                    Path(path).write_text(json.dumps(data,separators=(',',':'),allow_nan=False),encoding='utf-8')
                status.set('Geometry diagnostic saved. No textures or complete game files included.')
            except (ValueError,OSError) as exc:status.set('Diagnostic failed: '+str(exc))
        status=tk.StringVar(d,value='Reference fallback means the NPC’s individual face is not reconstructed.')
        ttk.Button(buttons,text='Copy report',command=copy_report).pack(side='left')
        ttk.Button(buttons,text='Save report…',command=save_report).pack(side='left',padx=5)
        ttk.Button(buttons,text='Save FaceGen diagnostic…',command=save_geometry).pack(side='left',padx=5)
        ttk.Button(buttons,text='Close',command=d.destroy).pack(side='right')
        ttk.Label(buttons,textvariable=status,wraplength=440).pack(side='left',fill='x',expand=True)
        scrollbar=ttk.Scrollbar(panel,orient='vertical');scrollbar.pack(side='right',fill='y')
        text=tk.Text(panel,wrap='word',bg='#171b22',fg='#dce4ed',insertbackground='#dce4ed',yscrollcommand=scrollbar.set)
        text.pack(fill='both',expand=True);scrollbar.configure(command=text.yview);text.insert('1.0',report);text.configure(state='disabled')

    def orbit_compare(self,i,e):
        p=self.models[i]
        if p.origin is not None:
            x,y=p.origin;p.origin=(e.x,e.y);p.camera.yaw=(p.camera.yaw+(e.x-x)*.45)%360;p.camera.pitch=max(-85,min(85,p.camera.pitch+(e.y-y)*.35));p.draw();self.sync_camera(i)
        return 'break'
    def zoom_compare(self,i,e):
        self.models[i].zoom(e);self.sync_camera(i);return 'break'
    def sync_camera(self,i):
        p=self.models[1-i];p.camera=copy_camera(self.models[i].camera,width=max(1,p.canvas.winfo_width()),height=max(1,p.canvas.winfo_height()));p.draw()
    def fit_models(self):
        if not self.models[0].mesh:return
        p=self.models[0];b=p.mesh.bounds;p.camera.x,p.camera.y,p.camera.z=((a+c)/2 for a,c in b);p.camera.extent=max(1,*(c-a for a,c in b));p.camera.zoom=1.35;p.draw();self.sync_camera(0)
    def detected_front(self,mesh=None):
        from ftt.characters.character_camera import front_yaw
        head=next((p.mesh for p in self.original_pieces if p.label=='Head'),None)
        fallback=front_yaw(head.vertices,head.uvs) if head else CHARACTER_FRONT_YAW
        return mesh_front(self.models[0].mesh if mesh is None else mesh,fallback)
    def front_angle(self,mesh=None):
        return (self.detected_front(mesh)+self.front_offset)%360
    def angle_models(self,offset):
        self.models[0].camera.yaw=(self.front_angle()+offset)%360;self.models[0].camera.pitch=0;self.models[0].draw();self.sync_camera(0)
    def front_models(self):self.angle_models(0)
    def side_models(self):self.angle_models(-90)
    def front_menu(self,event):
        menu=tk.Menu(self,tearoff=False)
        menu.add_command(label='Use current angle as front',command=lambda:self.set_front_offset(self.models[0].camera.yaw-self.detected_front()))
        menu.add_command(label='Restore automatic front',command=lambda:self.set_front_offset(0))
        try:menu.tk_popup(event.x_root,event.y_root)
        finally:menu.grab_release()
        return 'break'
    def set_front_offset(self,angle):
        self.front_offset=offset_value(angle)
        path=getattr(self.studio.app,'preferences_path',None)
        if path:
            try:
                values=read_settings(path).get('character_camera_offsets',{})
                values=dict(values) if isinstance(values,dict) else {}
                if self.front_offset:values[self.project_key]=self.front_offset
                else:values.pop(self.project_key,None)
                update_settings(path,character_camera_offsets=values)
            except OSError as exc:self.status.set('Camera calibration could not be saved: '+str(exc))
        self.front_models()

    def change_gaze(self,event=None,reset=False):
        if reset:self.gaze.set('0°')
        self.character.preview_gaze=int(self.gaze.get()[:-1]);self.refresh_models()
    def toggle_facegen(self):
        if self.model_future or self.future:self.facegen_mode.set(self.character.facegen_preview);return
        self.character.facegen_preview=self.facegen_mode.get();self.character.facegen_basis_preview='Race + NIF';self.load_model()
    def toggle_eyebrows(self):
        c=self.character
        if self.model_future or self.future:self.brows_var.set(c.remove_eyebrows);return
        from ftt.characters.eyebrow_parts import validate
        old=c.remove_eyebrows;c.remove_eyebrows=self.brows_var.get()
        try:validate(c)
        except ValueError as exc:
            c.remove_eyebrows=old;self.brows_var.set(old);messagebox.showwarning('Eyebrow add-ons',str(exc),parent=self);return
        self.load_model(preserve_camera=True)
        self.status.set(('Separate eyebrow add-ons removed' if c.remove_eyebrows else 'Original eyebrow add-ons restored')+'. Save to project and republish.')
    def toggle_texture_only(self):
        c=self.character
        if self.model_future or self.future:self.texture_only_var.set(c.texture_only);return
        enabled=self.texture_only_var.get()
        if enabled:
            try:
                from ftt.characters.native_facegen import color_baseline
                color_baseline(c.parts)
                if c.templated or not any(r.kind=='model' and r.label.startswith('Head mesh') and c.body_mesh_allowed(r) for r in c.original_resources):raise ValueError('This NPC has no editable race head')
            except ValueError as exc:
                self.texture_only_var.set(c.texture_only);messagebox.showerror('Custom texture mode',str(exc),parent=self);return
        c.texture_only=enabled
        self.load_model(preserve_camera=True)
        self.status.set(('Custom texture only: isolated tint suppression; geometry and painted texture preserved.' if enabled else 'Native coloration restored.')+' Save to project and republish to test in-game.')
    def load_model(self,preserve_camera=None):
        if self.model_future:return
        self.invalidate_fit()
        if hasattr(self,'animation'):self.animation.stop()
        self._preserve_load_camera=any(v.mesh is not None for v in self.models) if preserve_camera is None else preserve_camera
        self.facegen_toggle.state(['disabled']);self.outfit_box.state(['disabled']);self.browse_outfit_btn.state(['disabled']);self.model_status.set('Loading character preview…');self.model_future=track_future(self,'Loading character models and textures…',self.studio.app.mesh_executor.submit(load_comparison,self.character,self.outfit_values[self.outfit.get()]));self.model_poll=self.after(75,self.finish_model);self.inspect();self.update_project_buttons()
    def finish_model(self):
        self.model_poll=None
        if not self.model_future:return
        if not self.model_future.done():self.model_poll=self.after(75,self.finish_model);return
        future=self.model_future;self.model_future=None;self.facegen_toggle.state(['!disabled']);self.outfit_box.state(['!disabled','readonly']);self.browse_outfit_btn.state(['!disabled'])
        try:
            with processing(self,'Assembling character preview…'):
                self.original_pieces,self.pieces,self.model_notes=future.result();self.refresh_models(not getattr(self,'_preserve_load_camera',False));self.inspect()
        except Exception as exc:self.model_status.set('Unable to assemble preview: '+str(exc));self.inspect();self.update_project_buttons()
    @timed("Character assembly / shape refresh")
    def refresh_models(self,fit=False):
        if self.model_future:return
        self.invalidate_fit()
        if hasattr(self,'animation'):self.animation.stop()
        self.models[1].region_points=[];self.models[1].mask_points=[]
        old=copy_camera(self.models[0].camera)
        # Original geometry does not change on a working slider/texture edit.
        # Manual preview-fit adjustments intentionally affect the matching original style.
        from ftt.characters.hair_preview_fit import validated as valid_fit
        key=(self.head_only.get(),self.hide_hair.get(),tuple(sorted((k,valid_fit(v)) for k,v in getattr(self.character,'hair_preview_fits',{}).items())),getattr(self.character,'preview_gaze',0))
        cached=getattr(self,'_original_combined',None)
        if cached is None or cached[0] is not self.original_pieces or cached[1]!=key:
            original,_,notes=combine(self.character,self.original_pieces,False,*key[:2]);self._original_combined=(self.original_pieces,key,original,notes)
        else:_,_,original,notes=cached
        working,_,more=combine(self.character,self.pieces,True,*key[:2]);self.model_notes=list(dict.fromkeys(self.model_notes+notes+more));self.models[0].set(original,'No supported character meshes loaded');self.models[1].set(working,'No supported character meshes loaded')
        if original:
            if fit:self.models[0].camera.yaw=self.front_angle(original);self.models[0].camera.pitch=0;self.fit_models()
            else:self.models[0].camera=old;self.models[0].draw();self.sync_camera(0)
        if hasattr(self,'shape_window'):
            self.models[1].region_points=self.shape_window.overlay();self.models[1].mask_points=self.shape_window.sculpt.mask_points();self.models[1].draw() if self.models[1].region_points or self.models[1].mask_points else None
        self.update_project_buttons()
        brush=getattr(self,'outfit_brushes',None)
        if brush is not None and brush.winfo_exists():brush.update_status()
        individual=int(hair_changed(self.character))+int(native_changed(self.character))+int(self.character.texture_only)+int(self.character.remove_eyebrows)+len(outfit_corrections(self.character))+len(self.character.replacements)+len(self.character.private_replacements)+len(self.character.private_meshes);shared=len(self.character.shared_replacements)+len(self.character.shared_meshes);mapped=getattr(working,'mapped_texture_resources',set());unshown=[r.label for r in list(self.character.replacements)+list(self.character.private_replacements) if r not in mapped];self.model_notes=[n for n in self.model_notes if not n.startswith('Not visible in comparison: ')];self.model_notes.extend('Not visible in comparison: '+label for label in unshown);color_status=' • Custom texture only (export)' if self.character.texture_only else '';facegen_status='FaceGen: applied (experimental)' if any(n.startswith('Head: experimental FaceGen applied') for n in self.model_notes) else 'FaceGen: reference fallback' if self.facegen_mode.get() else 'FaceGen: off (generic reference head)';self.model_status.set(f'{facegen_status}{color_status} • {len(self.pieces)} components • {individual} NPC-only edits • {shared} shared edits • {sum(bool(v) for v in self.character.shape_values.values())} shape sliders • {len(self.character.sculpt_strokes)} sculpt dabs • {len(self.model_notes)} warning(s)' if original else 'No supported meshes loaded. See Diagnostics → Preview details.')
    def selected(self):
        s=self.tree.selection();return self.character.resources[int(s[0])] if s else None
    def shared_mode(self,r):
        return bool(r and (self.character.body_mesh_allowed(r) and self.scope_filter.get()=='Shared meshes' or self.character.shared_allowed(r) and (self.scope_filter.get()=='Shared textures' or not self.character.private_allowed(r))))
    def shape_active(self):
        section=self.edit_tabs.select()
        return section==str(self.shape_tab) or (section==str(self.face_tab) and not getattr(self,'face_options_open',False))
    def toggle_face_options(self):
        if self.shared_body or self.edit_tabs.select()!=str(self.face_tab):return
        self.shape_window.flush()
        self.face_options_open=not self.face_options_open
        if self.face_options_open:
            self.shape_window.pack_forget();self.face_options.pack(fill='both',expand=True);self.face_options_btn.configure(text='Back to sliders')
        else:
            self.face_options.pack_forget();self.shape_window.pack(in_=self.face_tab,fill='both',expand=True);self.face_options_btn.configure(text='Face settings…')
        self.shape_window.refresh_overlay()
    def open_shapes(self):
        self.open_body()
    def open_body(self):
        self.edit_tabs.select(self.shape_tab);self.change_edit_tab()
        if self.head_only.get():self.head_only.set(False);self.refresh_models(True)
    def open_face(self):
        if self.shared_body:return
        self.edit_tabs.select(self.face_tab);self.change_edit_tab()
        if not self.head_only.get():self.head_only.set(True);self.refresh_models(True)
    def open_textures(self,area='All'):
        if self.shared_body:return
        self.resource_area.set(area);self.scope_filter.set('This NPC only');self.fill_resources()
        self.edit_tabs.select(self.appearance_tab);self.change_edit_tab();self.views.select(self.compare_tab)
    def change_edit_tab(self,event=None):
        section=self.edit_tabs.select()
        if section==self._active_section:return
        self._active_section=section
        self.shape_window.flush()
        if getattr(self,'face_options_open',False):
            self.face_options.pack_forget();self.face_options_open=False;self.face_options_btn.configure(text='Face settings…')
        if self.shape_active():
            face=section==str(self.face_tab);self.shape_window.pack_forget()
            self.shape_window.pack(in_=self.face_tab if face else self.shape_tab,fill='both',expand=True)
            self.shape_window.set_section(face)
            self.views.select(self.compare_tab);self.head_only.set(face);self.refresh_models(True)
        else:
            self.shape_window.pack_forget();self.shape_window.refresh_overlay()
    @timed("Character resource inspection")
    def inspect(self,*_):
        if self.shared_body and getattr(self,'shared_ready',False):return
        r=self.selected();self.photos=[];self.preview.set(message='Select a mesh');self.canvas.pack_forget();self.images.pack(fill='both',expand=True)
        shared=self.shared_mode(r);body=bool(r and self.character.body_mesh_allowed(r));private=bool(r and (self.character.private_allowed(r) or body) and not shared);editable=bool(r and (r.editable or private or shared) and not self.future and not self.model_future)
        paintable=bool(r and r.kind=='texture' and editable)
        self.action_target.set('2  '+('Edit ' if (r.editable or private or shared) else 'View ')+resource_label(r).lower() if r else '2  Select an asset above');self.import_btn.configure(text='Import edited NIF…' if body else 'Import texture…');self.inspect_btn.state(['!disabled'] if r else ['disabled'])
        self.shared_btn.state(['!disabled'] if (self.character.shared_replacements or self.character.shared_meshes) and not self.future and not self.model_future and self.save_job is None else ['disabled']);self.import_btn.state(['!disabled'] if editable else ['disabled']);self.paint_btn.state(['!disabled'] if paintable else ['disabled'])
        changed=bool(r and (r in (self.character.shared_meshes if shared else self.character.private_meshes) if body else r.path in self.character.shared_replacements if shared else r in self.character.replacements or r in self.character.private_replacements))
        self.reset_btn.state(['!disabled'] if editable and changed else ['disabled']);self.remaster_btn.state(['!disabled'] if editable and r.kind=='texture' else ['disabled']);self.save_btn.refresh();self.export_btn.state(['!disabled'] if (hair_changed(self.character) or native_changed(self.character) or self.character.texture_only or self.character.remove_eyebrows or self.character.replacements or self.character.private_replacements or self.character.private_meshes) and not self.future and not self.project_npc else ['disabled'])
        self.update_project_buttons()
        self.detail.set((f'{resource_label(r)} · {r.row.source}\n{r.path}'+('\nPrivate race variant — verify FaceGen and race checks in-game.' if private and not r.editable else '')) if r else 'No resources in this category');name=getattr(self.character,'project_name',None) or self.character.row.name or self.character.row.edid
        self.edit_scope.set('Shared — affects ALL characters using this asset, not just this NPC.' if shared else f'Only {name} is affected.' if r and (r.editable or private) else 'View only — export the original mesh for external editing.' if r else 'Choose another category to find assets.')
        for l,v in zip(self.labels,self.sizes):l.configure(image='',text='No texture');v.set('')
        if not r or self.views.select()!=str(self.body) or self.model_future:return
        if r.kind=='model':
            self.images.pack_forget();self.canvas.pack(fill='both',expand=True)
            try:
                replacement=(self.character.shared_meshes if shared else self.character.private_meshes).get(r);self.preview.set(replacement[1] if replacement else self.character.library.load(r.path));self.detail.set(self.detail.get()+'\nReference mesh only — no skeleton pose or FaceGen morphs.')
            except Exception as exc:self.preview.set(message=str(exc))
            return
        for i,original in enumerate((True,False)):
            try:
                raw=self.read_texture(r,original);w,h=dimensions(raw);photo=tk.PhotoImage(master=self,data=image_bytes(raw,240),format='PPM');self.photos.append(photo);self.labels[i].configure(image=photo,text='');self.sizes[i].set(f'{w:,} × {h:,} • {len(raw)/1048576:.1f} MiB')
            except Exception as exc:self.labels[i].configure(image='',text=str(exc))
    def install_paint_support(self):
        if getattr(self,'paint_install',None):self.status.set('Installing optional face painting support…');return
        import sys
        if getattr(sys,'frozen',False):
            messagebox.showerror('Face painting support','NumPy is included in the packaged editor. Reinstall the complete release if it cannot be loaded.',parent=self);return
        if not messagebox.askyesno('Face painting support','Face painting needs NumPy in the ModTool Python environment. Install it now from PyPI? No game assets are uploaded.',parent=self):return
        import subprocess,sys
        def install():
            result=subprocess.run([sys.executable,'-m','pip','install','numpy>=1.26,<3'],capture_output=True,text=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if result.returncode:raise RuntimeError((result.stderr or result.stdout)[-1800:])
        self.status.set('Installing optional face painting support…');self.paint_install=track_future(self,'Installing face painting support…',self.studio.app.mesh_executor.submit(install))
        def check():
            self.paint_install_poll=None
            if not self.paint_install.done():self.paint_install_poll=self.after(150,check);return
            future=self.paint_install;self.paint_install=None
            try:
                future.result()
                import importlib;importlib.invalidate_caches()
                self.status.set('Face painting support installed.');self.paint_face()
            except Exception as exc:messagebox.showerror('Face painting setup',str(exc),parent=self)
        self.paint_install_poll=self.after(150,check)
    def paint_selected_texture(self):
        r=self.selected()
        if self.shared_body:return
        if not r or r.kind!='texture':
            self.status.set('Select an editable texture resource first.');return
        shared=self.shared_mode(r)
        editable=bool(r.editable or self.character.private_allowed(r) or shared)
        if not editable or self.future or self.model_future:
            self.status.set('This texture is not editable right now.');return
        try:
            from ftt.materials.texture_paint_ui import TexturePaintStudio
            raw=self.read_texture(r,False)
            current=[raw]
            def apply(result):
                c=self.character
                if r not in c.resources or self.future or self.model_future:raise ValueError('The original resource is no longer available or is loading. Reopen Texture Paint Studio.')
                latest=(c.shared_replacements.get(r.path) if shared else c.replacements.get(r) or c.private_replacements.get(r)) or c.texture(r,True)
                if latest!=current[0]:raise ValueError('This texture changed since the painter was opened. Reopen Texture Paint Studio to avoid overwriting newer edits.')
                (c.replace_shared if shared else c.replace_private if c.private_allowed(r) else c.replace)(r,result)
                current[0]=result
                self.status.set(resource_label(r)+': painted in 2D. Save to project or export when ready.')
                self.fill_resources();self.refresh_models()
            title='2D Texture Paint Studio — '+resource_label(r)
            existing=getattr(self,'texture_painter',None)
            if existing is not None and existing.winfo_exists():
                existing.lift();existing.focus_set();return
            self.texture_painter=TexturePaintStudio(self,raw,apply,title=title)
        except Exception as exc:messagebox.showerror('Texture painting',str(exc),parent=self)

    def paint_face(self):
        existing=getattr(self,'face_painter',None)
        if existing is not None and existing.winfo_exists():existing.lift();existing.focus_set();return
        if self.shared_body:return
        if self.future or self.model_future:
            self.status.set('Character resources are still loading. Try painting when loading finishes.');return
        if not self.models[1].renderer:
            messagebox.showerror('Face painting','Textured OpenGL preview is required for face painting.',parent=self);return
        try:
            try:from ftt.characters.face_paint_ui import FacePaintStudio
            except ModuleNotFoundError as exc:
                if exc.name!='numpy':raise
                self.install_paint_support();return
            self.shape_window.flush()
            c=self.character;r=next((r for r in c.resources if r.kind=='texture' and resource_label(r)=='Head texture'),None)
            if r is None or not (r.editable or c.private_allowed(r)):raise ValueError('This NPC has no editable head diffuse texture.')
            with processing(self,'Preparing face painting workspace…'):
                # Reuse the exact current head geometry and its mapped texture;
                # hair is hidden to give unobstructed access to the scalp.
                pieces=self.pieces
                if not any(p.label=='Head' for p in pieces):raise ValueError('No head mesh loaded. Choose an outfit that does not hide the head.')
                mesh,_,_=combine(c,pieces,True,True,True)
                ranges=[(a,n,k) for a,n,k,resource in getattr(mesh,'paint_head_ranges',[]) if resource==r]
                if not ranges or len({k for _,_,k in ranges})!=1:raise ValueError('Cannot identify a unique mapped head diffuse texture.')
                key=ranges[0][2];raw=c.texture(r);faces=[i for a,n,_ in ranges for i in range(a,a+n)]
                if mesh.textures[key]!=raw:raise ValueError('The displayed head texture differs from the editable resource. Reload the character first.')
                if len(set(mesh.uvs[i] for f in faces for i in mesh.faces[f]))<3:raise ValueError('Head has no usable texture coordinates.')
                from ftt.projects.project_characters import paint_archive
                try:archive=paint_archive(c,r,raw)
                except ValueError as exc:
                    if not messagebox.askyesno('Earlier painting layers',str(exc)+'\nStart a new layer stack from the current texture? Existing saved layers will be replaced only when you apply.',parent=self):return
                    archive=None
                expected=[raw]
                def apply(result,entry=None):
                    if r not in c.resources or self.future or self.model_future:raise ValueError('Character resources changed or are loading. Retry when ready.')
                    if c.texture(r)!=expected[0]:raise ValueError('The face texture changed in another editor. Reopen Face Texture Painting Studio.')
                    (c.replace_private if c.private_allowed(r) else c.replace)(r,result);expected[0]=result;c.face_paint_layers=entry
                    self.status.set('Face painting and editable layers applied. Save to project or export when ready.');self.fill_resources();self.refresh_models()
                self.face_painter=FacePaintStudio(self,mesh,r,raw,faces,key,apply,self.studio.app.mesh_executor,layer_archive=archive,project_apply=apply)
        except Exception as exc:messagebox.showerror('Face painting',str(exc),parent=self)
    def remaster_texture(self):
        r=self.selected()
        if not r or r.kind!='texture' or self.future or self.model_future:return
        shared=self.shared_mode(r)
        if not (r.editable or self.character.private_allowed(r) or shared):return
        if shared and not messagebox.askyesno('Shared texture','This replacement affects all users of the shared resource. Continue?',parent=self):return
        try:
            from texture_remaster_ui import RemasterDialog
            raw=self.read_texture(r,False)
            def apply(result):
                c=self.character
                if r not in c.resources or self.future or self.model_future:raise ValueError('The original resource is no longer available or is loading. Reopen Remaster Studio.')
                current=(c.shared_replacements.get(r.path) if shared else c.replacements.get(r) or c.private_replacements.get(r)) or c.texture(r,True)
                if current!=raw:raise ValueError('This texture changed since the remaster was opened. Reopen Remaster Studio to avoid overwriting newer edits.')
                (self.character.replace_shared if shared else self.character.replace_private if self.character.private_allowed(r) else self.character.replace)(r,result)
                w,h=dimensions(result);self.status.set(f'{r.label}: remastered to {w} × {h}. Save to project or export when ready.');self.fill_resources();self.refresh_models()
            try:original=self.read_texture(r,True)
            except (OSError,ValueError):original=None
            archive,archive_name=self.character.library.archived_texture(r.path)
            RemasterDialog(self,raw,apply,self.studio.app.mesh_executor,r.path,original_raw=original,archive_raw=archive,archive_name=archive_name,preferences_path=getattr(self.studio.app,'preferences_path',None))
        except Exception as exc:messagebox.showerror('Texture remaster',str(exc),parent=self)
    def replace(self):
        r=self.selected()
        if not r or self.future or self.model_future:return
        shared=self.shared_mode(r)
        if self.character.body_mesh_allowed(r):
            if not messagebox.askyesno('Import edited body mesh',('Shared: every user of the original mesh is affected. ' if shared else 'NPC-specific: a private race is created. ')+'Use a compatible skinned New Vegas NIF edited in an external tool. Skinning and animation cannot be validated here. Continue?',parent=self):return
            p=filedialog.askopenfilename(parent=self,title='Import edited body NIF',filetypes=[('New Vegas NIF','*.nif')])
            if not p:return
            try:
                from meshes import MAX_BYTES
                if Path(p).stat().st_size>MAX_BYTES:raise ValueError('Mesh exceeds size limit')
                with processing(self,'Importing edited NIF…'):self.character.replace_mesh(r,Path(p).read_bytes(),shared)
                self.status.set('Imported edited mesh; check comparison and export when ready.');self.fill_resources();self.refresh_models()
            except Exception as e:messagebox.showerror('Import mesh',str(e),parent=self)
            return
        if not (r.editable or self.character.private_allowed(r) or self.character.shared_allowed(r)):return
        if shared and not messagebox.askyesno('Shared texture','This texture is shared by multiple characters. Import a replacement for a separate global texture mod? The individual NPC export will not include it.',parent=self):return
        p=filedialog.askopenfilename(parent=self,title='Import replacement texture',filetypes=[('Image textures','*.dds *.png *.jpg *.jpeg')]);
        if not p:return
        self.status.set('Importing full-resolution texture…');self.future=track_future(self,'Importing full-resolution texture…',self.studio.app.mesh_executor.submit(import_texture,p));self.inspect();self.poll=self.after(100,lambda:self.finish_import(r,shared))
    def finish_import(self,r,shared=False):
        self.poll=None
        if not self.future:return
        if not self.future.done():self.poll=self.after(100,lambda:self.finish_import(r,shared));return
        future=self.future;self.future=None
        try:
            with processing(self,'Applying imported texture…'):
                raw=future.result();(self.character.replace_shared if shared else self.character.replace_private if self.character.private_allowed(r) else self.character.replace)(r,raw);w,h=dimensions(raw);self.status.set(f'{r.label}: {w} × {h} imported. Save to project when ready.');self.fill_resources()
        except Exception as exc:messagebox.showerror('Texture import',str(exc),parent=self);self.status.set('Import failed; original retained.')
        with processing(self,'Refreshing character preview…'):self.inspect();self.refresh_models()
    def reset(self):
        r=self.selected()
        if not r or self.future or self.model_future:return
        if self.character.body_mesh_allowed(r):(self.character.shared_meshes if self.shared_mode(r) else self.character.private_meshes).pop(r,None)
        elif self.shared_mode(r):self.character.shared_replacements.pop(r.path,None)
        else:
            self.character.replacements.pop(r,None);self.character.private_replacements.pop(r,None)
            from ftt.projects.project_characters import signature
            entry=getattr(self.character,'face_paint_layers',None)
            if entry and entry['resource']==signature(r):self.character.face_paint_layers=None
        self.fill_resources();self.refresh_models()
    def export_selection(self):
        r=self.selected()
        return (r.kind,r.path) if r else None
    def read_texture(self,r,original):
        if original:return self.character.texture(r,True)
        if self.shared_mode(r):
            return self.character.shared_replacements.get(r.path) or self.character.texture(r,True)
        # NPC-only mode must not accidentally export a shared draft.
        return self.character.replacements.get(r) or self.character.private_replacements.get(r) or self.character.texture(r,True)
    def read_export_resource(self,original):
        r=self.selected()
        if not r:return None
        return self.character.library.read_asset(r.path) if r.kind=='model' else self.read_texture(r,original)
    def save_original(self):
        r=self.selected()
        if r:self.save_btn.save(True,'nif' if r.kind=='model' else 'dds')
    def update_project_buttons(self):
        if not hasattr(self,'project_btn'):return
        pending=self.save_job is not None
        loading=bool(self.future or self.model_future)
        from ftt.characters.character_save import matches_state
        dirty=bool(getattr(getattr(self,'shape_window',None),'pending',None) is not None or not matches_state(self.character,self.saved_state,self.shared_body))
        self.draft_status.set('Saving…' if pending else 'Unsaved edits' if dirty else 'No unsaved edits')
        if hasattr(self,'facegen_toggle'):
            for button in (self.facegen_toggle,self.outfit_box,self.browse_outfit_btn):button.state(['disabled'] if loading else ['!disabled'])
        if hasattr(self,'playtest_btn'):self.playtest_btn.state(['disabled'] if pending or loading else ['!disabled'])
        for name in ('paint_3d_btn','face_paint_btn'):
            button=getattr(self,name,None)
            r=self.selected() if name=='paint_3d_btn' else None
            allowed=name=='face_paint_btn' or bool(r and resource_label(r)=='Head texture' and not self.shared_mode(r) and (r.editable or self.character.private_allowed(r)))
            if button is not None:button.state(['disabled'] if loading or not allowed else ['!disabled'])
        self.shared_btn.state(['!disabled'] if not pending and not loading and (self.character.shared_replacements or self.character.shared_meshes) else ['disabled'])
        if hasattr(self,'hair_btn'):self.hair_btn.state(['disabled'] if loading else ['!disabled'])
        if hasattr(self,'native_btn'):
            for button in (self.native_btn,self.native_color_btn,self.texture_only_btn,self.brows_btn):button.state(['disabled'] if loading else ['!disabled'])
        if pending:
            self.project_btn.state(['disabled']);self.export_btn.state(['disabled'])
            if hasattr(self,'fit_shared_btn'):self.fit_shared_btn.state(['disabled'])
            return
        if self.shared_body:
            self.project_btn.state(['disabled'] if loading else ['!disabled'])
            if hasattr(self,'fit_shared_btn'):self.fit_shared_btn.state(['disabled'] if loading else ['!disabled'])
            return
        c=self.character;active=bool(c.individual_body or hair_changed(c) or native_changed(c) or c.texture_only or c.remove_eyebrows or c.replacements or c.private_replacements or c.private_meshes or any(c.shape_values.values()) or sculpt_active(c) or outfit_corrections(c));shared=bool(c.shared_replacements or c.shared_meshes)
        self.export_btn.state(['!disabled'] if active and not self.project_npc and not self.future and not self.model_future else ['disabled'])
        self.project_btn.state(['!disabled'] if (active or shared or getattr(getattr(self,'shape_window',None),'pending',None) is not None or c.shape_regions or c.shape_masks or c.sculpt_strokes or self.project_key in self.studio.app.world.project_characters) and not self.future and not self.model_future else ['disabled'])
    def painting_ready(self):
        texture_painter=getattr(self,'texture_painter',None)
        if texture_painter is not None and texture_painter.winfo_exists() and texture_painter.dirty:
            texture_painter.lift();texture_painter.focus_set();self.status.set('Apply or discard pending 2D texture painting first.');return False
        painter=getattr(self,'face_painter',None)
        if painter is not None and painter.winfo_exists():
            painter.finish_stroke()
            if painter.job or painter.paint_jobs or painter.doc.revision!=painter.saved_revision:
                painter.lift();painter.status.set('Apply painting to character before saving or exporting.');self.status.set('Apply pending face painting first.');return False
        return True
    def save_playtest(self):
        return self.save_project(playtest=True)
    def save_project(self,playtest=False):
        if self.future or self.model_future or self.save_job is not None:
            self.status.set('Wait for the current character operation to finish before saving.');return False
        app=self.studio.app
        if not app.character_save_ready():return False
        if getattr(app,'master_loading',False):self.status.set('Wait for game data loading to finish before saving.');return False
        self.shape_window.flush()
        if not self.painting_ready():return False
        from ftt.characters.character_save import state,detach,start
        try:
            c=self.character;world=app.world;master=app.game_master
            if self.project_npc:
                from ftt.projects.project_npc_characters import verify
                c.project_name=verify(world,self.project_npc,{'project_design':c.project_design})['name']
            collection='shared_bodies' if self.shared_body else 'project_characters';key=self.shared_body or self.project_key
            baseline=getattr(world,collection).get(key)
            snapshot=detach(c);input_state=state(snapshot,self.shared_body)
            future=start(snapshot,self.shared_body,baseline)
            self.save_job=(future,world,master,collection,key,baseline,snapshot.index,input_state,playtest)
            app.pending_character_save=self
            self.save_cancelled=False;self.cancel_save_btn.pack(side='right',padx=4);self.cancel_save_btn.state(['!disabled'])
            track_future(self,'Generating character assets…',future)
            self.status.set('Generating saved meshes and armor in background. You can continue editing.');self.update_project_buttons();self.save_poll=self.after(60,self.finish_save)
            return True
        except Exception as exc:messagebox.showerror('Save character',str(exc),parent=self);return False
    def save_shared_body(self):
        return self.save_project()
    def cancel_save(self):
        if self.save_job is None:return
        self.save_cancelled=True;self.close_after_save=False;self.save_job[0].cancel()
        self.cancel_save_btn.state(['disabled']);self.status.set('Cancelling save; generated results will be discarded.')
    def release_save(self):
        app=self.studio.app
        if getattr(app,'pending_character_save',None) is self:app.pending_character_save=None
        self.save_job=None
    def finish_save(self):
        self.save_poll=None
        if self.save_job is None:return
        future,world,master,collection,key,baseline,index,input_state,playtest=self.save_job
        if not future.done():self.save_poll=self.after(60,self.finish_save);return
        from hitch_monitor import interacting,editor_priority
        if not self.save_cancelled and (interacting(self.studio.app) or editor_priority(self.studio.app)):
            self.save_poll=self.after(100,self.finish_save);return
        self.release_save();self.cancel_save_btn.pack_forget()
        committed=False
        try:
            if self.save_cancelled:self.status.set('Save cancelled. Project unchanged.');return
            from ftt.characters.character_save import commit,state
            saved=future.result();app=self.studio.app
            commit(app,world,master,index,collection,key,baseline,saved);committed=True
            # Do not mark edits made after the save began as saved, or overwrite them.
            painter=getattr(self,'face_painter',None)
            texture_painter=getattr(self,'texture_painter',None)
            paint_pending=bool(painter is not None and painter.winfo_exists() and (painter.job or painter.paint_jobs or painter.doc.revision!=painter.saved_revision)) or bool(texture_painter is not None and texture_painter.winfo_exists() and texture_painter.dirty)
            unchanged=(state(self.character,self.shared_body)==input_state and self.shape_window.pending is None and not self.future and not paint_pending)
            if not self.shared_body:
                input_state['individual_body']=saved['individual_body']
                if unchanged:
                    self.character.individual_body=saved['individual_body'];self.individual_body_var.set(saved['individual_body'])
            self.saved_state=input_state
            if saved.get('error'):
                self.status.set('Draft saved; export blocked: '+saved['error'])
                messagebox.showwarning('Draft saved; export blocked',saved['error']+'\nShape settings and resources were saved, but project export is blocked.',parent=self)
                return
            if self.shared_body:
                note=f"{len(saved['assets'])} body + {len(saved.get('outfit_assets',{}))} fitted outfit meshes."
            else:
                from core import walk
                from ftt.projects.project_characters import dec
                fitted=sum(r.typ=='ARMO' for r in walk(dec(saved['bundle']))) if saved.get('bundle') else 0
                note=f'Appearance saved; {fitted} individual fitted armor record(s). Changes need playtesting.'
            self.status.set('Committed to project; disk autosave queued. '+note+(' Newer edits are not saved yet.' if not unchanged else ''))
            if playtest and unchanged:app.playtest_dialog()
            elif playtest:self.status.set('Saved earlier settings. Save newer edits before playtesting.')
            if self.close_after_save and unchanged:self.close_after_save=False;self.close()
        except Exception as exc:
            self.status.set('Saved, but post-save update failed.' if committed else 'Save failed; check project state before retrying.');messagebox.showerror('Save character',str(exc),parent=self)
        finally:
            self.close_after_save=False
            if self.winfo_exists():self.update_project_buttons()
    @busy('Saving shared body to project…')
    def commit_shared_body(self,saved):
        from ftt.characters.shared_bodies import settings,validate
        from copy import copy
        app=self.studio.app;new=dict(app.world.shared_bodies)
        if saved['sliders'] or saved['regions'] or saved['masks']:new[self.shared_body]=saved
        else:new.pop(self.shared_body,None)
        candidate=copy(app.world);candidate.shared_bodies=new;validate(candidate)
        app.commit_character_entry('shared_bodies',self.shared_body,new.get(self.shared_body),'Save '+self.shared_body+' shared body');app.queue_project_autosave();self.saved_state={k:saved[k] for k in ('format','sliders','regions','masks')};self.update_project_buttons()
        report=saved.get('outfit_report',{});fits=len(saved.get('outfit_assets',{}));skips=len(report.get('skipped',{}))
        self.status.set('Committed to project; disk autosave queued. '+f"{len(saved['assets'])} body + {fits} fitted outfit meshes for next publish. "+(f'{skips} skipped; see fitting report.' if report else 'Outfits not fitted.'))
        return True
    def fit_shared_dialog(self):
        from ftt.characters.shared_bodies import capture,fit_outfits
        from copy import copy
        from threading import Event,Lock
        if self.model_future or self.save_job is not None or not self.studio.app.character_save_ready():return
        self.shape_window.flush();c=copy(self.character);c.shape_values=dict(c.shape_values);c.shape_regions=dict(c.shape_regions);c.shape_masks=list(c.shape_masks);c.library=MeshLibrary(c.library.root)
        from copy import deepcopy
        baseline=deepcopy(self.studio.app.world.shared_bodies.get(self.shared_body))
        d=EditorWindow(self);d.title('Fit shared '+self.shared_body+' outfits');d.geometry('650x400');hold_owner(d,self)
        f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True);ttk.Label(f,text='Fit shared clothing and armor',style='Section.TLabel').pack(anchor='w');ttk.Label(f,text='Uses the same mesh paths as the original outfits. Affects all wearers, including existing saves. Ambiguous or unsupported meshes are skipped.',wraplength=600).pack(anchor='w',pady=6)
        status=tk.StringVar(d,value='Preparing reference body…');ttk.Label(f,textvariable=status,wraplength=600).pack(anchor='w');bar=ttk.Progressbar(f,mode='determinate');bar.pack(fill='x',pady=6)
        report=tk.Text(f,bg='#10151b',fg='#dce4ed',wrap='word',height=8,state='disabled');report.pack(fill='both',expand=True)
        cancel=Event();lock=Lock();latest=[0,0,'Preparing reference body…']
        def progress(i,n,path):
            with lock:latest[:]=[i,n,path]
        def work():
            saved=capture(c,load_pieces(c)[0]);return fit_outfits(c,saved,cancel,progress)
        future=track_future(d,'Fitting shared outfits…',self.studio.app.mesh_executor.submit(work))
        def stop():
            if future.done():d.destroy()
            else:cancel.set();status.set('Canceling after current mesh…')
        btn=ttk.Button(f,text='Cancel',command=stop);btn.pack(side='right',pady=6);d.protocol('WM_DELETE_WINDOW',stop)
        def finish():
            if not d.winfo_exists():cancel.set();return
            if not future.done():
                if not cancel.is_set():
                    with lock:i,n,path=latest
                    bar.configure(maximum=max(1,n),value=i);status.set(f'{i} / {n} — {path}' if n else path)
                d.after(100,finish);return
            btn.configure(text='Close');bar.configure(value=bar.cget('maximum'))
            try:
                saved=future.result()
                if cancel.is_set():status.set('Canceled; project unchanged.');return
                if self.studio.app.world.shared_bodies.get(self.shared_body)!=baseline:
                    status.set('Shared body changed in another editor. Run fitting again; project unchanged.');return
                if not self.commit_shared_body(saved):return
                r=saved['outfit_report'];status.set(f"Saved: {len(saved['outfit_assets'])} fitted / {r['scanned']} unique outfit paths; {len(r['skipped'])} skipped. Republish to apply.")
                text='Unchanged meshes: '+str(r['unchanged'])+'\n\n'+('\n'.join(path+' — '+why for path,why in r['skipped'].items()) or 'No skipped meshes.')
                report.configure(state='normal');report.insert('1.0',text);report.configure(state='disabled')
            except InterruptedError:status.set('Canceled; project unchanged.')
            except Exception as exc:status.set('Fitting failed; project not updated: '+str(exc))
        d.bind('<Destroy>',lambda e:cancel.set() if e.widget is d else None,add='+');d.after(100,finish)
        return d
    def export(self):
        if self.future or self.model_future or self.save_job is not None or not self.painting_ready():return
        if getattr(self,'shape_window',None) and self.shape_window.winfo_exists():self.shape_window.flush()
        if (self.character.individual_body or self.character.texture_only or self.character.private_replacements or self.character.private_meshes or any(self.character.shape_values.values()) or sculpt_active(self.character)) and not messagebox.askyesno('Experimental private race','This mod creates a private race for the NPC. Shape sliders write experimental reference-body/head NIFs and fit directly carried body outfits. FaceGen may change or override the face geometry; race checks, skinning and animation need testing. Continue?',parent=self):return
        if outfit_corrections(self.character) and not messagebox.askyesno('Fitted outfit export','Export NPC-local fitted armor copies and update the matching carried inventory entries? Existing saves and animations require playtesting.',parent=self):return
        name='NVFMT_Character_'+self.character.token
        p=filedialog.asksaveasfilename(parent=self,initialfile=name+'.zip',defaultextension='.zip',filetypes=[('Mod ZIP','*.zip')]);
        if not p:return
        try:
            with processing(self,'Exporting NPC appearance…'):self.character.export(name,p)
            self.status.set('Exported NPC appearance. Install and enable the archive in your launcher.');messagebox.showinfo('Appearance exported','Install the ZIP with the NVForever launcher or a compatible mod manager. This overrides the selected NPC. Other NPCs retain their shared textures. '+('Native FaceGen coefficients are stored in the NPC record; verify the result in-game. ' if native_changed(self.character) else '')+('Private race and FaceGen compatibility require testing. Body shapes are baked into reference meshes and directly carried body outfits; leveled or dynamically equipped outfits are not fitted. FaceGen and animation may not match.' if self.character.texture_only or self.character.private_replacements or self.character.private_meshes or any(self.character.shape_values.values()) or sculpt_active(self.character) else ''),parent=self)
        except Exception as exc:messagebox.showerror('Export appearance',str(exc),parent=self)
    def export_shared(self):
        if self.future or self.model_future or self.save_job is not None or not self.painting_ready():return
        if not messagebox.askyesno('Export shared resources','This separate resource mod replaces original texture or mesh paths for every character using them. Preview sliders are not included. Continue?',parent=self):return
        p=filedialog.asksaveasfilename(parent=self,initialfile='NVFMT_Shared_'+self.character.token+'.zip',defaultextension='.zip',filetypes=[('Mod ZIP','*.zip')])
        if not p:return
        try:
            with processing(self,'Exporting shared resources…'):self.character.export_shared(p)
            self.status.set('Exported shared resource mod. Install with your launcher; no plugin required.')
        except Exception as exc:messagebox.showerror('Shared export',str(exc),parent=self)
    def destroyed(self,event):
        if event.widget is not self:return
        if getattr(self,'save_poll',None) is not None:
            try:self.after_cancel(self.save_poll)
            except tk.TclError:pass
            self.save_poll=None
        if getattr(self,'save_job',None) is not None:
            self.save_job[0].cancel();self.release_save()
        paint_poll=getattr(self,'paint_install_poll',None)
        if paint_poll is not None:
            try:self.after_cancel(paint_poll)
            except tk.TclError:pass
        if getattr(self,'paint_install',None):self.paint_install.cancel()
        if hasattr(self,'animation'):self.animation.stop(False)
        if self.poll is not None:
            try:self.after_cancel(self.poll)
            except tk.TclError:pass
            self.poll=None
        if self.future:self.future.cancel();self.future=None
        if self.model_poll is not None:
            try:self.after_cancel(self.model_poll)
            except tk.TclError:pass
            self.model_poll=None
        if self.model_future:self.model_future.cancel();self.model_future=None
    def close(self):
        if self.future:self.status.set('Texture import running. Wait for it to finish before closing.');return
        if self.save_job is not None:self.status.set('Character save running. Wait for completion or cancel the save before closing.');return
        texture_painter=getattr(self,'texture_painter',None)
        if texture_painter is not None and texture_painter.winfo_exists() and not texture_painter.close():return
        painter=getattr(self,'face_painter',None)
        if painter is not None and painter.winfo_exists() and not painter.close():return
        if getattr(self,'shape_window',None) and self.shape_window.winfo_exists():self.shape_window.flush()
        from ftt.characters.character_save import state
        if state(self.character,self.shared_body)!=self.saved_state:
            answer=messagebox.askyesnocancel('Unsaved character changes','Save these changes to the project before closing?',parent=self)
            if answer is None:return
            if answer:
                self.close_after_save=True
                if not self.save_project():self.close_after_save=False
                return
        if self.poll is not None:self.after_cancel(self.poll);self.poll=None
        if self.future:self.future.cancel()
        self.destroy()
