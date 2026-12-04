"""Material brushes for global DDS targets, with a verified model when available.
The engine excludes Pip-Boy/interface authored maps: never publish those maps.
"""
from pathlib import Path
import struct
from types import SimpleNamespace
from meshes import Mesh, MeshLibrary, parse_nif, normalize
from ftt.materials.global_textures import target, decode, category, GROUPS, check_pbr_conflict
from ftt.materials.pbr_materials import stem, validate_entry
from asset_materials import encoded, decoded, overlay, paint_geometry
from ftt.materials.texture_import import encode_dds


def saved_material(materials,path):
    if not path:return None
    try:entry=materials.get(stem(path))
    except ValueError:return None
    return entry if entry and normalize(entry['diffuse'])==path else None


def commit_pbr(app,path,entry,expected,expected_pbr):
    """Move a plain global replacement into the PBR collection atomically."""
    target(path);key=stem(path)
    if app.world.global_textures is not expected or app.world.pbr_materials is not expected_pbr:
        raise ValueError('Project textures changed. Reopen the editor.')
    if getattr(app,'_publish_busy',False):raise ValueError('Finish publishing first.')
    if normalize(entry['diffuse'])!=path:raise ValueError('Material target changed.')
    entry=dict(entry)
    if path in expected and 'albedo' not in entry:entry['albedo']=expected[path]
    validate_entry(key,entry)
    new=dict(expected);new.pop(path,None);materials=dict(expected_pbr);materials[key]=entry
    check_pbr_conflict(new,materials)
    app.snapshot_fields('Paint global material',shared=('global_textures','pbr_materials'))
    app.world.global_textures=new;app.world.pbr_materials=materials
    app.finish_edit();app.ensure_mesh_library();app.request_redraw();app.workflows.refresh()
    return new,materials


def reset_pbr(app,path,expected,expected_pbr):
    if app.world.global_textures is not expected or app.world.pbr_materials is not expected_pbr:raise ValueError('Project textures changed. Reopen the editor.')
    if getattr(app,'_publish_busy',False):raise ValueError('Finish publishing first.')
    key=stem(path)
    from asset_variants import items
    if any(path in item['variant_colors'] for item in items(app.world).values()):raise ValueError('Required variant texture. Remove the variant instead.')
    new=dict(expected);new.pop(path,None);materials=dict(expected_pbr);materials.pop(key,None)
    app.snapshot_fields('Reset global material',shared=('global_textures','pbr_materials'))
    app.world.global_textures=new;app.world.pbr_materials=materials
    app.finish_edit();app.ensure_mesh_library();app.request_redraw();app.workflows.refresh()
    return new,materials


def flat_mesh(path,raw):
    from PIL import Image
    import io
    with Image.open(io.BytesIO(raw)) as im:w,h=im.size
    x=w/max(w,h);y=h/max(w,h)
    return Mesh([(-x,-y,0),(x,-y,0),(x,y,0),(-x,y,0)],[(0,1,2),(0,2,3)],[(0,1),(1,1),(1,0),(0,0)],[(0,2,path)],{path:raw})


def find_model(library,path,control=None):
    """Search actual NIF references, including models not attached to records.
    Pip-Boy candidates are restricted to named Pip-Boy models first; for other
    paths rank model filenames, then verify literal diffuse paths in geometry.
    """
    if not library or path.startswith('textures/interface/'):return None
    if library.archives is None:library.index()
    paths=set()
    for a in library.archives:paths.update(p for p in a.entries if p.startswith('meshes/') and p.endswith('.nif'))
    if library.root.is_dir():
        root=next((p for p in library.root.iterdir() if p.is_dir() and p.name.lower()=='meshes'),None)
        if root:paths.update(p.relative_to(library.root).as_posix().lower() for p in root.rglob('*') if p.is_file() and p.suffix.lower()=='.nif')
    pip=category(path)==GROUPS[0];name=Path(path).stem
    from os.path import commonprefix
    def rank(p):
        n=Path(p).stem
        return (pip and 'pipboy' not in p.replace('_','').replace('-',''),-len(commonprefix((n,name))),p)
    # Limit the device lookup to named models; never guess a different texture.
    if pip:paths={p for p in paths if 'pipboy' in p.replace('_','').replace('-','')}
    # The engine can resolve a console path to a real PC texture. Match that
    # alias only for a selected PC file that actually exists in the data source.
    accepted={path}
    if '/pc/' in path:
        try:
            if library.read_asset(path):accepted.add(path.replace('/pc/','/xbox/',1))
        except (OSError,ValueError):pass
    relatives=[p.removeprefix('textures/').encode('cp1252') for p in accepted]
    needles=tuple(n for r in relatives for n in (r,r.replace(b'/',b'\\')))
    for i,p in enumerate(sorted(paths,key=rank)):
        if control and i%32==0:control.stage(f'Finding matching model ({i+1:,} / {len(paths):,})…')
        try:
            raw=library.read_asset(p);lower=raw.lower()
            if not any(n in lower for n in needles):continue
            mesh=parse_nif(raw)
            if any(k and normalize(k) in accepted for _,_,k in mesh.parts) and len(mesh.uvs)==len(mesh.vertices):
                mesh=library.load(p)
                # Rebind the actual diffuse to its selected resolved path for painting.
                mesh.parts=[(a,n,path if k and normalize(k) in accepted else k) for a,n,k in mesh.parts]
                return p,mesh
        except (ValueError,OSError,IndexError,TypeError,UnicodeError,struct.error):continue
    return None


