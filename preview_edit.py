"""Project-owned perspective editing. Uses shared scene history and native asset previews."""
from interiors import location_extent
from world_capacity import MAX_EXTERIOR_OBJECTS, MAX_INTERIOR_OBJECTS
from copy import deepcopy
import math
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow, center_dialog


def surface_point(camera, x, y, depth):
    """Inverse perspective projection of a depth-buffer sample (pixel center)."""
    if not math.isfinite(depth) or not 0 <= depth < 1: return None
    n,f=camera.near,camera.far
    d=n*f/(f-depth*(f-n))
    r=(x+.5-camera.width/2)*d/camera.focal
    u=(camera.height/2-y-.5)*d/camera.focal
    c,s,sp,cp=camera.axes(); forward=u*sp+d*cp
    return (camera.x+r*c-forward*s,camera.y+r*s+forward*c,camera.z+(u*cp-d*sp)/camera.exaggeration)


def can_change(preview, obj):
    # Existing references can still be transformed under their existing rules,
    # but removal/duplication is restricted to project-owned placements.
    return bool(preview.editable_object(obj) and (not preview.is_original() or obj.get('ref',0)<0))


def edit(preview, action, obj=None, base=None, point=None):
    app=preview.app; w=app.world
    if preview.readonly_scene():raise ValueError('This location is read-only. Include it in the project first.')
    if action!='place' and not can_change(preview,obj):raise ValueError('Select a project-owned object. Original references and generated entrances are protected.')
    if action=='delete':
        from ftt.gameplay.script_references import require_not_targeted
        require_not_targeted(w,[obj])
    if action=='place':
        if not point or not all(map(math.isfinite,point)):raise ValueError('Click a visible surface to place the asset.')
        from ftt.actors.actor_placement import placeable
        entry=app.game_master.entries.get(base)
        if not entry or not placeable(entry):raise ValueError('This asset is no longer available.')
        data=dict(base=base,x=point[0],y=point[1],offset=point[2],angle=0.,angle_x=0.,angle_y=0.,scale=1.)
    elif action=='duplicate':
        data={k:obj.get(k,0) for k in ('base','x','y','offset','angle','angle_x','angle_y','scale')}
    label={'delete':'Delete object in Game Preview','duplicate':'Duplicate object in Game Preview','place':'Place asset in Game Preview'}[action]
    if preview.is_original():
        from original_scenery import allocate,allowed_base,position,commit_area,KEYS
        from preview_travel import editable_cell_refs
        cid=preview.original_cell_id; area=w.original_areas[str(cid)]; table=deepcopy(area.get('objects',{}))
        if action!='place':
            current=next((v for v in editable_cell_refs(w,cid,app.game_master)[0] if v['ref']==obj['ref']),None)
            if current is None or any(current.get(k)!=obj.get(k) for k in (*KEYS,'base','disabled')):raise ValueError('Object changed in another editor; select it again.')
        if action=='delete':
            del table[str(-obj['ref'])];commit_area(app,cid,label,objects=table);return None
        if not allowed_base(app.game_master,data['base']):raise ValueError('This asset cannot be placed in an original location.')
        if action=='duplicate':
            from original_locations import catalog
            xy=catalog(app.game_master)[cid][2];data['x']+=128 if xy is None or data['x']+128<(xy[0]+1)*4096 else -128
        data['disabled']=False;position(app.game_master,cid,data);key=allocate(w);table[key]=data
        commit_area(app,cid,label,objects=table,next_object=int(key)+1);return -int(key)
    from multiworld import worlds,validate_cross,prune as prune_cross
    from ftt.travel.door_network import prune,validate as validate_doors
    from interiors import free_slot,validate as validate_interiors
    from edit_history import local
    slot=preview.scene_world().world_slot; cell=preview.cell_slot; live=worlds(w).get(slot)
    if live is None:raise ValueError('Location is no longer available.')
    if cell is None and live.draft_anchor:raise ValueError('Create an outdoor location first.')
    rows=live.objects if cell is None else next((c['objects'] for c in live.interiors if c['slot']==cell),None)
    if rows is None:raise ValueError('Location is no longer available.')
    if action!='place':
        current=next((v for v in rows if v['slot']==obj['slot']),None)
        if current!=obj:raise ValueError('Object changed in another editor; select it again.')
    limit=live.size*4096 if cell is None else location_extent(live,cell)
    if action!='delete':
        if action=='duplicate':
            data['x']+=128 if data['x']+128<limit else -128
        if not 0<=data['x']<limit or not 0<=data['y']<(live.extent[1] if cell is None else limit):raise ValueError('Keep the asset inside the location.')
        if action=='place' and cell is None:data['offset']-=live.height(data['x'],data['y'])
        if abs(data['offset'])>100000 or not .01<=data['scale']<=10:raise ValueError('Invalid placement height or scale.')
        data['slot']=free_slot(rows,MAX_EXTERIOR_OBJECTS if cell is None else MAX_INTERIOR_OBJECTS)
    app.snapshot_scene(label,slot)
    before=app.history_pending[1]
    try:
        if action=='delete':rows.remove(current)
        else:rows.append(data)
        prune(live);prune_cross(w);validate_interiors(live);validate_doors(live)
        if w.cross_links:validate_cross(w)
    except Exception:
        for ws,fields in before.scenes.items():local(w,ws).update(fields)
        w.cross_links[:]=before.cross_links;app.history_pending=None;raise
    app.finish_edit();app.dirty=True
    return None if action=='delete' else data['slot']


