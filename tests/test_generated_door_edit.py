from world_capacity import generated_door_slot
import unittest, math, copy
from types import SimpleNamespace
from ftt.travel.generated_door_edit import update_transform, object_for
from world_gates import gate_ids
from core import export,walk,U
from test_generated_gate_render import GeneratedGateRender

class GeneratedEdit(GeneratedGateRender):
    def test_saved_transforms(self):
        w=self.w;route=copy.deepcopy(w.route);o=object_for(w,1000000)
        update_transform(w,o['slot'],dict(o,x=1650,angle=180,offset=50))
        self.assertEqual(w.route,route);self.assertEqual(w.arrival['angle'],180)
        extra=object_for(w,1000001);before=copy.deepcopy(w.extra_gates)
        with self.assertRaises(ValueError):update_transform(w,extra['slot'],dict(extra,x=1650,y=1800,offset=50))
        self.assertEqual(w.extra_gates,before)
        link=object_for(w,generated_door_slot(0,0));update_transform(w,generated_door_slot(0,0),dict(link,angle=270,x=2100))
        self.assertEqual(w.interiors[0]['objects'][0]['link']['angle'],270)
        p=self.f.root/'edited.esp';export(w,self.f.m,p);rs={r.id:r for r in walk(p.read_bytes())};r=rs[gate_ids(0)[1]];self.assertAlmostEqual(U('<6f',r.fields()['DATA'])[5],math.pi,places=5)
        self.assertFalse(w.objects)
    def test_viewport_rotate_move_undo(self):
        for software in (True,False):
            with self.subTest(software=software):
                # Fresh application; use the normal Select and Rotate tool paths.
                a=self.app(software);a.angle_snap.set(False);a.grid_snap.set(False);a.focus(1600,1800);a.view.camera.zoom=8;a.redraw()
                x,y,_=a.view.camera.project(1600,1800,a.world.height(1600,1800)+40)
                event=lambda x,y:SimpleNamespace(x=int(x),y=int(y),state=0)
                a.tool.set('Select');a.click(event(x,y));self.assertEqual(a.generated_selection,1000000);self.assertIsNone(a.selected)
                a.tool.set('Rotate');a.redraw();a.click(event(x+30,y));a.drag(event(x+130,y));a.end_stroke();self.assertAlmostEqual(a.world.arrival['angle'],160)
                self.assertEqual(len(a.world.objects),0);a.undo_action();self.assertAlmostEqual(a.world.arrival['angle'],90);a.redo_action();self.assertAlmostEqual(a.world.arrival['angle'],160)
                a.select_generated(1000000);a.tool.set('Move');a.redraw();self.assertEqual(set(a.view.handles),{'X','Y','Z'})
                start,end,vec,col=a.view.handles['Z'];a.click(event(*end));self.assertIsNotNone(a.generated_drag);a.drag(event(end[0]+vec[0]*80,end[1]+vec[1]*80));a.end_stroke();self.assertGreater(a.world.arrival['offset'],90)
                a.snap_ground();self.assertEqual(a.world.arrival['offset'],0)
                # Reset shared fixture before the next renderer test.
                self.w.arrival.update(angle=90,offset=40)
    def test_list_select_and_numeric_transform(self):
        a=self.app(True);i=a.generated_rows.index(1000001);a.objects.selection_set(i);a.object_select();self.assertEqual(a.generated_selection,1000001);self.assertIn('Generated entrance',a.obj_info.get());d=a.transform();self.assertEqual(d.title(),'Entrance door transform');d.destroy()
        a.delete_object();self.assertEqual(len(a.world.extra_gates),1)
        a.clear_selection();self.assertIsNone(a.generated_selection)
