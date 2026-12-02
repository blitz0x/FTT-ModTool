"""Project-first native playtest dialog. Existing MO2 workflow remains optional."""
from pathlib import Path
import os
import tkinter as tk
from tkinter import ttk
from dark_dialogs import filedialog, messagebox
from window_policy import EditorWindow
from preferences import read_settings, update_settings
from nvforever_playtest import DirectPlaytest, test_home
from background_publish import run_job, PublishCancelled
from core import World
from edit_history import clone_world
from native_pbr_validation import cli_path, inspect as inspect_pbr


def open_playtest(app):
    if not app.character_save_ready():return
    old=getattr(app,'native_playtest_window',None)
    if old and old.winfo_exists():old.refresh_setup();old.deiconify();old.lift();return old
    d=app.native_playtest_window=EditorWindow(app);d.title('Playtest or install project — NVForever');d.geometry('810x750');d.minsize(720,680)
    p=ttk.Frame(d,padding=14);p.pack(fill='both',expand=True)
    ttk.Label(p,text='Playtest or install in NVForever',style='Title.TLabel').pack(anchor='w')
    ttk.Label(p,text='Install your project for normal play, or build it in an isolated test environment. Playtesting keeps your normal mods and saves separate. Close the game and launcher before installing or updating.',style='Hint.TLabel',wraplength=720).pack(fill='x',pady=(3,10))
    from game_setup_ui import configured_paths, open_setup
    engine=tk.StringVar(d);launcher=tk.StringVar(d)
    def refresh_setup():
        paths=configured_paths(app.preferences_path)
        engine.set(paths['nvforever_engine']);launcher.set(paths['nvforever_launcher'])
    d.refresh_setup=refresh_setup;refresh_setup()
    for title,var in [('Native launcher',launcher),('Game executable (direct start)',engine)]:
        row=ttk.Frame(p);row.pack(fill='x',pady=4);ttk.Label(row,text=title,width=29).pack(side='left');ttk.Entry(row,textvariable=var,state='readonly').pack(side='left',fill='x',expand=True)
    ttk.Button(p,text='Game & NVForever setup…',command=lambda:open_setup(app)).pack(anchor='e')
    ttk.Label(p,text='Launcher and engine must be from a compatible build. If the separately compiled launcher cannot locate the engine, use a prepared NVForever distribution or Start engine instead.',style='Hint.TLabel',wraplength=720).pack(fill='x',pady=(2,8))
    state=tk.StringVar(d,value='Ready to build. A named project is required for isolated test saves.');context=tk.StringVar(d)
    ttk.Label(p,textvariable=context,style='Hint.TLabel',wraplength=720).pack(fill='x',pady=4)
    ttk.Label(p,textvariable=state,wraplength=720,justify='left').pack(fill='x',pady=7)
    def refresh():
        master=app.game_master;data=getattr(master,'data_dir',Path(master.path).parent if master else 'Not connected')
        home=str(test_home(app.preferences_path,app.project)) if app.project else 'Save project to establish test home'
        context.set(f'Game Data: {data}\nTest home: {home}')
    def validate_pbr(backend,frozen,master,listing=False):
        cli=cli_path(read_settings(app.preferences_path),launcher.get().strip(),engine.get().strip())
        result=run_job(d,app,'Checking published PBR materials…',lambda control:inspect_pbr(backend,frozen,master,cli,control,listing))
        summary=result['status']+(('\nReport: '+result['log']) if result.get('log') else '')
        state.set(summary);app.status.set(result['status'].split('\n')[0])
        console=getattr(app,'nvforever_console',None)
        if console and console.winfo_exists():console.append('info','\n'+summary+'\n')
        return result,summary
    def action(mode=None,publish=True,pbr_view=None,validate_only=False,disable=False,normal=False):
        if not app.publish_ready() or not app.require_master():return
        try:
            refresh_setup()
            proc=getattr(app,'native_playtest_process',None)
            if proc is not None and proc.poll() is None:raise ValueError('Close the previous NVForever launcher or game first.')
            app.end_stroke();app.finish_edit();app.settings()
            if publish and not app.confirm_export_selection(d):return
            if not app.project or publish:
                if not app.save():return
            refresh();master=app.game_master;data=getattr(master,'data_dir',Path(master.path).parent)
            if normal:
                from nvforever_install import NormalInstall,normal_home
                home=normal_home()
                if not messagebox.askyesno('Regular NVForever installation',('Disable this installed mod? Your saves and files will be kept.' if disable else 'Build and enable this project in the regular NVForever launcher? This changes your normal mod list, not the isolated test environment.')+'\n\n'+str(home),parent=d):return
                backend=NormalInstall(home,data,launcher.get().strip(),engine.get().strip())
            else:backend=DirectPlaytest(test_home(app.preferences_path,app.project),data,launcher.get().strip(),engine.get().strip())
            if mode:backend.executable(mode)
            frozen=World(**clone_world(app.world.__dict__))
            if disable:
                if not normal and not messagebox.askyesno('Disable test mod','Disable this project in its isolated test home? Published files and saves are retained. Avoid loading saves that depend on the mod while disabled.',parent=d):return
                plugin=run_job(d,app,('Disabling installed mod…' if normal else 'Disabling test mod…'),lambda control:backend.disable(frozen,master,control))
                state.set(f'Disabled {plugin}. Saves and published files retained. Install again to re-enable.' if normal else f'Disabled {plugin}. Saves and published files retained. Open last build or publish to enable again.');app.status.set(state.get());return
            if mode and not publish:
                status=run_job(d,app,'Checking last published build…',lambda control:backend.build_status(frozen,master))
                if status['built']!=status['current'] and not messagebox.askyesno('Older project build','The last published build does not match the current project. Open it anyway? Choose No and publish again to test your latest edits.',parent=d):return
            if validate_only:
                result,summary=validate_pbr(backend,frozen,master,True)
                messagebox.showinfo('Native PBR report',summary,parent=d);return
            if publish:
                transition=run_job(d,app,'Checking published plugin identity…',lambda control:backend.transition_info(frozen))
                if transition and not messagebox.askyesno('Update installed build' if normal else 'Update test build',f'Your new content requires {transition[1]} instead of {transition[0]}. ModTool will keep a backup of the old build, replace the active plugin and preserve your saves.\n\nStart a new game: existing saves may depend on the previous plugin name. Continue?',parent=d):return
                report,folder,plugin=run_job(d,app,'Publishing full project for NVForever…',lambda control:backend.publish(frozen,master,control))
                state.set(f'Published {plugin} • {report["published_resources"]} resource files. Native load order enabled.\nRevision: {report["project_revision"][:12]} · Plugin SHA-256: {report["plugin_sha256"][:12]}');app.status.set(state.get())
                if report.get('previous_build_archive'):
                    messagebox.showinfo('Build updated','The new plugin is enabled. Start a new game rather than loading a save made with the old plugin. Your saves were not changed.\n\nPrevious build backup:\n'+report['previous_build_archive'],parent=d)
                from ftt.navigation.publish_warnings import summary as navigation_summary
                if warning:=navigation_summary(report):messagebox.showwarning('Published — navigation review',warning,parent=d)
                for key in ('voice_warnings','script_warnings'):
                    if report.get(key):messagebox.showwarning('Publish warnings','\n'.join(report[key][:10]),parent=d)
                if report.get('character_restoration_notices'):
                    messagebox.showinfo('Character restoration','Character recovery records prepared. Test with disposable saves.\n'+'\n'.join(str(i.get('name',''))+': '+str(i.get('mode','')) for i in report['character_restoration_notices']),parent=d)
            validation_status=''
            if normal and publish:
                state.set(f'Installed {plugin} in your regular NVForever home. Close ModTool and open the regular launcher to play.\n{folder}');app.status.set(state.get());return
            if publish and (folder/'textures'/'pbr').is_dir():
                result,summary=validate_pbr(backend,frozen,master)
                validation_status='\n'+result['status'].split('\n')[0]
                if result['ok'] is False:
                    findings=[f'{f.get("path", "")}: {f.get("message", "")}' for f in result.get('findings',[]) if isinstance(f,dict) and f.get('level')=='error'][:5]
                    detail=summary+'\n'+'\n'.join(findings)
                    if mode and not messagebox.askyesno('Native PBR errors',detail+'\n\nThe build is published. Launch anyway?',parent=d):return
                    if not mode:messagebox.showwarning('Native PBR errors',detail,parent=d)
            if mode:
                proc,log,plugins=run_job(d,app,'Launching NVForever…',lambda control:backend.launch(frozen,master,mode,control,pbr_view=pbr_view))
                app.native_playtest_process=proc
                app.native_playtest_log=(str(backend.home),str(log),list(plugins),proc.pid)
                from nvforever_playtest import launch_identity
                try:
                    identity=launch_identity(log);revision_status='\n'+('Published revision matches current project.' if identity['Built project revision']==identity['Current project revision'] else 'WARNING: launched an older project revision.')
                except (ValueError,OSError):revision_status='\nBuild identity unavailable; republish before recording runtime evidence.'
                state.set(f'Started {mode} process (PID {proc.pid}). Confirm project is checked on Mods page / in game.\nLaunch log: {log}{revision_status}{validation_status}')
                app.status.set(f'NVForever {mode} started; runtime not yet verified.')
                console=getattr(app,'nvforever_console',None)
                if console and console.winfo_exists():console.append('info',f'\nNative playtest PID {proc.pid}\nHome: {backend.home}\nLoad order: {plugins}\nLaunch log: {log}\n')
                def poll():
                    if not d.winfo_exists():return
                    code=proc.poll()
                    if code is None:d.after(800,poll)
                    else:
                        state.set(f'{mode.capitalize()} process exited ({code}). Game may have been launched separately.\nLaunch log: {log}')
                        if console and console.winfo_exists():console.append('info',f'Native {mode} process exited ({code}). Log: {log}\n')
                d.after(800,poll)
        except PublishCancelled:state.set('Cancelled before the next protected operation.')
        except Exception as exc:state.set(str(exc));messagebox.showerror('NVForever playtest',str(exc),parent=d)
    ttk.Separator(p).pack(fill='x',pady=6)
    ttk.Label(p,text='Install for normal play',style='Title.TLabel').pack(anchor='w')
    ttk.Label(p,text='Install or update your full project in the regular launcher. ModTool is not needed to start the game.',style='Hint.TLabel',wraplength=720).pack(anchor='w')
    row=ttk.Frame(p);row.pack(fill='x',pady=4)
    ttk.Button(row,text='Install / update mod',style='Accent.TButton',command=lambda:action(normal=True)).pack(side='left',padx=(0,6))
    ttk.Button(row,text='Disable installed mod…',command=lambda:action(publish=False,disable=True,normal=True)).pack(side='left')
    ttk.Separator(p).pack(fill='x',pady=6)
    ttk.Label(p,text='Isolated playtest',style='Title.TLabel').pack(anchor='w')
    row=ttk.Frame(p);row.pack(fill='x',pady=7)
    for label,fn,style in [('Publish & open launcher',lambda:action('launcher'),'Accent.TButton'),('Build test mod only',lambda:action(),'TButton'),('Open last build',lambda:action('launcher',False),'TButton')]:ttk.Button(row,text=label,command=fn,style=style).pack(side='left',padx=(0,6))
    row=ttk.Frame(p);row.pack(fill='x',pady=4)
    ttk.Button(row,text='Publish & start engine',command=lambda:action('engine')).pack(side='left')
    ttk.Button(row,text='Disable test mod…',command=lambda:action(publish=False,disable=True)).pack(side='left',padx=6)
    row=ttk.Frame(p);row.pack(fill='x',pady=4)
    ttk.Label(row,text='PBR diagnostic view').pack(side='left',padx=(0,6))
    views={'Authored materials':'authored','Roughness':'roughness','Metallic':'metallic','Occlusion':'occlusion','Normals':'normal','Height':'height','Reflection':'reflection'}
    view=tk.StringVar(d,value='Authored materials')
    ttk.Combobox(row,textvariable=view,values=tuple(views),state='readonly',width=19).pack(side='left')
    ttk.Button(row,text='Inspect last build',command=lambda:action('engine',False,views[view.get()])).pack(side='left',padx=6)
    ttk.Button(row,text='Validate last build',command=lambda:action(publish=False,validate_only=True)).pack(side='left',padx=4)
    ttk.Label(p,text='Published PBR packs are checked automatically when fnvtool is available (set its path in Game & NVForever setup). Validation checks file format, not visual quality.',style='Hint.TLabel',wraplength=720).pack(fill='x',pady=4)
    ttk.Label(p,text='Open last build does not include later project edits. Native launch opens the main menu or launcher; automatic cell travel is not assumed.',style='Hint.TLabel',wraplength=720).pack(fill='x',pady=5)
    refresh();return d
