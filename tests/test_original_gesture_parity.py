"""Original-location GECK gestures, including real mouse/key event dispatch."""
import unittest
from types import SimpleNamespace as E
from copy import deepcopy
from unittest.mock import patch
import test_original_placement_parity as parity
from object_gestures import transform_values,gesture_mode
from viewport import Camera

class GestureMath(unittest.TestCase):
    def test_constraints_and_alt(self):
        cam=Camera(width=1000,height=800,extent=1000,exaggeration=1)
        old=dict(x=-100,y=-200,offset=13,angle=10,scale=1)
        a=cam.project(-100,-200,13);b=cam.project(-100,-200,113)
        self.assertEqual(transform_values(cam,old,b[0]-a[0],b[1]-a[1],'move',gesture_mode('move',{'z'}),64),{'offset':128})
        self.assertAlmostEqual(transform_values(cam,old,b[0]-a[0],b[1]-a[1],'move',gesture_mode('move',{'z'},True),64)['offset'],113)
        self.assertEqual(transform_values(cam,old,30,0,'rotate',gesture_mode('rotate',{'x'}),angle=30),{'angle_x':30})
        self.assertEqual(transform_values(cam,old,30,0,'rotate',gesture_mode('rotate',{'x'},True),angle=30),{'angle_x':21})

