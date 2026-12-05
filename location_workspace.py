"""Project location navigation; one live editor, stable world/cell identities.

The active world remains the sole mutable project context. Tabs store viewport
state, never copies of editable project records.
"""
from world_capacity import MAX_WORLD_SIZE, decode_generated_door
import tkinter as tk
from tkinter import ttk, font
import json, os
from session import atomic_text, encode
from diagnostics import log
from multiworld import worlds

CAMERA=('x','y','z','yaw','pitch','zoom','exaggeration')

# Placement is an armed operation tied to the current asset and location. Never
# restore a stale placement gesture simply by selecting another tab.
def tab_tool(tool):
    return 'Select' if tool in ('Place','Prefab') else tool

def camera_state(camera):
    return dict(camera={k:getattr(camera,k) for k in CAMERA},before_top=getattr(camera,'_before_top',None))

def restore_camera(camera,state):
    for k,v in state.get('camera',{}).items():setattr(camera,k,v)
    camera._before_top=state.get('before_top');camera.set_free_pitch(camera.free_pitch)

def capture_vars(scene,names):
    return {k:getattr(scene,k).get() for k in names if hasattr(scene,k)}

def restore_vars(scene,state):
    for k,v in state.get('controls',{}).items():
        if hasattr(scene,k):getattr(scene,k).set(v)

