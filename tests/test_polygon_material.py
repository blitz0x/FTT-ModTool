import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from ftt.materials.polygon_selection import PolygonSelection, combine
from ftt.materials.material_paint_tools import MaskedProjection, Selection, fill
from ftt.materials.material_layers import doc_from_mask
from ftt.characters.face_paint import UVProjection, MirrorProjection, replay_stroke

class PolygonMaterialTests(unittest.TestCase):
    def test_concave_inverse_and_resolution(self):
        pts=[(.1,.1),(.9,.1),(.9,.4),(.4,.4),(.4,.9),(.1,.9)]
        p=PolygonSelection(pts);q=PolygonSelection(pts,True)
        for size in [(103,77),(1024,512),(2049,1025)]:
            a=np.asarray(p.mask(size));b=np.asarray(q.mask(size));w,h=size
            self.assertEqual(a[int(.7*h),int(.7*w)],0);self.assertEqual(a[int(.2*h),int(.7*w)],255)
            self.assertTrue(np.all(a.astype(int)+b==255));self.assertEqual(a.tobytes(),p.copy().mask(size).tobytes())
    def test_stroke_and_mirror_full_resolution(self):
        p=PolygonSelection([(.15,.2),(.65,.2),(.65,.8),(.15,.8)])
        projection=MaskedProjection(MirrorProjection(UVProjection((0,0,256,256)),.5),p)
        for size in [(256,256),(1301,777)]:
            d=doc_from_mask(Image.new('L',size));replay_stroke(d,projection.worker_copy(),[(10,128),(245,128)],(90,.3,(255,255,255),1),None)
            a=np.asarray(d.image)[:,:,0];mask=np.asarray(p.mask(size));self.assertTrue(a.any());self.assertFalse(a[mask==0].any())
    def test_fill_intersection_and_erase(self):
        p=PolygonSelection([(.2,.2),(.8,.2),(.8,.8),(.2,.8)])
        s=Selection([[(0,0),(.5,0),(.5,1)],[(0,0),(.5,1),(0,1)]])
        d=doc_from_mask(Image.new('L',(256,256)));sel=combine(p,s)
        self.assertTrue(fill(d,sel,None,(255,255,255),1));self.assertEqual(d.image.getchannel('R').tobytes(),sel.mask((256,256)).tobytes())
        before=d.image.tobytes();self.assertTrue(fill(d,sel,None,(0,0,0),1));self.assertFalse(d.image.getchannel('R').getbbox());self.assertTrue(d.undo());self.assertEqual(d.image.tobytes(),before)
    def test_editor_handles_and_clip(self):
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
            def event(u,v,state=0):return SimpleNamespace(x=round(l+u*(r-l)),y=round(t+v*(b-t)),state=state)
            for u,v in ((.15,.15),(.8,.15),(.8,.8),(.15,.8)):
                e=event(u,v);p.uv_press(e);p.uv_release(e)
            p.finish_polygon();self.assertEqual(len(p.polygon_points),4);self.assertIsNotNone(p.polygon);self.assertEqual(p.tool.get(),'Paint')
            p.edit_polygon();p.uv_press(event(.15,.15));p.uv_move(event(.35,.25));p.uv_release(event(.35,.25));self.assertAlmostEqual(p.polygon_points[0][0],.35,delta=.02)
            p.finish_polygon();p.fill_selected();a.update();mask=p.polygon.mask(p.doc.image.size);arr=np.asarray(p.doc.image)[:,:,0];self.assertTrue(arr.any());self.assertFalse(arr[np.asarray(mask)==0].any())
            p.polygon_mode.set('Protect inside');p.refresh_polygon();self.assertTrue(p.polygon.inverted);p.clear_polygon();self.assertIsNone(p.polygon);p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()
