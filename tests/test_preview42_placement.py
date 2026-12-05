import unittest
from types import SimpleNamespace
from core import World
from meshes import Mesh
from ftt.actors.npc_placement import terrain_height,placement_record,height_warning
import test_npc_guided_experience as fixture

class PlacementSafety(unittest.TestCase):
    def test_height_sampling_and_warning(self):
        mesh=Mesh([(0,0,1000),(128,0,1010),(0,128,1020),(128,128,1100)],[(0,1,3),(0,3,2)])
        terrain=mesh,dict(x=-4096,y=0,offset=0)
        self.assertEqual(terrain_height(terrain,-4032,64),1050)
        p=dict(world=-1,cell=1,grid=[-1,0],x=-4032,y=64,z=0)
        self.assertIn('1050',height_warning(World(size=1),p,object(),{1:terrain}))
        p['z']=1050;self.assertIsNone(height_warning(World(size=1),p,object(),{1:terrain}))
    def test_canonical_custom_position(self):
        w=World(size=1);self.assertEqual(placement_record(w,(0,-1),(500,600,0),450)['angle'],90)
        self.assertIn('below terrain',height_warning(w,placement_record(w,(0,-1),(500,600,-100))))
        with self.assertRaises(ValueError):placement_record(w,(0,-1),(4096,0,0))

class PickerConfirmation(unittest.TestCase):
    setUp=fixture.GuidedExperience.setUp
    app=fixture.GuidedExperience.app
    def test_default_marker_is_not_confirmed(self):
        a,d=self.app();p=d.visual_location((-1,0x106),'Mojave');a.update();self.assertFalse(p.npc_position_confirmed)
        self.assertAlmostEqual(float(p.vars['z'].get()),terrain_height(p.terrain,2048,2048))
        p.apply();a.update();self.assertTrue(p.winfo_exists());self.assertIn('initial marker',p.note.get());self.assertEqual(d.get('location'),'Not placed')
        p.mode.set('Plane');p.plane.set('48');p.camera.x,p.camera.y,p.camera.z=500,700,48;p.tool.set('Place');p.draw();x,y,_=p.camera.project(500,700,48);p.click(SimpleNamespace(x=x,y=y,state=0));p.apply();a.update();self.assertFalse(p.winfo_exists());self.assertEqual(d.locations[d.get('location')],(-1,0x106));self.assertEqual(float(d.get('z')),48)
    def test_publish_warning_and_locate(self):
        from core import export_archive
        from narrative import state
        a,d=self.app();d.destroy()
        self.d['placement']=dict(world=0,cell=-1,x=500,y=600,z=-100,angle=0)
        # Assign to the active project's current narrative, then inspect and export.
        state(a.world)['npcs'][self.key]['placement']=dict(self.d['placement'])
        from ftt.projects.project_readiness import inspect
        issues=inspect(a.world,self.m)['issues'];self.assertTrue(any(r['area']=='Placement' and 'below terrain' in r['message'] for r in issues))
        report=export_archive(a.world,self.m,self.root/'Placement.zip');self.assertTrue(report['npc_placement_warnings'])
        a.select_workflow('Home');a.update();panel=a.workflows.explorer('NPCs & Quests');panel.refresh();panel.story_tree.selection_set('npcs:'+self.key);panel.update_story_actions();self.assertFalse(panel.locate_npc_btn.instate(['disabled']))
