"""Project-first native playtest dialog. Existing MO2 workflow remains optional."""
from pathlib import Path
import os
import tkinter as tk
from tkinter import ttk, filedialog
from dark_dialogs import messagebox
from window_policy import EditorWindow, center_dialog
from preferences import read_settings, update_settings
from nvforever_playtest import DirectPlaytest, test_home
from background_publish import run_job, PublishCancelled
from core import World
from edit_history import clone_world
from native_pbr_validation import cli_path, inspect as inspect_pbr


def open_diagnostics(app):
    return open_playtest(app, diagnostics=True)


def open_playtest(app, diagnostics=False, uv_probe=None):
    if not app.character_save_ready():return
    attr='native_uv_probe_window' if uv_probe else 'native_pbr_window' if diagnostics else 'native_playtest_window'
    old=getattr(app,attr,None)
    if old and old.winfo_exists():
        if uv_probe:old.destroy()
        else:old.refresh_setup();old.deiconify();old.lift();return old
    d=EditorWindow(app);setattr(app,attr,d)
    d.title('Mesh & UV comparison — NVForever' if uv_probe else 'Published PBR diagnostics — NVForever' if diagnostics else 'Playtest or install project — NVForever')
    d.geometry('800x460' if diagnostics else '840x580')
    outer=ttk.Frame(d,padding=14);outer.pack(fill='both',expand=True)
    footer=ttk.Frame(outer);footer.pack(side='bottom',fill='x',pady=(8,0))
    ttk.Button(footer,text='Close',command=d.destroy).pack(side='right')
    feedback=ttk.Frame(outer);feedback.pack(side='bottom',fill='x',pady=(7,0))
    from design_ui import BG, FG, MUTED
    # The launch controls must not live inside a scrolling canvas. Keep all
    # actions visible, even when the window first receives mouse focus.
    p=ttk.Frame(outer);p.pack(fill='both',expand=True)
    ttk.Label(p,text='Mesh & UV comparison' if uv_probe else 'Published PBR diagnostics' if diagnostics else 'Playtest or install in NVForever',style='Title.TLabel').pack(anchor='w')
    from game_setup_ui import configured_paths
    from nvforever_install import normal_home, launch_regular
    engine=tk.StringVar(d);launcher=tk.StringVar(d)
    state=tk.StringVar(d,value='Ready. Choose how you want to run NVForever.')
    profile=tk.StringVar(d);setup_status=tk.StringVar(d)
    def refresh():
        if app.project:
            home=test_home(app.preferences_path,str(app.project)+'.uv-diagnostics' if uv_probe else app.project)
            profile.set(f'Test profile: {Path(app.project).stem}  ·  {home.name[:8]}')
        else:profile.set('Test profile: save a named project to create one.')
    def refresh_setup():
        paths=configured_paths(app.preferences_path)
        engine.set(paths['nvforever_engine']);launcher.set(paths['nvforever_launcher'])
        missing=[name for name,value in [('Launcher',launcher.get()),('Direct engine',engine.get())] if not value or not Path(value).is_file()]
        text=(' / '.join(missing)+' not configured. Use Game & NVForever setup.') if missing else ''
        if setup_status.get()!=text:setup_status.set(text)
        refresh()
    d.refresh_setup=refresh_setup;refresh_setup()
    def profile_details():
        try:
            normal=str(normal_home())
            isolated=str(test_home(app.preferences_path,str(app.project)+'.uv-diagnostics' if uv_probe else app.project)) if app.project else 'Save a named project first.'
            messagebox.showinfo('NVForever profiles',f'Normal play home (regular mod list and saves):\n{normal}\n\nIsolated test home (separate mod list, settings and saves):\n{isolated}\n\nThe launcher and engine use the selected home, including their in-game Mods list. Each named project path gets its own stable test home.\n\nLaunch logs and custom-start script traces are in ftt-launch-logs inside the corresponding home. Normal game launch uses the configured engine directly; the launcher may use a different executable.',parent=d)
        except (OSError,ValueError) as exc:messagebox.showerror('NVForever profiles',str(exc),parent=d)
    def save_startup_capture():
        try:
            proc=getattr(app,'native_playtest_process',None)
            if proc is not None and proc.poll() is None:raise ValueError('Close the game and launcher before collecting startup logs.')
            homes={'normal':normal_home()}
            if app.project:homes['isolated']=test_home(app.preferences_path,str(app.project)+'.uv-diagnostics' if uv_probe else app.project)
            target=filedialog.asksaveasfilename(parent=d,title='Save startup diagnostics',initialdir=str(Path.home()),initialfile='FTT-Startup-Diagnostics.zip',defaultextension='.zip',filetypes=[('Diagnostic ZIP','*.zip')])
            if not target:return
            from startup_capture import capture
            path,count=run_job(d,app,'Collecting startup logs…',lambda control:capture(homes,target))
            state.set(f'Saved {count} log files to {path}. Share this ZIP to diagnose startup. No saves or game assets included.')
        except PublishCancelled:state.set('Cancelled.')
        except Exception as exc:messagebox.showerror('Startup diagnostics',str(exc),parent=d)
    def open_regular(direct=False):
        try:
            refresh_setup()
            proc=getattr(app,'native_playtest_process',None)
            if proc is not None and proc.poll() is None:raise ValueError('Close the previous NVForever launcher or game first.')
            exe=(engine if direct else launcher).get().strip();home=normal_home()
            proc=run_job(d,app,'Opening normal NVForever…',lambda control:launch_regular(exe,home,control,direct=direct,configured_engine=engine.get().strip()))
            app.native_playtest_process=proc
            state.set('Normal '+('game' if direct else 'launcher')+' opened. Uses your regular mod list and saves; no project rebuild.')
            log=getattr(proc,'ftt_startup_log',None)
            if isinstance(log,Path):
                state.set(state.get()+'\nStartup trace: '+str(log))
                if warnings:=getattr(proc,'ftt_startup_warnings',[]):messagebox.showwarning('Installed New Game check','\n'.join(warnings)+'\nReinstall or disable the project before starting a new game.',parent=d)
            app.status.set('Normal NVForever started.')
        except PublishCancelled:state.set('Cancelled.')
        except Exception as exc:state.set(str(exc));messagebox.showerror('Normal NVForever launcher',str(exc),parent=d)
    def validate_pbr(backend,frozen,master,listing=False):
        cli=cli_path(read_settings(app.preferences_path),launcher.get().strip(),engine.get().strip())
        result=run_job(d,app,'Checking published PBR materials…',lambda control:inspect_pbr(backend,frozen,master,cli,control,listing))
        summary=result['status']+(('\nReport: '+result['log']) if result.get('log') else '')
        state.set(summary);app.status.set(result['status'].split('\n')[0])
        console=getattr(app,'nvforever_console',None)
        if console and console.winfo_exists():console.append('info','\n'+summary+'\n')
        return result,summary
    def action(mode=None,publish=True,pbr_view=None,validate_only=False,disable=False,normal=False,stored_tangents=None):
        state.set('Preparing project…')
        if not app.publish_ready() or not app.require_master():
            state.set(app.status.get() or 'Finish the pending editor task or game setup before building.');return
        try:
            refresh_setup()
            proc=getattr(app,'native_playtest_process',None)
            if proc is not None and proc.poll() is None:raise ValueError('Close the previous NVForever launcher or game first.')
            app.end_stroke();app.finish_edit();app.settings()
            if publish and not app.confirm_export_selection(d):state.set('Build cancelled.');return
            if not app.project or publish:
                if not app.save():state.set('Build cancelled: project was not saved.');return
            refresh();master=app.game_master;data=getattr(master,'data_dir',Path(master.path).parent)
            if normal:
                from nvforever_install import NormalInstall,normal_home
                home=normal_home()
                if not messagebox.askyesno('Regular NVForever installation',('Disable this installed mod? Your saves and files will be kept.' if disable else 'Build and enable this project in the regular NVForever launcher? This changes your normal mod list, not the isolated test environment.')+'\n\n'+str(home),parent=d):return
                backend=NormalInstall(home,data,launcher.get().strip(),engine.get().strip())
            else:backend=DirectPlaytest(test_home(app.preferences_path,str(app.project)+'.uv-diagnostics' if uv_probe else app.project),data,launcher.get().strip(),engine.get().strip())
            if mode:backend.executable(mode)
            frozen=World(**clone_world(app.world.__dict__))
            if uv_probe:
                from ftt.materials.mesh_uv_diagnostics import install_probe
                if uv_probe[1]!='current':install_probe(frozen,*uv_probe)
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
                state.set(f'Installed {plugin} for normal play. Select Open normal launcher to play with your regular mods and saves.');app.status.set(state.get());return
            if publish and (folder/'textures'/'pbr').is_dir():
                result,summary=validate_pbr(backend,frozen,master)
                validation_status='\n'+result['status'].split('\n')[0]
                if result['ok'] is False:
                    findings=[f'{f.get("path", "")}: {f.get("message", "")}' for f in result.get('findings',[]) if isinstance(f,dict) and f.get('level')=='error'][:5]
                    detail=summary+'\n'+'\n'.join(findings)
                    if mode and not messagebox.askyesno('Native PBR errors',detail+'\n\nThe build is published. Launch anyway?',parent=d):return
                    if not mode:messagebox.showwarning('Native PBR errors',detail,parent=d)
            if mode:
                proc,log,plugins=run_job(d,app,'Launching NVForever…',lambda control:backend.launch(frozen,master,mode,control,pbr_view=pbr_view,**({"stored_tangents":stored_tangents} if stored_tangents is not None else {})))
                app.native_playtest_process=proc
                app.native_playtest_log=(str(backend.home),str(log),list(plugins),proc.pid)
                from nvforever_playtest import launch_identity
                try:
                    identity=launch_identity(log);revision_status='\n'+('Published revision matches current project.' if identity['Built project revision']==identity['Current project revision'] else 'WARNING: launched an older project revision.')
                except (ValueError,OSError):revision_status='\nBuild identity unavailable; republish before recording runtime evidence.'
                state.set(f'Isolated {mode} started. Confirm the project is enabled in the Mods list; regular mods and saves are not imported. Selected texture packs are included.{revision_status}{validation_status}')
                app.status.set(f'NVForever {mode} started; runtime not yet verified.')
                console=getattr(app,'nvforever_console',None)
                if console and console.winfo_exists():console.append('info',f'\nNative playtest PID {proc.pid}\nHome: {backend.home}\nLoad order: {plugins}\nLaunch log: {log}\n')
                def poll():
                    if not d.winfo_exists() or getattr(app,'native_playtest_process',None) is not proc:return
                    code=proc.poll()
                    if code is None:d.after(800,poll)
                    else:
                        state.set(f'Isolated {mode} exited ({code}). The game may still be running if started by the launcher.')
                        if console and console.winfo_exists():console.append('info',f'Native {mode} process exited ({code}). Log: {log}\n')
                d.after(800,poll)
        except PublishCancelled:state.set('Cancelled before the next protected operation.')
        except Exception as exc:state.set(str(exc));messagebox.showerror('NVForever playtest',str(exc),parent=d)
    def hint(parent,text=None,var=None):
        return ttk.Label(parent,text=text,textvariable=var,style='Hint.TLabel',wraplength=610,justify='left')
    def buttons(parent,items):
        row=ttk.Frame(parent);row.pack(fill='x',pady=(5,0))
        for i,(label,fn,accent) in enumerate(items):
            ttk.Button(row,text=label,command=fn,style='Accent.TButton' if accent else 'TButton').grid(row=0,column=i,sticky='ew',padx=(0,5))
            row.columnconfigure(i,weight=1)
    if uv_probe:
        hint(p,'Texture: '+uv_probe[0]+'\nDiagnostic material: '+uv_probe[1]+'\nThis builds a temporary copy of the project in a separate test profile. The checker and chrome tests replace only the selected texture with a flat-normal diagnostic material. The current-material test uses the last applied material. Regular installs and ordinary playtests are untouched.').pack(fill='x',pady=(5,12))
        buttons(p,[('Build & test stored tangents',lambda:action('engine',stored_tangents=True),True)])
        buttons(p,[('Build & test generated tangents',lambda:action('engine',stored_tangents=False),False)])
        hint(p,'Use the same location and lighting for both tests. The generated-tangent switch requires a compatible NVForever build. The game itself is the reference; the app preview is approximate.').pack(fill='x',pady=8)
    elif diagnostics:
        hint(p,'Build and inspect the current project, or inspect the last isolated test build. Validation checks material file format, not visual quality. Configure fnvtool in Game & NVForever setup.').pack(fill='x',pady=(5,12))
        views={'Authored materials':'authored','Roughness':'roughness','Metallic':'metallic','Occlusion':'occlusion','Normals':'normal','Height':'height','Reflection':'reflection'}
        view=tk.StringVar(d,value='Authored materials')
        ttk.Label(p,text='PBR diagnostic view').pack(anchor='w')
        ttk.Combobox(p,textvariable=view,values=tuple(views),state='readonly').pack(fill='x',pady=4)
        buttons(p,[('Build & inspect',lambda:action('engine',True,views[view.get()]),True),('Inspect last build',lambda:action('engine',False,views[view.get()]),False),('Validate last build',lambda:action(publish=False,validate_only=True),False)])
    else:
        hint(p,'Close NVForever before building or installing. Choose a profile below.').pack(fill='x',pady=(4,10))
        normal=ttk.LabelFrame(p,text='Install for normal play',padding=10);normal.pack(fill='x',pady=(0,10))
        hint(normal,'REGULAR PROFILE  •  Your existing mods, load order and saves').pack(fill='x')
        ttk.Label(normal,text='Install this project alongside your existing mods.',wraplength=610,justify='left').pack(fill='x',pady=(4,3))
        buttons(normal,[('Install / update mod',lambda:action(normal=True),True),('Open normal launcher',open_regular,False),('Disable installed mod…',lambda:action(publish=False,disable=True,normal=True),False)])
        buttons(normal,[('Start installed game',lambda:open_regular(True),False)])
        test=ttk.LabelFrame(p,text='Isolated playtest',padding=10);test.pack(fill='x')
        ttk.Label(test,textvariable=profile,style='Section.TLabel',wraplength=610).pack(fill='x')
        hint(test,'SEPARATE PROFILE  •  Its own settings, Mods list and saves').pack(fill='x',pady=(3,0))
        ttk.Label(test,text='Only this project, selected texture packs and official masters are enabled. Regular mods and saves are untouched.',wraplength=610,justify='left').pack(fill='x',pady=(4,3))
        buttons(test,[('Build & start test game',lambda:action('engine'),True),('Build & open test launcher',lambda:action('launcher'),False)])
        buttons(test,[('Build test mod only',lambda:action(),False),('Open last test build',lambda:action('launcher',False),False),('Disable test mod…',lambda:action(publish=False,disable=True),False)])
        from ftt.gameplay.alternate_start import startup_quest
        try:
            custom=startup_quest(app.world)
            if custom:hint(test,'This project replaces the opening. Build, then choose New Game.').pack(fill='x',pady=(5,0))
        except ValueError as exc:hint(test,str(exc)).pack(fill='x',pady=(5,0))
        hint(test,'Open last test build uses the previous build, without rebuilding.').pack(fill='x',pady=(6,0))
        ttk.Button(footer,text='Profile details…',command=profile_details).pack(side='left')
        ttk.Button(footer,text='Save startup diagnostics…',command=save_startup_capture).pack(side='left',padx=5)
    ttk.Separator(feedback).pack(fill='x',pady=(0,5))
    # Keep the footer geometry fixed even when launch logs or setup warnings change.
    setup_label=tk.Label(feedback,textvariable=setup_status,bg=BG,fg=MUTED,height=2,anchor='nw',justify='left',wraplength=610);setup_label.pack(fill='x')
    status_label=tk.Label(feedback,textvariable=state,bg=BG,fg=FG,height=2,anchor='nw',justify='left',wraplength=610);status_label.pack(fill='x')
    # Long status messages remain available without resizing the action area.
    status_label.bind('<Button-1>',lambda e:messagebox.showinfo('Playtest status',state.get(),parent=d))
    d.bind('<FocusIn>',lambda e:refresh_setup() if e.widget is d else None,add='+')
    d.bind('<Escape>',lambda e:d.destroy())
    refresh();d.update_idletasks()
    # Fit actual font metrics and DPI rather than relying on a guessed height.
    # The native minimum size prevents shrinking controls out of view.
    d.minsize(max(680,d.winfo_reqwidth()),max(400,d.winfo_reqheight()))
    d.geometry(f'{max(d.winfo_width(),d.winfo_reqwidth(),680)}x{max(d.winfo_height(),d.winfo_reqheight(),400)}')
    center_dialog(d,app);return d