class LocationWorkspace:
    def __init__(self,app,pan):
        self.app=app;self.pan=pan;self.active=(app.world.world_slot,-1);self.opened=[self.active];self.states={};self.changing=False;self.original_editor=None;self.pending_active=None;self.tab_signature=None;self.reference=None;self._resume_timer=None
        self.empty=ttk.Frame(app,padding=32)
        ttk.Label(self.empty,text='Create your first location',style='Title.TLabel').pack(pady=(30,6))
        ttk.Label(self.empty,text='This project does not need an outdoor area. Start with any location, or return Home to create other content.',style='Hint.TLabel',wraplength=520,justify='center').pack(pady=(0,16))
        ttk.Button(self.empty,text='Create an outdoor area…',command=lambda:__import__('workflow_wizards').open_task(app,'exterior'),style='Accent.TButton').pack(pady=4)
        ttk.Button(self.empty,text='Create an indoor area…',command=lambda:__import__('workflow_wizards').open_task(app,'interior')).pack(pady=4)
        ttk.Button(self.empty,text='Browse original locations…',command=self.browse_original).pack(pady=4)
        ttk.Button(self.empty,text='Return to project Home',command=lambda:app.select_workflow('Home')).pack(pady=4)
        self.bar=ttk.Frame(app,padding=(9,2));self.tabs=ttk.Frame(self.bar);self.tabs.pack(side='left',fill='x',expand=True)
        right=self.right=ttk.Frame(self.bar);right.pack(side='right',before=self.tabs);ttk.Label(right,text='Locations').pack(side='left',padx=4)
        self.choice=ttk.Combobox(right,state='readonly',width=29);self.choice.pack(side='left');self.choice.bind('<<ComboboxSelected>>',self.choose)
        for event in ('<MouseWheel>','<Button-4>','<Button-5>'):self.choice.bind(event,lambda e:'break')
        app.tooltips.attach(self.choice,'Choose any project interior or exterior. Switching locations keeps edits in memory; autosave runs normally for actual edits.','Project locations')
        for text,fn in [('New location…',self.new_location),('Original areas…',self.browse_original),('Reference…',self.open_reference)]:
            b=app.button(right,text,fn,style='Compact.TButton');b.pack(side='left',padx=2)
        from ftt.actors.npc_placement import NPCPlacement
        self.npcs=NPCPlacement(self)
        self.npc_button=app.button(right,'NPCs ▸',self.toggle_npc,style='Compact.TButton');self.npc_button.pack(side='left',padx=2);app.tooltips.attach(self.npc_button,'Show or hide NPC placement tools for the current location.')
        visibility=ttk.Checkbutton(right,text='Show NPCs & enemies',variable=self.npcs.visible,command=self.npcs.toggle_visible)
        visibility.pack(side='left',padx=2)
        app.tooltips.attach(visibility,'Show the actors placed in this location, including residents, creatures and enemy spawns. Open NPCs to select an actor and edit its patrol.')
        self.model_toggle=self.npcs.model_toggle
        self.bar.bind('<Configure>',lambda e:self.refresh(),add='+');self.refresh()
    def open_reference(self):
        if self.busy():return
        if self.reference is None:
            from reference_scene import ReferenceDock
            self.reference=ReferenceDock(self)
        self.show_reference();self.reference.choose()
    def show_reference(self):
        r=self.reference
        if r is None or self.app.workflows.active!='World Builder':return
        if self.app.focus_view.active or (self.visible_original() and self.original_editor and self.original_editor.focus.active) or (self.visible_interior() and self.app.interior_window.fullscreen):return
        target=self.original_editor if self.visible_original() else self.app.interior_window if self.visible_interior() else self.pan
        if target is None or target.winfo_manager()!='pack':return
        r.configure(width=max(280,min(850,int(self.app.winfo_width()*r.width_fraction))))
        r.pack(side='right',fill='y',before=target,padx=(0,9),pady=(0,8));r.schedule()
    def close_reference(self):
        if self.reference is not None:
            self.reference.destroy();self.reference=None
    def hide_reference(self):
        if self.reference is not None:self.reference.pause();self.reference.pack_forget()
    def toggle_npc(self):
        return self.npcs.toggle()
    def browse_original(self):
        if not self.app.require_master():return
        from original_location_ui import OriginalLocationBrowser
        return OriginalLocationBrowser(self.app)
    def labels(self):
        result={}
        w=self.app.world
        for slot,v in sorted([(w.world_slot,vars(w)),*[(int(k),v) for k,v in w.other_worlds.items()]]):
            if not v.get('draft_anchor'):result[slot,-1]='Exterior · '+v['name']
            for c in v['interiors']:result[slot,c['slot']]='Interior · '+c['name']
        from original_locations import modified
        for row in modified(w,self.app.game_master).values():
            if row['cell'] is not None:result[-1,row['cell']]='Original '+row['kind'].lower()+' · '+row['name']
        return result
    def refresh(self):
        labels=self.labels();self.opened=[k for k in self.opened if k in labels or (k[0]==-1 and self.app.game_master is None)];self.states={k:v for k,v in self.states.items() if k in labels}
        if self.app.world.draft_anchor and self.active==(self.app.world.world_slot,-1):labels[self.active]='No exterior selected'
        if self.active[1]==-2 and self.active[0]==self.app.world.world_slot:
            labels[self.active]='Interior · New room'
        if self.active not in labels:
            was_original=self.visible_original()
            if was_original:self.hide_original()
            d=self.app.interior_window
            self.active=(self.app.world.world_slot,-2) if d and d.winfo_exists() and d.winfo_manager() else (self.app.world.world_slot,-1)
            if self.active[1]==-2:labels[self.active]='Interior · New room'
            elif self.app.world.draft_anchor:labels[self.active]='No exterior selected'
            if was_original and self.app.workflows.active=='World Builder':self.queue_resume()
        if not self.changing and not self.empty_active() and self.active[1]!=-2 and self.active not in self.opened and self.pending_active is None:self.opened.append(self.active)
        self.keys=list(labels);self.choice['values']=list(labels.values());self.choice.current(self.keys.index(self.active))
        if self.app.workflows.active=='World Builder' and hasattr(self.app.shell,'fullscreen_button') and not self.app.workflows.travel_visible():self.app.shell.fullscreen_button.state(['disabled'] if self.empty_active() else ['!disabled'])
        self.npc_button.state(['!disabled'] if not self.empty_active() else ['disabled'])
        self.npcs.refresh()
        if self.visible_original() and self.original_editor and self.original_editor.winfo_exists():self.original_editor.refresh()
        available=[k for k in self.opened if k in labels and not (self.empty_active() and k==self.active)]
        # Keep tab order, with an overflow menu for narrower windows.
        width=max(self.bar.winfo_width(),self.app.winfo_width())-self.right.winfo_reqwidth()-28
        tab_width=font.nametofont('TkDefaultFont').measure('M'*17)+50
        capacity=max(1,(width-65)//max(1,tab_width))
        signature=(self.active,tuple((k,labels[k]) for k in available),capacity)
        if signature==getattr(self,'signature',None):return
        self.signature=signature
        for w in self.tabs.winfo_children():w.destroy()
        if len(available)<=capacity:visible=available
        else:
            index=available.index(self.active) if self.active in available else 0
            start=max(0,min(index-capacity+1,len(available)-capacity))
            visible=available[start:start+capacity]
        self.tab_buttons={};self.tab_close_buttons={}
        if len(visible)<len(available):
            more=ttk.Menubutton(self.tabs,text='More ▾',style='Compact.TButton');more.pack(side='right',padx=2)
            menu=tk.Menu(more,tearoff=False);more.configure(menu=menu)
            for key in available:
                if key in visible:continue
                sub=tk.Menu(menu,tearoff=False);sub.add_command(label='Open',command=lambda k=key:self.open(k));sub.add_command(label='Close',command=lambda k=key:self.close_tab(k));menu.add_cascade(label=labels[key],menu=sub)
        for k in visible:
            # Show the location name first; the full type/world stays in the tooltip.
            full=labels[k].split(' · ',1)[-1].split(' / ')[0]
            label=full if len(full)<=20 else full[:19]+'…'
            frame=ttk.Frame(self.tabs);frame.pack(side='left',padx=(0,3))
            style='Accent.TButton' if k==self.active else 'Compact.TButton'
            b=ttk.Button(frame,text=label,command=lambda key=k:self.open(key),style=style);b.pack(side='left');self.tab_buttons[k]=b;self.app.tooltips.attach(b,labels[k])
            x=ttk.Button(frame,text='×',width=2,style=style,command=lambda key=k:self.close_tab(key));x.pack(side='left');self.tab_close_buttons[k]=x
            if len(available)==1 and k[1]==-1:x.state(['disabled'])
            self.app.tooltips.attach(x,'Close '+labels[k]+' (keeps the location and its edits)')
    def tab_file(self):
        return self.app.preferences_path.with_name('location_tabs.json')
    def tab_project_key(self):
        return os.path.normcase(str(self.app.project.resolve())) if self.app.project else ':recovery:'
    def read_tab_store(self):
        try:
            data=json.loads(self.tab_file().read_text(encoding='utf-8'))
            return data if isinstance(data,dict) else {}
        except (OSError,ValueError):return {}
    def remember_tabs(self):
        # Small per-user metadata only; never serialize the project for navigation.
        if self.changing:return
        key=self.tab_project_key();active=self.pending_active or self.active
        if active[1]==-2:active=(self.app.world.world_slot,-1)
        entry={'opened':[list(k) for k in self.opened if k[1]!=-2],'active':list(active)}
        signature=(key,entry)
        if signature==self.tab_signature:return
        try:
            data=self.read_tab_store();data[key]=entry;atomic_text(self.tab_file(),encode(data));self.tab_signature=signature
        except (OSError,ValueError) as exc:log.warning('Could not save location tabs: %s',exc)
    def load_tabs(self, fresh=False):
        data={} if fresh else self.read_tab_store().get(self.tab_project_key(),{})
        if not isinstance(data,dict):data={}
        labels=self.labels()
        def valid(k):
            return isinstance(k,list) and len(k)==2 and all(type(v) is int for v in k) and (tuple(k) in labels or (k[0]==-1 and 0<k[1]<=0xffffffff and self.app.game_master is None))
        raw=data.get('opened',[]);self.opened=list(dict.fromkeys(tuple(k) for k in raw if valid(k))) if isinstance(raw,list) else []
        fallback=(self.app.world.world_slot,-1)
        self.active=fallback
        target=data.get('active');target=tuple(target) if valid(target) else (self.opened[-1] if self.opened else fallback)
        if target not in self.opened:self.opened.append(target)
        self.pending_active=target if target!=self.active else None
        # The loaded tab entry already represents the persisted state. Avoid
        # rewriting it during startup unless normalization or restoration changes it.
        self.tab_signature=(self.tab_project_key(),data) if not fresh else None;self.signature=None
        if self.app.workflows.active=='World Builder' and not self.app.workflows.travel_visible():self.restore_active_tab()
        self.refresh();self.remember_tabs()
    def restore_active_tab(self):
        key=self.pending_active
        if self.changing or key is None:return
        if (key[0]==-1 or key[1]!=-1) and not self.app.game_master:return
        if key not in self.labels():self.pending_active=None;self.refresh();self.remember_tabs();return
        if not self.open(key):
            self.pending_active=key
    def master_ready(self):
        if self.app.workflows.active=='World Builder' and not self.app.workflows.travel_visible():self.restore_active_tab()
        self.refresh();self.remember_tabs()
    def choose(self,e=None):
        i=self.choice.current()
        if i>=0 and self.keys[i][1]!=-2:self.open(self.keys[i])
    def show_bar(self):
        if self.app.workflows.travel_visible():return
        if not self.bar.winfo_manager():
            # The world pan and the embedded frame are siblings of the strip.
            sibling=next((w for w in (self.pan,self.app.interior_window,self.original_editor) if w is not None and w.winfo_exists() and w.winfo_manager()=='pack'),None)
            opts=dict(fill='x')
            if sibling is not None:opts['before']=sibling
            self.bar.pack(**opts)
        self.refresh()
        if not self.empty_active():self.npcs.show()
    def empty_active(self):return self.app.world.draft_anchor and self.active==(self.app.world.world_slot,-1)
    def visible_original(self):return self.active[0]==-1
    def visible_interior(self):return not self.visible_original() and self.active[1]!=-1 and self.app.interior_window is not None and self.app.interior_window.winfo_exists()
    def busy(self):
        a=self.app;d=a.interior_window
        if self.empty_active():return
        if self.visible_original():return bool(self.original_editor and self.original_editor.busy())
        return bool(a.camera_keyboard_busy() or (d and d.winfo_exists() and d.drag))
    def capture(self):
        a=self.app;d=a.interior_window
        if self.visible_original():
            if self.original_editor and self.original_editor.cid==self.active[1]:
                d=self.original_editor.scene
                state=dict(**camera_state(d.camera),view=d.view_mode.get(),selected=list(d.selection_keys()) if hasattr(d,'selection_keys') else [],primary=getattr(d,'selected',None),tool=tab_tool(d.tool.get()),controls=capture_vars(d,('plane','mode','cut','cut_height','wire','light_preview','night','doors','axis','show_disabled')))
                state['camera']['extent']=d.camera.extent
                self.states[self.active]=state
            return
        if self.active[0]!=a.world.world_slot:return
        if self.active[1]!=-1 and d and d.winfo_exists() and d.cell_slot==self.active[1]:
            self.states[self.active]=dict(**camera_state(d.camera),selected=d.obj_slot,group=list(d.selection_keys()),tool=tab_tool(d.tool.get()),controls=capture_vars(d,('plane','cut','cut_height','show_door_markers','show_navmesh','light_preview','wire','rotate_axis')))
        elif self.active[1]==-1:
            self.states[self.active]=dict(**camera_state(a.view.camera),selected=[a.world.objects[i]['slot'] for i in a.selected_indices()],primary=a.world.objects[a.selected]['slot'] if a.selected in a.selected_indices() else None,generated=a.generated_selection,tool=tab_tool(a.tool.get()),controls=capture_vars(a,('mode','wire','road_show','light_preview','night_lighting','show_door_markers','water_visible','water_grid','rotate_axis')))
    def cancel_reference_group(self):
        from reference_scene import cancel_group
        cancel_group(self.app);cancel_group(self.app.interior_window)
        if self.app.tool.get()=='Prefab':self.app.prefab_cancel()
        if self.original_editor:cancel_group(self.original_editor.scene)
    def hide(self):
        self.cancel_resume()
        d=self.app.interior_window
        if d and d.winfo_exists() and d.fullscreen:d.focus_mode.exit()
        self.cancel_reference_group();self.hide_reference();self.capture();self.hide_original();self.npcs.hide();self.bar.pack_forget();self.pan.pack_forget();self.empty.pack_forget()
        if d and d.winfo_exists():d.clear_keys();d.pack_forget()
        if self.app.view.direct:self.app.view.direct.hide()
    def cancel_resume(self):
        if self._resume_timer is not None:
            self.app.after_cancel(self._resume_timer);self._resume_timer=None
    def queue_resume(self):
        if self._resume_timer is None:
            self._resume_timer=self.app.after_idle(self._resume_if_visible)
    def _resume_if_visible(self):
        self._resume_timer=None
        if self.app.workflows.active=='World Builder':self.resume()
    def resume(self):
        if self.app.workflows.travel_visible():return
        self.restore_active_tab()
        if self.empty_active() and not self.changing and self.pending_active is None:
            keys=self.labels()
            target=next((k for k in keys if k[0]>=0 and k[1]==-1),None) or next((k for k in keys if self.app.game_master),None)
            if target is not None and self.open(target):return
        self.show_bar()
        if self.visible_original():self.show_original(self.active[1])
        elif self.visible_interior():self.show_interior(self.app.interior_window)
        else:self.show_exterior()
    def show_interior(self,d):
        if self.app.workflows.active!='World Builder' or self.app.workflows.travel_visible():return
        if self.app.focus_view.active:self.app.focus_view.exit()
        self.hide_original();self.app.camera_keys.stop();self.pan.pack_forget();self.empty.pack_forget()
        if self.app.view.direct:self.app.view.direct.hide()
        self.show_bar();d.pack(fill='both',expand=True,padx=9,pady=(0,8));d.schedule();self.show_reference()
    def show_exterior(self):
        a=self.app;self.hide_original();self.active=(a.world.world_slot,-1)
        d=a.interior_window
        if d and d.winfo_exists():
            if d.fullscreen:d.focus_mode.exit()
            d.clear_keys();d.pack_forget()
        if a.workflows.active=='World Builder' and not a.workflows.travel_visible():
            self.show_bar()
            if self.empty_active():
                self.pan.pack_forget();self.npcs.hide();self.hide_reference();self.empty.pack(fill='both',expand=True)
                if a.view.direct:a.view.direct.hide()
            else:
                self.empty.pack_forget();self.pan.pack(fill='both',expand=True,padx=9,pady=(0,8));a.request_redraw();a.canvas.focus_set();self.show_reference()
        self.refresh()
    def release_editor(self,d):
        if d.fullscreen:d.focus_mode.exit()
        self.capture();d.pack_forget();self.active=(self.app.world.world_slot,-1)
    def editor_refreshed(self,d):
        if not self.changing and not self.visible_original() and self.active[1]!=-1 and d.cell_slot!=self.active[1]:self.adopt_interior(d)
        else:self.refresh()
    def adopt_interior(self,d):
        self.active=(self.app.world.world_slot,d.cell_slot if d.cell_slot is not None else -2)
        self.refresh()
        self.show_interior(d);self.remember_tabs()
    def open(self,key):
        a=self.app
        if self.changing:return False
        if key not in self.labels():return False
        if key[0]==-1 and not a.game_master:
            a.status.set('Original location will be available after game data loads.');return False
        if self.busy():a.status.set('Finish the active editing gesture before switching locations.');self.refresh();return False
        if self.visible_original() and self.original_editor and not self.original_editor.confirm_leave():return False
        if key!=self.active:
            self.cancel_reference_group();a.mesh_deferred.clear()
            scene=self.original_editor.scene if self.visible_original() and self.original_editor else a.interior_window if self.visible_interior() else a
            if scene is not None and getattr(scene,'scene_edit',True) and scene.tool.get()=='Place':scene.tool.set('Select')
        self.capture();a.end_stroke();a.finish_edit();self.changing=True;self.pending_active=None
        try:
            if a.focus_view.active:a.focus_view.exit()
            if a.interior_window and a.interior_window.fullscreen:a.interior_window.focus_mode.exit()
            if not a.select_workflow('World Builder'):return False
            if key[0]==-1:
                from original_locations import catalog
                if key[1] not in catalog(a.game_master):a.status.set('Original location is unavailable. Load the game Data folder.');return False
                self.active=key
                try:self.show_original(key[1])
                except (ValueError,OSError,TypeError) as exc:self.show_exterior();a.error(exc);return False
                if key not in self.opened:self.opened.append(key)
                return True
            self.hide_original()
            if key[0]!=a.world.world_slot and not a.switch_exterior(key[0]):return False
            self.active=key;state=self.states.get(key,{})
            if key[1]==-1:
                self.show_exterior()
                if state:
                    restore_camera(a.view.camera,state)
                    slots={o['slot']:i for i,o in enumerate(a.world.objects)}
                    a.select_many([slots[k] for k in state.get('selected',[]) if k in slots],slots.get(state.get('primary')))
                    a.generated_selection=state.get('generated');a.tool.set(state.get('tool','Select'));restore_vars(a,state);a.refresh_objects()
                a.sync_height_view()
            else:
                d=self.ensure_editor()
                if d is None:self.show_exterior();return False
                d.cell_slot=key[1];d.select_many(state.get('group',[state.get('selected')]),state.get('selected'));d.tool.set(state.get('tool','Select'));d.refresh();d.fit()
                if d.obj_slot is not None and not d.obj():d.obj_slot=None;d.refresh()
                if state:restore_camera(d.camera,state);restore_vars(d,state)
                else:
                    d.camera._before_top=None
                    if d.camera.pitch==90:d.camera.yaw,d.camera.pitch=-35,38
                    d.plane.set('0');d.cut.set(False);d.cut_height.set('180');d.show_door_markers.set(True);d.show_navmesh.set(True);d.wire.set(False)
                self.show_interior(d);d.canvas.focus_set()
            if key not in self.opened:self.opened.append(key)
            if self.npcs.active():self.npcs.prepare_scene()
            self.refresh();return True
        finally:
            self.changing=False;self.refresh();self.remember_tabs()
    def hide_original(self):
        if self.original_editor and self.original_editor.winfo_exists():self.original_editor.hide()
    def show_original(self,cid):
        a=self.app
        if a.workflows.active!='World Builder' or a.workflows.travel_visible():return
        if self.original_editor and self.original_editor.focus.active:self.original_editor.focus.exit()
        a.camera_keys.stop();self.pan.pack_forget();self.empty.pack_forget();self.npcs.hide()
        if a.view.direct:a.view.direct.hide()
        d=a.interior_window
        if d and d.winfo_exists():
            if d.fullscreen:d.focus_mode.exit()
            d.clear_keys();d.pack_forget()
        if self.original_editor and (self.original_editor.cid!=cid or self.original_editor.game_source is not a.game_master):
            self.original_editor.destroy();self.original_editor=None
        if self.original_editor is None:
            from original_workspace import OriginalWorkspace
            from processing import processing
            with processing(a,'Opening original location…'):self.original_editor=OriginalWorkspace(self,cid)
            saved=self.states.get((-1,cid),{});scene=self.original_editor.scene
            if saved:
                restore_camera(scene.camera,saved)
                if scene.original_exterior_shell:scene.view_mode.set(saved.get('view','3D terrain'))
                restore_vars(scene,saved)
                if getattr(scene,'scene_edit',False):scene.tool.set(saved.get('tool','Select'))
                if hasattr(scene,'select_many'):scene.select_many(saved.get('selected',[]),saved.get('primary'))
        self.npcs.signature=None;self.original_editor.reconcile();self.show_bar();self.original_editor.pack(fill='both',expand=True,padx=9,pady=(0,8));self.original_editor.scene.canvas.focus_set();self.original_editor.scene.schedule();self.refresh();
        if self.npcs.active():self.npcs.prepare_scene()
        self.show_reference()
    def ensure_editor(self):
        a=self.app
        if not a.require_master():return None
        d=a.interior_window
        if d is None or not d.winfo_exists():
            from interior_ui import EmbeddedInteriorEditor
            from processing import processing
            with processing(a,'Preparing interior editor…'):
                a.interior_window=EmbeddedInteriorEditor(a);d=a.interior_window
        return d
    def open_interiors(self,slot=None):
        a=self.app
        if not a.require_master():return None
        if self.busy():return None
        if not a.select_workflow('World Builder'):return None
        if slot is None:
            d=a.interior_window;slot=d.cell_slot if d and d.winfo_exists() else (a.world.interiors[0]['slot'] if a.world.interiors else None)
        if slot is not None:return a.interior_window if self.open((a.world.world_slot,slot)) else None
        self.capture();d=self.ensure_editor();self.active=(a.world.world_slot,-2);self.show_interior(d);d.canvas.focus_set();return d
    def new_location(self,default=None,on_created=None,guided=False, *, exterior_only=False):
        from location_creation import NewLocation
        if self.busy():return None
        return NewLocation(self,default or ('Interior' if self.visible_interior() else 'Exterior'),on_created,guided=guided,exterior_only=exterior_only)
    def new_interior(self):
        # Compatibility entry point; both types are available in the same dialog.
        return self.new_location('Interior')
    def create_interior(self,name,objects=None,*,spawn=None,ambient=None):
        from copy import copy
        from interiors import new_cell,required_extent,expand
        from processing import processing
        a=self.app
        if self.busy() or not a.require_master():return False
        a.end_stroke();a.finish_edit();a.settings()
        with processing(a,'Creating interior…'):
            c=new_cell(a.world,name.strip());c['objects']=list(objects or [])
            if spawn is not None:c['spawn']=list(spawn)
            if ambient is not None:c['ambient']=ambient
            expand(c,required_extent(c['objects'],c['spawn']))
            from ftt.navigation.auto_interior_nav import seed
            nav_note=seed(c,a.game_master,a.world) if objects else ''
            candidate=copy(a.world);candidate.interiors=[*a.world.interiors,c];candidate.validate()
            self.capture();a.snapshot_scene('Create interior');a.world.interiors.append(c);a.finish_edit();a.dirty=True
            opened=self.open((a.world.world_slot,c['slot']))
        a.status.set('Created interior: '+c['name']+('' if opened else ' · Open from Locations')+(' · '+nav_note if nav_note else ''));return True
    def create_exterior(self,name,edid,size,seed,relief,texture=None,*,size_y=None):
        from multiworld import add
        from processing import processing
        a=self.app
        if self.busy():return False
        if not 1<=size<=MAX_WORLD_SIZE or not 0<=relief<=3000:raise ValueError('Size must be 1–64 cells and relief 0–3000 units.')
        if texture is None:
            from location_creation import ground_materials
            _,preferred=ground_materials(a.game_master);texture=preferred.id if preferred else 0
        elif not a.game_master or texture not in a.game_master.entries or a.game_master.entries[texture].typ!='LTEX':
            raise ValueError('The selected ground texture is no longer available. Choose another material.')
        a.end_stroke();a.finish_edit();a.settings()
        with processing(a,'Creating exterior…'):
            candidate=add(a.world,name,edid,size,seed,relief,texture=texture,**({'size_y':size_y} if size_y is not None else {}))
            if not a.prepare_location_change():return False
            a.snapshot('Create exterior');a.activate_exterior(candidate);a.finish_edit();a.dirty=True
            if texture:a.land_textured.set(True);a.switch_landscape()
            a.select_workflow('World Builder');self.show_exterior();self.remember_tabs();a.queue_project_autosave()
        return True
    def close_tab(self,key=None):
        key=self.active if key is None else key
        if key not in self.opened and key!=self.active:return False
        if key!=self.active:
            self.opened=[k for k in self.opened if k!=key];self.states.pop(key,None)
            if self.pending_active==key:self.pending_active=None
            self.refresh();self.remember_tabs();return True
        if self.busy():return False
        if key[1]==-1 and len(self.opened)<=1:return False
        index=self.opened.index(key) if key in self.opened else len(self.opened)
        candidates=[k for k in self.opened if k!=key and k in self.labels() and (k[0]!=-1 or self.app.game_master)]
        target=candidates[min(index,len(candidates)-1)] if candidates else (self.app.world.world_slot,-1)
        if target==key:return False
        if not self.open(target):return False
        self.opened=[k for k in self.opened if k!=key];self.states.pop(key,None);self.refresh();self.remember_tabs();return True
    def reset(self):
        self.cancel_resume();self.close_reference()
        if self.original_editor:self.original_editor.destroy();self.original_editor=None
        self.npcs.close();self.npcs.key=None;self.states.clear();self.pending_active=None;self.tab_signature=None;self.active=(self.app.world.world_slot,-1);self.opened=[self.active];self.refresh()
    def follow_selected(self):
        a=self.app;d=a.interior_window
        if self.visible_original():return self.original_editor.follow_gate()
        if not self.visible_interior() and a.generated_object():
            o=a.generated_object();slot=o['slot']
            if slot>=1000000:
                from world_gates import get
                from ftt.travel.original_travel import original_cell
                world_slot=a.world.world_slot;gate=slot-1000000;route,_=get(a.world,gate)
                cid=original_cell(a.game_master,route) if route else None
                if cid is None:a.status.set('The original destination is unavailable.');return False
                if not self.open((-1,cid)):return False
                editor=self.original_editor
                if editor.actor is not None and not editor.explore():return False
                editor.select_gate(world_slot,gate)
                scene=editor.scene;scene.camera.x,scene.camera.y,scene.camera.z=(route[k] for k in ('x','y','z'));scene.schedule();return True
            cell,door=decode_generated_door(slot)
            if self.open((a.world.world_slot,cell)):a.focus_door((cell,door));return True
            return False
        if self.visible_interior() and len(d.selection_keys())>1:a.status.set('Select one connected door first.');return False
        if self.visible_interior() and d.obj() and d.obj().get('link'):
            from world_gates import linked_exterior_object
            o=linked_exterior_object(d.cell(),d.obj());slot=a.world.world_slot
            if not self.open((slot,-1)):return False
            a.select_generated(o['slot']);a.focus_object();return True
        if self.visible_interior() and d.obj():key=(d.cell_slot,d.obj_slot)
        elif not self.visible_interior() and a.selected is not None:key=(-1,a.world.objects[a.selected]['slot'])
        else:a.status.set('Select a connected door first.');return False
        from ftt.travel.door_network import pairs
        peer=pairs(a.world).get(key)
        if peer:destination=(a.world.world_slot,*peer[0])
        else:
            src=(a.world.world_slot,*key);destination=None
            for link in a.world.cross_links:
                for side,other in (('a','b'),('b','a')):
                    if tuple(link[side])==src:destination=tuple(link[other]);break
        if destination is None:a.status.set('No linked project location for this door. Use Travel & connections to link it.');return False
        if self.open(destination[:2]):a.focus_door(destination[1:]);return True
        return False
