"""Release preparation regressions; synthetic masters, never game installation files."""
import unittest, os, zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from session import stamp, read_session, write_recovery
from core import World, walk, U, export_archive


class RecoveryTests(unittest.TestCase):
    def test_recreate_deleted_file_with_unchanged_binary_assets(self):
        with TemporaryDirectory() as td:
            path=Path(td)/'session.ftt'
            w=World(size=1);w.variant_assets={'example.dds':'YWJj'}
            data=dict(version=1,world=vars(w),project=None)
            write_recovery(path,data,expected=None);old=stamp(path);path.unlink()
            write_recovery(path,data,data,expected=old)
            self.assertEqual(read_session(path)[0],data)
            external={**data,'project':'external'};old=stamp(path)
            write_recovery(path,external,expected=old)
            with self.assertRaises(OSError):write_recovery(path,data,data,expected=old)
            self.assertEqual(read_session(path)[0],external)

    def test_editor_autosave_and_manual_save_recreate_deleted_recovery(self):
        from app import App
        with TemporaryDirectory() as td,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            root=Path(td);a=App(root/'settings.json')
            try:
                a.name.set('Retain this');self.assertTrue(a.autosave());a.session_path.unlink()
                self.assertTrue(a.recovery_changed());self.assertTrue(a.autosave());self.assertEqual(read_session(a.session_path)[0]['world']['name'],'Retain this')
                a.session_path.unlink();a._start_narrative_autosave();a._finish_narrative_autosave(wait=True)
                self.assertEqual(read_session(a.session_path)[0]['world']['name'],'Retain this')
                p=root/'Named.ftt';a.world=World(size=1);a.sync(draw=False)
                with patch('app.filedialog.asksaveasfilename',return_value=str(p)):self.assertTrue(a.save())
                a.session_path.unlink();self.assertTrue(a.save());self.assertEqual(read_session(a.session_path)[0]['world'],vars(World.load(p)))
                # External recovery replacement is preserved, even with no live changes.
                other=read_session(a.session_path)[0];other['project']='external';write_recovery(a.session_path,other,expected=stamp(a.session_path))
                self.assertFalse(a.autosave());self.assertEqual(read_session(a.session_path)[0]['project'],'external')
            finally:a.destroy()

    def test_named_project_open_reports_recovery_failure(self):
        from app import App
        with TemporaryDirectory() as td,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            root=Path(td);a=App(root/'settings.json')
            try:
                with patch.object(a,'leave_project',return_value=True),patch.object(a,'autosave',return_value=False):
                    self.assertTrue(a.new_named_project('Named',root))
                self.assertTrue((root/'Named.ftt').exists());self.assertIn('could not be updated',a.startup_recovery_note);self.assertIn('recovery save failed',a.status.get())
            finally:a.destroy()


class SetupAndGateTests(unittest.TestCase):
    def test_storage_probe_and_protected_game_data(self):
        from game_setup_ui import validate_project_folder
        with TemporaryDirectory() as td:
            root=Path(td);folder=root/'Projects';self.assertEqual(validate_project_folder(str(folder)),folder);self.assertEqual(list(folder.iterdir()),[])
            game=root/'Game'/'Data';game.mkdir(parents=True)
            with self.assertRaisesRegex(ValueError,'outside'):validate_project_folder(str(game/'Projects'),game)
            self.assertFalse((game/'Projects').exists())
            file=root/'not-a-folder';file.touch()
            with self.assertRaisesRegex(ValueError,'Cannot write'):validate_project_folder(str(file))
            with patch('game_setup_ui.tempfile.NamedTemporaryFile',side_effect=OSError('denied')):
                with self.assertRaisesRegex(ValueError,'denied'):validate_project_folder(str(folder))

    def test_skips_and_callback_warnings_are_not_passes(self):
        from release_check import run_module
        with TemporaryDirectory() as td:
            for content,expected in [('Ran 2 tests in 0.1s\nOK (skipped=1)','skipped-tests'),('Ran 0 tests in 0.1s\nOK','no-tests'),('invalid command name\nRan 2 tests in 0.1s\nOK','callback-warning'),('Ran 2 tests in 0.1s\nOK','passed')]:
                def run(command,log,timeout,cancel):log.write_text(content);return 'passed',0
                with patch('release_check.run_process',side_effect=run):self.assertEqual(run_module('test_core',Path(td),10)['status'],expected)


class IntegratedPublication(unittest.TestCase):
    def test_mini_dlc_save_publish_and_verify(self):
        from test_npc_roles import RolesTests
        from test_door_network import door
        from multiworld import add, connect, switch
        from interiors import new_cell
        from narrative import state, allocate
        from ftt.actors.npc_companion import configure, defaults
        from ftt.gameplay.gameplay_studio import candidate_script
        from portable_release import verify_archive
        from copy import deepcopy
        f=RolesTests();f.setUp();self.addCleanup(f.doCleanups);f.setup_role()
        w=f.w;w.objects=[door(0)];w.interiors[0]['objects']=[door(0,3900,3900)]
        s=state(w);key=allocate(s);npc=deepcopy(f.d);npc.pop('merchant');npc.update(edid='FTT_Companion',name='Companion',placement=dict(world=0,cell=0,x=4000,y=4000,z=8,angle=0));s['npcs'][key]=npc;configure(npc,s,defaults())
        w=add(w,'Second region','FTT_SecondRegion',1,relief=0);w.objects=[door(0,2500,2600),door(1,3000,3000)]
        connect(w,f.m,(0,-1,0),(1,-1,0));connect(w,f.m,(0,0,0),(1,-1,1))
        s,key=candidate_script(state(w),None,'Once reward','FTT_OnceReward',True,'short rewarded','If rewarded == 0\nSet rewarded to 1\nplayer.AddItem Caps001 5\nEndIf');w.narrative=s
        p=f.root/'Integrated.ftt';w.save(p);saved=World.load(p);self.assertEqual(vars(saved),vars(w))
        archive=f.root/'Integrated.zip';report=export_archive(saved,f.m,archive);self.assertGreater(verify_archive(archive,report['package_manifest']),0)
        with zipfile.ZipFile(archive) as z:rs=list(walk(z.read(report['plugin'])))
        types={r.typ for r in rs};self.assertTrue({'WRLD','CELL','NPC_','ACHR','QUST','PACK','DIAL','INFO','SCPT','CONT'}.issubset(types))
        doors={r.id:U('<I',r.fields()['XTEL'])[0] for r in rs if r.typ=='REFR' and 'XTEL' in r.fields()};self.assertEqual(len(doors),4);self.assertTrue(all(doors.get(dst)==src for src,dst in doors.items()))
        self.assertEqual(sum(r.typ=='NPC_' for r in rs),2)
