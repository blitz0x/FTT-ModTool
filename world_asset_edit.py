"""World Builder -> Asset Studio, using stable placed-object identities.
Original game references are never retargeted; project-added original-cell objects can be isolated.
"""
from pathlib import Path
from types import SimpleNamespace
import re, uuid, struct


def source_row(index, master, world, base):
    from asset_variants import items
    from dlc import NAMES
    from meshes import normalize
    from asset_workshop import SUPPORTED
    entry=master.entries.get(base)
    if entry is None or entry.typ not in SUPPORTED or not entry.model:
        raise ValueError('Select a supported single-model asset.')
    item=items(world).get(str(base))
    if item:
        from model_import import variant_row
        row=variant_row(index,item,base)
    else:
        owner=NAMES.get(base>>24,'').lower()
        row=next((r for r in index.chains.get((owner,base&0xffffff),()) if r.source==owner),None)
        if row and (row.typ!=entry.typ or normalize(row.model)!=normalize(entry.model)):
            raise ValueError('The indexed source does not match the World Builder model.')
    if row is None:raise ValueError('This asset has no supported indexed source record. Project variants and official game assets are supported.')
    return row, bool(item)


def placement(world,key):
    """Key is (world slot, interior slot or -1, object slot)."""
    from edit_history import local
    ws,cell,slot=key
    if ws==-1:
        if type(slot) is not int or slot<=0:raise ValueError('Only project-added original objects can be retargeted.')
        try:return world.original_areas[str(cell)]['objects'][str(slot)]
        except KeyError:raise ValueError('Original-location placement changed; select it again.') from None
    data=local(world,ws)
    objects=data['objects'] if cell==-1 else next(c['objects'] for c in data['interiors'] if c['slot']==cell)
    return next(o for o in objects if o['slot']==slot)


def original_placement_key(editor,o):
    ref=o.get('ref',0)
    if ref>=0 or ref==-999 or not o.get('movable') or o.get('disabled'):return None
    key=(-1,editor.cell_id,-ref)
    try:current=placement(editor.app.world,key)
    except ValueError:return None
    if any(o.get(k)!=v for k,v in current.items()):return None
    return key


def isolated_copy(world, master, index, root, base, key, expected):
    """Create resources and retarget exactly one REFR, as one detached edit."""
    from asset_workshop import Variant,ModelCopy
    from asset_variants import create
    from meshes import MeshLibrary,model_path
    from world_records import decode,attach
    from core import string
    from ftt.travel.door_network import validate as validate_doors
    from multiworld import worlds
    if placement(world,key)!=expected or expected['base']!=base:raise ValueError('Placement changed; select it again.')
    row,existing=source_row(index,master,world,base)
    lib=MeshLibrary(root,world.variant_assets,world.pbr_materials)
    if existing:
        item=world.custom_records[str(base)]
        variant=Variant.__new__(Variant);variant.index=index;variant.row=row;variant.library=lib;variant.replacements={};variant.token=uuid.uuid4().hex[:16]
        variant.model=ModelCopy(lib.read_asset(model_path(string(decode(str(base),item)[2]['MODL']))))
    else:variant=Variant(index,row,lib)
    name='FTT_'+re.sub(r'[^A-Za-z0-9_]','_',row.edid or row.typ)[:39]+'_'+variant.token[:12]
    result,new_base=create(world,master,variant,name)
    # create() is shallow by design; detach just the target scene before changing it.
    from copy import deepcopy
    ws,cell,_=key
    if ws==-1:result.original_areas=deepcopy(result.original_areas)
    elif ws==result.world_slot:
        if cell==-1:result.objects=deepcopy(result.objects)
        else:result.interiors=deepcopy(result.interiors)
    else:
        data=result.other_worlds[str(ws)];field='objects' if cell==-1 else 'interiors';data[field]=deepcopy(data[field])
    placement(result,key)['base']=new_base
    result.validate()
    for area in worlds(result).values():validate_doors(area,attach(area,master))
    return result,new_base


