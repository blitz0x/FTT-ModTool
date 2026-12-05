"""Isolated synthetic regression checks, with incremental reports and cancellation."""
import argparse, datetime, json, os, platform, re, subprocess, sys, tempfile, time, zipfile
from pathlib import Path
from diagnostics import VERSION
ROOT=Path(__file__).resolve().parent
FOUNDATION=('test_project_store','test_preview_certification','test_project_checkpoint','test_manual_save_worker','test_autosave_interval','test_history','test_processing','test_core','test_multiworld','test_project_records','test_project_readiness','test_startup','test_home_explorer','test_project_content_removal','test_background_publish','test_portable_release','test_preview_gameplay_reliability','test_final_performance_audit','test_diagnostics','test_edit_priority','test_developer_diagnostics','test_project_start','test_game_setup','test_startup_onboarding','test_viewport_regression','test_terrain_creation','test_visual_selection_upgrade','test_workspace_navigation','test_project_navigator','test_project_library','test_contextual_creation','test_guided_workflows','test_starter_templates','test_room_templates','test_direct_room_creation','test_housing_copy','test_auto_interior_nav','test_automatic_navigation','test_auto_exterior_nav','test_nav_prefab_repair','test_player_home','test_home_visual_choices','test_preview_edit','test_visual_room','test_npc_guided_experience','test_mod_doctor','test_native_deployment_safety','test_navigation_workflow','test_preview43_navigation_ui','test_preview44_character_ui','test_npc_creation_wizard','test_wizard_steps','test_wizard_drafts','test_actor_wizard_drafts','test_preview42_placement','test_npc_visual_placement','test_sound_studio','test_voice_clone','test_full_npc_voice','test_ai_runtime','test_home_life_workflow','test_plugin_transition','test_dialogue_voice','test_lip_and_wheel')
# Retain the latest preview fixes in the default gate, not only the complete suite.
FOUNDATION+=('test_quest_studio','test_preview10_performance','test_portable_content_preview11','test_interior_floor_coverage','test_preview13_ui','test_home_wizard_polish','test_player_home_original','test_preview17_nav','test_project_delete_preview18','test_release_audit_preview19','test_preview20_toolbar','test_focus_view','test_focus_parity','test_preview36_home','test_launcher_cleanup')
FOUNDATION+=('test_world_capacity','test_world_allocation','test_regional_view','test_cell_storage','test_paged_terrain','test_preview95_landscape','test_preview96_sculpt','test_voice_rights','test_patrol_route','test_placed_population')
# Five roadmap reference workflows, using synthetic records rather than real game assets.
REFERENCE=('test_quest_studio','test_preview_certification','test_player_home_original','test_interior_floor_coverage','test_npc_companion','test_dialogue_voice','test_record_equipment','test_gameplay_examples','test_gameplay_picker_guidance','test_arrival_destination','test_alternate_start','test_merchant_setup','test_quest_sequence','test_quest_journeys','test_quest_stage_graph','test_quest_branch_templates','test_quest_combat','test_retired_actor_import','test_quest_outcomes','test_multiworld','test_portable_release')
ARCHIVE=ROOT/'TestSuite.zip'

TEST_DIR=ROOT/'tests'

def available_modules():
    modules={p.stem for p in ROOT.glob('test_*.py')}
    if TEST_DIR.is_dir():modules.update(p.stem for p in TEST_DIR.glob('test_*.py'))
    elif ARCHIVE.is_file():
        with zipfile.ZipFile(ARCHIVE) as bundle:
            modules.update(Path(name).stem for name in bundle.namelist() if re.fullmatch(r'test_\w+\.py',name))
    return sorted(modules)

def activate_test_suite():
    source=TEST_DIR if TEST_DIR.is_dir() else ARCHIVE
    if source.exists() and str(source) not in sys.path:sys.path.append(str(source))

def isolated_env(sandbox):
    env=dict(os.environ,XDG_CONFIG_HOME=sandbox,LOCALAPPDATA=sandbox,APPDATA=sandbox,HOME=sandbox,USERPROFILE=sandbox,PYTHONUNBUFFERED='1')
    for key in ('NVF_DIAGNOSTIC_SESSION','NVF_STARTUP_PROGRESS','NVF_STARTUP_STATUS'):
        env.pop(key,None)
    from startup_bridge import ENV
    env.pop(ENV,None)
    env['PYTHONPATH']=os.pathsep.join(filter(None,(str(TEST_DIR) if TEST_DIR.is_dir() else str(ARCHIVE) if ARCHIVE.is_file() else '',env.get('PYTHONPATH',''))))
    return env

