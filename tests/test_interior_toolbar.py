"""Geometry and interaction regressions for the compact interior toolbar."""
import unittest
from unittest.mock import patch
from tkinter import ttk
from app import App
from core import World
from interiors import new_cell
import test_core
from test_world_toolbar import descendants


class InteriorToolbarLayout(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.app=App(f.root/'settings.json')
        a=self.app;self.addCleanup(a.destroy);a.game_master=f.m;a.world=World(size=1);a.world.interiors.append(new_cell(a.world,'Room'));a.sync();self.d=a.open_interiors();a.update()

    def test_all_controls_unobscured_at_common_sizes(self):
        d=self.d;a=self.app
        self.assertEqual(set(d.tool_buttons),{'Select','Move','Rotate','Scale','Place','Arrival'})
        for size in ('1000x650','1160x760','1500x850','1920x1080'):
            d.geometry(size);a.update();flow=d.edit_flow
            checks={w.cget('text'):w for w in descendants(flow) if isinstance(w,ttk.Checkbutton)}
            self.assertEqual(set(checks),{'Roads','Night','Doors','Lighting','Wireframe','Navmesh','Ceiling cutaway','Angle','Grid','Edge snap','Free orbit'})
            self.assertIs(checks['Doors'].master,checks['Lighting'].master)
            relevant=[w for w in descendants(flow) if isinstance(w,(ttk.Button,ttk.Radiobutton,ttk.Checkbutton,ttk.Entry,ttk.Combobox)) and w.winfo_ismapped()]
            for w in relevant:
                self.assertTrue(w.winfo_ismapped(),(size,str(w)))
                x=w.winfo_rootx()+w.winfo_width()//2;y=w.winfo_rooty()+w.winfo_height()//2
                hit=d.winfo_containing(x,y)
                self.assertTrue(hit is w or str(hit).startswith(str(w)+'.'),(size,str(w),str(hit)))
                self.assertGreaterEqual(w.winfo_rootx(),flow.winfo_rootx())
                self.assertLessEqual(w.winfo_rootx()+w.winfo_width(),flow.winfo_rootx()+flow.winfo_width())
            for name,w in d.tool_buttons.items():
                from scene_toolbar import tool_label
                self.assertEqual(w.cget('text'),tool_label(name));self.assertEqual(str(w.cget('compound')),'left')
                self.assertGreaterEqual(w.winfo_width(),36);self.assertGreaterEqual(w.winfo_height(),26)
                self.assertTrue(w.tooltip_text)
            self.assertGreater(d.canvas.winfo_height(),100)
            if size=='1920x1080':self.assertLessEqual(flow.winfo_height(),145)
        d.tool_buttons['Move'].invoke();a.update();self.assertEqual(d.tool.get(),'Move')
        d.tool_buttons['Arrival'].invoke();a.update();self.assertEqual(d.tool.get(),'Arrival')

    def test_shared_camera_and_wireframe(self):
        d=self.d;a=self.app;d.geometry('1500x850');a.update()
        widgets=list(descendants(d.edit_flow))
        top=next(w for w in widgets if isinstance(w,ttk.Button) and w.cget('text')=='Top (T)')
        pitch=d.camera.pitch;top.invoke();a.update();self.assertEqual(d.camera.pitch,90)
        top.invoke();a.update();self.assertEqual(d.camera.pitch,pitch)
        wire=next(w for w in widgets if isinstance(w,ttk.Checkbutton) and w.cget('text')=='Wireframe')
        wire.invoke();d.draw();self.assertTrue(d.wire.get());wire.invoke();d.draw();self.assertFalse(d.wire.get())
        focus=next(w for w in widgets if isinstance(w,ttk.Button) and w.cget('text')=='Focus arrival')
        d.camera.x+=50;focus.invoke();a.update();self.assertEqual((d.camera.x,d.camera.y,d.camera.z),tuple(d.cell()['spawn'][:3]))

    def test_sidebar_order_matches_requested_layout(self):
        d=self.d;a=self.app
        for size in ('1000x650','1920x1080'):
            d.geometry(size);a.update()
            d.right_tabs.select(1);a.update();self.assertTrue(d.objects.winfo_ismapped())
            self.assertLessEqual(d.canvas.winfo_rootx()+d.canvas.winfo_width(),d.objects.winfo_rootx())
            self.assertLessEqual(d.transform_fields.winfo_rootx()+d.transform_fields.winfo_width(),d.canvas.winfo_rootx())
            d.right_tabs.select(0);a.update();self.assertTrue(d.assets.winfo_ismapped())
            self.assertLessEqual(d.canvas.winfo_rootx()+d.canvas.winfo_width(),d.assets.winfo_rootx())
            self.assertLess(d.canvas.winfo_rootx(),d.preview.canvas.winfo_rootx())
        self.assertEqual(d.right_tabs.tab(1,'text'),'Placed objects')

    def test_snap_status_does_not_change_viewport_geometry(self):
        d=self.d;a=self.app;a.update();before=(d.canvas.winfo_rooty(),d.canvas.winfo_height())
        d.snap_text.set('Edge aligned | X 4352.0 Y 4096.0 Z 0.0');a.update()
        self.assertEqual(before,(d.canvas.winfo_rooty(),d.canvas.winfo_height()))
        d.snap_text.set('');a.update();self.assertEqual(before,(d.canvas.winfo_rooty(),d.canvas.winfo_height()))

if __name__=='__main__':unittest.main()
