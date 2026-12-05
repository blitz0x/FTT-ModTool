import unittest
from types import SimpleNamespace as E
from unittest.mock import patch
from core import World
from interiors import new_cell,EXTENT
from meshes import Mesh
from placement import scrub_value,ghost_gl
import test_core

class PlacementTests(unittest.TestCase):
    def setUp(self):
        from app import App
        f=self.f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        from preferences import update_settings
        update_settings(f.root/'settings.json',placement_preview=False) # obsolete preference must not disable previews
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=self.a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.select_workflow('World Builder',remember=False);a.game_master=f.m;a.world=World(size=1,relief=0);a.sync();a.update()
        self.asset=f.m.entries[0x101];self.mesh=Mesh([(-128,-128,0),(128,128,0),(128,-128,0)],[(0,1,2)]);a.mesh_cache[self.asset.id]=(self.mesh,'')
    def test_exterior_ghost_and_commit(self):
        a=self.a;a.pending=self.asset;a.tool.set('Place');a.mode.set('Map');a.grid_snap.set(True);a.grid_step.set('128');a.redraw()
        a.coords=lambda e:(2010,2010);e=E(x=100,y=100,state=0);a.hover(e);a.redraw();self.assertTrue(a.canvas.find_withtag('placement_ghost'));self.assertFalse(a.world.objects);self.assertFalse(a.undo)
        a.placement_key(E(keysym='r',state=0));a.redraw();o=dict(a.view.ghost);self.assertEqual(o['angle'],15);a.click(e);self.assertEqual({k:v for k,v in a.world.objects[0].items() if k!='slot'},o);a.undo_action();self.assertFalse(a.world.objects)
        a.hover(e);a.placement_key(E(keysym='Escape',state=0));a.redraw();self.assertIsNone(a.view.ghost)
    def test_windows_numlock_preserves_exterior_snap(self):
        a=self.a;a.pending=self.asset;a.tool.set('Place');a.mode.set('Map');a.grid_snap.set(True);a.grid_step.set('128');a.coords=lambda e:(2010,2010)
        with patch('hotkeys.WINDOWS',True):
            e=E(x=100,y=100,state=8);a.hover(e);a.redraw();self.assertFalse(a.placement_alt);self.assertEqual(a.view.ghost['x'],2048)
            a.click(e);self.assertEqual(a.world.objects[-1]['x'],2048)
            a.hover(E(x=100,y=100,state=0x20008));a.redraw();self.assertTrue(a.placement_alt);self.assertEqual(a.view.ghost['x'],2010)
    def test_interior_ghost_scrub_and_undo(self):
        a=self.a;a.world.interiors.append(new_cell(a.world,'Room'));d=a.open_interiors();a.update();d.asset=self.asset;d.tool.set('Place');d.grid_snap.set(True);d.grid_step.set('128');d.draw();x,y,_=d.camera.project(4010,4010,0);e=E(x=x,y=y,state=0)
        d.hover_snap(e);d.draw();self.assertTrue(d.canvas.find_withtag('placement_ghost'));self.assertFalse(d.cell()['objects']);self.assertFalse(a.undo)
        d.rotate_placement(90);candidate=dict(d.ghost);d.click(e);self.assertEqual({k:v for k,v in d.obj().items() if k!='slot'},candidate);d.tool.set('Select');self.assertIsNone(d.ghost)
        before=len(a.undo);original=d.obj()['x'];d.scrub_start(E(x_root=100),'x');d.scrub_move(E(x_root=120,state=0));a.redraw();d.scrub_move(E(x_root=140,state=0));d.scrub_end();self.assertEqual(d.obj()['x'],original+80);self.assertEqual(len(a.undo),before+1);d.history(False);self.assertEqual(d.obj()['x'],original);d.history(True);self.assertEqual(d.obj()['x'],original+80)
        d.asset=self.asset;d.tool.set('Place');d.hover_snap(e);d.draw();self.assertIsNotNone(d.ghost);self.assertTrue(d.canvas.find_withtag('placement_ghost'));d.close()
    def test_exterior_ground_move_setting_and_alt(self):
        a=self.a;a.world.objects.append(dict(base=self.asset.id,x=1000,y=1000,offset=128,angle=0,scale=1,slot=10));a.selected=0;a.tool.set('Move');a.grid_snap.set(False);a.edge_snap.set(False)
        a.surface_snap.set(False);a.move_selected((1100,1200));self.assertEqual(a.world.objects[0]['offset'],128)
        a.surface_snap.set(True);a.move_selected((1300,1400),alt=True);self.assertEqual(a.world.objects[0]['offset'],128)
        a.move_selected((1500,1600));self.assertEqual(a.world.objects[0]['offset'],0)
    def test_scrub_modifiers(self):
        self.assertEqual(scrub_value('x',100,10,0,EXTENT),120);self.assertEqual(scrub_value('x',100,10,1,EXTENT),102);self.assertEqual(scrub_value('x',100,10,4,EXTENT),300);self.assertEqual(scrub_value('scale',1,-1000,0,EXTENT),.01)

class GhostGLTest(unittest.TestCase):
    def test_blend_and_depth_write(self):
        from native_gl import Renderer
        from viewport import Camera
        from test_gpu import textured_nif,dds
        from meshes import parse_nif
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close);cam=Camera(width=160,height=120,extent=200,exaggeration=1,pitch=85,yaw=0);m=parse_nif(textured_nif());m.textures['textures/rock.dds']=dds();o=dict(x=0,y=0,angle=0,scale=1)
        r.begin(cam);bg=r.pixel(80,60,120);r.draw(m);full=r.pixel(80,60,120);r.begin(cam);self.assertTrue(ghost_gl(r,m,o,0));ghost=r.pixel(80,60,120);self.assertNotEqual(ghost,bg);self.assertNotEqual(ghost,full)
        r.draw(m,(0,0,-10,0,1));self.assertEqual(r.pixel(80,60,120),full)
