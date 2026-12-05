import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image, ImageFilter
from ftt.materials.polygon_selection import WorkAreaSelection, PolygonSelection, adjust_mask, validate_recipe, projected_protection, _max_axis
from ftt.materials.material_paint_tools import MaskedProjection, fill
from ftt.materials.material_layers import doc_from_mask
from ftt.characters.face_paint import UVProjection, MirrorProjection, replay_stroke

def rect(l,t,r,b,**kw):return dict(points=[[l,t],[r,t],[r,b],[l,b]],mode='Paint inside',**kw)

class WorkAreaTests(unittest.TestCase):
    def test_boolean_and_nested_snapshot(self):
        a=rect(.1,.1,.6,.6);b=rect(.4,.4,.9,.9);size=(100,100)
        x=np.asarray(PolygonSelection(a['points']).mask(size));y=np.asarray(PolygonSelection(b['points']).mask(size))
        for op,expected in [('Add',np.maximum(x,y)),('Subtract',np.where(y,0,x)),('Intersect',np.minimum(x,y))]:
            recipe={**a,'operations':[{'operation':op,'area':b}]};s=WorkAreaSelection(recipe,size)
            self.assertTrue(np.array_equal(s.mask(size),expected));self.assertEqual(s.copy().mask(size).tobytes(),s.mask(size).tobytes())
        recipe={**a,'operations':[{'operation':'Add','area':{**b,'mode':'Protect inside'}}]};s=WorkAreaSelection(recipe,size)
        recipe['operations'][0]['area']['points'][0][0]=.99
        self.assertTrue(np.array_equal(s.mask(size),np.maximum(x,255-y)))
    def test_edge_filter_exact_and_inward(self):
        rng=np.random.default_rng(4);im=Image.fromarray(rng.integers(0,256,(61,57),dtype=np.uint8))
        # Compare the separable implementation to a trusted Pillow filter away from borders.
        for r in [1,2,5,16,64]:
            a=np.asarray(im);got=_max_axis(a,r,0);expected=np.array([np.pad(row,(r,r)).astype(int)[np.arange(a.shape[1])[:,None]+np.arange(2*r+1)].max(1) for row in a]);self.assertTrue(np.array_equal(got,expected))
        a=PolygonSelection(rect(.2,.2,.8,.8)['points']).mask((100,100));grow=adjust_mask(a,5,0);shrink=adjust_mask(a,-5,0);self.assertEqual(grow.getbbox(),(15,15,85,85));self.assertEqual(shrink.getbbox(),(25,25,75,75));soft=np.asarray(adjust_mask(a,0,8));self.assertFalse(soft[np.asarray(a)==0].any());self.assertGreater(soft[50,50],250);self.assertTrue(((soft>0)&(soft<255)).any())
    def test_full_resolution_paint_fill_and_preview(self):
        size=(1300,780);r=rect(.1,.1,.9,.9,operations=[{'operation':'Subtract','area':rect(.4,.4,.6,.6)}],grow=-8,feather=16);s=WorkAreaSelection(r,size);a=np.asarray(s.mask(size));self.assertEqual(a[390,650],0)
        d=doc_from_mask(Image.new('L',size));self.assertTrue(fill(d,s,None,(255,255,255),1));self.assertTrue(np.array_equal(np.asarray(d.image)[:,:,0],a));self.assertTrue(d.undo())
        p=MaskedProjection(MirrorProjection(UVProjection((0,0,256,256)),.5),s);replay_stroke(d,p.worker_copy(),[(20,128),(236,128)],(80,.3,(255,255,255),1),None);paint=np.asarray(d.image)[:,:,0];self.assertTrue(paint.any());self.assertFalse(paint[a==0].any())
        self.assertTrue(s.mask((650,390)).getbbox());self.assertEqual(s.mask((650,390)).getpixel((325,195)),0)
    def test_validation(self):
        for area in [rect(0,0,1,1,grow=65),rect(0,0,1,1,feather=-1),rect(0,0,1,1,operations=[{'operation':'Bogus','area':rect(0,0,1,1)}])]:
            with self.assertRaises(ValueError):validate_recipe(area)
    def test_projected_combination(self):
        from ftt.characters.face_paint import Projection
        mesh=SimpleNamespace(vertices=[(0,0,1),(10,0,1),(0,10,1)],faces=[(0,1,2)],uvs=[(0,0),(1,0),(0,1)])
        camera=SimpleNamespace(width=10,height=10,project=lambda x,y,z:(x,y,z));p=Projection(mesh,camera,[0]);s=WorkAreaSelection(rect(0,0,1,1,operations=[{'operation':'Subtract','area':rect(.4,0,1,1)}]),(100,100));a=np.asarray(projected_protection(p,s));self.assertEqual(a[1,7,3],120);self.assertEqual(a[4,1,3],0)
    def test_editor_save_combine_recall_fill(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from pbr_library import Library
        from test_material_brush import material
        from test_asset_materials import color, PATH
        from ftt.materials.pbr_materials import stem,validate_entry
        import time
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);f.src.write_bytes(color((200,30,20,255)))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            lib=Library(Path(a.preferences_path).parent/'MaterialLibrary');lib.save('Example',material());a.game_master=f.f.m;a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();p=w.open_material_brush();a.update()
            def set_area(area):
                p.clear_polygon();p.polygon_points=[tuple(q) for q in area['points']];p.polygon_closed=True;p.refresh_polygon()
            set_area(rect(.4,.4,.6,.6));p.area_name.set('Hole');p.save_work_area();set_area(rect(.1,.1,.9,.9));p.combine_work_area('Subtract');p.area_grow_var.set('-1');p.area_feather_var.set('2');p.refine_work_area();p.area_name.set('Ring');p.save_work_area();expected=p.polygon.mask(p.doc.image.size).tobytes();p.clear_polygon();p.load_work_area();self.assertEqual(p.polygon.mask(p.doc.image.size).tobytes(),expected);self.assertEqual(p.area_grow_var.get(),'-1');self.assertEqual(len(p.area_operations),1)
            p.fill_mask();a.update();self.assertEqual(p.doc.image.getchannel('R').tobytes(),expected);p.apply();deadline=time.monotonic()+10
            while p.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(p.job);entry=a.world.pbr_materials[stem(PATH)];validate_entry(stem(PATH),entry);self.assertEqual(entry['paint_layers']['work_areas']['Ring']['operations'][0]['operation'],'Subtract');p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()
