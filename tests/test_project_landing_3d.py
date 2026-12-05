import copy, math, unittest
from types import SimpleNamespace as E
from ftt.travel.door_network import connect,endpoint_landing,arrival,ref_id
from core import export,walk,U
from ftt.projects.project_landing_ui import ProjectLandingEditor,project_scene
from test_connection_first import ConnectionFirstTests

class Landing3DTests(unittest.TestCase):
    setUp=ConnectionFirstTests.setUp
    def editor(self,i):
        a=self.a
        n=a.open_door_network((-1,29));a.update();d=n.edit_landing(i);a.update()
        return n,d
    def test_camera_speed_by_location(self):
        a=self.a;connect(a.world,a.game_master,(-1,29),(0,23));a.camera_speed_settings.update(interior=35,exterior=250)
        for i,expected in [(0,250),(1,35)]:
            n,d=self.editor(i);self.assertEqual(d.camera_keys.speed(),expected);n.close()
    def test_exterior_floor_and_export(self):
        a=self.a;w=a.world;connect(w,a.game_master,(-1,29),(0,23));before=copy.deepcopy(w.objects)
        n,d=self.editor(0);self.assertEqual(d.selected,'landing');self.assertNotIn('Place',d.tool_buttons);self.assertNotIn('Scale',d.tool_buttons);self.assertFalse(d.cut.get())
        d.camera.pitch=90;d.camera.yaw=0;d.draw();x,y=1700,1900;p=d.camera.project(x,y,w.height(x,y));d.tool_buttons['Arrival'].invoke();d.click(E(x=p[0],y=p[1]));self.assertAlmostEqual(d.manual_landing['x'],x,places=4);self.assertAlmostEqual(d.manual_landing['y'],y,places=4);self.assertGreater(d.manual_landing['z'],w.height(x,y)-2)
        d.tool_buttons['Move'].invoke();d.draw();start=d.manual_landing['x'];p0,p1,vec,col=d.handles['X'];d.click(E(x=p1[0],y=p1[1]));d.drag_object(E(x=p1[0]+vec[0]*40,y=p1[1]+vec[1]*40));d.object_drag=None;self.assertAlmostEqual(d.manual_landing['x'],start+40,places=4)
        d.transform_vars['angle'].set('135');d.commit_fields();d.apply();self.assertEqual(w.objects,before);self.assertTrue(n.pair_dirty());self.assertIsNone(w.door_links[0].get('landing_a'));n.save_pair();pose=endpoint_landing(w,(-1,29));self.assertAlmostEqual(pose[0],1740,places=4);self.assertAlmostEqual(pose[5],math.radians(135));out=self.f.root/'arrival.esm';export(w,a.game_master,out);r={r.id:r for r in walk(out.read_bytes())};actual=U('<6f',r[ref_id((0,23))].fields()['XTEL'],4)
        for p,q in zip(actual,pose):self.assertAlmostEqual(p,q,places=3)
        n.close()
    def test_cancel_and_reset_with_reversed_automatic(self):
        a=self.a;w=a.world;manual=dict(x=4100,y=4200,z=35,angle=47);connect(w,a.game_master,(-1,29),(0,23),distance=190,reverse_b=True,turn_b=180,landing_b=manual);old=copy.deepcopy(w.door_links)
        n,d=self.editor(1);self.assertTrue(d.cut.get());self.assertEqual(d.manual_landing,manual);d.update_target(dict(x=1));self.assertTrue(n.pair_dirty());self.assertEqual(w.door_links,old)
        from unittest.mock import patch
        with patch('ftt.travel.door_network_ui.messagebox.askyesno',return_value=True):n.close()
        n,d=self.editor(1);self.assertFalse(n.pair_dirty());self.assertEqual(d.manual_landing,manual)
        d=n.edit_landing(1);a.update();d.reset_landing();self.assertEqual(d.landing_pose(),arrival(w,(0,23),-190,180));d.apply();self.assertTrue(n.pair_dirty());n.save_pair();self.assertEqual(endpoint_landing(w,(0,23)),arrival(w,(0,23),-190,180));n.close()
    def test_unmodified_automatic_and_bounds(self):
        a=self.a;w=a.world;connect(w,a.game_master,(-1,29),(0,23));n,d=self.editor(1);d.update_target(dict(x=-1));self.assertTrue(d.winfo_exists());self.assertIn('inside',d.note.get());d.reset_landing();d.apply();self.assertFalse(n.pair_dirty());n.close()

    def test_dual_views_keep_independent_cameras_and_drafts(self):
        a=self.a;w=a.world;connect(w,a.game_master,(-1,29),(0,23));n,d=self.editor(0);a.geometry("1240x790");a.update_idletasks();a.update();other=n.arrival_editors[1].view
        self.assertIsNot(d,other);self.assertIsNot(d.camera,other.camera);self.assertTrue(other.canvas.winfo_ismapped(), [(str(q),q.winfo_geometry(),q.winfo_ismapped()) for q in (a,n,n.tabs,n.card_panel,n.previews[0],n.previews[1],other,other.canvas)]);before=other.landing_pose();other.camera.yaw=111;d.camera.yaw=22;d.rotate_selected(45);a.update()
        self.assertIs(n.arrival_editors[0].view,d);self.assertIs(n.arrival_editors[1].view,other);self.assertEqual(d.camera.yaw,22);self.assertEqual(other.camera.yaw,111);self.assertEqual(other.landing_pose(),before);self.assertIsNone(w.door_links[0].get('landing_a'));n.save_pair();self.assertIsNotNone(w.door_links[0].get('landing_a'));self.assertIsNone(w.door_links[0].get('landing_b'));n.close()
