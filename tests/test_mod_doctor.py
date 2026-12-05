import unittest, os, json
from unittest.mock import patch
from copy import deepcopy
from core import World
from multiworld import add, switch
from mod_doctor import terrain_issues, repair_ground
from runtime_verification import fingerprint
from nvforever_playtest import launch_identity
from mo2_resources import digest
import test_nvforever_playtest
import test_core

class DoctorTests(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.f=f
    def test_ground_checks_no_mutation(self):
        w=World(size=1);before=deepcopy(vars(w));rows=terrain_issues(w,self.f.m)
        self.assertEqual(rows[0]['repair_value'],0x100);self.assertEqual(vars(w),before)
        w.texture=0x100;self.assertEqual(terrain_issues(w,self.f.m),[])
        w.texture=0x999;self.assertEqual(terrain_issues(w,self.f.m)[0]['level'],'Error')
        w.texture=0;w.draft_anchor=True;self.assertEqual(terrain_issues(w,self.f.m),[])
    def test_travel_reachability(self):
        from mod_doctor import travel_issues
        w=World(size=1)
        self.assertEqual(travel_issues(w)[0]['key'],[0,-1])
        w.route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30)
        self.assertEqual(travel_issues(w),[])
        w=add(w,'Other','Other',1,relief=0)
        self.assertEqual([r['key'] for r in travel_issues(w)],[[1,-1]])
        self.assertEqual(travel_issues(w),travel_issues(switch(w,0)))
    def test_repair_inactive_world_undo_and_stale(self):
        from app import App
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.f.m
        a.world=add(World(size=1,texture=0x100),'Other','Other',1,relief=0)
        a.world=switch(a.world,0);a.sync();a.update()
        row=terrain_issues(a.world,a.game_master)[0];self.assertEqual(row['key'],[1,-1]);repair_ground(a,row)
        self.assertEqual(a.world.other_worlds['1']['texture'],0x100);self.assertEqual(a.world.texture,0x100)
        with self.assertRaises(ValueError):repair_ground(a,row)
        a.undo_action();self.assertEqual(a.world.other_worlds['1']['texture'],0);a.redo_action();self.assertEqual(a.world.other_worlds['1']['texture'],0x100)
    def test_repair_via_ui_and_cancel(self):
        from app import App
        from ftt.projects.project_readiness_ui import open_window
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.f.m;a.world=World(size=1);a.sync();a.update()
        win=open_window(a);self.addCleanup(lambda:win.destroy() if win.winfo_exists() else None)
        row=next(str(i) for i,r in enumerate(win.result['issues']) if r.get('repair'))
        win.tree.selection_set(row);win.select()
        with patch('ftt.projects.project_readiness_ui.messagebox.askyesno',return_value=False):win.repair_selected()
        self.assertEqual(a.world.texture,0)
        with patch('ftt.projects.project_readiness_ui.messagebox.askyesno',return_value=True):win.repair_selected()
        self.assertEqual(a.world.texture,0x100);self.assertFalse(any(r.get('repair') for r in win.result['issues']))

class IdentityTests(unittest.TestCase):
    setUp=test_nvforever_playtest.DirectTests.setUp
    def test_build_identity_and_stale_launch(self):
        report,folder,plugin=self.b.publish(self.w,self.m)
        rev=fingerprint(self.w);self.assertEqual(report['project_revision'],rev);self.assertEqual(report['plugin_sha256'],digest(folder/plugin))
        owner=json.loads((folder/'.nvfmt-owner.json').read_text());self.assertEqual(owner['project_revision'],rev)
        self.w.name='Changed after publish'
        with patch('nvforever_playtest.subprocess.Popen'),patch('nvforever_playtest.idle'):
            _,log,_=self.b.launch(self.w,self.m)
        rows=launch_identity(log);self.assertEqual(rows['Executable SHA-256'],digest(self.exe));self.assertEqual(rows['Plugin SHA-256'],digest(folder/plugin));self.assertEqual(rows['Built project revision'],rev);self.assertEqual(rows['Current project revision'],fingerprint(self.w));self.assertEqual(rows['Revision matches'],'False')
        self.b.publish(self.w,self.m)
        with patch('nvforever_playtest.subprocess.Popen'),patch('nvforever_playtest.idle'):
            _,log,_=self.b.launch(self.w,self.m)
        self.assertEqual(launch_identity(log)['Revision matches'],'True')
    def test_legacy_header_is_not_evidence(self):
        p=self.root/'old.log';p.write_text('Executable: test\n\n');self.assertRaises(ValueError,launch_identity,p)