def open_painter(owner,path,raw,library,entry,apply_color,apply_pbr):
    from background_publish import run_job
    from ftt.materials.material_brush_ui import MaterialPaintStudio
    from ftt.materials.material_brush import Brush
    from viewport import Camera
    app=owner.app
    found=run_job(owner,app,'Finding 3D surface for material brush…',lambda c:find_model(library,path,c))
    model,mesh=found if found else (None,flat_mesh(path,raw))
    from ftt.materials.reflection_tools import pack_entry
    try:entry=pack_entry(library,path,entry)
    except ValueError:
        if path.startswith(('textures/interface/','textures/pipboy3000/')):pass
        else:raise
    try:stem(path);full=bool(model)
    except ValueError:full=False
    # Existing full PBR material can still be edited in UV view if its model is unavailable.
    if entry is not None:full=True
    key=next(k for _,_,k in mesh.parts if k and normalize(k)==path)
    if full:overlay(mesh,app.world.pbr_materials)
    mesh,ids=paint_geometry(mesh,key,raw)
    camera=Camera(exaggeration=1,yaw=325 if model else 0,pitch=38 if model else 90)
    owner.preview=SimpleNamespace(renderer=getattr(app.view,'renderer',None),preview_light=None,preview_materials=None,background_mode='Default',camera=camera)
    owner.models={1:owner.preview};owner.studio=SimpleNamespace(app=app)
    entry=entry or {'diffuse':path,'maps':{},'scalars':{}}
    if full:
        # Keep any previously saved plain replacement as the base when migrating.
        if path in app.world.global_textures and 'albedo' not in entry:entry={**entry,'albedo':encoded(raw)}
        normal=None
        for start,count,k in mesh.parts:
            if k==key and mesh.normal_paths.get(start) and library:
                try:normal=library.read_asset(mesh.normal_paths[start])
                except (OSError,ValueError):pass
                if normal:break
        painter=MaterialPaintStudio(owner,mesh,SimpleNamespace(path=path+' • '+(model or 'UV preview')),ids,key,entry,raw,normal,apply_pbr,app.mesh_executor)
    else:
        class GlobalColorPaint(MaterialPaintStudio):
            reflection_compatibility=True
            def build_layers(self,parent):
                super().build_layers(parent)
                from tkinter import ttk
                ttk.Label(parent,text='Compatibility mode: PBR maps are preview-only; Apply saves Base Color only. Layer edits are session-only.',style='Hint.TLabel',wraplength=1000).pack(anchor='w')
            def encode_project_paint(self):
                from copy import copy
                old=self.brush;color_only=copy(old);color_only.channels=old.channels & {'Base Color'}
                changed=color_only.composite_pass(self.doc.image.getchannel('R'))
                if 'albedo' not in changed and 'albedo' not in old.committed_roles:raise ValueError('Paint Base Color before applying. Other channels are preview-only for this target.')
                raw=encode_dds(changed.get('albedo',old.base['albedo']))
                restored=Brush({'diffuse':path,'maps':{},'scalars':{}},raw)
                restored.select(old.stamp_entry);restored.settings(old.channels,old.scale,old.rotation);restored.blend_mode=old.blend_mode
                return raw,restored
            def finish_apply(self):
                super().finish_apply()
                if self.status.get().startswith('Baked textures'):self.status.set('Base Color saved. Preview-only PBR channels and session layers were not published.')
        painter=GlobalColorPaint(owner,mesh,SimpleNamespace(path=path+' • '+(model or 'flat UV preview')),ids,key,entry,raw,None,apply_color,app.mesh_executor)
        painter.apply_btn.configure(text='Apply Base Color');painter.status.set('Material brush compatibility mode. Only Base Color will be saved.')
    return painter