def run_process(command,log,timeout,cancel=None):
    """One child process; reap it before deleting temporary settings."""
    with tempfile.TemporaryDirectory(prefix='ftt-regression-') as sandbox, log.open('wb') as stream:
        if cancel is not None and cancel.is_set():return 'cancelled',None
        proc=subprocess.Popen(command,cwd=ROOT,env=isolated_env(sandbox),stdout=stream,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        deadline=time.monotonic()+timeout
        try:
            while True:
                code=proc.poll()
                if code is not None:return ('passed' if code==0 else 'failed'),code
                if cancel is not None and cancel.is_set():return 'cancelled',None
                if time.monotonic()>=deadline:return 'timeout',None
                time.sleep(.08)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=1)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()

def run_module(module,output,timeout,cancel=None):
    started=time.monotonic();log=output/(module+'.log')
    from rc_runtime import test_command
    status,code=run_process(test_command(module),log,timeout,cancel)
    content=log.read_text(encoding='utf-8',errors='replace')
    counts=re.findall(r'^Ran (\d+) tests? in ',content,re.M);skips=re.findall(r'\bskipped=(\d+)',content)
    callbacks=len(re.findall(r'invalid command name|Exception in Tkinter callback|background error',content,re.I))
    if status=='passed' and (not counts or int(counts[-1])==0):status='no-tests'
    if status=='passed' and callbacks:status='callback-warning'
    if status=='passed' and skips:status='skipped-tests'
    return dict(module=module,status=status,returncode=code,seconds=round(time.monotonic()-started,3),tests=int(counts[-1]) if counts else None,skips=int(skips[-1]) if skips else 0,callback_warnings=callbacks,log=log.name)

def save_report(path,report):
    temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(report,indent=2),encoding='utf-8');temporary.replace(path)

def run_suite(modules,output,timeout=90,cancel=None,notify=lambda *args:None):
    modules=list(dict.fromkeys(modules));available=available_modules()
    if not modules or any(m not in available for m in modules):raise ValueError('Test suite missing or contains unknown modules. Restore the test suite.')
    if timeout<=0:raise ValueError('Timeout must be positive')
    if sys.platform.startswith('linux') and not os.environ.get('DISPLAY'):raise ValueError('GUI tests require a display (or xvfb-run).')
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    report=dict(version=VERSION,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),platform=platform.platform(),python=sys.version,kind='regression',state='running',planned_modules=modules,scope='Synthetic automated tests; not NVForever runtime or novice certification',modules=[])
    path=output/'report.json';save_report(path,report)
    try:
        for module in modules:
            if cancel is not None and cancel.is_set():break
            notify('start',module)
            row=run_module(module,output,timeout,cancel);report['modules'].append(row);save_report(path,report);notify('result',row)
        report['state']='cancelled' if len(report['modules'])!=len(modules) or any(r['status']=='cancelled' for r in report['modules']) else 'complete'
    except BaseException as exc:
        report['state']='interrupted' if isinstance(exc,KeyboardInterrupt) else 'error';report['error']=str(exc);raise
    finally:
        report['summary']=dict(modules=len(report['modules']),tests_reported=sum(r['tests'] or 0 for r in report['modules']),skipped=sum(r['skips'] for r in report['modules']),nonpassing_modules=[r['module'] for r in report['modules'] if r['status']!='passed']);save_report(path,report)
    return report

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--suite',choices=['foundation','reference','all'],default='foundation');p.add_argument('--module',action='append',default=[]);p.add_argument('--timeout',type=float,default=90);p.add_argument('--output',type=Path);p.add_argument('--list',action='store_true');args=p.parse_args(argv)
    try:available=available_modules()
    except (OSError,zipfile.BadZipFile) as exc:p.error(f'Cannot read TestSuite.zip: {exc}')
    if not available:p.error('Test suite missing. Restore the test suite from the development package.')
    if args.list:
        print('\n'.join(available));print(f'{len(available)} test modules');return 0
    modules=args.module or (available if args.suite=='all' else REFERENCE if args.suite=='reference' else FOUNDATION)
    now=datetime.datetime.now(datetime.timezone.utc);output=(args.output or ROOT/'ReleaseChecks'/now.strftime('%Y%m%dT%H%M%S%fZ')).resolve()
    def notify(kind,row):
        if kind=='result':print(f"{row['module']}: {row['status']} ({row['tests']} tests, {row['seconds']:.1f}s)",flush=True)
    try:report=run_suite(modules,output,args.timeout,notify=notify)
    except ValueError as exc:p.error(str(exc))
    print('Report:',output/'report.json',flush=True)
    return int(report['state']!='complete' or bool(report['summary']['nonpassing_modules']))

if __name__=='__main__':raise SystemExit(main())
