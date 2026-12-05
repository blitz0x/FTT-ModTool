import math
import unittest
from copy import deepcopy
from unittest.mock import patch
from types import SimpleNamespace
from core import World,export,walk,U
from ftt.travel.door_network import connect,endpoint_landing
from multiworld import add,worlds,combined_graph
from ftt.projects.project_door_links import connect_project
from ftt.travel.original_home_links import links,arrivals
from ftt.travel.travel_endpoints import special,save_special
from ftt.projects.project_explorer import connection_rows
from export_selection import plan
from ftt.travel.arrival_controls import heading
import test_player_home_original as fixture
import test_connection_first as local_fixture

class HomeArrivalTests(unittest.TestCase):
    setUp=fixture.PlayerHome.setUp
    def make_home(self):
        from test_npc_visual_placement import persistent_fixture
        from ftt.construction.housing_templates import copy_layout
        from ftt.construction.player_home import build_home,transform
        a=self.a;a.game_master=persistent_fixture(a.game_master);a.sync();m=a.game_master
        p=copy_layout(m,0x400);house=transform(0x600,dict(x=2000,y=2000,offset=0,angle=90));door=transform(0x102,dict(x=2200,y=2000,offset=0,angle=90));inside=next(o['slot'] for o in p.objects if o['base']==0x102)
        a.world,cell=build_home(a.world,m,a.world.world_slot,'Custom home',house,door,p,inside,original_cell=0x106);a.sync();a.update();return (cell,inside)
    def test_home_edit_undo_export_and_original_location(self):
        a=self.a;k=self.make_home();w=a.world;m=a.game_master
        e=a.workflows.show_connections();a.update();rows=connection_rows(w,m);self.assertEqual(len(rows),1);self.assertEqual(rows[0][1],'Player home');e.link_tree.selection_set(rows[0][0]);n=e.edit_link();a.update();a.update_idletasks();a.update();self.assertEqual(n.special_context[0],'home');self.assertEqual(n.summary.get(),'1 connection · 0 unconnected doors');self.assertFalse(n.pair_dirty());self.assertTrue(n.link_btn.instate(['disabled']))
        self.assertIn('Player arrives in Custom home',n.endpoint_titles[0].get());self.assertIn('Original game',n.details[1].get());self.assertEqual(n.preview_pose(0),endpoint_landing(w,k));self.assertTrue(n.previews[1].winfo_ismapped())
        nodes,edges,dist,keys=combined_graph(w,m);self.assertIn((-1,0x106),keys.values());self.assertIn(k[0],dist)
        # Original exterior uses absolute coordinates and the same arrival-only 3D editor.
        picker=n.edit_landing(1);a.update();self.assertTrue(any(o['base']==0x600 for o in picker.refs));picker.update_target(dict(x=2390.,y=2080.,offset=48.,angle=123.));picker.apply();a.update();self.assertEqual(n.manual[1],dict(x=2390.,y=2080.,z=48.,angle=123.));self.assertTrue(n.pair_dirty())
        n.set_landing(0,dict(x=4000.,y=3900.,z=80.,angle=30.));n.save_pair();a.update();self.assertFalse(n.pair_dirty());self.assertEqual(endpoint_landing(w,k)[:3],(4000,3900,80))
        out=self.f.f.f.root/'ManualHome.esp';export(w,m,out);poses=[U('<6f',r.fields()['XTEL'],4) for r in walk(out.read_bytes()) if 'XTEL' in r.fields()];self.assertEqual({tuple(p[:3]) for p in poses},{(4000,3900,80),(2390,2080,48)});self.assertAlmostEqual(next(p[5] for p in poses if p[0]==2390),math.radians(123),places=5)
        n.history(False);a.update();self.assertIsNone(n.manual[0]);self.assertIsNone(n.manual[1]);n.history(True);a.update();self.assertEqual(n.manual[1]['angle'],123);self.assertFalse(n.pair_dirty());n.close()
        a.world.export_exclusions.append(rows[0][0]);filtered,_,errors=plan(a.world,m);self.assertFalse(errors);self.assertFalse(list(links(filtered)));self.assertEqual(len(filtered.original_areas[str(0x106)]['objects']),2);a.world.export_exclusions.remove(rows[0][0]);a.locations.open((-1,0x106));a.update();o=a.locations.original_editor;self.assertTrue(any(r[1][0]=='home' for r in o.gate_rows.values() if isinstance(r[1],tuple)));n=o.connections();a.update();self.assertEqual(n.special_context[0],'home');n.close()
    def test_home_validation_rollback_and_reset(self):
        k=self.make_home();w=self.a.world;m=self.a.game_master;ctx=deepcopy(special(w,k));before=deepcopy(ctx[1]);p=dict(x=999999.,y=2080.,z=48.,angle=123.)
        with self.assertRaises(ValueError):save_special(w,m,k,ctx,[None,p])
        self.assertEqual(special(w,k)[1],before);save_special(w,m,k,ctx,[None,dict(p,x=2300.)]);ctx=deepcopy(special(w,k));save_special(w,m,k,ctx,[None,None]);self.assertEqual(special(w,k)[1],before)

