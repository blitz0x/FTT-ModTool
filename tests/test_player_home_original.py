import unittest
from core import Master,record,z,group,export,walk,U,World
from ftt.construction.player_home import houses,transform,build_home
from ftt.construction.housing_templates import copy_layout
from workflow_wizards import open_task
from multiworld import worlds
import test_housing_copy as fixture

class PlayerHome(unittest.TestCase):
    def setUp(self):
        f=fixture.HousingCopy();f.setUp();self.addCleanup(f.doCleanups);self.a=f.a;self.f=f
        m=self.a.game_master;m.path.write_bytes(m.path.read_bytes()+group(0,'STAT',record('STAT',0x600,[('EDID',z('TestHouseExterior')),('MODL',z('house.nif'))]))+group(0,'DOOR',record('DOOR',0x102,[('EDID',z('TestDoor')),('MODL',z('door.nif'))])))
        self.a.game_master=Master(m.path);self.a.sync();self.a.update()
    def test_original_wizard_and_native_export(self):
        from test_npc_visual_placement import persistent_fixture
        from core import PERSIST,fid
        a=self.a;a.game_master=persistent_fixture(a.game_master);a.sync();a.update();d=open_task(a,'home');a.update()
        # Browse before selecting a location; modal opens and closes safely.
        d.choose_house();a.update();browser=d.grab_current();self.assertIsNot(browser,d);self.assertEqual(browser.title(),'Choose a house exterior');browser.event_generate('<Escape>');a.update()
        mp=d.choose_original();a.update();mp.selected=(0,0);mp.choose();a.update();self.assertEqual(d.original_cell,0x106);self.assertTrue(a.world.draft_anchor)
        d.house=a.game_master.entries[0x600];d.refresh();picker=d.place_house();a.update();picker.update_target(dict(x=2000.,y=2000.,offset=0.,angle=90.));picker.apply();a.update();self.assertIsNotNone(d.house_pose);self.assertFalse(a.world.original_areas)
        d.door=a.game_master.entries[0x102];picker=d.place_door();a.update();self.assertTrue(any(o['base']==0x600 for o in picker.refs));picker.update_target(dict(x=2200.,y=2000.,offset=0.,angle=90.));self.assertIn('Scale',picker.tool_buttons);picker.tool_buttons['Scale'].invoke();picker.draw()
        from types import SimpleNamespace
        x,y,_=picker.camera.project(2200.,2000.,0.);picker.click(SimpleNamespace(x=x,y=y));self.assertEqual(picker.object_drag[0],'Scale');picker.drag_object(SimpleNamespace(x=x+20,y=y));self.assertGreater(picker.door()['scale'],1.);picker.object_drag=None
        picker.transform_vars['scale'].set('0.75');picker.commit_fields();self.assertAlmostEqual(picker.door()['scale'],.75);picker.apply();a.update();self.assertAlmostEqual(d.door_pose['scale'],.75)
        picker=d.place_door();a.update();self.assertAlmostEqual(picker.door()['scale'],.75);picker.close();a.update()
        d.set_layout(copy_layout(a.game_master,0x400));self.assertTrue(d.submit(),d.status.get() if d.winfo_exists() else '');a.update();self.assertTrue(a.save());w=World.load(a.project);self.assertEqual(len(w.original_areas[str(0x106)]['objects']),2);self.assertEqual(len(w.interiors),1)
        out=self.f.f.f.root/'OriginalHome.esp';export(w,a.game_master,out);rs=list(walk(out.read_bytes()));refs=[r for r in rs if 'XTEL' in r.fields()];self.assertEqual(len(refs),2);self.assertIn(.75,[U('<f',r.fields().get('XSCL',b'\x00\x00\x80?'))[0] for r in refs]);self.assertEqual(U('<I',refs[0].fields()['XTEL'])[0],refs[1].id);self.assertEqual(U('<I',refs[1].fields()['XTEL'])[0],refs[0].id);self.assertTrue(all(r.flags&PERSIST for r in refs));self.assertTrue(any(r.path[-2:]==((6,fid(0x105)),(8,fid(0x105))) for r in refs));self.assertFalse(any(r.typ=='WRLD' and r.id>>24==1 for r in rs))
        a.undo_action();self.assertFalse(a.world.original_areas);self.assertFalse(a.world.interiors);a.redo_action();self.assertTrue(a.world.original_areas)
        from ftt.travel.original_home_links import links
        from preview_travel import portals,cell_portals
        from original_scenery import commit_area
        from mod_doctor import travel_issues
        from multiworld import add
        self.assertFalse(travel_issues(a.world))
        _,_,c,o,l=next(links(a.world));p=next(cell_portals(a.world,0x106,a.game_master));q=next(portals(a.world,c['slot'],a.game_master,a.world));self.assertEqual(p.destination,c['slot']);self.assertEqual(q.original_cell,0x106)
        # A second exterior must not change the native reciprocal link IDs.
        multi=add(a.world,'Another landscape','AnotherLandscape',1,42,0,0x100);dest=self.f.f.f.root/'MultiHome.esp';export(multi,a.game_master,dest);r=[r for r in walk(dest.read_bytes()) if 'XTEL' in r.fields()];self.assertEqual(len(r),2);self.assertEqual(U('<I',r[0].fields()['XTEL'])[0],r[1].id)
        # Removing the original door unlinks the interior; undo restores the pair.
        from copy import deepcopy
        table=deepcopy(a.world.original_areas[str(0x106)]['objects']);del table[l['object']];self.assertTrue(commit_area(a,0x106,'Remove house door',objects=table));self.assertFalse(list(links(a.world)));a.undo_action();self.assertEqual(len(list(links(a.world))),1)

    def test_original_cancel(self):
        from test_npc_visual_placement import persistent_fixture
        a=self.a;a.game_master=persistent_fixture(a.game_master);a.sync();a.update();d=open_task(a,'home');mp=d.choose_original();mp.selected=(0,0);mp.choose();d.destroy();self.assertFalse(a.world.original_areas);self.assertFalse(a.world.interiors)
