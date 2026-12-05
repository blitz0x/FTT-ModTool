import unittest,math
from types import SimpleNamespace as E
from copy import deepcopy
from unittest.mock import patch
import test_interior_tools as it
import test_original_gesture_parity as og
from object_gestures import absolute_group_values

class CreatedInteriorGroup(unittest.TestCase):
    setUp=it.InteriorToolbarRegression.setUp
    event=it.InteriorToolbarRegression.event
    def setup_objects(self):
        d=self.d;d.grid_snap.set(False);d.edge_snap.set(False);d.angle_snap.set(False)
        d.click(self.event(4000,4000));d.click(self.event(4400,4000));d.tool.set('Select');self.a.geck_enabled.set(True);d.select_many((0,1));d.refresh();d.draw();return d
    def test_group_transform_undo_and_duplicate(self):
        d=self.setup_objects();a=self.a;before=deepcopy(d.cell()['objects']);n=len(a.undo);anchor=d.selection_anchor();x,y,_=d.camera.project(anchor['x'],anchor['y'],anchor['offset']);q=d.camera.project(anchor['x']+100,anchor['y'],anchor['offset']);d.held={'x'};d.begin_geck(E(x=x,y=y),'move');d.move(E(x=q[0],y=q[1],state=0));d.release(E());self.assertEqual(len(a.undo),n+1)
        for o,b in zip(d.cell()['objects'],before):self.assertAlmostEqual(o['x'],b['x']+100);self.assertAlmostEqual(o['y'],b['y'])
        a.undo_action();self.assertEqual(d.cell()['objects'],before);d.select_many((0,1));d.refresh();d.duplicate();self.assertEqual(len(d.cell()['objects']),4);self.assertEqual(len(d.selection_keys()),2);d.delete_object();self.assertEqual(len(d.cell()['objects']),2)
    def test_tab_selection_restore(self):
        d=self.setup_objects();a=self.a;self.assertTrue(a.locations.open((0,-1)));self.assertTrue(a.locations.open((0,0)));self.assertEqual(set(d.selection_keys()),{0,1})
    def test_real_key_right_drag(self):
        d=self.setup_objects();a=self.a;d.select_many((0,));d.refresh();d.focus_object();a.update();d.draw();d.canvas.focus_force();a.update();c=d.canvas;x,y,_=d.camera.project(4000,4000,0);n=len(a.undo)
        c.event_generate('<KeyPress-x>');c.event_generate('<Button-3>',x=round(x),y=round(y));c.event_generate('<B3-Motion>',x=round(x)+30,y=round(y));c.event_generate('<ButtonRelease-3>',x=round(x)+30,y=round(y));c.event_generate('<KeyRelease-x>');a.update();self.assertAlmostEqual(d.obj()['angle_x'],21);self.assertEqual(len(a.undo),n+1)
    def test_group_boundary_atomic_and_rotation(self):
        d=self.setup_objects();a=self.a;before=deepcopy(d.cell()['objects']);n=len(a.undo);d.held={'x'};p=d.camera.project(4200,4000,0);q=d.camera.project(10000,4000,0);d.begin_geck(E(x=p[0],y=p[1]),'move');d.move(E(x=q[0],y=q[1],state=0));d.release(E());self.assertEqual(d.cell()['objects'],before);self.assertEqual(len(a.undo),n)
        d.held=set();d.begin_geck(E(x=p[0],y=p[1]),'rotate');d.right_move(E(x=p[0]+90/.7,y=p[1],state=0));d.right_release(E());self.assertEqual(len(a.undo),n+1);o,b=d.cell()['objects'];self.assertAlmostEqual(o['x'],b['x']);self.assertAlmostEqual(abs(o['y']-b['y']),400)
    def test_single_geck_and_ctrl_click(self):
        d=self.setup_objects();a=self.a;d.select_many((0,));d.refresh();d.draw();p=d.camera.project(4400,4000,0)
        with patch.object(d,'pick_object',return_value=1):d.click(E(x=p[0],y=p[1],state=4));self.assertEqual(set(d.selection_keys()),{0,1})
        d.select_many((0,));d.refresh();d.held={'s'};p=d.camera.project(4000,4000,0)
        with patch.object(d,'pick_object',return_value=0):d.click(E(x=p[0],y=p[1],state=0));d.move(E(x=p[0]+math.log(2)*100,y=p[1],state=0));d.release(E())
        self.assertAlmostEqual(d.obj()['scale'],2);self.assertEqual(d.cell()['objects'][1]['scale'],1)

class OriginalGroup(unittest.TestCase):
    setUp=og.OriginalGestures.setUp
    app=og.OriginalGestures.app
    open=og.OriginalGestures.open
    def check(self,cid):
        a,s=self.open(cid);a.geck_enabled.set(True);s.grid_snap.set(False);s.angle_snap.set(False);x=1000 if s.mojave else -1000;y=2000 if s.mojave else -1000
        k1=s.add_at(x,y,12);k2=s.add_at(x+400,y,12);s.tool.set('Select');s.select_many((-int(k1),-int(k2)));s.focus();s.draw();before=deepcopy(s.area());n=len(a.undo);master=a.game_master.path.read_bytes();p=s.camera.project(x+200,y,12);q=s.camera.project(x+300,y,12);s.camera_held={'x'};self.assertTrue(s.begin_geck(E(x=p[0],y=p[1]),'move'));s.drag_object(E(x=q[0],y=q[1],state=0));s.release_object();self.assertEqual(len(a.undo),n+1)
        for k in (k1,k2):self.assertAlmostEqual(s.area()['objects'][k]['x'],before['objects'][k]['x']+100)
        a.undo_action();a.update();self.assertEqual(s.area(),before);s.select_many((-int(k1),-int(k2)));s.duplicate();self.assertEqual(len(s.area()['objects']),4);self.assertEqual(len(s.selection_keys()),2);self.assertEqual(a.game_master.path.read_bytes(),master)
        with patch('original_scenery_ui.messagebox.askyesno',return_value=True):s.remove()
        self.assertEqual(len(s.area()['objects']),2);self.assertFalse(self.errors)
    def test_original_exterior(self):self.check(0x106)
    def test_original_interior(self):self.check(0x103)
    def test_original_tab_selection_restore(self):
        a,s=self.open(0x106);k1=s.add_at(1000,2000,12);k2=s.add_at(1400,2000,12);s.select_many((-int(k1),-int(k2)));a.set_original_area_included(0x103,True);self.assertTrue(a.locations.open((-1,0x103)));self.assertTrue(a.locations.open((-1,0x106)));self.assertEqual(set(a.locations.original_editor.scene.selection_keys()),{-int(k1),-int(k2)})
    def test_mixed_protected_and_boundary(self):
        a,s=self.open(0x106);a.geck_enabled.set(True);s.grid_snap.set(False);k1=s.add_at(1000,2000,12);k2=s.add_at(1400,2000,12);s.tool.set('Select');s.select_many((-int(k1),-int(k2)));before=deepcopy(s.area());n=len(a.undo);items=s.selected_items();items[0]['movable']=False;self.assertFalse(s.begin_geck(E(x=10,y=10),'move'));items[0]['movable']=True;s.camera_held={'x'};p=s.camera.project(1200,2000,12);q=s.camera.project(5000,2000,12);s.begin_geck(E(x=p[0],y=p[1]),'move');s.drag_object(E(x=q[0],y=q[1],state=0));s.release_object();self.assertEqual(s.area(),before);self.assertEqual(len(a.undo),n)
