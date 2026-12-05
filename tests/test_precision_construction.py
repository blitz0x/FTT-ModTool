import unittest
from copy import deepcopy
from unittest.mock import patch
from ftt.construction.construction_tools import candidates, points, dimensions, apply
from ftt.construction.construction_tools_ui import dialog
from interiors import new_cell
import test_original_workspace


def shape(i,x,y=1000,z=12):
    return dict(slot=i,base=0x101,x=x,y=y,offset=z,scale=1.5,angle=30,angle_x=15,angle_y=5)

class PrecisionMath(unittest.TestCase):
    def test_align_distribute_and_terrain(self):
        items=[shape(0,100),shape(1,130),shape(2,300)];before=deepcopy(items);height=lambda x,y:x*.25
        aligned=candidates(items,'align',axis='X',target='Primary',primary=1,height=height)
        self.assertEqual([o['x'] for o in aligned],[130]*3)
        self.assertEqual([p[2] for p in points(aligned,height)],[p[2] for p in points(items,height)])
        distributed=candidates(items,'distribute',height=height);self.assertEqual([o['x'] for o in distributed],[100,200,300]);self.assertEqual([p[2] for p in points(distributed,height)],[p[2] for p in points(items,height)])
        z=candidates(items,'align',axis='Z',target='Maximum',height=height);self.assertEqual([p[2] for p in points(z,height)],[87]*3);self.assertEqual(items,before)
    def test_group_and_reset(self):
        items=[shape(0,100),shape(1,300)];out=candidates(items,'group',translation=(10,20,30),rotation=(0,0,90),factor=2)
        self.assertAlmostEqual(out[0]['x'],210);self.assertAlmostEqual(out[1]['x'],210);self.assertAlmostEqual(out[0]['y'],1220);self.assertAlmostEqual(out[1]['y'],820);self.assertEqual(out[0]['offset'],42);self.assertEqual(out[0]['scale'],3)
        reset=candidates(out,'reset_both');self.assertEqual(points(reset),points(out));self.assertEqual(tuple(reset[0][k] for k in ('angle','angle_x','angle_y','scale')),(0,0,0,1));self.assertEqual(dimensions(points(items)),(200,0,0))
        for kw in (dict(factor=0),dict(translation=(float('nan'),0,0))):
            with self.assertRaises(ValueError):candidates(items,'group',**kw)
        with self.assertRaises(ValueError):candidates(items,'distribute')

class PrecisionIntegration(unittest.TestCase):
    setUp=test_original_workspace.Integration.setUp
    app=test_original_workspace.Integration.app
    def verify(self,a,s,original=False):
        before=deepcopy(a.world.__dict__);n=len(a.undo);ids=[o.get('ref',o.get('slot')) for o in s.selected_items()]
        self.assertEqual(len(ids),3);self.assertTrue(s.precision_button.instate(['!disabled']))
        self.assertTrue(apply(s,'distribute',axis='X'));a.update();self.assertEqual(len(a.undo),n+1)
        self.assertEqual([o['x'] for o in s.selected_items()],[1000,1250,1500])
        self.assertEqual([o.get('ref',o.get('slot')) for o in s.selected_items()],ids)
        self.assertFalse(apply(s,'distribute',axis='X'));self.assertEqual(len(a.undo),n+1)
        self.assertTrue(apply(s,'align',axis='Y',target='Primary'));a.update();self.assertEqual(len({o['y'] for o in s.selected_items()}),1)
        self.assertTrue(apply(s,'reset_both'));a.update();self.assertTrue(all(o['angle']==0 and o['scale']==1 for o in s.selected_items()))
        self.assertTrue(apply(s,'group',translation=(10,20,30)));a.update()
        self.assertEqual([o['x'] for o in s.selected_items()],[1010,1260,1510]);self.assertEqual(len(a.undo),n+4)
        snapshot=deepcopy(a.world.__dict__)
        self.assertFalse(apply(s,'group'))
        if not original or s.mojave is not None:
            with self.assertRaises(ValueError):apply(s,'group',translation=(100000,0,0))
            self.assertEqual(a.world.__dict__,snapshot)
        with self.assertRaises(ValueError):apply(s,'group',factor=1000)
        self.assertEqual(a.world.__dict__,snapshot);self.assertEqual(len(a.undo),n+4)
        s.measure_origins.set(True);(s.redraw if s is a else s.draw)();self.assertTrue(s.canvas.find_withtag('construction_measure'))
        self.assertEqual(a.world.__dict__,snapshot)
        keys=s.selection_keys() if s is not a else s.selected_indices();s.select_many(keys[:2]);(s.refresh_objects if s is a else s.refresh if not original else s.refresh_list)();(s.redraw if s is a else s.draw)();self.assertTrue(any('Distance' in s.canvas.itemcget(t,'text') for t in s.canvas.find_withtag('construction_measure') if s.canvas.type(t)=='text'));s.select_many(keys);(s.refresh_objects if s is a else s.refresh if not original else s.refresh_list)()
        s.measure_origins.set(False);(s.redraw if s is a else s.draw)();self.assertFalse(s.canvas.find_withtag('construction_measure'))
        d=dialog(s,a);self.assertIsNotNone(d);a.update();self.assertTrue(d.winfo_ismapped());d.destroy()
        for _ in range(4):a.undo_action();a.update()
        for key in ('objects','interiors','original_areas','door_links','cross_links'):self.assertEqual(a.world.__dict__[key],before[key],key)
        a.redo_action();a.update();self.assertEqual(len(a.undo),n+1)
    def test_constructed_exterior_and_interior(self):
        a=self.app();a.world.objects=[shape(i,x,1000+i*40) for i,x in enumerate((1000,1100,1500))];c=new_cell(a.world,'Precision room');c['objects']=deepcopy(a.world.objects);a.world.interiors.append(c);a.sync();a.locations.open((0,-1));a.update();a.mode.set('Map');a.select_many((0,1,2),1);a.refresh_objects();self.verify(a,a)
        a.locations.open((0,c['slot']));a.update();s=a.interior_window;s.select_many((0,1,2),1);s.refresh();self.verify(a,s);self.assertFalse(self.errors)
    def test_original_locations(self):
        a=self.app();master=a.game_master.path.read_bytes()
        for cid in (0x103,0x106):
            a.set_original_area_included(cid,True);a.locations.open((-1,cid));a.update();s=a.locations.original_editor.scene;s.category.set('Search all');s.query.set('00000101');s.select_by_id(0x101)
            keys=[]
            for i,x in enumerate((1000,1100,1500)):
                keys.append(-int(s.add_at(x,1000+i*40,12)));s.update_target(dict(angle=30,scale=1.5))
            s.select_many(keys,keys[1]);self.verify(a,s,True)
            self.assertEqual(a.game_master.path.read_bytes(),master)
            protected=next((o for o in s.refs if o['ref']!=-999 and not o['movable']),None)
            if protected:
                s.select_many((keys[0],protected['ref']));self.assertTrue(s.precision_button.instate(['disabled']));before=deepcopy(a.world.original_areas)
                with self.assertRaises(ValueError):apply(s,'reset_both')
                self.assertEqual(a.world.original_areas,before)
        self.assertFalse(self.errors)
