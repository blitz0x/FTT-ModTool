import unittest
from unittest.mock import patch
from types import SimpleNamespace
from viewport import Camera
from ftt.navigation.interior_nav_brush import TrianglePicker,connectivity
from ftt.navigation.interior_nav_overlay import overlay_rows,LIFT
from ftt.navigation.interior_navigation import generate,pack_draft
from test_interior_navigation import floor,obj
from core import World
from interiors import new_cell
import test_core

class BrushTests(unittest.TestCase):
    def test_front_surface_and_cutaway(self):
        cam=Camera(x=50,y=50,z=0,width=400,height=400,extent=100,zoom=1,pitch=90,yaw=0,exaggeration=1)
        tris=[((0,0,z),(100,0,z),(0,100,z)) for z in (0,50)]
        x,y,_=cam.project(20,20,0)
        self.assertEqual(TrianglePicker(tris,cam).pick(x,y),1)
        self.assertEqual(TrianglePicker(tris,cam,20).pick(x,y),0)
        self.assertIsNone(TrianglePicker(tris,cam).pick(0,0))
    def test_exact_connectivity(self):
        faces=[[[0,0,0],[32,0,0],[0,32,0],1],[[32,0,0],[32,32,0],[0,32,0],1],[[64,0,0],[96,0,0],[64,32,0],1],[[32,0,8],[32,32,8],[0,32,8],1]]
        raw=pack_draft(dict(step=32,source='0'*64,missing=[],faces=faces))
        labels,sizes,main,invalid=connectivity(raw)
        self.assertEqual(sorted(sizes),[1,1,2]);self.assertEqual(labels[0],labels[1]);self.assertNotEqual(labels[0],labels[3]);self.assertFalse(invalid)
    def test_live_viewport_paint_and_history(self):
        from app import App
        fx=test_core.Tests();fx.setUp();self.addCleanup(fx.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(fx.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=fx.m;app.world=World(size=1)
        c=new_cell(app.world,'Brush room');c['objects']=[obj(0,0x101,x=1024,y=1024)];app.world.interiors.append(c)
        c['navigation']=pack_draft(generate(c,lambda _:floor(384,256),lambda _:'Floors',clearance=0));app.sync()
        view=app.open_interiors(c['slot']);view.camera.x=1216;view.camera.y=1152;view.camera.z=0;view.camera.zoom=25;view.camera.pitch=90;view.camera.yaw=0;app.update()
        view.enter_nav_paint();view.nav_brush_state.set(0);app.update();view.draw();raw=view.cell()['navigation'];undo=len(app.undo)
        def point(x,y):
            a,b,_=view.camera.project(x,y,LIFT);return SimpleNamespace(x=a,y=b)
        a,b=point(1030,1050),point(1400,1050)
        view.click(a);view.move(b);self.assertIs(view.cell()['navigation'],raw);self.assertGreater(len(view._nav_brush['changed']),5);self.assertGreater(sum(s==0 for _,s in overlay_rows(view,view.cell())[0]),5)
        view.release(b);app.update();self.assertEqual(len(app.undo),undo+1);self.assertGreater(view.cell()['navigation']['states'].count('0'),5)
        view.history(False);app.update();self.assertEqual(view.cell()['navigation'],raw)
        view.history(True);app.update();saved=view.cell()['navigation'];self.assertGreater(saved['states'].count('0'),5)
        view.nav_brush_state.set(2);view.click(a);view.move(b);self.assertTrue(view._nav_brush);view.exit_fullscreen();self.assertEqual(view.cell()['navigation'],saved);self.assertIsNone(view._nav_brush)
        view.nav_regions.set(True);rows,cache=overlay_rows(view,view.cell());self.assertIsNotNone(cache['diagnostics'])
        view.tool.set('Select');app.update();self.assertFalse(view.nav_paint_bar.winfo_ismapped())

    def test_landing_diagnostics(self):
        from ftt.navigation.interior_nav_brush import landing_warning
        faces=[[[0,0,0],[32,0,0],[0,32,0],1],[[32,0,0],[32,32,0],[0,32,0],1],[[64,0,0],[96,0,0],[64,32,0],0],[[128,0,0],[160,0,0],[128,32,0],1]]
        raw=pack_draft(dict(step=32,source='0'*64,missing=[],faces=faces));cache=dict(raw=raw,diagnostics=connectivity(raw))
        self.assertIsNone(landing_warning(cache,(8,8,8)))
        self.assertEqual(landing_warning(cache,(70,8,8)),'Blocked landing')
        self.assertEqual(landing_warning(cache,(136,8,8)),'Landing outside largest region')
        self.assertEqual(landing_warning(cache,(200,8,8)),'No navigation surface')
