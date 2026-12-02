"""Explicit Home maintenance. Work on detached data, commit only after confirmation."""
import json
from pathlib import Path
import time
from tkinter import ttk
import tkinter as tk
from dark_dialogs import messagebox
from background_publish import run_job, PublishCancelled
from edit_history import clone_session, clone_world
from core import World
from multiworld import project_content
from project_store import is_container, compact
from session import stamp, write_project, write_recovery, AUTOSAVE_INTERVAL
from storage_stats import format_bytes
from ftt.projects.project_optimize import analyze


def persist(snapshot, path, previous, recovery, recovery_previous, recovery_stamp, control):
    """Commit named project first; report post-commit failures without pretending rollback."""
    World(**snapshot['world']).validate()
    control.stage('Saving optimized project…',commit=True)
    write_project(path,snapshot['world'],previous,expected=snapshot['project_stamp'])
    snapshot['project_stamp']=stamp(path)
    warnings=[]
    try:
        control.stage('Reclaiming unused project storage…',commit=True)
        compact(path,expected=snapshot['project_stamp'])
    except Exception as exc:warnings.append('Project compaction: '+str(exc))
    snapshot['project_stamp']=stamp(path)
    new_recovery_stamp=None
    try:
        control.stage('Updating recovery session…',commit=True)
        write_recovery(recovery,snapshot,recovery_previous,expected=recovery_stamp)
        new_recovery_stamp=stamp(recovery)
        try:
            compact(recovery,kind='session',expected=new_recovery_stamp)
        except Exception as exc:warnings.append('Recovery compaction: '+str(exc))
        new_recovery_stamp=stamp(recovery)
    except Exception as exc:warnings.append('Recovery update: '+str(exc))
    return snapshot,new_recovery_stamp,warnings


def show_report(app,report,title='Project asset inspection',summary=None):
    d=tk.Toplevel(app);d.title(title);d.geometry('800x470');d.transient(app)
    f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
    ttk.Label(f,text=f"{len(report['textures'])} unique textures  •  {report['eligible']} eligible  •  {format_bytes(report['estimated_binary_savings'])} potential savings").pack(anchor='w',pady=(0,8))
    if summary:ttk.Label(f,text=summary,wraplength=750,justify='left').pack(anchor='w',fill='x',pady=(0,8))
    area=ttk.Frame(f);area.pack(fill='both',expand=True)
    t=tk.Text(area,wrap='word',bg='#171b22',fg='#e3e8ef',relief='flat');scroll=ttk.Scrollbar(area,command=t.yview);t.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');t.pack(side='left',fill='both',expand=True)
    for row in sorted(report['textures'],key=lambda r:r['before_bytes'],reverse=True):
        target=f" → {row['target_width']} × {row['target_height']}" if 'target_width' in row else ''
        t.insert('end',f"{row.get('width','?')} × {row.get('height','?')}{target} | {row.get('format','?')} | {row['status']} | {format_bytes(row['before_bytes'])} → {format_bytes(row['after_bytes'])}\n")
        t.insert('end','\n'.join(row['resources'])+'\n'+(row.get('reason','')+'\n' if row.get('reason') else '')+'\n')
    t.insert('end',report['note'])
    meshes=report.get('global_meshes',{})
    if meshes.get('unique_meshes'):
        t.insert('end',f"\n\nGLOBAL BODY / OUTFIT MESHES\n{meshes['unique_meshes']} unique meshes • {format_bytes(meshes['uncompressed_bytes'])} uncompressed payload. Exact physical storage is shown on Home.\n")
        for row in meshes['meshes']:
            t.insert('end',f"\n{format_bytes(row['bytes'])} | {row['references']} reference(s)\n"+'\n'.join(row['paths'])+'\n')
    t.configure(state='disabled')
    def copy_report():
        d.clipboard_clear();d.clipboard_append(json.dumps(report,indent=2))
    ttk.Button(f,text='Copy diagnostic report',command=copy_report).pack(side='left',pady=(8,0));ttk.Button(f,text='Close',command=d.destroy).pack(side='right',pady=(8,0))


def optimize(app,inspect=False):
    if not app.publish_ready():return
    if not inspect:
        if not app.project or not is_container(app.project):
            messagebox.showinfo('Optimize project','Save the project as .ftt first.',parent=app);return
        if not app.close_direct_character():return
        app.finish_edit()
        app._finish_narrative_autosave(wait=True)
        if stamp(app.project)!=app.project_stamp:
            app.error('Project changed on disk. Reopen before optimizing.');return
    try:
        snapshot=clone_session(app.session_data())
        def scan(control):return analyze(snapshot['world'],control,apply=False)
        report=run_job(app,app,'Inspecting project textures…',scan)
        if inspect or not report['eligible']:
            show_report(app,report);return
        skipped=sum(r['status']=='skipped' for r in report['textures'])
        if not messagebox.askyesno('Optimize project',f"Reduce {report['eligible']} unique oversized textures to at most 2K (eyes 1K)?\n\nEstimated binary savings: {format_bytes(report['estimated_binary_savings'])}.\nSkipped textures: {skipped}.\n\nExisting compressed mip levels will be reused. Editable paint layers and unsupported textures are protected. This permanently removes the larger versions, saves the project and clears undo/redo history. No backup is created. The installed mod is unchanged until you publish again.\n\nProceed?",parent=app):return
        # Dialog event loops can run scheduled work; never apply a stale snapshot.
        app._finish_narrative_autosave(wait=True)
        if app.project is None or str(app.project)!=snapshot['project'] or stamp(app.project)!=app.project_stamp or project_content(app.world.__dict__)!=project_content(snapshot['world']):
            raise ValueError('Project changed during inspection. Run Optimize again.')
        snapshot=clone_session(app.session_data());path=Path(app.project);before=path.stat().st_size
        prior=app._saved_project_content['shared'] if app._saved_project_content else None
        def job(control):
            result=analyze(snapshot['world'],control,apply=True)
            if not result['eligible']:raise ValueError('No eligible textures remain.')
            committed,recovery_stamp,warnings=persist(snapshot,path,prior,app.session_path,app._saved_session_state,app._recovery_stamp,control)
            return result,committed,recovery_stamp,warnings,path.stat().st_size
        result,committed,recovery_stamp,warnings,after=run_job(app,app,'Optimizing project storage…',job)
        app.world.project_characters=committed['world']['project_characters']
        app.project_stamp=committed['project_stamp'];app._saved_project_content=project_content(clone_world(committed['world']))
        if recovery_stamp is not None:
            app._recovery_stamp=recovery_stamp;app._saved_session_state=clone_session(committed)
        app.clear_history();app._character_entry_changed();app._next_autosave_check=time.monotonic()+AUTOSAVE_INTERVAL
        app.workflows.refresh()
        summary=f"Saved project: {format_bytes(before)} → {format_bytes(after)}. Publish again to update the installed mod."+ ('\nWarnings:\n'+'\n'.join(warnings) if warnings else '')
        app.status.set(f"Optimized {result['eligible']} unique textures • {format_bytes(before)} → {format_bytes(after)}")
        show_report(app,result,'Optimization results',summary=summary)
    except PublishCancelled:return
    except Exception as exc:app.error(exc)
