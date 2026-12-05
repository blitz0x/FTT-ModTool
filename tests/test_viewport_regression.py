import unittest,os
from unittest.mock import patch
from types import SimpleNamespace
from core import World, Entry
from viewport import Camera
from landscape import preview_weights
from gpu_view import terrain_mesh
from terrain_visual import material_meshes
from window_policy import centered_position
from lighting import configure_exterior,Light
import test_core

class ViewportRegression(unittest.TestCase):
    def test_monitor_coordinates(self):
        self.assertEqual(centered_position((-1920,0,0,1040),600,400),(-1260,320))
        self.assertEqual(centered_position((1920,20,3840,1060),600,400),(2580,340))
    def test_decimated_paint(self):
        w=World(size=8,relief=0);c=Camera(width=400,height=400,pitch=90,yaw=0);c.fit(w);w.paint={str(129*w.n+129):{'257':255}}
        self.assertGreater(preview_weights(w,130,130,2).get('257',0),0)
        m=terrain_mesh(w,c,lambda z:'#808080',(512,512));self.assertIn(257,m.material_ids);self.assertTrue(any(m.paint_weights));passes=material_meshes(m,w,256,{},{});self.assertEqual(len(passes),2);self.assertTrue(any(passes[1].alphas));self.assertTrue(passes[1].faces)
    def test_night_independent(self):
        from native_gl import Renderer
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close)
        from meshes import Mesh
        m=Mesh([(-100,-100,0),(100,-100,0),(100,100,0),(-100,100,0)],[(0,1,2),(0,2,3)])
        c=Camera(width=160,height=120,extent=200,exaggeration=1,pitch=90,yaw=0)
        items=[({},Light(200,(255,40,20)),(0,0,40))]
        def frame(night,enabled):
            r.begin(c);configure_exterior(r,c,items,night=night,enabled=enabled);r.draw(m);return r.pixel(80,60,120)&255
        day=frame(False,False);night=frame(True,False);light=frame(True,True)
        self.assertLess(night,day/3);self.assertGreater(light,night);self.assertEqual(frame(False,False),day)
    def test_new_project_real_brush_and_software_night(self):
        from app import App
        from workflow_wizards import open_task
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);errors=[];a.report_callback_exception=lambda *e:errors.append(e);a.update()
        f.m.entries[0x110]=Entry(0x110,'LTEX','Dirt','');a.game_master=f.m;a.sync();self.assertTrue(a.new_named_project('Test',str(f.root)))
        d=open_task(a,'exterior');a.update();x,y=centered_position((0,0,a.winfo_screenwidth(),a.winfo_screenheight()),d.winfo_width(),d.winfo_height());self.assertLess(abs(d.winfo_x()-x),5);self.assertLess(abs(d.winfo_y()-y),5);d.name.set('Outside');d.size.set('1');d.relief.set('0');d.submit();a.update();a.redraw();self.assertTrue(a.canvas.winfo_ismapped());self.assertFalse(a.world.draft_anchor)
        a.mode.set('3D terrain');a.view.camera.pitch=90;a.view.camera.yaw=0;a.redraw();cam=a.view.camera;x,y,_=cam.project(2048,2048,a.world.height(2048,2048));p=a.coords(SimpleNamespace(x=x,y=y));self.assertIsNotNone(p)
        def fill():return a.canvas.itemcget(a.canvas.find_withtag('terrain')[0],'fill')
        day=fill();a.night_lighting.set(True);a.light_preview.set(False);a.toggle_lighting();a.redraw();self.assertNotEqual(day,fill());a.night_lighting.set(False);a.toggle_lighting();a.redraw();self.assertEqual(day,fill())
        a.paint_palette=[0x110];a.paint_material=0x110;a.refresh_paint_panel();a.activate_paint('Paint');a.brush.set('4');a.strength.set('20');a.redraw();a.canvas.event_generate('<Button-1>',x=round(x),y=round(y));a.canvas.event_generate('<ButtonRelease-1>',x=round(x),y=round(y));a.update();a.redraw();self.assertTrue(a.world.paint,a.status.get());before=dict(a.world.paint);a.undo_action();self.assertFalse(a.world.paint);a.redo_action();self.assertEqual(a.world.paint,before);self.assertFalse(errors,errors)