def open_asset(app,base,key=None,unique=False,expected=None):
    from background_publish import run_job
    from asset_workshop_ui import AssetWorkshop
    from records import Patch
    from core import World
    from edit_history import clone_world
    from dark_dialogs import messagebox
    try:
        if not app.require_master():return
        app.end_stroke();app.finish_edit();app.settings()
        world=app.world;rev=app.workspace_revision;master=app.game_master
        if key is not None and (placement(world,key)!=expected or expected['base']!=base):raise ValueError('Placement changed; select it again.')
        raw_master=getattr(master,'_project_base',master)
        paths=list(getattr(raw_master,'sources',{0:raw_master.path}).values())
        root=Path(getattr(raw_master,'data_dir',Path(raw_master.path).parent))
        frozen=World(**clone_world(world.__dict__)) if unique else world
        def job(control):
            control.stage('Resolving the selected game record…')
            index=app.record_index_service.request(paths).result()
            row,existing=source_row(index,master,frozen,base)
            candidate=None;new_base=base
            if unique:
                control.stage('Creating isolated model and material resources…')
                candidate,new_base=isolated_copy(frozen,master,index,root,base,key,expected)
            return index,row,existing,candidate,new_base
        index,row,existing,candidate,new_base=run_job(app,app,'Opening Asset Studio…',job)
        if app.world is not world or app.workspace_revision!=rev or app.game_master is not master:raise ValueError('Project changed; select the asset again.')
        if candidate is not None:
            app.commit_scoped_world('Make placed asset unique',candidate);app.sync();app.queue_project_autosave()
            if key[0]==-1 and app.locations.visible_original():
                editor=app.locations.original_editor
                if editor and editor.cid==key[1]:
                    editor.reconcile();editor.scene.select_many((-key[2],))
            # Original location is unchanged; keep selection on the same placement.
            app.status.set('Unique asset created. Only the selected placement was reassigned.')
        studio=SimpleNamespace(app=app,root=root,index=index,patch=Patch())
        win=AssetWorkshop(studio,row,new_base if unique or existing else None,parent=app)
        if unique:win.status.set('Unique project variant • only the selected placement uses this new asset.')
        return win
    except Exception as exc:messagebox.showerror('Asset Studio',str(exc) or 'Selected placement no longer exists.',parent=app)


def menu(owner,event,base,key=None,obj=None):
    import tkinter as tk
    from asset_workshop import SUPPORTED
    app=getattr(owner,'app',owner)
    entry=app.game_master.entries.get(base) if app.game_master else None
    if not entry or entry.typ not in SUPPORTED or not entry.model:return
    if getattr(owner,'_asset_edit_menu',None):owner._asset_edit_menu.destroy()
    from design_ui import BG, FG
    m=tk.Menu(owner,tearoff=False,bg=BG,fg=FG,activebackground="#36576d",activeforeground=FG);owner._asset_edit_menu=m
    expected=dict(obj) if obj is not None else None
    from asset_variants import items
    variant=str(base) in items(app.world)
    m.add_command(label='Edit variant in Asset Studio…' if variant else 'Edit asset in Asset Studio… (shared textures)',command=lambda:open_asset(app,base,key,expected=expected))
    if key is not None:m.add_command(label='Make unique & edit… (this placement only)',command=lambda:open_asset(app,base,key,True,expected))
    try:m.tk_popup(event.x_root,event.y_root)
    finally:m.grab_release()
    return 'break'


def start_right(owner,e):
    owner._asset_right=(e.x,e.y) if owner.tool.get() in ('Select','Move','Rotate','Scale') and not (getattr(e,'state',0)&5) else None


def move_right(owner,e):
    p=getattr(owner,'_asset_right',None)
    if p is not None:
        if max(abs(e.x-p[0]),abs(e.y-p[1]))<3:return True
        owner._asset_right=None
    return False


def end_right(owner,e):
    p=getattr(owner,'_asset_right',None);owner._asset_right=None
    return p is not None and max(abs(e.x-p[0]),abs(e.y-p[1]))<3


def exterior_menu(app,e):
    if app.redraw_timer is not None:app.redraw()
    hit=app.hit_object(e,app.coords(e))
    if hit is None:return
    app.selected=hit;app.refresh_objects();app.redraw();app.right_tabs.select(app.placed_panel)
    o=app.world.objects[hit];return menu(app,e,o['base'],(app.world.world_slot,-1,o['slot']),o)


def interior_menu(editor,e):
    c=editor.cell();i=editor.pick_object(e.x,e.y)
    if c is None or i is None or not 0<=i<len(c['objects']):return
    o=c['objects'][i];editor.select_many((o['slot'],));editor.refresh_transform();editor.schedule()
    return menu(editor,e,o['base'],(editor.app.world.world_slot,editor.cell_slot,o['slot']),o)


