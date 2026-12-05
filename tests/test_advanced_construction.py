import math
import unittest
from copy import deepcopy
from unittest.mock import patch
from ftt.construction.advanced_construction import array_steps, array_candidates, create_array, world_boxes, closest_boxes, relative_bounds
from ftt.construction.construction_tools import candidates, points, apply
from ftt.construction.construction_tools_ui import array_dialog, dialog
from test_precision_construction import shape
from interiors import new_cell
import test_original_workspace

def obj(i,x,y=1000):
    return dict(shape(i,x,y),angle=0,angle_x=0,angle_y=0,scale=1)

class AdvancedMath(unittest.TestCase):
    def test_bounds(self):
        items=[obj(0,100),dict(obj(1,140),scale=2),obj(2,300)];bounds=lambda b:((-10,20),(-5,5),(0,20))
        out=candidates(items,'align',use_bounds=True,target='Maximum',bounds=bounds)
        self.assertEqual([b[0][1] for b in world_boxes(out,points(out),bounds)],[320]*3)
        out=candidates(items,'distribute',use_bounds=True,bounds=bounds)
        boxes=world_boxes(out,points(out),bounds);self.assertEqual(out[0],items[0]);self.assertEqual(out[-1],items[-1]);self.assertEqual(boxes[1][0][0]-boxes[0][0][1],boxes[2][0][0]-boxes[1][0][1]);self.assertEqual(math.dist(*closest_boxes(boxes[0],boxes[1])),55)
        b=relative_bounds(dict(items[0],angle=90),bounds(0));self.assertAlmostEqual(b[0][1],5);self.assertAlmostEqual(b[1][0],-20)
        with self.assertRaises(ValueError):candidates(items,'align',use_bounds=True,bounds=lambda b:None)
    def test_pivot_mirror(self):
        items=[obj(0,100),obj(1,300)]
        out=candidates(items,'group',rotation=(0,0,90),pivot='Primary origin',primary=0)
        self.assertAlmostEqual(out[1]['x'],100);self.assertAlmostEqual(out[1]['y'],800)
        out=candidates(items,'mirror',axis='X',pivot='Custom XYZ',custom=(400,0,0));self.assertEqual([o['x'] for o in out],[700,500]);self.assertEqual([o['angle'] for o in out],[0,0]);self.assertEqual([o['scale'] for o in out],[1,1])
        with self.assertRaises(ValueError):candidates(items,'mirror',pivot='Custom XYZ',custom=(float('nan'),0,0))
    def test_arrays(self):
        items=[obj(0,100)];ps=points(items);steps=array_steps('Rectangular',counts=(2,3,1),spacing=(10,20,0));out=array_candidates(items,ps,(0,0,0),steps)
        self.assertEqual(len(out),5);self.assertEqual({(o['x'],o['y']) for o in out},{(100,1020),(100,1040),(110,1000),(110,1020),(110,1040)})
        steps=array_steps('Radial',total=4,sweep=360);out=array_candidates(items,ps,(0,1000,12),steps);self.assertEqual([(round(o['x']),round(o['y'])) for o in out],[(0,900),(-100,1000),(0,1100)])
        for kw in (dict(counts=(0,2,1)),dict(counts=(3,1,1),spacing=(0,1,1)),dict(counts=(4096,4096,1))):
            with self.assertRaises(ValueError):array_steps('Rectangular',**kw)
        with self.assertRaises(ValueError):array_steps('Radial',total=1)

class AdvancedIntegration(unittest.TestCase):
    setUp=test_original_workspace.Integration.setUp
    app=test_original_workspace.Integration.app
    def verify(self,a,s):
        self.assertEqual(len(s.selected_items()),2);before=deepcopy(a.world.__dict__);n=len(a.undo)
        with patch('ftt.construction.construction_tools.mesh_bounds',return_value=((-10,20),(-5,5),(0,20))):
            self.assertTrue(apply(s,'align',axis='Y',target='Minimum',use_bounds=True));a.update()
        self.assertTrue(apply(s,'mirror',axis='X',pivot='Primary origin'));a.update()
        self.assertTrue(create_array(s,'Rectangular',counts=(2,2,1),spacing=(30,40,0)));a.update();self.assertEqual(len(s.selected_items()),6)
        self.assertTrue(create_array(s,'Radial',total=3,sweep=180,pivot='Custom XYZ',custom=(1200,1200,12)));a.update();self.assertEqual(len(s.selected_items()),12)
        self.assertEqual(len(a.undo),n+4)
        snapshot=deepcopy(a.world.__dict__)
        with self.assertRaises(ValueError):create_array(s,'Rectangular',counts=(4096,1,1),spacing=(1,1,1))
        self.assertEqual(a.world.__dict__,snapshot)
        with patch('ftt.construction.construction_tools_ui.mesh_bounds',return_value=((-10,20),(-5,5),(0,20))):
            s.measure_bounds.set(True);(s.redraw if s is a else s.draw)();self.assertTrue(s.canvas.find_withtag('construction_measure'));s.measure_bounds.set(False)
        for fn in (dialog,array_dialog):
            d=fn(s,a);a.update();self.assertTrue(d.winfo_ismapped());d.destroy()
        for _ in range(4):a.undo_action();a.update()
        for key in ('objects','interiors','original_areas','door_links','cross_links'):self.assertEqual(a.world.__dict__[key],before[key],key)
        a.redo_action();a.update();self.assertEqual(len(a.undo),n+1)
    def test_constructed(self):
        a=self.app();a.world.objects=[obj(0,1000),obj(1,1300,1100)];c=new_cell(a.world,'Advanced room');c['objects']=deepcopy(a.world.objects);a.world.interiors.append(c);a.sync();a.locations.open((0,-1));a.update();a.mode.set('Map');a.select_many((0,1),0);a.refresh_objects();self.verify(a,a)
        a.locations.open((0,c['slot']));a.update();s=a.interior_window;s.select_many((0,1),0);s.refresh();self.verify(a,s);self.assertFalse(self.errors)
    def test_original(self):
        a=self.app();master=a.game_master.path.read_bytes()
        for cid in (0x103,0x106):
            a.set_original_area_included(cid,True);a.locations.open((-1,cid));a.update();s=a.locations.original_editor.scene;s.category.set('Search all');s.query.set('00000101');s.select_by_id(0x101)
            keys=[]
            for x,y in ((1000,1000),(1300,1100)):keys.append(-int(s.add_at(x,y,12)))
            s.select_many(keys,keys[0]);self.verify(a,s);self.assertEqual(a.game_master.path.read_bytes(),master)
        self.assertFalse(self.errors)
