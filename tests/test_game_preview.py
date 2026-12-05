import math,unittest
from unittest.mock import patch
from types import SimpleNamespace as E
from game_preview import GameCamera,start_camera,speed_value,EYE_HEIGHT
from core import World
from interiors import new_cell
from meshes import Mesh
from native_gl import Renderer
from test_gpu import dds
import test_core

class GameCameraTests(unittest.TestCase):
    def test_speed_and_diagonal(self):
        c=GameCamera(x=0,y=0,z=0,yaw=0,pitch=0);c.move({'w','d'},300,1);self.assertAlmostEqual(math.hypot(c.x,c.y),300)
        c.move({'e'},100,1,True);self.assertEqual(c.z,100);self.assertFalse(c.move({'e'},100,1,False));self.assertEqual(speed_value('nan',300),300);self.assertEqual(speed_value('250.5'),250.5)
    def test_spawn_and_projection(self):
        w=World(size=1);c=start_camera(w);self.assertEqual(c.z,w.height(c.x,c.y)+EYE_HEIGHT)
        c.width=800;c.height=600;self.assertEqual(c.project(c.x,c.y+200,c.z),(400,300,200))
        self.assertGreater(c.project(c.x+50,c.y+100,c.z)[0],c.project(c.x+50,c.y+200,c.z)[0]);i=new_cell(w,'Room');self.assertEqual(start_camera(w,i).z,i['spawn'][2]+EYE_HEIGHT)
    def test_real_gl_perspective_and_pick(self):
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close);c=GameCamera(x=0,y=0,z=0,yaw=0,pitch=0,width=160,height=120,exaggeration=1)
        mesh=Mesh([(-20,100,-20),(20,100,-20),(0,100,20)],[(0,1,2)])
        r.begin(c,pick=True);r.draw(mesh,pick=17);self.assertEqual(r.pixel(80,60,120),17)
        # Behind the viewer and outside near plane must be clipped.
        r.begin(c,pick=True);r.draw(mesh,(0,-200,0,0,1),pick=18);self.assertEqual(r.pixel(80,60,120),0)

class PreviewGUI(unittest.TestCase):
    def setUp(self):
        from app import App
        f=self.f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'0'}):self.a=App(f.root/'settings.json')
        a=self.a;self.addCleanup(a.destroy)
        if not a.renderer:self.skipTest(a.renderer_error)
        a.game_master=f.m;a.world=World(size=1,relief=0);a.sync();a.update();a.ensure_mesh_library()
        a.mesh_cache[0x101]=(Mesh([(-40,0,-40),(40,0,-40),(0,0,40)],[(0,1,2)]),'')
        self.errors=[];a.report_callback_exception=lambda *e:self.errors.append(e)
    def test_exterior_preview_transform_and_restore(self):
        a=self.a;w=a.world;w.objects=[dict(slot=0,base=0x101,x=2048,y=2248,offset=EYE_HEIGHT,scale=1,angle=0)];before=(a.view.camera.x,a.view.camera.y,a.view.camera.pitch);p=a.open_game_preview();a.update();p.draw();self.assertIsNotNone(p.photo);self.assertEqual(len(p.scene),1)
        p.show_tools.set(True);p.toggle_tools();p.draw();x,y,_=p.camera.project(2048,2248,w.height(2048,2248)+EYE_HEIGHT);self.assertEqual(p.pick(x,y),0)
        p.tool.set('Select');p.click(E(x=x,y=y));self.assertEqual(p.selected,0);p.tool.set('Move');p.axis.set('X');p.click(E(x=x,y=y));p.transform_drag(E(x=x+30,y=y,state=0));self.assertEqual(w.objects[0]['x'],2048);p.transform_end();self.assertGreater(w.objects[0]['x'],2048);self.assertEqual(len(a.undo),1)
        p.history(None,False);self.assertEqual(a.world.objects[0]['x'],2048);p.speed.set('450');p.save_speed();p.close();self.assertEqual((a.view.camera.x,a.view.camera.y,a.view.camera.pitch),before);self.assertFalse(self.errors)
    def test_interior_preview_toolbar_and_speed(self):
        a=self.a;c=new_cell(a.world,'Room');a.world.interiors.append(c);c['objects']=[dict(slot=0,base=0x101,x=4096,y=3896,offset=c['spawn'][2]+EYE_HEIGHT,scale=1,angle=0)];d=a.open_interiors();a.update();p=d.open_game_preview();a.update();p.draw();self.assertIsNotNone(p.photo);self.assertEqual(len(p.scene),1)
        p.show_tools.set(True);p.toggle_tools();p.draw();self.assertTrue(p.floating.winfo_manager());p.speed.set('875');p.save_speed();p.selected=0;p.tool.set('Rotate');p.axis.set('Z');x,y,_=p.camera.project(4096,3896,c['objects'][0]['offset']);p.click(E(x=x,y=y));p.transform_drag(E(x=x+80,y=y,state=8|0x20000));p.transform_end();self.assertEqual(c['objects'][0]['angle'],40);p.show_tools.set(False);p.toggle_tools();self.assertFalse(p.floating.winfo_manager());p.close();self.assertIsNone(a.grab_current());self.assertFalse(self.errors)
        p=d.open_game_preview();self.assertEqual(p.speed.get(),'875');p.close();d.close()
    def test_rotate_defaults_to_z_in_both_workspaces(self):
        a=self.a
        for interior in (False,True):
            d=None
            if interior:
                a.world.interiors.append(new_cell(a.world,'Axis test'))
                d=a.open_interiors();a.update()
            p=d.open_game_preview() if d else a.open_game_preview();a.update()
            p.axis.set('X');p.activate_tool_hotkey('Rotate');self.assertEqual(p.axis.get(),'Z')
            # Manual axis choice remains usable until Rotate is selected again.
            p.axis.set('Y');p.update_selection();self.assertEqual(p.axis.get(),'Y')
            p.activate_tool_hotkey('Move');self.assertEqual(p.axis.get(),'Y')
            p.tool.set('Rotate');p.tool_changed();self.assertEqual(p.axis.get(),'Z')
            p.close()
            if d:d.close()
        self.assertFalse(self.errors)
    def test_shared_tool_keys_in_preview(self):
        a=self.a;p=a.open_game_preview();a.update();p.show_tools.set(False);p.toggle_tools()
        p.canvas.focus_force();a.update()
        for key,name in zip('2341',('Move','Rotate','Scale','Select')):
            p.canvas.event_generate('<KeyPress-'+key+'>');p.canvas.event_generate('<KeyRelease-'+key+'>');a.update();self.assertEqual(p.tool.get(),name);self.assertTrue(p.show_tools.get())
        p.canvas.event_generate('<KeyPress-5>');a.update();self.assertEqual(p.tool.get(),'Select')
        p.speed_entry.focus_force();a.update();p.speed_entry.event_generate('<KeyPress-3>');a.update();self.assertEqual(p.tool.get(),'Select');p.close();self.assertFalse(self.errors)
if __name__=='__main__':unittest.main()
