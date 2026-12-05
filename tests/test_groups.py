import unittest, math
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from core import World
from ftt.construction.construction import pivot, transform_group, group_copies, rotate_vertex, composed_angles
from app import App


def objects():
    return [dict(slot=0,base=0x101,x=1024,y=1024,offset=40,angle=0,scale=1),dict(slot=1,base=0x101,x=1536,y=1024,offset=40,angle=0,scale=1)]

class Groups(unittest.TestCase):
    def test_rigid_group(self):
        w=World(size=1,relief=0);o=objects();c=pivot(w,o)
        result=transform_group(w,o,c,(0,100,50),(0,0,90),2)
        self.assertAlmostEqual(result[0]['x'],1280);self.assertAlmostEqual(result[1]['x'],1280)
        self.assertAlmostEqual(result[0]['y'],1636);self.assertAlmostEqual(result[1]['y'],612)
        for item in result:
            self.assertAlmostEqual(item['offset'],90);self.assertEqual(item['scale'],2);self.assertAlmostEqual(item['angle'],90)
        self.assertEqual(o,objects())
    def test_compose_world_rotation(self):
        for old,rot in [((31,42,19),(12,45,82)),((0,90,0),(0,0,25)),((0,-90,0),(0,0,25)),((0,0,0),(0,90,0))]:
            a=composed_angles(old,rot)
            for v in [(1,0,0),(0,1,0),(0,0,1)]:
                for x,y in zip(rotate_vertex(v,*a),rotate_vertex(rotate_vertex(v,*old),*rot)):self.assertAlmostEqual(x,y)
    def test_absolute_height_and_atomic_bounds(self):
        w=World(size=1,relief=1000);o=objects();c=pivot(w,o)
        result=transform_group(w,o,c,(100,400,75))
        for a,b in zip(o,result):self.assertAlmostEqual(w.height(b['x'],b['y'])+b['offset'],w.height(a['x'],a['y'])+a['offset']+75)
        for args in [((3500,0,0),(0,0,0),1),((0,0,0),(0,0,0),11)]:
            with self.assertRaises(ValueError):transform_group(w,o,c,*args)
        self.assertEqual(o,objects())
    def test_copy_assembly(self):
        w=World(size=1,relief=1000);w.objects=objects();result=group_copies(w,w.objects,2,0,512,8,90,False)
        self.assertEqual([i['slot'] for i in result],[2,3,4,5]);self.assertEqual(len(w.objects),2)
        self.assertAlmostEqual(result[0]['x'],1280);self.assertAlmostEqual(result[0]['angle'],90)
        with self.assertRaises(ValueError):group_copies(w,w.objects,3000,0,0,0)
    def test_gui_selection_transform_and_undo(self):
        with TemporaryDirectory() as t:
            a=App(Path(t)/'settings.json')
            try:
                a.world=World(size=1,relief=0);a.world.objects=objects();a.sync();a.select_workflow('World Builder');a.update();a.focus_arrival()
                a.selected=0;a.refresh_objects();a.redraw();a.tool.set('Select');x,y,_=a.view.camera.project(1536,1024,a.world.height(1536,1024)+40);a.click(SimpleNamespace(x=x,y=y-7,state=4));self.assertEqual(a.objects.curselection(),(0,1));self.assertIn('2 objects selected',a.obj_info.get())
                a.tool.set('Move');a.redraw();h=a.view.handles['X'];start,end,vec,_=h
                a.click(SimpleNamespace(x=end[0],y=end[1]));a.drag(SimpleNamespace(x=end[0]+vec[0]*128,y=end[1]+vec[1]*128));a.end_stroke()
                self.assertAlmostEqual(a.world.objects[0]['x'],1152);self.assertAlmostEqual(a.world.objects[1]['x'],1664)
                a.tool.set('Rotate');a.rotate_axis.set('X');a.begin_group_drag();a.apply_group(rotation=(30,0,0),drag=True);a.apply_group(rotation=(0,0,0),drag=True);a.end_stroke();self.assertEqual(a.world.objects[0].get('angle_x',0),0)
                a.duplicate_object();self.assertEqual(len(a.world.objects),4);self.assertEqual(a.selected_indices(),[2,3]);a.delete_object();self.assertEqual(len(a.world.objects),2);a.undo_action();self.assertEqual(len(a.world.objects),4)
                a.all_objects();self.assertEqual(len(a.selection),4);a.clear_selection();self.assertFalse(a.selection)
                a.objects.selection_set(0,1);a.object_select();self.assertEqual(a.selected_indices(),[0,1]);a.objects.selection_clear(0,'end');a.object_select();self.assertFalse(a.selection)
            finally:a.destroy()