class OriginalGestures(unittest.TestCase):
    setUp=parity.OriginalPlacementParity.setUp
    app=parity.OriginalPlacementParity.app
    open=parity.OriginalPlacementParity.open
    def check(self,cid):
        a,s=self.open(cid);a.geck_enabled.set(True);s.grid_snap.set(False);s.angle_snap.set(False);s.add_at(1000 if s.mojave else -100,2000 if s.mojave else -200,12);s.tool.set('Select');s.focus();a.update();s.draw();s.canvas.focus_force();a.update()
        before=deepcopy(s.area());created=deepcopy(a.world.objects);master=a.game_master.path.read_bytes();n=len(a.undo);c=s.canvas
        def mouse(seq,x,y):c.event_generate(seq,x=round(x),y=round(y));a.update()
        o=dict(s.target());x,y,_=s.camera.project(o['x'],o['y'],o['offset']);yaw=s.camera.yaw
        c.event_generate('<KeyPress-x>');mouse('<Button-3>',x,y);self.assertEqual(s.object_drag[0],'geck');mouse('<B3-Motion>',x+30,y);mouse('<ButtonRelease-3>',x+30,y);c.event_generate('<KeyRelease-x>');a.update()
        self.assertAlmostEqual(s.target()['angle_x'],21);self.assertEqual(s.target()['angle'],0);self.assertEqual(s.camera.yaw,yaw);self.assertEqual(len(a.undo),n+1)
        a.undo_action();a.update();self.assertEqual(s.area(),before);a.redo_action();a.update();self.assertAlmostEqual(s.target()['angle_x'],21)
        # Pick the actual selected scene reference (a proxy when no model is available).
        s.draw();o=dict(s.target());x,y,_=s.camera.project(o['x'],o['y'],o['offset']);n=len(a.undo)
        with patch.object(s,'pick_reference',return_value=s.target()):
            c.event_generate('<KeyPress-s>');mouse('<Button-1>',x,y);mouse('<B1-Motion>',x+30,y);mouse('<ButtonRelease-1>',x+30,y);c.event_generate('<KeyRelease-s>');a.update()
        self.assertGreater(s.target()['scale'],1);self.assertEqual(len(a.undo),n+1);self.assertEqual(s.target()['x'],o['x'])
        # A no-motion right click is not a history entry.
        n=len(a.undo);mouse('<Button-3>',x,y);mouse('<ButtonRelease-3>',x,y);self.assertEqual(len(a.undo),n)
        # A click can now open Asset Studio's context menu; dismiss before the next gesture.
        menu=getattr(s,'_asset_edit_menu',None)
        if menu is not None:menu.unpost();menu.grab_release();c.focus_force();a.update()
        s.draw();o=dict(s.target());x,y,_=s.camera.project(o['x'],o['y'],o['offset']);b=s.camera.project(o['x'],o['y'],o['offset']+120)
        with patch.object(s,'pick_reference',return_value=s.target()):
            c.event_generate('<KeyPress-z>');mouse('<Button-1>',x,y);mouse('<B1-Motion>',b[0],b[1]);mouse('<ButtonRelease-1>',b[0],b[1]);c.event_generate('<KeyRelease-z>');a.update()
        self.assertAlmostEqual(s.target()['offset'],o['offset']+120,delta=1.5/s.camera.scale);self.assertEqual(s.target()['x'],o['x']);self.assertEqual(s.target()['y'],o['y'])
        a.geck_enabled.set(False);n=len(a.undo);mouse('<Button-3>',x,y);mouse('<B3-Motion>',x+30,y);mouse('<ButtonRelease-3>',x+30,y);self.assertNotEqual(s.camera.yaw,yaw);self.assertEqual(len(a.undo),n)
        self.assertEqual(a.world.objects,created);self.assertEqual(a.game_master.path.read_bytes(),master);self.assertFalse(self.errors)
    def test_exterior(self):self.check(0x106)
    def test_interior(self):self.check(0x103)
    def test_edge_snap_negative_ghost_commit(self):
        from meshes import Mesh
        from preferences import read_settings
        a,s=self.open(0x103);s.grid_snap.set(False);s.edge_snap.set(True);s.edge_step.set('32');s.construction_changed();self.assertTrue(read_settings(a.preferences_path)['interior_edge_snap'])
        mesh=Mesh([(-128,-128,0),(128,128,0),(128,-128,0)],[(0,1,2)])
        a.mesh_cache[0x101]=(mesh,'');s.local_meshes[0x101]=mesh
        s.add_at(-1000,-1000,12);s.place_selected();s.focus();s.draw()
        sx,sy,_=s.camera.project(-750,-990,12);e=E(x=sx,y=sy,state=0);s.hover(e);s.refresh_ghost()
        self.assertAlmostEqual(s.ghost['x'],-744);self.assertAlmostEqual(s.ghost['y'],-1000)
        raw=s.pick_placement(sx,sy,True);self.assertAlmostEqual(raw['x'],-750);self.assertAlmostEqual(raw['y'],-990)
        expected=dict(s.ghost);n=len(a.undo);s.place(e);a.update();self.assertEqual(len(a.undo),n+1);self.assertEqual(list(s.area()['objects'].values())[-1],expected)
        s.tool.set('Select');o=dict(s.target());x,y,_=s.camera.project(o['x'],o['y'],o['offset']);q=s.camera.project(-738,-1000,12);a.geck_enabled.set(True);s.camera_held={'x'};s.begin_geck(E(x=x,y=y),'move');s.drag_object(E(x=q[0]+5,y=q[1],state=0));s.release_object();self.assertEqual(s.target()['y'],o['y']);self.assertFalse(self.errors)
    def test_protected_and_cell_boundary(self):
        a,s=self.open(0x106);a.geck_enabled.set(True);s.grid_snap.set(False);s.add_at(1000,2000,12);s.tool.set('Select');s.focus();a.update();n=len(a.undo);before=deepcopy(s.area());o=s.target();o['movable']=False;self.assertFalse(s.begin_geck(E(x=10,y=10),'rotate'));o['movable']=True
        p=s.camera.project(o['x'],o['y'],o['offset']);q=s.camera.project(5000,o['y'],o['offset']);s.camera_held={'x'};self.assertTrue(s.begin_geck(E(x=p[0],y=p[1]),'move'));s.drag_object(E(x=q[0],y=q[1],state=0));s.release_object();self.assertEqual(s.area(),before);self.assertEqual(len(a.undo),n);self.assertFalse(self.errors)

    def test_shift_movement_original_locations(self):
        import time
        for cid in (0x103,0x106):
            a,s=self.open(cid);a.camera_smoothing='Off';m=s.camera_keys;c=s.canvas
            s.camera.yaw=0;c.focus_force();a.update()
            for geck in (False,True):
                a.geck_enabled.set(geck)
                def move(shift):
                    m.stop();s.camera.y=1000
                    if shift:c.event_generate('<KeyPress-Shift_L>')
                    c.event_generate('<KeyPress-w>',state=1 if shift else 0)
                    self.assertIn('w',m.keys);m.canvas.after_cancel(m.timer);m.last=1
                    with patch('camera_movement.time.monotonic',return_value=1.02):m.tick()
                    result=s.camera.y-1000
                    c.event_generate('<KeyRelease-w>');c.event_generate('<KeyRelease-Shift_L>');a.update();m.stop()
                    return result
                normal=move(False);self.assertGreater(normal,0);self.assertAlmostEqual(move(True),normal*3,places=6)
                c.event_generate('<KeyPress-w>');c.event_generate('<KeyPress-Shift_L>');self.assertTrue(m.shift);c.event_generate('<KeyRelease-Shift_L>');self.assertFalse(m.shift);m.stop()
            self.assertFalse(self.errors)