class AssetChooser(EditorWindow):
    """Search actual game catalog, preview the model, then click a scene surface."""
    def __init__(self, owner):
        super().__init__(owner);self.owner=owner;self.app=owner.app;self.master_data=self.app.game_master;self.timer=None;self.world=self.app.world;self.location=(owner.scene_world().world_slot,owner.cell_slot,owner.original_cell_id);self.revision=self.app.workspace_revision
        self.title('Place an asset');self.geometry('760x520');self.minsize(560,380)
        from asset_browser import Catalog,CATEGORIES
        from mesh_view import Preview
        from preview_link import PreviewLink
        from ftt.construction.room_asset_preview import friendly
        self.friendly=friendly;self.catalog=Catalog(self.master_data);self.rows=[]
        self.query=tk.StringVar(self);self.category=tk.StringVar(self,value='Furniture');self.detail=tk.StringVar(self,value='Select an asset')
        top=ttk.Frame(self,padding=8);top.pack(fill='x');ttk.Combobox(top,textvariable=self.category,values=CATEGORIES,state='readonly',width=22).pack(side='left');search=ttk.Entry(top,textvariable=self.query);search.pack(side='left',fill='x',expand=True,padx=8)
        footer=ttk.Frame(self,padding=8);footer.pack(side='bottom',fill='x');ttk.Button(footer,text='Cancel',command=self.destroy).pack(side='right');self.use=ttk.Button(footer,text='Choose & place',command=self.accept,state='disabled',style='Accent.TButton');self.use.pack(side='right',padx=6)
        body=ttk.Frame(self,padding=8);body.pack(fill='both',expand=True);left=ttk.Frame(body);left.pack(side='left',fill='both',expand=True);right=ttk.Frame(body);right.pack(side='right',fill='both',expand=True,padx=(8,0))
        self.list=tk.Listbox(left,bg='#10151b',fg='#dce4ed',selectbackground='#385b74',exportselection=False,width=30);sb=ttk.Scrollbar(left,command=self.list.yview);sb.pack(side='right',fill='y');self.list.configure(yscrollcommand=sb.set);self.list.pack(fill='both',expand=True)
        self.canvas=tk.Canvas(right,bg='#10151b',width=300,highlightthickness=0);self.canvas.pack(fill='both',expand=True);self.preview=Preview(self.canvas,self.app.view.renderer);self.link=PreviewLink(self,self.app);ttk.Label(right,textvariable=self.detail,wraplength=280).pack(fill='x');ttk.Label(right,text='Drag to rotate · Scroll to zoom',style='Hint.TLabel').pack()
        self.query.trace_add('write',self.refresh);self.category.trace_add('write',self.refresh);self.list.bind('<<ListboxSelect>>',self.select);self.list.bind('<Double-Button-1>',self.accept);self.bind('<Escape>',lambda e:self.destroy());self.protocol('WM_DELETE_WINDOW',self.destroy);self.refresh();self.tick();center_dialog(self,owner);search.focus_set()
    def refresh(self,*_):
        from original_scenery import allowed_base
        rows=self.catalog.search(self.query.get(),self.category.get(),False,self.app.favorites,self.app.recent)
        self.rows=[e for e in rows if not self.owner.is_original() or allowed_base(self.master_data,e.id)][:1500]
        self.list.delete(0,'end')
        for e in self.rows:self.list.insert('end',self.friendly(e))
        self.select()
    def selected(self):
        s=self.list.curselection();return self.rows[s[0]] if s else None
    def select(self,*_):
        e=self.selected();self.link.show(self.preview,e);self.detail.set(self.friendly(e) if e else 'Select an asset (search to narrow results)');self.use.configure(state='normal' if e else 'disabled')
    def tick(self):
        self.timer=None
        if self.app.game_master is self.master_data:self.link.show(self.preview,self.selected())
        self.timer=self.after(180,self.tick)
    def accept(self,*_):
        e=self.selected()
        if e and self.app.game_master is self.master_data:
            if self.app.world is not self.world or self.app.workspace_revision!=self.revision or self.location!=(self.owner.scene_world().world_slot,self.owner.cell_slot,self.owner.original_cell_id):
                self.detail.set('The project or location changed. Close and reopen the asset browser.');return
            self.owner.begin_asset_placement(e.id);self.destroy();self.owner.focus_canvas()
    def destroy(self):
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        super().destroy()
