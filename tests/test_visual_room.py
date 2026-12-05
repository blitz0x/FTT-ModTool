import unittest
from core import Entry
from meshes import Mesh
import test_room_templates as room_fixture
from test_room_templates import box
from workflow_wizards import open_task
from lighting import Light
from ftt.construction.room_layouts import candidates,ranked_parts

class VisualRoom(unittest.TestCase):
    def setUp(self):
        f=room_fixture.Rooms();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.a=f.a
    def test_checked_defaults_and_preview(self):
        a=self.a; m=a.game_master
        for n,name,mesh in [(0x305,'KitWallStraightBad',box((0,192),(0,192),(0,192))),(0x306,'KitFloorTileBad',box((0,200),(0,100),(0,12))),(0x307,'BusHulkRoofStatic01',box((0,192),(0,192),(0,12)))]:
            m.entries[n]=Entry(n,'STAT',name,'',name+'.nif');self.f.models[n]=mesh
        d=self.f.guide.open_templates();self.assertEqual(d.part_ids(),[0x300,0x301,0x302]);self.assertNotIn(0x307,[e.id for e in candidates(m,'Ceiling tile')]);a.update();v=d.visual
        self.assertIs(v.preview.mesh,self.f.models[0x300]);self.assertTrue(v.canvas.winfo_ismapped());self.assertTrue(v.use.winfo_ismapped());self.assertTrue(d.submit_button.winfo_ismapped())
        # Browse without committing and show real geometry validation.
        v.open('Wall panel',*d.parts[1]);v.query.set('StraightBad');v.list.selection_set(0);v.select();self.assertIs(v.preview.mesh,self.f.models[0x305]);self.assertIn('straight upright',v.fit.get());self.assertEqual(d.part_ids()[1],0x301)
        v.query.set('KitWall');v.show_current();self.assertEqual(v.preview_id,0x301);v.accept();self.assertIn('Wall panel',d.manual_roles)
        d.destroy();a.update()
    def test_no_matching_ceiling_and_light(self):
        a=self.a;m=a.game_master;m.entries[0x302].edid='OtherCeiling';m.lights[0x203]=Light(256,(255,190,110))
        d=self.f.guide.open_templates();self.assertIsNone(d.part_ids()[2]);v=d.visual;v.open('Light',*d.picks[2]);a.update();self.assertTrue(v.light.winfo_ismapped());self.assertEqual(v.light.cget('bg'),'#ffbe6e');self.assertFalse(v.canvas.winfo_ismapped());d.destroy();a.update()
    def test_missing_defaults_dont_commit(self):
        a=self.a;self.f.models[0x301]=box((0,192),(0,192),(0,192));d=self.f.guide.open_templates();self.assertIsNone(d.part_ids()[1]);self.assertFalse(d.submit());self.assertFalse(a.world.interiors[0]['objects']);d.destroy()
if __name__=='__main__':unittest.main()