def list_context(owner,e,kind):
    placed=owner.placed_objects;box=placed.list
    if not box.size():return
    i=box.nearest(e.y);bounds=box.bbox(i)
    if not bounds or not bounds[1]<=e.y<bounds[1]+bounds[3]:return
    k=placed.visible[i][0];placed.select_keys((k,),k)
    if kind=='exterior':
        owner.object_select();o=next((o for o in owner.world.objects if k==('object',o['slot'])),None)
        key=(owner.world.world_slot,-1,o['slot']) if o else None
    elif kind=='interior':
        owner.select_object();o=owner.obj();key=(owner.app.world.world_slot,owner.cell_slot,o['slot']) if o else None
    else:
        o=next((o for o in owner.refs if o['ref']==k),None);key=original_placement_key(owner,o) if o else None
        if o:owner.select_object(o)
        if key:return menu(owner,e,o['base'],key,placement(owner.app.world,key))
    if o:return menu(owner,e,o['base'],key,o)


def resolve_texture_source(index, library, entry, control=None):
    """Return a verified paintable diffuse reference, preferring saved identity.

    Legacy edits do not identify a model. Rank names only to accelerate discovery;
    the full normalized diffuse path must match a real shader slot. Scan other
    indexed models if the likely names fail. Never match by basename alone.
    """
    from asset_workshop import paintable_record, Variant
    from asset_materials import target
    from meshes import model_path
    from os.path import commonprefix
    try:wanted=target(entry['diffuse'])
    except ValueError:return None  # non-DDS materials remain in Material Studio
    name=Path(wanted).stem
    def compact(s):return re.sub(r'[^a-z0-9]','',s.lower())
    name=compact(name)
    recorded=index.by_key.get(tuple(entry.get('asset_source',())))
    winners={r.key for r in index.winners.values()}
    def rank(row):
        model=compact(Path(row.model.replace('\\','/')).stem)
        edid=compact(row.edid)
        prefix=max(len(commonprefix([name,model])),len(commonprefix([name,edid])))
        return (row!=recorded, name not in (model,edid), -prefix, row.key not in winners, row.source, row.id)
    candidates=sorted((r for r in index.rows if paintable_record(index,r)),key=rank)
    # A Bethesda shader texture set contains literal texture path strings. Cheap
    # prefilter avoids parsing geometry for unrelated models; the actual slot
    # comparison below is authoritative. Cache only per-model negative hits.
    relative=wanted.removeprefix('textures/').encode('cp1252')
    needles=(relative,relative.replace(b'/',b'\\'))
    missed=set()
    for i,row in enumerate(candidates):
        if control is not None and i%32==0:control.stage(f'Checking model references ({i+1:,} / {len(candidates):,})…')
        try:
            path=model_path(row.model)
            if path in missed:continue
            raw=library.read_asset(path).lower()
            if not any(n in raw for n in needles):missed.add(path);continue
            # Shared texture editing does not depend on record duplication.
            variant=Variant(index,row,library,allow_shared=True)
            for slot,source in variant.model.slots():
                if slot[1]!=0 or not source:continue
                try:matches=target(source)==wanted
                except ValueError:continue
                if matches:return row
        except (ValueError,OSError,IndexError,UnicodeError,TypeError, struct.error):continue
    return None


def open_saved_texture(app,entry):
    """Reopen the saved model, or recover a legacy texture-only association."""
    if not app.game_master:return None
    from background_publish import run_job,PublishCancelled
    from asset_workshop_ui import AssetWorkshop
    from records import Patch
    from meshes import MeshLibrary
    from ftt.records.record_index_service import default_paths
    master=getattr(app.game_master,'_project_base',app.game_master)
    root=Path(getattr(master,'data_dir',Path(master.path).parent))
    paths=list(dict.fromkeys(Path(p).resolve() for p in [*getattr(master,'sources',{0:master.path}).values(),*default_paths(root,app.preferences_path)]))
    world=app.world;revision=app.workspace_revision
    win=None
    try:
        def job(control):
            control.stage('Loading indexed game records…')
            index=app.record_index_service.request(paths).result()
            library=MeshLibrary(root,world.variant_assets,world.pbr_materials)
            return index,resolve_texture_source(index,library,entry,control)
        index,row=run_job(app,app,'Finding model for saved texture…',job)
        if app.world is not world or app.workspace_revision!=revision or getattr(app.game_master,'_project_base',app.game_master) is not master:raise PublishCancelled('Project or game source changed.')
        if row is None:return None
        studio=SimpleNamespace(app=app,root=root,index=index,patch=Patch())
        win=AssetWorkshop(studio,row,parent=app)
        if win.select_texture_path(entry['diffuse']):
            if tuple(entry.get('asset_source',()))!=row.key:
                win.status.set('Recovered a model using this exact texture path. Shared edits affect all matching surfaces; the next paint save remembers this model.')
            return win
        win.destroy();return None
    except PublishCancelled:
        if win is not None:win.destroy()
        raise
    except Exception:
        if win is not None:win.destroy()
        raise
