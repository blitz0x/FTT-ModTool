import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
from core import World
from interiors import new_cell
from ftt.navigation.interior_navigation import generate, pack_draft
from ftt.navigation.interior_nav_overlay import overlay_rows, meshes_for, draw_gl, LIFT
from ftt.navigation.nav_paint_stroke import clipped_samples
from test_interior_navigation import floor,obj
import test_core

class PaintStroke(unittest.TestCase):
    def test_bounded_sampling(self):
        pts=list(clipped_samples((-10000,10),(10000,10),200,100))
        self.assertLess(len(pts),203);self.assertAlmostEqual(pts[0][0],0);self.assertAlmostEqual(pts[-1][0],200)
        self.assertEqual(list(clipped_samples((-5,-5),(-2,-2),200,100)),[])
        self.assertEqual(list(clipped_samples((4,5),(4,5),200,100)),[(4,5)])
    def test_live_stroke_undo_cancel_overlay(self):
        from app import App
        fx=test_core.Tests();fx.setUp();self.addCleanup(fx.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(fx.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=fx.m;app.world=World(size=1)
        c=new_cell(app.world,'Brush room');c['objects']=[obj(0,0x101,x=1024,y=1024)];app.world.interiors.append(c)
        c['navigation']=pack_draft(generate(c,lambda _:floor(384,256),lambda _:'Floors',clearance=0));app.sync()
        view=app.open_interiors(c['slot']);view.camera.x=1216;view.camera.y=1152;view.camera.z=0;view.camera.zoom=25;view.camera.pitch=90;app.update()
        win=view.open_interior_navigation();app.update();raw=win.cell()['navigation'];undo=len(app.undo)
        def point(x,y):
            a,b=win.project_point((x,y,0));return SimpleNamespace(x=a,y=b)
        start=point(1030,1050);end=point(1400,1050)
        win.click(start);win.pointer_drag(end);self.assertIs(win.cell()['navigation'],raw);self.assertEqual(len(app.undo),undo)
        self.assertGreater(len(win.paint_stroke['changed']),5)
        rows,cache=overlay_rows(view,win.cell());self.assertGreater(sum(s==0 for _,s in rows),5);self.assertEqual({p[2] for tri,_ in rows for p in tri},{LIFT})
        fill,edge=meshes_for(cache);self.assertEqual(len(fill.faces),len(raw['states']));self.assertTrue(fill.overlay and edge.unlit);r=Mock();draw_gl(r,cache);self.assertEqual(r.draw.call_count,2)
        view.draw();self.assertTrue(view.canvas.find_withtag('navmesh-overlay'))
        win.pointer_release(end);app.update();self.assertEqual(len(app.undo),undo+1);self.assertGreater(win.cell()['navigation']['states'].count('0'),5)
        win.history(False);app.update();self.assertEqual(win.cell()['navigation'],raw);self.assertTrue(all(s==1 for _,s in overlay_rows(view,win.cell())[0]))
        win.history(True);app.update();self.assertGreater(win.cell()['navigation']['states'].count('0'),5)
        saved=win.cell()['navigation'];win.state.set(2);win.click(start);win.pointer_drag(end);self.assertTrue(any(s==2 for _,s in overlay_rows(view,win.cell())[0]));win.clear_selection();app.update();self.assertEqual(win.cell()['navigation'],saved);self.assertFalse(any(s==2 for _,s in overlay_rows(view,win.cell())[0]));view.show_navmesh.set(False);view.draw();self.assertFalse(view.canvas.find_withtag('navmesh-overlay'));win.close()
