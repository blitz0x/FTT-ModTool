"""Visual placement of project NPC references, independent of scenery tools."""
from interiors import location_extent
import math
from copy import copy,deepcopy
import tkinter as tk
from tkinter import ttk
from narrative import state,validate
from multiworld import worlds


def placement_record(world,location,xyz,angle=0,master=None):
    """Canonical placement for both wizard and World Builder. Exterior project Z is relative."""
    if location is None:return None
    slot,cell=location;x,y,z=map(float,xyz);angle=float(angle)
    if not all(map(math.isfinite,(x,y,z,angle))):raise ValueError('Position must be finite.')
    p=dict(world=slot,cell=cell,x=x,y=y,z=z,angle=angle%360)
    if slot==-1:
        from original_locations import validate_position
        v=validate_position(master,cell,x,y,z,angle)
        if v[2] is not None:p['grid']=list(v[2])
    else:
        w=worlds(world).get(slot)
        if w is None or (cell==-1 and w.draft_anchor) or (cell!=-1 and not any(c['slot']==cell for c in w.interiors)):raise ValueError('Select a saved project location first.')
        extent=w.size*4096 if cell==-1 else location_extent(w,cell)
        if not (0<=x<extent and 0<=y<(w.extent[1] if cell==-1 else extent)):raise ValueError('Position is outside the editable location.')
    return p


def terrain_height(terrain,x,y):
    """Sample the actual two LAND triangles, not the mesh bounding-box midpoint."""
    mesh,obj=terrain;u=(x-obj['x'])/128;v=(y-obj['y'])/128
    width=round((mesh.bounds[0][1]-mesh.bounds[0][0])/128)+1
    height=len(mesh.vertices)//width
    if width<2 or height<2 or not 0<=u<=width-1 or not 0<=v<=height-1:return None
    i=min(width-2,int(u));j=min(height-2,int(v));a=u-i;b=v-j
    verts=mesh.vertices;k=j*width+i
    z0,z1,z2,z3=(verts[n][2] for n in (k,k+1,k+width,k+width+1))
    return obj['offset']+(z0+(z1-z0)*a+(z3-z1)*b if a>=b else z0+(z3-z2)*a+(z2-z0)*b)


def height_warning(world,p,master=None,cache=None):
    """Warn conservatively about buried actors, never auto-change existing placements."""
    if not p:return None
    if p['world']!=-1:
        if p['cell']==-1 and p['z'] < -64:return 'NPC starts more than 64 units below terrain. Locate and move the NPC onto a surface.'
        return None
    if not p.get('grid') or master is None:return None
    cid=p['cell'];cache={} if cache is None else cache
    if cid not in cache:
        from vanilla_interior import load_mojave_scene
        try:
            _,_,mesh,obj=load_mojave_scene(master,tuple(p['grid']),landscape=world.original_areas.get(str(cid),{}).get('landscape'));cache[cid]=(mesh,obj)
        except (OSError,ValueError,KeyError,TypeError,AttributeError):cache[cid]=None
    terrain=cache[cid]
    if terrain is not None:
        z=terrain_height(terrain,p['x'],p['y'])
        if z is not None and p['z']<z-64:return f'NPC starts {z-p["z"]:.0f} units below terrain. Locate and move the NPC onto a surface (or verify an intentional underground placement).'
    return None


def placement_warnings(world,master):
    cache={};result=[]
    for d in state(world)['npcs'].values():
        if d.get('clone') and (warning:=height_warning(world,d.get('placement'),master,cache)):
            result.append(d['name']+': '+warning)
    return result


def set_placement(world,key,location,xyz=None,angle=0,master=None):
    """Return validated narrative state; never mutate the live project."""
    s=deepcopy(state(world));d=s['npcs'].get(key)
    if not d or not d['clone']:raise ValueError('Select a new project NPC, not an original-game actor.')
    d['placement']=placement_record(world,location,xyz,angle,master)
    candidate=copy(world);candidate.narrative=s;validate(candidate);return s


