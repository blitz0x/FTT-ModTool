"""Custom interior cutaway: view-only, picking, lighting, and shared renderer isolation."""
import copy, unittest
from unittest.mock import patch
from meshes import Mesh
from core import World
from interiors import new_cell
from viewport import Camera
import test_core

class InteriorCutaway(unittest.TestCase):
    def check_editor(self,software):
        from app import App
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':str(int(software))}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy)
        if not software and not a.renderer:self.skipTest('OpenGL unavailable')
        a.game_master=f.m;a.world=World(size=1);cell=new_cell(a.world,'Room');a.world.interiors.append(cell)
        cell['objects']=[dict(slot=i,base=0x101,x=4096,y=4096,offset=z,angle=0,scale=1) for i,z in enumerate((0,240))];cell['ambient']=128
        a.sync();d=a.open_interiors();a.update();a.mesh_cache[0x101]=(Mesh([(-100,-100,0),(100,-100,0),(0,100,0)],[(0,1,2)]),'');d.obj_slot=None;d.camera.x=d.camera.y=4096;d.camera.z=0;d.camera.pitch=90;d.camera.yaw=0;d.camera.zoom=16
        before=copy.deepcopy(cell);d.draw();x,y=d.camera.project(4096,4096,0)[:2];self.assertEqual(d.pick_object(x,y),1)
        d.cut.set(True);d.draw();self.assertEqual(d.cut_z(),180);self.assertEqual(d.pick_object(x,y),0)
        if software:self.assertFalse(d.canvas.find_withtag('obj:1'));self.assertTrue(d.canvas.find_withtag('obj:0'))
        else:self.assertIn('OpenGL',d.canvas.itemcget(d.canvas.find_all()[-1],'text'))
        d.change_cut(128);d.draw();self.assertEqual(d.pick_object(x,y),1)
        d.cut_height.set('invalid');self.assertIsNone(d.cut_z());d.cut_height.set('180');d.cut.set(False);d.draw();self.assertEqual(d.pick_object(x,y),1);self.assertEqual(cell,before);d.close()
    def test_software(self):self.check_editor(True)
    def test_opengl(self):self.check_editor(False)
    def test_lit_geometry_and_reset(self):
        from native_gl import Renderer
        from lighting import configure
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close);cam=Camera(width=160,height=120,extent=250,exaggeration=1,pitch=90,yaw=0)
        floor=Mesh([(-100,-100,0),(100,-100,0),(0,100,0)],[(0,1,2)])
        roof_mesh=Mesh(list(floor.vertices),list(floor.faces));roof_mesh.colors=[(1.,.1,.1)]*3
        def draw(roof,cut=None):
            r.begin(cam);self.assertEqual(configure(r,cam,[],.5),'Lighting 0/0');r.clip_ceiling(cut);r.draw(floor)
            if roof:r.draw(roof_mesh,(0,0,240,0,1))
            return r.pixel(80,60,120)
        baseline=draw(False);self.assertNotEqual(draw(True),baseline);self.assertEqual(draw(True,180),baseline);self.assertNotEqual(draw(True),baseline);self.assertEqual(r.GetError(),0)
