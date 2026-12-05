import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
import numpy as np
from ftt.materials.polygon_selection import PolygonSelection, projected_protection
import time
class PolygonCameraTests(unittest.TestCase):
    def test_camera(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from pbr_library import Library
        from test_material_brush import material
        from test_asset_materials import color
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);f.src.write_bytes(color((200,30,20,255)))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            lib=Library(Path(a.preferences_path).parent/'MaterialLibrary');lib.save('Example',material());a.game_master=f.f.m;a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();p=w.open_material_brush();a.update()
            p.edit_polygon();l,t,r,b=p.uv_rectangle()
            for u,v in ((.15,.15),(.8,.15),(.8,.8),(.15,.8)):
                e=SimpleNamespace(x=round(l+u*(r-l)),y=round(t+v*(b-t)),state=0);p.uv_press(e);p.uv_release(e)
            p.finish_polygon();self.assertTrue(p.uv_canvas.find_withtag('polygon_area'))
            original=p.polygon;points=tuple(p.polygon_points);mask=original.mask(p.doc.image.size).tobytes();background=p.uv_canvas.find_withtag('uv_background')
            def wait_overlay():
                deadline=time.monotonic()+4
                while time.monotonic()<deadline:
                    a.update()
                    if p.canvas.find_withtag('polygon_mesh_overlay'):return
                    time.sleep(.025)
                self.fail('Current camera never received its projected polygon overlay')
            wait_overlay()
            p.draw_uv_now();self.assertEqual(background,p.uv_canvas.find_withtag('uv_background'))
            for event,x,y in [('<Button-3>',100,100),('<B3-Motion>',200,130),('<ButtonRelease-3>',200,130),('<MouseWheel>',200,130),('<Button-2>',100,100),('<B2-Motion>',200,130),('<ButtonRelease-2>',200,130)]:
                kw={'delta':120} if event=='<MouseWheel>' else {};p.canvas.event_generate(event,x=x,y=y,**kw);a.update();time.sleep(.15);a.update();self.assertTrue(p.uv_canvas.find_withtag('polygon_area'),event);self.assertIs(p.polygon,original,event);self.assertEqual(tuple(p.polygon_points),points,event);self.assertTrue(p.canvas.find_withtag('polygon_mesh_status'),event)
            wait_overlay();self.assertEqual(p.polygon_overlay_key,(p.projection_camera()[1],original))
            for view in ('Front','Back','Top','Perspective'):
                p.set_view(view);a.update();wait_overlay();self.assertEqual(p.polygon_overlay_key,(p.projection_camera()[1],original));self.assertEqual(tuple(p.polygon_points),points)
            p.uv_canvas.event_generate('<MouseWheel>',x=100,y=100,delta=120);a.update();self.assertTrue(p.uv_canvas.find_withtag('polygon_area'));self.assertEqual(p.polygon.mask(p.doc.image.size).tobytes(),mask)
            p.fit_uv();a.update();self.assertEqual(p.polygon.mask(p.doc.image.size).tobytes(),mask)
            p.edit_polygon();p.polygon_mode.set('Off');p.refresh_polygon();a.update();self.assertTrue(p.uv_canvas.find_withtag('polygon_area'));self.assertIsNone(p.polygon)
            with patch('ftt.characters.face_paint_ui.FacePaintStudio.route_surface_click',lambda self,e:self.request_surface('other.dds',None)),patch('ftt.characters.face_paint_ui.FacePaintStudio.request_surface') as switch:
                self.assertTrue(p.route_surface_click(SimpleNamespace()));switch.assert_not_called()
            p.polygon_mode.set('Paint inside');p.finish_polygon();a.update();wait_overlay()
            p.clear_polygon();a.update();self.assertFalse(p.uv_canvas.find_withtag('polygon_area'));self.assertFalse(p.canvas.find_withtag('polygon_mesh_status'));self.assertFalse(p.canvas.find_withtag('polygon_mesh_overlay'))
            p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()

    def test_projected_mask_tracks_uv_and_visibility(self):
        from ftt.characters.face_paint import Projection
        # Two triangles, one unpaintable occluder in front of the paint surface.
        mesh=SimpleNamespace(vertices=[(0,0,1),(10,0,1),(0,10,1),(0,0,0),(3,0,0),(0,3,0)],faces=[(0,1,2),(3,4,5)],uvs=[(0,0),(1,0),(0,1),(0,0),(1,0),(0,1)])
        camera=SimpleNamespace(width=10,height=10,project=lambda x,y,z:(x,y,z))
        projection=Projection(mesh,camera,[0]);selection=PolygonSelection([(0,0),(.5,0),(.5,1),(0,1)])
        a=np.asarray(projected_protection(projection,selection));b=np.asarray(projected_protection(projection,PolygonSelection(selection.points,True)))
        self.assertEqual(a[1,7,3],120);self.assertEqual(a[4,1,3],0);self.assertEqual(b[4,1,3],120);self.assertEqual(a[0,0,3],0);self.assertEqual(b[0,0,3],0);self.assertEqual(a[9,9,3],0)
        self.assertTrue(np.array_equal((a[:,:,3]>0)|(b[:,:,3]>0),projection.paintable_pixels))
