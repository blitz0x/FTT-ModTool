"""Project-owned original location workspace."""
import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
from copy import deepcopy
from original_locations import catalog,checked
from narrative import state
from vanilla_interior_ui import EmbeddedOriginalScene

class OriginalWorkspace(ttk.Frame):
    def __init__(self,workspace,cid):
        super().__init__(workspace.app);self.workspace=workspace;self.app=workspace.app;self.cid=cid;self.game_source=self.app.game_master;self.scene=None;self.actor=None;self.signature=None
        self.entry=catalog(self.app.game_master)[cid];self.ready=True
        try:checked(self.app.game_master,cid)
        except ValueError as e:self.ready=False;self.blocked=str(e)
        from original_scenery import sources
        self.scenery_ready=True
        try:sources(self.app.game_master,cid)
        except ValueError as e:self.scenery_ready=False;self.scenery_blocked=str(e)
        # Location tabs, NPC placement and Travel are owned by the shared workspace.
        # These variables retain only the selected identities, not a second toolbar.
        self.hint=tk.StringVar(self,value=('Original location · project-owned scenery edits' if self.scenery_ready else 'Preview only · '+self.scenery_blocked))
        self.choice=tk.StringVar(self);self.gate_choice=tk.StringVar(self)
        from original_focus import OriginalFocus
        self.focus=OriginalFocus(self)
        self.refresh();self.build_scene()
    @property
    def unplace_btn(self):return self.workspace.npcs.unplace_button
    def close_npc_drawer(self):
        if self.actor is not None:return self.explore()
        return True
    def open_game_preview(self):
        from game_preview import open_game_preview
        if self.busy():return None
        if self.actor is None and getattr(self.scene,"scene_edit",False):
            self.scene.commit_fields()
            if self.scene.fields_dirty:return None
        return open_game_preview(self.app,original=self)
    def movement(self):
        return self.app.controls_settings()
    def refresh(self):
        entries=state(self.app.world)['npcs']
        def here(d):
            p=d.get('placement') or {};return (p.get('world'),p.get('cell'))==(-1,self.cid)
        old=self.actors.get(self.choice.get(),self.actor) if hasattr(self,'actors') else self.actor
        self.actors={f"{d['name']} [{d['edid']}]"+(' · here' if here(d) else ' · elsewhere' if d.get('placement') else ''):k for k,d in sorted(entries.items(),key=lambda item:(not here(item[1]),item[1]['name'].casefold(),item[0])) if d['clone']}
        sig=tuple(self.actors.items())
        if sig!=self.signature:
            self.choice.set(next((n for n,k in self.actors.items() if k==old),next(iter(self.actors),'')));self.signature=sig
        self.refresh_npc_actions();self.refresh_gates()
    def refresh_npc_actions(self):
        controller=self.workspace.npcs
        if controller.enabled and self.workspace.visible_original():controller.refresh()
    def choose(self,e=None):
        if self.actor is not None:
            previous=self.actor
            if not self.edit():self.choice.set(next((n for n,k in self.actors.items() if k==previous),''))
        self.refresh_npc_actions()
    def edit(self):
        key=self.actors.get(self.choice.get())
        if not self.ready or not key or self.busy():return False
        if not self.confirm_leave():return False
        self.actor=key;self.workspace.npcs.open(key);self.build_scene(True);return True
    def toggle_npc(self):
        return self.explore() if self.actor is not None else self.edit()
    def focus_npc(self):
        if self.edit():self.scene.focus()
    def select_gate(self,slot,gate):
        self.refresh_gates();label=next((n for n,r in self.gate_rows.items() if r[:2]==(slot,gate)),None)
        if label is None:return False
        self.gate_choice.set(label);self.app.status.set('Connection selected · open Travel & connections to edit its doors and arrivals.');return True
    def unplace(self):
        key=self.actors.get(self.choice.get());a=self.app
        p=state(a.world)['npcs'].get(key,{}).get('placement') or {}
        if (p.get('world'),p.get('cell'))!=(-1,self.cid) or self.busy() or not self.confirm_leave():return
        from dark_dialogs import messagebox
        if not messagebox.askyesno('Unplace NPC','Remove this NPC from the location? Its appearance, quests and dialogue remain in the project.',parent=a):return
        from ftt.actors.npc_placement import set_placement
        try:s=set_placement(a.world,key,None)
        except ValueError as exc:a.status.set(str(exc));return
        a.snapshot_fields('Unplace NPC',shared=('narrative',));a.world.narrative=s;a.finish_edit();a.dirty=True;a.queue_project_autosave();self.reconcile()
    def explore(self):
        if self.busy() or not self.confirm_leave():return False
        self.actor=None;self.build_scene(True);return True
    def new(self):
        a=self.app
        if not self.ready or not a.select_workflow('NPCs & Quests'):return
        from narrative_ui import EditDialog
        return EditDialog(a.workflows.narrative_panel,'npcs',None,location=(-1,self.cid),guided=True)
    def refresh_gates(self):
        from ftt.travel.original_travel import local_gates,gate_label
        prev=self.gate_rows.get(self.gate_choice.get()) if hasattr(self,'gate_rows') else None
        self.gate_rows={gate_label(r):r for r in local_gates(self.app.world,self.app.game_master,self.cid)}
        from ftt.travel.original_home_links import links
        for slot,_,c,o,l in links(self.app.world):
            if l['cell']==self.cid:self.gate_rows[f"{c['name']} · Home door #{o['slot']:03}"]=(slot,('home',c['slot'],o['slot']))
        labels=list(self.gate_rows);chosen=next((n for n,r in self.gate_rows.items() if prev and r[:2]==prev[:2]),next(iter(self.gate_rows),''))
        if self.gate_choice.get()!=chosen:self.gate_choice.set(chosen)
    def connections(self):
        row=self.gate_rows.get(self.gate_choice.get())
        if not row:return self.app.workflows.show_connections()
        if self.busy() or not self.confirm_leave():return None
        a=self.app;slot,gate=row[:2]
        if not a.switch_exterior(slot):return None
        if isinstance(gate,tuple) and gate[0]=='home':return a.open_door_network(gate[1:],use_selection=False)
        win=a.open_door_network(use_selection=False)
        if win:
            win.show_vanilla()
            if win.vanilla.choose_slot(gate):return win
        return None
    def arrival_position(self):
        """Resolve the same selected original-location arrival used by Travel."""
        self.refresh_gates();row=self.gate_rows.get(self.gate_choice.get())
        if not row:return None
        from ftt.travel.arrival import vanilla_landing
        if len(row)>2:return vanilla_landing(row[3])
        from ftt.travel.original_home_links import links,arrivals
        for slot,_,cell,obj,link in links(self.app.world):
            if (slot,('home',cell['slot'],obj['slot']))==row[:2]:
                door=self.app.world.original_areas.get(str(self.cid),{}).get('objects',{}).get(link['object'])
                if door:return arrivals(cell,obj,link,door)[0]
        return None
    def edit_arrival(self):
        if self.gate_choice.get() not in self.gate_rows:return None
        win=self.connections()
        if win:
            if win.special_context and win.special_context[0]=='home':return win.edit_landing(1)
            picker=win.vanilla.open_interior()
            if picker:picker.select_landing();return picker
        return None
    def new_gate(self):
        if not self.ready or self.busy() or not self.confirm_leave():return None
        a=self.app;cid=self.cid
        win=a.open_door_network(use_selection=False)
        if win:
            win.show_vanilla()
            if win.vanilla.new_at_original(cid):return win
        return None
    def follow_gate(self):
        row=self.gate_rows.get(self.gate_choice.get())
        if not row:return False
        a=self.app;slot,gate=row[:2]
        if isinstance(gate,tuple) and gate[0]=='home':return self.workspace.open((slot,gate[1]))
        if not self.workspace.open((slot,-1)):return False
        from world_gates import get,gate_view
        from ftt.travel.arrival import anchor
        route,arrival=get(a.world,gate)
        if not route:return False
        x,y,off,_,_=anchor(gate_view(a.world,route,arrival));a.focus(x,y);a.view.camera.z=a.world.height(x,y)+off;a.select_generated(1000000+gate);a.request_redraw();return True
    def build_scene(self,keep_camera=False):
        a=self.app;name,kind,xy,_=self.entry;camera=None
        if self.focus.active:self.focus.exit()
        self.focus.cancel_jobs()
        if self.scene is not None:
            if keep_camera:camera=deepcopy(self.scene.camera)
            self.scene.destroy();self.scene=None
        moves={}
        from multiworld import worlds
        from world_gates import gates
        for w in worlds(a.world).values():
            for _,q,_ in gates(w):
                if xy is None and q.get('kind')!='mojave' and q['cell']==self.cid:moves.update(q.get('moves',{}))
        p=state(a.world)['npcs'].get(self.actor,{}).get('placement') or {}
        here=p.get('world')==-1 and p.get('cell')==self.cid
        vals={k:tk.StringVar(self,value=str(p[k]) if here and k in p else '160' if k=='distance' else '0' if k in ('angle','turn') else '') for k in ('x','y','z','angle','distance','turn')}
        route=SimpleNamespace(manager=self,app=a,embedded=True,npc_mode=True,preview_mode=self.actor is None,npc_name='',values=vals,labels={'cell':tk.StringVar(self,value=name)},moves=moves,manual_landing=None,accept_position=self.accept_position)
        route.npc_name=state(a.world)['npcs'].get(self.actor,{}).get('name','');route.markers=self.markers;route.npc_models=self.model_rows;route.npc_controller=self.workspace.npcs
        if self.actor is None and self.scenery_ready:
            from original_scenery_ui import OriginalSceneryScene
            route.preview_mode=False
            self.scene=OriginalSceneryScene(route,self.cid,mojave=xy)
        else:self.scene=EmbeddedOriginalScene(route,self.cid,None,mojave=xy)
        self.scene.canvas.bind('<Escape>',self.escape)
        self.scene.pack(fill='both',expand=True)
        if camera is not None:self.scene.camera=camera
        self.baseline=self.draft();self.scene.canvas.focus_set();self.scene.schedule()
    def accept_position(self,d):
        from ftt.actors.npc_placement import set_placement
        a=self.app;key=self.actor
        s=set_placement(a.world,key,(-1,self.cid),(d['x'],d['y'],d['offset']),d['angle'],master=a.game_master)
        if s==state(a.world):self.baseline=self.draft();return
        a.snapshot_fields('Place NPC in original location',shared=('narrative',));a.world.narrative=s;a.finish_edit();a.dirty=True;a.queue_project_autosave();self.baseline=self.draft();self.refresh()
    def model_rows(self,cam,door,cut_z):
        from ftt.actors.npc_world_preview import scene_rows
        from ftt.actors.npc_placement import local_actors
        w=self.app.world;controller=self.workspace.npcs
        if not controller.visible.get() or not controller.show_models.get():controller.models.begin_frame(());return [],{}
        actors=[(k,d,p) for k,d,p in local_actors(w,(-1,self.cid),self.app.game_master) if k!=self.actor]
        if self.actor and door:
            d=state(w)['npcs'].get(self.actor)
            if d:actors.append((self.actor,d,dict(x=door['x'],y=door['y'],z=door['offset'],angle=door['angle'])))
        return scene_rows(controller.models,w,(-1,self.cid),cam,self.actor or (controller.key if controller.active() else None),cut_z,actors)
    def markers(self):
        from ftt.actors.npc_placement import local_actors
        for k,d,p in local_actors(self.app.world,(-1,self.cid),self.app.game_master):
            if k!=self.actor:yield d['name'],p
    def draft(self):
        if not self.scene or self.actor is None:return None
        return tuple(self.scene.vars[k].get() for k in ('x','y','z','angle'))
    def confirm_leave(self):
        if self.actor is not None and getattr(self.scene,'fields_dirty',False):
            self.scene.commit_fields()
            if self.scene.fields_dirty:return False
        if self.actor is None and hasattr(self.scene,'commit_fields') and getattr(self.scene,'scene_edit',False):
            self.scene.commit_fields()
            if self.scene.fields_dirty:return False
        if self.actor is None or self.draft()==getattr(self,'baseline',None):return True
        from dark_dialogs import messagebox
        if not messagebox.askyesno('Unsaved NPC placement','Discard the uncommitted NPC position? Use NPC position to keep it in the project.',parent=self.app):return False
        # Revert the visual draft so hidden scenes cannot later overwrite it.
        for k,v in zip(('x','y','z','angle'),self.baseline):self.scene.vars[k].set(v)
        self.scene.refresh_fields();return True
    def reconcile(self):
        self.refresh()
        if self.actor is not None and self.actor not in state(self.app.world)['npcs']:
            self.actor=None;self.build_scene(True);return
        if self.actor is not None:
            # Undo / redo may have replaced the underlying saved placement.
            p=state(self.app.world)['npcs'].get(self.actor,{}).get('placement') or {}
            here=p.get('world')==-1 and p.get('cell')==self.cid
            for k in ('x','y','z','angle'):self.scene.vars[k].set(str(p[k]) if here else '0' if k=='angle' else '')
            self.baseline=self.draft();self.scene.refresh_fields()
        if hasattr(self.scene,'sync_from_project'):self.scene.sync_from_project()
        self.scene.schedule()
    def escape(self,event=None):
        if self.focus.active:
            if getattr(self.scene,'scene_edit',False) and self.scene.tool.get()=='Place':return self.scene.cancel_tool(event)
            if not self.busy():self.focus.exit()
            return 'break'
        if getattr(self.scene,'scene_edit',False):return self.scene.cancel_tool(event)
    def destroy(self):
        if self.focus.active:self.focus.exit()
        self.focus.close()
        super().destroy()
    def hide(self):
        if self.focus.active:self.focus.exit()
        self.pack_forget()
        if self.scene:self.scene.camera_keys.stop();self.scene.close_native()
    def busy(self):return bool(self.scene and (self.scene.drag or self.scene.object_drag or getattr(self.scene,"gesture_button",None)))
