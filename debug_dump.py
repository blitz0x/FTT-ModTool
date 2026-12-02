"""Explicit, read-only diagnostic archives. No automatic dumps or game writes."""
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import base64
import hashlib
import json
import os
import platform
import sys
import zipfile
import io


SCHEMA = 1
MAX_LOG_BYTES = 256 * 1024
COMPACT_SUMMARY_BYTES = 2 * 1024 * 1024
COMPACT_GEOMETRY_BYTES = 8 * 1024 * 1024
COMPACT_OTHER_BYTES = 256 * 1024
COMPACT_ARCHIVE_BYTES = 16 * 1024 * 1024
MAX_MESH_BYTES = 32 * 1024 * 1024
MAX_MESHES = 24
MAX_VERTICES = 500_000


def payload_info(text):
    h = hashlib.sha256()
    for i in range(0, len(text), 1024 * 1024):
        h.update(text[i:i + 1024 * 1024].encode('utf-8'))
    return {'omitted_payload': True, 'characters': len(text), 'encoded_sha256': h.hexdigest()}


def summarize(value, key=''):
    """Preserve project structure, but omit embedded binary/base64 payloads."""
    if isinstance(value, dict):
        if key in ('assets', 'outfit_assets'):
            return {k: payload_info(v) if isinstance(v, str) else summarize(v) for k, v in value.items()}
        return {k: summarize(v, k) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        if key == 'rows':
            return [[r[0], summarize(r[1]), payload_info(r[2])] if isinstance(r, (list, tuple)) and len(r) == 3 and isinstance(r[2], str) else summarize(r) for r in value]
        return [summarize(v) for v in value]
    if isinstance(value, str) and (key in ('bundle', 'archive') or len(value) > 4096):
        return payload_info(value)
    return value


def mesh_data(mesh):
    """Coordinates/triangles, not DDS, NIF, or full game files."""
    if mesh is None:
        return None
    result = {'vertex_count': len(mesh.vertices), 'triangle_count': len(mesh.faces),
              'parts': mesh.parts, 'notes': mesh.preview_notes, 'normal_paths':mesh.normal_paths}
    if len(mesh.vertices) > MAX_VERTICES or len(mesh.faces) > MAX_VERTICES * 2:
        result['omitted'] = 'Geometry exceeds diagnostic budget'
        return result
    result.update(vertices=mesh.vertices, faces=mesh.faces)
    for key in ('preview_head_range', 'outfit_inspection_ranges', 'outfit_correction_ranges', 'outfit_reference_vertices'):
        if hasattr(mesh, key):
            result[key] = getattr(mesh, key)
    return result


def workshop_snapshot(workshop):
    """Capture Tk-owned state on the UI thread; no baking or encoding here."""
    from ftt.characters.character_save import state
    from ftt.projects.project_characters import signature
    c = workshop.character
    # Raw replacements in state() are immutable, but unnecessary for the light dump.
    settings = state(c, bool(workshop.shared_body))
    for k in ('replacements', 'private_replacements', 'shared_replacements', 'private_meshes', 'shared_meshes'):
        settings.pop(k, None)
    outfit = workshop.outfit_values.get(workshop.outfit.get())
    meta = {'key': workshop.project_key, 'name': getattr(c, 'project_name', None) or c.row.name or c.row.edid,
            'source': c.row.source, 'female': c.female, 'shared_body': workshop.shared_body,
            'outfit': workshop.outfit.get(), 'outfit_path': outfit.path if outfit else None,
            'facegen_preview': c.facegen_preview, 'facegen_basis_preview': c.facegen_basis_preview,
            'head_only': workshop.head_only.get(), 'hide_hair': workshop.hide_hair.get(),
            'model_loading': bool(workshop.model_future), 'settings': settings,
            'resources': [signature(r) for r in c.resources], 'notes': list(getattr(workshop, 'model_notes', []))}
    # Capture displayed mesh objects, not widgets; the modal progress guard prevents
    # user edits, and normal preview refresh replaces the mesh rather than editing it.
    animation=getattr(workshop,'animation',None)
    if animation is not None:
        meta['animation']={'running':animation.running,'ended':animation.ended,'asset':animation.asset_path,'elapsed_requested':animation.elapsed,'status':animation.status.get()}
    meshes = [getattr(v, 'mesh', None) for v in workshop.models]
    # Independent source reads on the worker.  No UI or project changes.
    from ftt.characters.character_save import detach
    return meta, meshes, detach(c), outfit


def character_geometry(snapshot, world, control):
    from ftt.characters.character_preview import load_pieces, resolved_pieces
    from ftt.characters.body_studio import shape_frames, shape_settings, piece_vertices
    from meshes import parse_nif
    meta, previews, c, outfit = snapshot
    result = {'workshop': summarize(meta), 'displayed': {k: mesh_data(m) for k, m in zip(('original', 'edited'), previews)},
              'reference_cases': {}, 'saved_meshes': [], 'errors': []}
    for title, clothing, fg, working in [('bare_original', None, False, False), ('outfit_original', outfit, False, False), ('bare_reference', None, False, True), ('bare_facegen', None, True, True), ('outfit_reference', outfit, False, True), ('outfit_facegen', outfit, True, True)]:
        control.stage('Inspecting character geometry: ' + title + '…')
        try:
            pieces, notes = load_pieces(c, clothing, working=working, facegen=fg, library=c.library, load_textures=False, labels={'Head', 'Upper body', 'Left hand', 'Right hand'})
            resolved = resolved_pieces(c, pieces, working)
            frames = shape_frames(resolved, *shape_settings(c), c.sculpt_strokes)
            rows = []
            for p in resolved:
                data = mesh_data(p.mesh)
                if 'vertices' in data:
                    data['deformed_vertices'] = piece_vertices(p, c.shape_values, frames) if working else list(p.mesh.vertices)
                    if working and p.outfit_path:
                        from ftt.characters.outfit_correction import field_for, deform
                        data['deformed_vertices'] = deform(field_for(c,p.outfit_path,sum(p.mesh.bounds[0])/2),p.mesh.vertices,data['deformed_vertices'])
                data.update(label=p.label, path=p.outfit_path or (p.model_resource.path if p.model_resource else None), texture_path=p.resource.path if p.resource else None, normal_paths=p.mesh.normal_paths, resource_slot=p.model_resource.slot if p.model_resource else None)
                rows.append(data)
            frame_keys = ('b', 'cx', 'cy', 'lo', 'hi', 'height', 'body_top', 'reference_lo', 'reference_height', 'calibration', 'half', 'torso', 'chest_depth', 'chest_mid')
            result['reference_cases'][title] = {'pieces': rows, 'notes': notes, 'frames': {k: {attr: getattr(f, attr) for attr in frame_keys} if f else None for k, f in zip(('body', 'face'), frames)}}
        except Exception as exc:
            result['errors'].append(title + ': ' + str(exc))
    # Actual saved mesh bytes are decoded and parsed, not included as raw NIFs.
    saved = world.get('project_characters', {}).get(meta['key'], {})
    body = world.get('shared_bodies', {}).get('female' if meta['female'] else 'male', {})
    candidates = [('individual', p, v) for p, v in saved.get('assets', {}).items() if p.lower().endswith('.nif')]
    relevant = {r[1] for r in meta['resources'] if isinstance(r[1], str) and r[1].lower().endswith('.nif')}
    relevant.add(meta['outfit_path'])
    candidates += [('global_body', p, v) for p, v in body.get('assets', {}).items() if p in relevant]
    candidates += [('global_outfit', p, v) for p, v in body.get('outfit_assets', {}).items() if p in relevant]
    # Prioritize exact selected head/body/outfit assets, then other saved meshes.
    from ftt.characters.outfit_fit import inventory_body_rows, local_id
    from ftt.characters.character_preview import outfit_for
    token=saved.get('token')
    private_paths={}
    if token:
        for p in result['reference_cases'].get('bare_reference',{}).get('pieces',[]):
            if p['label'] in ('Head','Upper body') and p.get('resource_slot') is not None:
                private_paths[p['label']]=f'meshes/characters/nvfmt_variants/{token}/body_{p["resource_slot"]}.nif'
        if outfit:
            try:
                matches=[r for r in inventory_body_rows(c) if (o:=outfit_for(c,r)) and o.path==outfit.path]
                if len(matches)==1:private_paths['outfit']=f'meshes/characters/nvfmt_variants/{token}/outfit_{local_id(matches[0]):06x}.nif'
            except Exception as exc:result['errors'].append('Saved outfit mapping: '+str(exc))
    result['private_paths']=private_paths
    priority=set(private_paths.values())|relevant
    candidates.sort(key=lambda row: (row[1] not in priority, row[0], row[1]))
    for scope, path, encoded in candidates[:MAX_MESHES]:
        control.stage('Inspecting saved mesh: ' + Path(path).name + '…')
        row = {'scope': scope, 'path': path}
        try:
            if len(encoded) > MAX_MESH_BYTES * 4 // 3 + 4:
                raise ValueError('Mesh exceeds diagnostic size limit')
            raw = base64.b64decode(encoded, validate=True)
            row.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), geometry=mesh_data(parse_nif(raw, character_preview=True, bind_candidates=False)))
        except Exception as exc:
            row['error'] = str(exc)
        result['saved_meshes'].append(row)
    if len(candidates) > MAX_MESHES:
        result['errors'].append(f'Saved mesh limit: {len(candidates)-MAX_MESHES} meshes omitted')
    # Source and committed assets are intentionally reported as candidates, not
    # an inferred VFS winner. A draft can differ from the committed project.
    from neck_diagnostics import saved_cases
    result['saved_neck_cases']=saved_cases(result)
    return result