def local_actors(world,location,master=None):
    if location[0]==-1 and master is not None:
        from ftt.actors.placed_population import local
        for key,d in local(master,location[1]).items():yield key,d,d['placement']
    for key,d in state(world)['npcs'].items():
        p=d.get('placement')
        if d['clone'] and p and (p['world'],p['cell'])==location:yield key,d,p


class NPCPlacement:
    def __init__(self,workspace):
        self.workspace=workspace;self.app=workspace.app;self.enabled=False;self.key=None;self.mode='Select';self.signature=None
        a=self.app;from ftt.actors.npc_world_preview import PreviewCache
        self.models=PreviewCache(a,self.redraw);self.model_rows=[];self.model_messages={};self.model_hits=[]
        from preferences import read_settings
        self.show_models=tk.BooleanVar(a,value=read_settings(a.preferences_path).get('npc_world_models',True));self.frame=ttk.Frame(a,padding=(10,3));self.label=tk.StringVar(a,value='');self.mode_var=tk.StringVar(a,value='Select');self.values={};self.fields={}
        from scene_toolbar import FlowBar
        bar=FlowBar(self.frame);bar.pack(fill='x');g=bar.group()
        ttk.Label(g,text='NPC placement',style='Title.TLabel').pack(side='left',padx=(0,6));self.combo=ttk.Combobox(g,state='readonly',width=27);self.combo.pack(side='left');self.combo.bind('<<ComboboxSelected>>',self.choose)
        for seq in ('<MouseWheel>','<Button-4>','<Button-5>'):self.combo.bind(seq,lambda e:'break')
        tools=bar.group();self.buttons={}
        for mode in ('Select','Place / Move','Face toward'):
            b=ttk.Radiobutton(tools,text=mode,variable=self.mode_var,value=mode,command=lambda m=mode:self.set_mode(m));b.pack(side='left',padx=3);self.buttons[mode]=b
        g=bar.group()
        for k,title in [('x','X'),('y','Y'),('z','Z'),('angle','Facing°')]:
            ttk.Label(g,text=title).pack(side='left',padx=(3,1));v=self.fields[k]=tk.StringVar(a);e=ttk.Entry(g,textvariable=v,width=7);e.pack(side='left');e.bind('<Return>',lambda e:self.apply());a.tooltips.attach(e,'Custom exterior Z is above terrain. Interior and original-game Z are absolute.' if k=='z' else title+' in game units' if k!='angle' else 'Actor heading in degrees.')
        self.visible=tk.BooleanVar(a,value=True)
        from ftt.actors.patrol_ui import PatrolPanel
        self.patrol=PatrolPanel(self)
        self.patrol_button=a.button(g,'Patrol route…',self.open_patrol,style='Compact.TButton')
        self.patrol_button.pack(side='left',padx=3)
        self.apply_button=a.button(g,'Apply',self.apply,style='Compact.TButton');self.apply_button.pack(side='left',padx=3)
        g=bar.group();self.focus_button=a.button(g,'Focus NPC',self.focus,style='Compact.TButton');self.focus_button.pack(side='left',padx=2);self.unplace_button=a.button(g,'Unplace',self.unplace,style='Compact.TButton');self.unplace_button.pack(side='left',padx=2);a.button(g,'+ New NPC',self.new_npc,style='Compact.TButton').pack(side='left',padx=2);a.button(g,'NPC roster',self.roster,style='Compact.TButton').pack(side='left',padx=2);a.button(g,'Done',self.close,style='Compact.TButton').pack(side='left',padx=2)
        g=bar.group();self.model_toggle=ttk.Checkbutton(g,text='NPC models',variable=self.show_models,command=self.toggle_models);self.model_toggle.pack(side='left',padx=2);a.tooltips.attach(self.model_toggle,'Show assembled NPC models at close zoom instead of lightweight markers.')
        ttk.Label(self.frame,textvariable=self.label,style='Hint.TLabel').pack(anchor='w');a.tooltips.attach(self.combo,'Select an actor by name or click their model or marker in the scene.')
    def open_patrol(self):
        self.visible.set(True)
        self.set_mode('Select')
        self.patrol.open()
    def toggle_visible(self):
        if not self.visible.get() and self.patrol.actor is not None:self.patrol.close()
        self.model_hits=[]
        if self.visible.get() and not self.active() and not self.workspace.busy() and not self.workspace.empty_active():
            self.open()
        else:self.redraw()
    def active(self):return self.enabled and self.frame.winfo_manager()=='pack' and self.app.workflows.active=='World Builder'
    def toggle(self):
        if self.workspace.busy():return
        if self.enabled:self.close()
        else:self.open()
    def open(self,key=None):
        self.enabled=True;self.key=key or self.key;self.signature=None;self.set_mode('Select');self.show();self.prepare_scene();self.refresh();self.redraw()
    def prepare_scene(self):
        a=self.app
        if self.workspace.visible_original():
            v=self.workspace.original_editor
            if v and v.actor is None and getattr(v.scene,'scene_edit',False):
                v.scene.tool.set('Select');v.scene.clear_ghost();v.scene.select_object(None)
        elif self.workspace.visible_interior():
            d=a.interior_window;d.tool.set("Select");d.obj_slot=None;d.clear_ghost();d.refresh()
        else:
            a.end_stroke();a.tool.set("Select");a.selected=None;a.clear_brush();a.refresh_objects()
    def show(self):
        if self.enabled and self.workspace.bar.winfo_manager()=='pack' and not self.frame.winfo_manager():self.frame.pack(fill='x',after=self.workspace.bar)
        if hasattr(self.workspace,'npc_button'):self.workspace.npc_button.configure(text='NPCs ▾' if self.enabled else 'NPCs ▸')
    def hide(self):
        self.frame.pack_forget()
        if hasattr(self.workspace,'npc_button'):self.workspace.npc_button.configure(text='NPCs ▸')
    def close(self):
        if self.workspace.visible_original():
            v=self.workspace.original_editor
            if v and v.actor is not None and not v.explore():return False
        self.enabled=False;self.hide();self.set_mode('Select');self.redraw();return True
    def new_npc(self):
        location=self.workspace.active
        if self.workspace.busy() or not self.app.select_workflow('NPCs & Quests'):return None
        from narrative_ui import EditDialog
        return EditDialog(self.app.workflows.narrative_panel,'npcs',None,location=location,guided=True)
    def roster(self):
        if self.close():self.app.select_workflow('NPCs & Quests')
    def set_mode(self,m):
        if self.patrol.actor is not None:self.patrol.close()
        self.mode=m;self.mode_var.set(m);self.hint()
    def actor_data(self):
        from ftt.actors.placed_population import resident
        return resident(self.app.world,self.app.game_master,self.key)
    def hint(self):
        d=self.actor_data()
        p=d.get('placement');here=p and (p['world'],p['cell'])==self.workspace.active
        self.label.set(('Select or create a new NPC in the roster.' if not d else {'Select':'Click an NPC model or marker to select it.','Place / Move':'Click a loaded surface or fixed Z plane to place or move this NPC.' if self.workspace.visible_original() else 'Click terrain or the interior guide plane to place or move this NPC.','Face toward':'Click a point to set the selected NPC’s facing direction.'}[self.mode])+('  •  Placed in another location' if p and not here else ''))
    def refresh(self):
        if not self.enabled:return
        if self.patrol.actor is not None and not self.patrol.valid():self.patrol.close()
        entries={k:d for k,d in state(self.app.world)['npcs'].items() if d['clone']}
        if self.workspace.active[0]==-1:
            from ftt.actors.placed_population import local
            entries.update(local(self.app.game_master,self.workspace.active[1]))
        sig=(self.workspace.active,[(k,d['name'],d['edid'],d.get('placement')) for k,d in entries.items()]);sig=deepcopy(sig)
        if sig==self.signature:return
        self.signature=sig
        def here(d):
            p=d.get('placement') or {};return (p.get('world'),p.get('cell'))==self.workspace.active
        self.values={f"{d['name']} [{d['edid']}]"+(' · here' if here(d) else ' · elsewhere' if d.get('placement') else ''):k for k,d in sorted(entries.items(),key=lambda item:(not here(item[1]),item[1]['name'].casefold(),item[0]))};self.combo.configure(values=list(self.values))
        if self.key not in entries:self.key=next(iter(self.values.values()),None)
        self.combo.set(next((s for s,k in self.values.items() if k==self.key),''));p=entries.get(self.key,{}).get('placement');here=p and (p['world'],p['cell'])==self.workspace.active
        for k,v in self.fields.items():v.set(f'{p[k]:.2f}' if p else ('0' if k in ('z','angle') else ''))
        editable=not self.workspace.visible_original() or bool(self.workspace.original_editor and self.workspace.original_editor.ready)
        patrol_ready=here and editable
        editable=editable and not (self.key or '').startswith('resident:')
        for b,ready in [(self.patrol_button,patrol_ready),(self.apply_button,here and editable),(self.focus_button,bool(p)),(self.unplace_button,bool(p) and editable),(self.buttons['Place / Move'],bool(self.key) and self.workspace.active[1]>=-1 and editable),(self.buttons['Face toward'],here and editable)]:b.state(['!disabled'] if ready else ['disabled'])
        if (self.mode=='Face toward' and not here) or not self.key:self.set_mode('Select')
        self.hint()
    def choose(self,e=None):self.key=self.values.get(self.combo.get());self.signature=None;self.refresh();self.redraw()
    def redraw(self):
        a=self.app;d=a.interior_window
        if self.workspace.visible_original():
            original=self.workspace.original_editor
            if original and original.scene:original.scene.schedule()
        elif self.workspace.visible_interior() and d:d.schedule()
        else:a.request_redraw()
    def commit(self,location,xyz=None,angle=0):
        a=self.app;s=set_placement(a.world,self.key,location,xyz,angle,master=a.game_master)
        if s==state(a.world):return
        a.snapshot_fields('Edit NPC placement',shared=('narrative',));a.world.narrative=s;a.finish_edit();a.dirty=True;a.queue_project_autosave();self.signature=None;self.refresh();self.redraw()
    def apply(self):
        if self.apply_button.instate(["disabled"]):return
        try:self.commit(self.workspace.active,[float(self.fields[k].get()) for k in ('x','y','z')],float(self.fields['angle'].get()))
        except (ValueError,KeyError) as e:self.app.error(e)
    def unplace(self):
        from dark_dialogs import messagebox
        if state(self.app.world)['npcs'].get(self.key,{}).get('patrol'):return self.app.error('Delete the patrol stops and save the route before unplacing this actor.')
        if self.key and messagebox.askyesno('Unplace NPC','Remove the NPC from its location? The NPC and its dialogue remain in the project.',parent=self.app):self.commit(None)
    def focus(self):
        p=self.actor_data().get('placement')
        if not p:return
        if p['world']==-1:
            if self.workspace.open((-1,p['cell'])):
                editor=self.workspace.original_editor;scene=editor.scene
                scene.camera.x,scene.camera.y,scene.camera.z=p['x'],p['y'],p['z'];scene.camera.extent=1200;scene.camera.zoom=1;scene.schedule();self.refresh();return editor
            return None
        if not self.workspace.open((p['world'],p['cell'])):return
        a=self.app
        if p['cell']==-1:
            a.focus(p['x'],p['y']);a.view.camera.z=a.world.height(p['x'],p['y'])+p['z'];a.view.camera.zoom=max(a.view.camera.zoom,a.view.camera.extent/650);a.redraw()
        else:
            d=a.interior_window;d.camera.x,d.camera.y,d.camera.z=p['x'],p['y'],p['z'];d.camera.zoom=max(d.camera.zoom,d.camera.extent/650);d.schedule()
        self.refresh()
    def click(self,e,editor=None,*,original=False):
        passive=not self.active()
        if passive and (not self.visible.get() or (editor or self.app).tool.get()!='Select'):return False
        if original and self.workspace.original_editor.actor is not None:return False
        a=self.app;canvas=editor.canvas if editor else a.canvas;canvas.focus_set();self.refresh()
        patrol=self.patrol.valid()
        if patrol and self.patrol.click(e,canvas):return True
        if passive or (self.mode=='Select' and not patrol):
            if not self.visible.get():return True
            found=False
            for item in reversed(canvas.find_overlapping(e.x-6,e.y-6,e.x+6,e.y+6)):
                tag=next((t for t in canvas.gettags(item) if t.startswith('npc:')),None)
                if tag:self.key=tag[4:];found=True;break
            if original and not found:
                hits=[]
                for key,d,p in local_actors(a.world,self.workspace.active,a.game_master):
                    if p['z']>editor.cut_z():continue
                    x,y,depth=editor.camera.project(p['x'],p['y'],p['z'])
                    distance=math.hypot(x-e.x,y-e.y)
                    if distance<=12:hits.append((distance,key))
                if hits:self.key=min(hits)[1];found=True
            if not found:
                model_hits=getattr(editor,'original_npc_hits',[]) if original else self.model_hits
                hits=[(b[4],key) for key,b in model_hits if b[0]-3<=e.x<=b[2]+3 and b[1]-3<=e.y<=b[3]+3]
                if hits:self.key=min(hits)[1];found=True
            if passive:
                if found:self.open(self.key)
                return found
            if found:self.signature=None;self.refresh();self.redraw()
            return True
        if not self.key:return True
        p=self.actor_data().get('placement');here=p and (p['world'],p['cell'])==self.workspace.active
        try:
            if original:
                from vanilla_interior import surface_position,plane_position
                from mesh_view import world_vertices
                if self.mode=='Face toward' and here:pos=plane_position(editor.camera,e.x,e.y,p['z'])
                elif editor.mode.get()=='Surface':
                    if editor.timer is not None:editor.draw()
                    geometry=[(m,o) for m,o in editor.geometry_faces if not o.get('disabled')]
                    if editor.terrain and not any(o['ref']==-999 for _,o in geometry):geometry.append(editor.terrain)
                    pos=surface_position(editor.camera,e.x,e.y,((m,world_vertices(m,o,o['offset'])) for m,o in geometry),editor.cut_z())
                else:pos=plane_position(editor.camera,e.x,e.y,float(editor.plane.get()))
                if pos is None:raise ValueError('Click a loaded floor or terrain surface, or choose a fixed Z plane.')
                xy=pos[:2];z=pos[2]
            elif editor:
                z=p['z'] if self.mode=='Face toward' and here else float(editor.plane.get());xy=editor.plane_pick(e.x,e.y,z)
            else:
                xy=a.coords(e);z=p['z'] if p else 0
            if xy is None:raise ValueError('Click within the editable location.')
            x,y=xy
            if patrol:
                placement_record(a.world,self.workspace.active,(x,y,z),master=a.game_master)
                self.patrol.click(e,canvas,(x,y,0 if not original and editor is None else z))
            elif self.mode=='Face toward':
                if not here:return True
                if math.hypot(x-p['x'],y-p['y'])<.01:return True
                self.commit(self.workspace.active,(p['x'],p['y'],p['z']),math.degrees(math.atan2(x-p['x'],y-p['y'])))
            else:
                if original:pass  # Absolute original-game coordinates from the picked surface.
                elif editor:
                    grid,_=editor.snap_settings()
                    if grid and not editor.alt_down(e):
                        from ftt.construction.construction import snapped
                        x,y=snapped(x,grid),snapped(y,grid)
                elif not __import__('hotkeys').alt_pressed(getattr(e,'state',0)):x,y=a.snap_xy((x,y))
                self.commit(self.workspace.active,(x,y,z),p['angle'] if p else 0);self.set_mode('Select')
        except (ValueError,ZeroDivisionError,OverflowError) as exc:a.status.set(str(exc))
        return True
    def toggle_models(self):
        from preferences import update_settings
        try:update_settings(self.app.preferences_path,npc_world_models=self.show_models.get())
        except OSError as exc:self.app.status.set(str(exc))
        self.redraw()
    def prepare_models(self,world,loc,cam,enabled=True,cut_z=None):
        from ftt.actors.npc_world_preview import scene_rows
        self.model_hits=[];self.model_rows=[];self.model_messages={}
        if enabled and self.visible.get() and self.show_models.get():
            self.model_rows,self.model_messages=scene_rows(self.models,world,loc,cam,self.key if self.active() else None,cut_z)
        else:self.models.begin_frame(())
        return self.model_rows
    def draw(self,canvas,editor=None):
        a=self.app;self.refresh();loc=(a.world.world_slot,editor.cell_slot if editor else -1)
        if editor:project=editor.camera.project
        elif a.mapbox:
            ox,oy,side=a.mapbox;lim=a.world.size*4096;project=lambda x,y,z:(ox+x/lim*side,oy+side-y/a.world.extent[1]*side)
        else:project=a.view.camera.project
        # Only use a model hitbox when the renderer actually presented that mesh.
        if (editor and not getattr(editor,'npc_models_rendered',False)) or (not editor and (a.mapbox or a.view.gpu_scene is None)):
            self.model_rows=[]
        model_bounds={key:b for key,mesh,t,b in self.model_rows};self.model_hits=list(model_bounds.items())
        if not self.visible.get():return
        for key,d,p in local_actors(a.world,loc):
            x,y,z=p['x'],p['y'],p['z'];z=z if editor else z+a.world.height(x,y)
            if editor and editor.cut_z() is not None and z>editor.cut_z():continue
            sx,sy=project(x,y,z)[:2]
            if key not in model_bounds and not (-10<=sx<=canvas.winfo_width()+10 and -10<=sy<=canvas.winfo_height()+10):continue
            col='#ffd78b' if self.active() and key==self.key else '#80d9e8';tag=('npc:'+key,'npc-marker')
            b=model_bounds.get(key)
            if b:
                if self.active() and key==self.key:canvas.create_rectangle(*b[:4],outline=col,dash=(3,3),tags=tag)
                canvas.create_oval(sx-4,sy-4,sx+4,sy+4,outline=col,width=1,tags=tag)
            else:
                canvas.create_oval(sx-7,sy-7,sx+7,sy+7,fill='#172830',outline=col,width=2,tags=tag)
                canvas.create_oval(sx-3,sy-4,sx+3,sy+2,fill=col,outline='',tags=tag)
            rad=math.radians(p['angle']);tx,ty=project(x+math.sin(rad)*128,y+math.cos(rad)*128,z)[:2];dx,dy=tx-sx,ty-sy;n=math.hypot(dx,dy)
            if n>.001:canvas.create_line(sx,sy,sx+dx/n*23,sy+dy/n*23,fill=col,width=2,arrow='last',tags=tag)
            canvas.create_text((b[0]+b[2])/2 if b else sx+10,b[1]-4 if b else sy-10,text=d['name'],anchor='s' if b else 'sw',fill=col,tags=tag)
            if self.active() and key==self.key and key in self.model_messages:canvas.create_text(sx+10,sy+12,text=self.model_messages[key],anchor='nw',fill=col,tags=tag)
        self.patrol.draw(canvas,project,a.world)
