import unittest,time
from copy import deepcopy
from unittest.mock import patch
from core import World
from mod_doctor import navigation_issues
from ftt.navigation.navigation import scene_signature
from interiors import new_cell
from ftt.navigation.interior_navigation import pack_draft,signature
from test_core import Tests as Fixture

class NavigationWorkflowTests(unittest.TestCase):
    def test_coverage_and_stale_read_only(self):
        w=World(size=2);w.navigation={'cells':{'0,0':[1]*256,'0,1':[0]*256},'sources':{'0,0':scene_signature(w)}}
        c=new_cell(w,'Room');w.interiors.append(c);before=deepcopy(vars(w));rows=navigation_issues(w)
        self.assertEqual(before,vars(w));self.assertTrue(all(r['action']=='navigation' for r in rows));text=' '.join(r['message'] for r in rows)
        for phrase in ('2 of 4','1 outdoor cells','stale','no recorded','not included','No indoor'):self.assertIn(phrase,text)
        w.export_exclusions=['location:0','location:0:0'];self.assertEqual(navigation_issues(w),[])
    def test_indoor_draft_states(self):
        w=World(size=1,auto_navigation=False);w.draft_anchor=True;c=new_cell(w,'Room');w.interiors.append(c)
        c['navigation']=pack_draft(dict(step=64,source=signature(c),missing=[],faces=[[[0,0,0],[64,0,0],[0,64,0],1]]))
        self.assertEqual(len(navigation_issues(w)),1);self.assertIn('not included',navigation_issues(w)[0]['message']);c['navigation_export']=True;self.assertEqual(navigation_issues(w),[])
        c['navigation']['source']='0'*64;c['navigation']['missing']=[123];c['navigation']['states']='0';self.assertEqual(len(navigation_issues(w)),3)
    def make_app(self):
        from app import App
        f=Fixture();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=f.m;a.sync();a.update();return a,f
    def test_missing_generation_and_undo(self):
        a,f=self.make_app();a.world=World(size=2,relief=0);a.world.navigation={'cells':{'0,0':[2]*256}};a.sync();a.update();win=a.open_navigation();win.geometry_mode.set(False)
        with patch('ftt.navigation.navigation_ui.messagebox.askyesno') as confirm:
            win.generate(True,missing_only=True);deadline=time.monotonic()+15
            while win.generation and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertFalse(win.generation);confirm.assert_not_called()
        self.assertEqual(len(a.world.navigation['cells']),4);self.assertEqual(a.world.navigation['cells']['0,0'],[2]*256);self.assertNotIn('0,0',a.world.navigation['sources']);win.generate(True,missing_only=True);self.assertIn('already',win.status.get());a.undo_action();self.assertEqual(len(a.world.navigation['cells']),1);a.redo_action();self.assertEqual(len(a.world.navigation['cells']),4);win.close()
    def test_home_guide_and_doctor_open_interior(self):
        from workflow_wizards import open_task
        from ftt.projects.project_readiness_ui import open_window
        a,f=self.make_app();self.assertTrue(a.new_named_project('Nav guide',f.root));d=open_task(a,'interior');d.blank.set(True);d.toggle_blank();d.name.set('Room');self.assertTrue(d.submit());a.update();win=a.interior_window.open_interior_navigation();self.assertEqual(win.slot,0);self.assertTrue(a.world.draft_anchor);win.close()
        doctor=open_window(a);row=next(str(i) for i,r in enumerate(doctor.result['issues']) if r.get('action')=='navigation');doctor.tree.selection_set(row);doctor.open_selected();self.assertEqual(a.interior_navigation_window.slot,0);a.interior_navigation_window.close();doctor.destroy()