def write_json(archive, name, obj):
    # Streaming avoids making an extra copy of the entire project JSON in memory.
    with archive.open(name, 'w', force_zip64=True) as output:
        for chunk in json.JSONEncoder(ensure_ascii=True, separators=(',', ':'), allow_nan=False).iterencode(obj):
            for i in range(0, len(chunk), 1024 * 1024):
                output.write(chunk[i:i + 1024 * 1024].encode('utf-8'))


class BudgetExceeded(ValueError):pass


def bounded_json(obj, limit):
    out=io.BytesIO()
    for chunk in json.JSONEncoder(ensure_ascii=True,separators=(',', ':'),allow_nan=False).iterencode(obj):
        raw=chunk.encode('utf-8')
        if out.tell()+len(raw)>limit:raise BudgetExceeded('Diagnostic member exceeds budget')
        out.write(raw)
    return out.getvalue()


def sampled_geometry(value, count):
    """Retain index-correlated samples and extrema; never call samples full meshes."""
    if isinstance(value, dict):
        vertices=value.get('vertices')
        if isinstance(vertices,(tuple,list)) and len(vertices)>count:
            n=len(vertices); indices=set(range(0,n,max(1,(n+count-1)//count)))
            for axis in range(3):
                indices.update(sorted(range(n),key=lambda i:vertices[i][axis])[:32])
                indices.update(sorted(range(n),key=lambda i:vertices[i][axis])[-32:])
            indices=sorted(indices)
            result={k:sampled_geometry(v,count) for k,v in value.items() if k not in ('vertices','faces','deformed_vertices','outfit_reference_vertices')}
            result.update(vertices=[vertices[i] for i in indices],vertex_indices=indices,geometry_sampled=True,original_vertex_count=n,faces_omitted=True)
            deformed=value.get('deformed_vertices')
            if isinstance(deformed,(tuple,list)) and len(deformed)==n:result['deformed_vertices']=[deformed[i] for i in indices]
            return result
        return {k:sampled_geometry(v,count) for k,v in value.items() if k!='outfit_reference_vertices'}
    if isinstance(value,(tuple,list)):return [sampled_geometry(v,count) for v in value]
    return value


def compact_member(z,name,obj,limit,fallback=None):
    try:raw=bounded_json(obj,limit)
    except BudgetExceeded:
        raw=bounded_json(fallback if fallback is not None else {'omitted':'Diagnostic member exceeds compact budget'},limit)
    z.writestr(name,raw)


def compact_geometry(z,data):
    try:raw=bounded_json(data,COMPACT_GEOMETRY_BYTES)
    except BudgetExceeded:
        for count in (4096,1024,256):
            try:
                sampled=sampled_geometry(data,count)
                sampled['compact_note']='Geometry sampled to fit the compact dump; vertex_indices correspond to original vertex indices. Triangle topology may be omitted.'
                raw=bounded_json(sampled,COMPACT_GEOMETRY_BYTES);break
            except BudgetExceeded:continue
        else:raw=bounded_json({'workshop':data.get('workshop'), 'omitted':'Geometry exceeded compact budget even after sampling'},COMPACT_GEOMETRY_BYTES)
    z.writestr('character-geometry.json',raw)


def write_dump(folder, world, metadata, logs, control, full=False, workshop=None, profile=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    dest = folder / f'FTT-Debug-{stamp}-{uuid4().hex[:8]}.zip'
    temp = dest.with_suffix('.partial')
    try:
        control.stage('Collecting project and character settings…')
        with zipfile.ZipFile(temp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as z:
            metadata = dict(metadata, schema=SCHEMA, created_utc=datetime.now(timezone.utc).isoformat(), full_project=full,
                            note='Committed in-memory project at capture time. Workshop data, if present, may include unsaved settings. Not a gameplay trace.')
            from ftt.projects.project_size import analyze
            size_report=analyze(world,control)
            if full:
                write_json(z, 'manifest.json', metadata)
                write_json(z, 'project-summary.json', summarize(world))
                write_json(z, 'project-size.json',size_report)
            else:
                compact_member(z,'manifest.json',metadata,COMPACT_OTHER_BYTES)
                compact_member(z,'project-size.json',size_report,COMPACT_OTHER_BYTES,{k:v for k,v in size_report.items() if k!='largest_payloads'})
                summary=summarize(world)
                fallback={'omitted':'Full scene metadata exceeds compact budget','project_characters':summary.get('project_characters',{}),'shared_bodies':summary.get('shared_bodies',{}),'export_exclusions':summary.get('export_exclusions',[])}
                try:compact_member(z,'project-summary.json',summary,COMPACT_SUMMARY_BYTES,fallback)
                except BudgetExceeded:compact_member(z,'project-summary.json',{'omitted':'Project metadata exceeds compact budget; see project-size.json'},COMPACT_SUMMARY_BYTES)
            if full:
                control.stage('Writing full project snapshot…')
                write_json(z, 'project.json', world)
            if workshop is not None:
                geometry=character_geometry(workshop,world,control)
                from neck_diagnostics import report
                compact_member(z,'neck-boundary.json',report(geometry),COMPACT_OTHER_BYTES)
                if full:write_json(z,'character-geometry.json',geometry)
                else:compact_geometry(z,geometry)
            control.stage('Collecting recent diagnostic logs…')
            errors = []
            for name in ('events.log', 'events.log.1', 'events.log.2', 'faults.log'):
                try:
                    p = Path(logs) / name
                    if not p.is_file():continue
                    with p.open('rb') as f:
                        f.seek(max(0, p.stat().st_size - MAX_LOG_BYTES)); z.writestr('logs/'+name, f.read(MAX_LOG_BYTES))
                except OSError as exc:errors.append(name+': '+str(exc))
            if profile:
                try:
                    from mo2 import profile_lists
                    mods, plugins = profile_lists(profile)
                    compact_member(z,'mo2-profile.json',{'mods':mods,'plugins':plugins},COMPACT_OTHER_BYTES)
                except Exception as exc:errors.append('MO2 profile: '+str(exc))
            compact_member(z,'collection-notes.json',{'errors':errors,'logs_limit_bytes_per_file':MAX_LOG_BYTES,'compact_archive_limit':COMPACT_ARCHIVE_BYTES},COMPACT_OTHER_BYTES)
            z.writestr('README.txt', 'FTT ModTool diagnostic archive.\nProject summary omits embedded payloads; optional project.json is a full snapshot.\nCharacter geometry is diagnostic, not a game-ready asset. Logs and project names may contain local paths or private information. Review before sharing.\nNo game saves or complete installed game files are collected.\n')
        if not full and temp.stat().st_size>COMPACT_ARCHIVE_BYTES:raise BudgetExceeded('Compact archive exceeded its size limit; no oversized file was retained.')
        control.stage('Finishing diagnostic archive…', commit=True)
        os.replace(temp, dest)
        return dest
    finally:
        temp.unlink(missing_ok=True)


def reveal(folder):
    if sys.platform == 'win32':
        os.startfile(str(folder))
    else:
        import subprocess
        subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', str(folder)])


def capture(owner, app, workshop=None, mode=None):
    from dark_dialogs import messagebox
    from diagnostics import VERSION, session_path, root, log
    from preferences import read_settings
    from edit_history import clone_world
    from background_publish import run_job, PublishCancelled
    from hitch_monitor import monitor, interacting
    if getattr(app, '_publish_busy', False) or interacting(app) or getattr(app, 'history_pending', None) is not None:
        messagebox.showwarning('Debug dump', 'Finish the active editing gesture or operation before creating a dump.', parent=owner)
        return None
    if mode=='neck':
        if workshop is None:return None
        if workshop.model_future:
            messagebox.showinfo('Neck reproduction','Wait for the selected preview to finish loading.',parent=owner);return None
        if not messagebox.askyesno('Share neck reproduction','Include the selected character, saved and draft custom assets, selected global body/outfit, source head/body/outfit meshes and morph files, and full diagnostic geometry? Review the archive and third-party asset permissions before sharing. No logs or game saves are included.',parent=owner):return None
        choice=False
    elif mode=='full':
        if not messagebox.askyesno('Share project','Create a ZIP containing the full project snapshot, embedded custom assets, recent logs and mod names? This may be large. Review before sharing. No game saves are included.',parent=owner):return None
        choice=False
    else:
        choice = messagebox.askyesnocancel('Create debug dump', 'Create a shareable diagnostic ZIP.\n\nYes: compact diagnostic (recommended, maximum 16 MiB).\nNo: full project snapshot including embedded custom assets (can be hundreds of MB).\n\nLogs and project data can include local paths, mod names and private project content. Review the archive before sharing. No game saves are collected.', parent=owner)
        if choice is None:return None
    try:
        world = clone_world(vars(app.world))
        selected = workshop_snapshot(workshop) if workshop is not None else None
        prefs = read_settings(app.preferences_path)
        mo2 = prefs.get('mo2', {})
        if not isinstance(mo2,dict):mo2={}
        meta = {'application_version':VERSION, 'python':platform.python_version(), 'platform':platform.platform(),
                'project_file':Path(app.project).name if app.project else None, 'project_disk_bytes':Path(app.project).stat().st_size if app.project and Path(app.project).is_file() else None, 'dirty':app.dirty,
                'master':getattr(getattr(app,'game_master',None),'path',None).name if getattr(getattr(app,'game_master',None),'path',None) else None,
                'active_workflow':getattr(getattr(app,'workflows',None),'active',None), 'active_world_slot':app.world.world_slot,
                'tool':app.tool.get(), 'renderer':app.render_label.get(), 'timings':monitor.summary(),
                'undo_count':len(app.undo), 'redo_count':len(app.redo), 'autosave_status':app.auto_status.get(),
                'pending_character_save':bool(getattr(app,'pending_character_save',None)),
                'mo2_instance':mo2.get('instance'), 'mo2_launcher':mo2.get('title')}
        folder = root() / 'Debug Dumps'
        if mode=='neck':
            from neck_repro import write_repro
            # Avoid including unrelated project names, local paths or timing logs.
            path=run_job(owner,app,'Creating neck reproduction…',lambda control:write_repro(folder,world,selected,{'application_version':VERSION},control))
        else:
            path = run_job(owner,app,'Creating debug dump…',lambda control:write_dump(folder,world,meta,session_path(),control,full=not choice,workshop=selected,profile=mo2.get('profile')))
    except PublishCancelled:return None
    except Exception as exc:
        log.exception('Debug dump failed');messagebox.showerror('Debug dump',str(exc),parent=owner);return None
    try:reveal(path.parent)
    except OSError as exc:
        messagebox.showwarning('Debug dump created',f'Archive saved, but could not open the folder: {exc}\n\n{path}',parent=owner);return path
    messagebox.showinfo('Debug dump created',f'Share this ZIP file for analysis ({path.stat().st_size/1048576:.2f} MiB):\n\n{path}\n\nThe containing folder has been opened.',parent=owner)
    return path
