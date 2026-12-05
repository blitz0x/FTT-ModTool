import copy, os, unittest
from unittest.mock import patch
from app import App
from core import World
from interiors import new_cell
from meshes import Mesh
from world_gates import put, generated_exterior_objects
from preview_travel import portals
from test_direct import Surface
from test_door_network import door
from ftt.travel.travel import set_link
import test_core

class GeneratedGateRender(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.w=World(size=1,relief=0,route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30),arrival=dict(x=1600,y=1800,offset=40,angle=90))
        put(self.w,1,dict(self.w.route,x=400,y=500),dict(x=2500,y=2000,offset=20,angle=45))
        c=new_cell(self.w,'Room');c['objects']=[door(0,100,100)];self.w.interiors.append(c)
        set_link(self.w,self.f.m,0,0,dict(x=2000,y=2800,offset=12,angle=30,distance=160))
        self.mesh=Mesh([(-100,0,0),(100,0,0),(100,0,260),(-100,0,260)],[(0,1,2),(0,2,3)])
    def app(self,software):
        with patch.dict(os.environ,{'NVF_SOFTWARE':str(int(software))}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.f.m;a.sync();a.select_workflow('World Builder');a.update();a.view.mesh_for=lambda base:self.mesh;a.redraw();return a
    def test_generated_objects_match_preview(self):
        before=copy.deepcopy(self.w.__dict__);objs=list(generated_exterior_objects(self.w));self.assertEqual(len(objs),3)
        self.assertEqual({o['slot']:o for o in objs},{p.slot:p.obj for p in portals(self.w,-1,self.f.m) if p.generated});self.assertEqual(before,self.w.__dict__)
    def test_software_render(self):
        a=self.app(True);a.redraw();self.assertTrue(a.canvas.find_withtag('generated-door'));self.assertFalse(a.view.objects);self.assertFalse(a.world.objects)
        a.view.mesh_for=lambda base:None;a.redraw();self.assertFalse(a.canvas.find_withtag('generated-door'));self.assertTrue(a.canvas.find_withtag('vanilla-gate'))
    def test_gl_and_native_scene(self):
        a=self.app(False);v=a.view
        if not a.renderer:self.skipTest(a.renderer_error)
        poses={(o['x'],o['y'],self.w.height(o['x'],o['y'])+o['offset'],o['angle'],o['scale'],0,0) for o in generated_exterior_objects(self.w)}
        self.assertEqual({t for m,t,i in v.gpu_scene if t is not None and i>=4097},poses)
        surface=Surface(a.canvas);v.direct=surface
        try:
            with patch.object(a.renderer,'image',side_effect=AssertionError('unexpected readback')):a.redraw()
            self.assertEqual(surface.frames,1);self.assertEqual({t for m,t,i in v.gpu_scene if t is not None and i>=4097},poses)
        finally:v.direct=None
