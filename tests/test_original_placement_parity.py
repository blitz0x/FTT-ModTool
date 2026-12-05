"""Placement behavior on both original location types, via real Tk key bindings."""
import unittest, math
from copy import deepcopy
from types import SimpleNamespace as E
from unittest.mock import patch
from core import World, export, walk, U
from placement import rotation_delta
import test_original_workspace

class OriginalPlacementParity(unittest.TestCase):
    setUp=test_original_workspace.Integration.setUp
    app=test_original_workspace.Integration.app
    def open(self,cid):
        a=self.app();a.geometry('1500x850');a.set_original_area_included(cid,True);self.assertTrue(a.locations.open((-1,cid)));a.update();s=a.locations.original_editor.scene
        s.category.set('Search all');s.query.set('TestRock');self.assertTrue(s.select_by_id(0x101));s.mode.set('Plane');s.plane.set('12');s.grid_snap.set(True);s.grid_size.set('64');s.angle_snap.set(True);s.angle_size.set('30');s.canvas.focus_force();a.update();s.draw()
        return a,s
    def key(self,a,s,key):
        s.canvas.event_generate('<KeyPress-'+key+'>');s.canvas.event_generate('<KeyRelease-'+key+'>');a.update()
    def pointer(self,s,x,y,z=12):
        sx,sy,_=s.camera.project(x,y,z);e=E(x=sx,y=sy,state=0);s.hover(e);s.refresh_ghost();return e
    def check_placement(self,cid):
        a,s=self.open(cid);base=a.game_master.path.read_bytes();before=deepcopy(a.world.original_areas);created=deepcopy(a.world.objects)
        for geck in (False,True):
            a.geck_enabled.set(geck);s.canvas.focus_force();a.update();self.key(a,s,'5');self.assertEqual(s.tool.get(),'Place')
            e=self.pointer(s,1010 if s.mojave else -110,2010 if s.mojave else -210)
            self.assertIsNotNone(s.ghost);self.assertEqual(s.ghost['angle'],0)
            self.key(a,s,'r');self.assertEqual(s.ghost['angle'],30)
            self.key(a,s,'R');self.assertEqual(s.ghost['angle'],0)
            self.key(a,s,'r');self.key(a,s,'r');self.assertEqual(s.ghost['angle'],60)
            s.angle_snap.set(False);self.key(a,s,'r');self.assertEqual(s.ghost['angle'],75)
            s.angle_snap.set(True)
            with patch('hotkeys.WINDOWS',True):
                s.key_down(E(keysym='r',state=8));self.assertEqual(s.ghost['angle'],105)
                s.key_down(E(keysym='r',state=4));self.assertEqual(s.ghost['angle'],105)
                s.key_down(E(keysym='Alt_L',state=0));self.assertNotEqual(s.ghost['x']%64,0)
                s.camera_release(E(keysym='Alt_L'));self.assertEqual(s.ghost['x']%64,0)
            self.assertEqual(a.world.original_areas,before);expected=dict(s.ghost);undo=len(a.undo)
            s.click(e);a.update();self.assertEqual(s.tool.get(),'Place');self.assertEqual(len(a.undo),undo+1);key=next(iter(s.area()['objects']));self.assertEqual(s.area()['objects'][key],expected)
            # Export rotation from the saved transform, not a transient ghost.
            p=self.root/'parity.esp';export(a.world,a.game_master,p);r=next(r for r in walk(p.read_bytes()) if r.id==0x01000000|int(key));self.assertAlmostEqual(U('<6f',r.fields()['DATA'])[5],math.radians(105),places=5)
            self.key(a,s,'Escape');self.assertEqual(s.tool.get(),'Select');self.assertIsNone(s.ghost)
            a.undo_action();a.update();self.assertEqual(a.world.original_areas,before);a.redo_action();a.update();self.assertEqual(s.area()['objects'][key],expected);a.undo_action();a.update()
            self.assertEqual(a.world.objects,created);self.assertEqual(a.game_master.path.read_bytes(),base)
        self.assertFalse(self.errors)
    def test_exterior(self):self.check_placement(0x106)
    def test_interior(self):self.check_placement(0x103)
    def test_repeat_click_and_shared_exterior_snap_settings(self):
        a,s=self.open(0x106);s.place_selected();s.key_down(E(keysym='r',state=0));e=self.pointer(s,1010,2010);s.click(e);a.update();e2=self.pointer(s,1550,2410);s.click(e2);a.update()
        self.assertEqual(len(s.area()['objects']),2);self.assertEqual({o['angle'] for o in s.area()['objects'].values()},{30});self.assertEqual(s.tool.get(),'Place');self.assertIs(s.grid_snap,a.grid_snap);self.assertIs(s.angle_snap,a.angle_snap)
        old=a.grid_snap.get();s.key_down(E(keysym='q',state=0));self.assertNotEqual(a.grid_snap.get(),old);self.assertFalse(self.errors)
    def test_negative_scrub_and_grid_axis(self):
        a,s=self.open(0x103);s.grid_snap.set(False);s.add_at(-100,-200,12);s.scrub_start(E(x_root=100),'x');s.scrub_move(E(x_root=110,state=0));s.scrub_end();self.assertEqual(s.target()['x'],-80);self.assertEqual(s.target()['y'],-200)
        s.grid_snap.set(True);o=dict(s.target());s.object_drag=('Z',0,0,o,(0,1));s.drag_object(E(x=0,y=20,state=0));s.release_object();self.assertEqual(s.target()['x'],-80);self.assertEqual(s.target()['y'],-200);self.assertEqual(s.target()['offset']%64,0);self.assertFalse(self.errors)
    def test_ground_and_always_on_ghost(self):
        a,s=self.open(0x106);s.grid_snap.set(False);s.add_at(1000,2000,1000);s.key_down(E(keysym='f',state=0));self.assertNotEqual(s.target()['offset'],1000);self.assertEqual(s.target()['x'],1000)
        s.place_selected();self.pointer(s,1000,2000);self.assertIsNotNone(s.ghost);s.refresh_ghost();self.assertIsNotNone(s.ghost)
        s.key_down(E(keysym='t',state=0));pitch=s.camera.pitch;s.key_down(E(keysym='t',state=0));self.assertEqual(s.camera.pitch,pitch);s.camera_release(E(keysym='t'));s.key_down(E(keysym='t',state=0));self.assertNotEqual(s.camera.pitch,pitch);self.assertFalse(self.errors)

class RotationHelper(unittest.TestCase):
    def test_modifiers(self):
        with patch('hotkeys.WINDOWS',True):
            self.assertEqual(rotation_delta(E(keysym='r',state=8),30),30)
            self.assertEqual(rotation_delta(E(keysym='R',state=9),30),-30)
            self.assertIsNone(rotation_delta(E(keysym='r',state=0x20008),30))
            self.assertIsNone(rotation_delta(E(keysym='r',state=4),30))
            self.assertEqual(rotation_delta(E(keysym='r',state=0),0),15)
