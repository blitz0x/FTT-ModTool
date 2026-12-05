"""Additional regression cases for shared World Builder construction behavior."""
import unittest
from types import SimpleNamespace as E
from unittest.mock import patch
from core import World
from placement import exterior_snap, reset_rotation, rotate_preview, preview_shape
import test_placement, test_original_placement_parity

class SharedMath(unittest.TestCase):
    def test_terrain_absolute_edge_checks_and_world_limits(self):
        w=World(size=1,relief=0);box=((-128,128),(-128,128),(0,128));bounds=lambda base:box
        o=dict(base=1,x=1024,y=1024,offset=0,angle=0,scale=1,slot=0);w.objects=[o]
        p=dict(o);p.pop('slot');self.assertEqual(exterior_snap(w,p,1271,1018,bounds,64,32),(1280,1024,0))
        p['offset']=1000;self.assertEqual(exterior_snap(w,p,1271,1018,bounds,64,32),(1280,1024,None))
        p['offset']=0;self.assertEqual(exterior_snap(w,p,1271,1018,bounds,0,32,0),(1280,1018,0))
        self.assertEqual(exterior_snap(w,p,1271,1018,bounds,0,0),(1271,1018,None))
        self.assertLess(exterior_snap(w,p,4095,4095,bounds,128,32)[0],4096)
    def test_reference_rotation_and_reset(self):
        e=E(reference_shape=(1,dict(angle_x=20,angle_y=30,scale=2)))
        reset_rotation(e);rotate_preview(e,15,'X');rotate_preview(e,-15,'Y');self.assertEqual(preview_shape(e,1),dict(angle_x=35,angle_y=15,scale=2))
        e.reference_group=[{}];rotate_preview(e,30,'X');self.assertEqual(e.placement_angle,30)
        reset_rotation(e);self.assertEqual(preview_shape(e,1),dict(angle_x=20,angle_y=30,scale=2))

class NewScene(unittest.TestCase):
    setUp=test_placement.PlacementTests.setUp
    def test_edge_ghost_commit_and_alt_move(self):
        a=self.a;a.world.objects=[dict(base=self.asset.id,slot=0,x=1024,y=1024,offset=0,angle=0,scale=1.)]
        a.edge_snap.set(True);a.edge_step.set('32');a.grid_snap.set(True);a.grid_step.set('64');a.pending=self.asset;a.tool.set('Place');a.mode.set('Map');a.redraw()
        a.coords=lambda e:(1271,1018);e=E(x=100,y=100,state=0);a.hover(e);a.redraw();expected=dict(a.view.ghost)
        self.assertEqual((expected['x'],expected['y']),(1280,1024));a.click(e);self.assertEqual({k:v for k,v in a.world.objects[-1].items() if k!='slot'},expected)
        a.tool.set('Move');a.selected=1;a.move_selected((1531,1151),alt=True);self.assertEqual((a.world.objects[1]['x'],a.world.objects[1]['y']),(1531,1151))
    def test_axes_new_exterior_and_interior(self):
        from interiors import new_cell
        a=self.a;a.pending=self.asset;a.tool.set('Place');a.rotate_axis.set('X');a.rotate_placement(30);a.rotate_axis.set('Y');a.rotate_placement(-15)
        o=a.placement_candidate((1000,1000));self.assertEqual((o['angle_x'],o['angle_y'],o['angle']),(30,345,0))
        a.world.interiors.append(new_cell(a.world,'Room'));d=a.open_interiors();a.update();d.asset=self.asset;d.tool.set('Place');d.rotate_axis.set('X');d.rotate_placement(30);d.rotate_axis.set('Y');d.rotate_placement(-15)
        x,y,_=d.camera.project(4000,4000,0);o,_=d.placement_candidate(x,y);self.assertEqual((o['angle_x'],o['angle_y'],o['angle']),(30,345,0))

class OriginalScene(unittest.TestCase):
    setUp=test_original_placement_parity.OriginalPlacementParity.setUp
    app=test_original_placement_parity.OriginalPlacementParity.app
    open=test_original_placement_parity.OriginalPlacementParity.open
    pointer=test_original_placement_parity.OriginalPlacementParity.pointer
    def test_original_axes_and_shared_edge_settings(self):
        for cid in (0x103,0x106):
            a,s=self.open(cid);s.place_selected();s.axis.set('X');s.rotate_placement(30);s.axis.set('Y');s.rotate_placement(-15)
            if s.mojave:self.assertIs(s.edge_snap,a.edge_snap);self.assertIs(s.edge_step,a.edge_step)
            e=self.pointer(s,1000,2000);o=dict(s.ghost);self.assertEqual((o['angle_x'],o['angle_y'],o['angle']),(30,345,0))
            s.click(e);self.assertEqual(next(iter(s.area()['objects'].values())),o)