class InlineArrivalTests(unittest.TestCase):
    setUp=local_fixture.ConnectionFirstTests.setUp
    def test_inline_move_aim_draft_and_cross_save(self):
        a=self.a;w=a.world;m=a.game_master;connect(w,m,(-1,29),(0,23));n=a.open_door_network((-1,29));a.update();editor=n.edit_landing(1);a.update();editor.camera.pitch=90;editor.camera.yaw=0;editor.draw();old=n.preview_pose(1);editor.mode.set('Plane');editor.plane.set(str(old[2]-8));editor.tool.set('Arrival');x,y,_=editor.camera.project(4064,4032,old[2]-8);editor.click(SimpleNamespace(x=x,y=y));self.assertAlmostEqual(n.manual[1]['x'],4064);self.assertAlmostEqual(n.manual[1]['y'],4032);self.assertAlmostEqual(n.manual[1]['z'],old[2]);editor.tool.set('Face');x,y,_=editor.camera.project(4164,4032,old[2]);editor.click(SimpleNamespace(x=x,y=y));self.assertAlmostEqual(n.manual[1]['angle'],90);self.assertTrue(n.pair_dirty());self.assertIsNone(w.door_links[0].get('landing_b'));n.save_pair();self.assertAlmostEqual(endpoint_landing(w,(0,23))[0],4064);self.assertAlmostEqual(endpoint_landing(w,(0,23))[1],4032);n.close();self.assertEqual(heading(0,0,1,0),90)
        from test_door_network import door
        w.objects.append(door(30,2400,2000));v=add(w,'Other','OtherWorld',2);v.objects=[door(0,2200,2200)];from multiworld import switch
        a.world=switch(v,0);a.sync();connect_project(a.world,m,(0,-1,30),(1,-1,0));e=a.workflows.show_connections();a.update();e.link_tree.selection_set(next(k for k in e.link_tree.get_children() if k.startswith('cross:')));n=e.edit_link();a.update();self.assertEqual(n.special_context[0],'cross');n.set_landing(1,dict(x=2300.,y=2300.,z=512.,angle=90.));n.save_pair();self.assertEqual(a.world.cross_links[0]['landing_b']['angle'],90);n.close()
    def test_world_gate_both_manual_poses_export(self):
        a=self.a;w=a.world;w.route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30);n=a.open_door_network(use_selection=False);n.show_vanilla();a.update();v=n.vanilla
        v.set_project_landing(dict(x=2220.,y=2230.,z=700.,angle=57.));v.set_original_landing(dict(x=120.,y=300.,z=15.,angle=130.));v.save();a.update();self.assertFalse(v.dirty());self.assertEqual(w.arrival['landing']['angle'],57);self.assertEqual(w.route['landing']['angle'],130)
        out=self.f.root/'gate_manual.esp';export(w,a.game_master,out);poses=[U('<6f',r.fields()['XTEL'],4) for r in walk(out.read_bytes()) if 'XTEL' in r.fields()];self.assertEqual({tuple(p[:3]) for p in poses},{(2220,2230,700),(120,300,15)});n.close()
