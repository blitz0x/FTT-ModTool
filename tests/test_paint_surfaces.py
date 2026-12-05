import unittest,time
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import numpy as np
from obj_import import load_obj
from meshes import parse_nif
from ftt.materials.pbr_materials import stem
from test_material_brush import material
from test_asset_materials import color

class PaintSurfaceTests(unittest.TestCase):
    def test_switch_and_save_both_surfaces(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from pbr_library import Library
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups)
        obj=f.root/'two.obj';obj.write_text('v -20 0 0\nv -10 0 0\nv -10 10 0\nv 10 0 0\nv 20 0 0\nv 20 10 0\nvt 0 0\nvt 1 0\nvt 1 1\nusemtl Left\nf 1/1 2/2 3/3\nusemtl Right\nf 4/1 5/2 6/3\n');m=load_obj(obj);f.original.write_bytes(m.raw);paths=[p for _,_,p in parse_nif(m.raw).parts]
        for path in paths:(f.root/path).write_bytes(color((200,30,20,255)))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            lib=Library(Path(a.preferences_path).parent/'MaterialLibrary');lib.save('Example',material());a.game_master=f.f.m;a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();self.assertEqual(set(w.paint_targets()),set(paths));p=w.open_material_brush();a.update();p.view.camera.pitch=85;p.view.camera.yaw=0;p.invalidate_projection();a.update();p.scale_var.set('2');p.update_settings();p.opacity.set(72)
            def click(p,i):
                proj=p.project();ys,xs=np.nonzero(proj.owner==i);self.assertGreater(len(xs),0);j=len(xs)//2;e=SimpleNamespace(x=int(xs[j]),y=int(ys[j]),state=0);p.press(e)
                if p.winfo_exists():p.release()
                a.update()
            click(p,0);self.assertTrue(p.doc.image.getchannel('R').getbbox());self.assertFalse(a.world.pbr_materials);click(p,1);deadline=time.monotonic()+15
            while w.paint_window is p and time.monotonic()<deadline:a.update();time.sleep(.02)
            q=w.paint_window;self.assertIsNot(q,p);a.update();self.assertEqual(q.active_surface,paths[1]);self.assertIn(stem(paths[0]),a.world.pbr_materials);self.assertEqual(q.brush.scale,2);self.assertEqual(q.opacity.get(),72);self.assertEqual(q.view.camera.pitch,85);self.assertTrue(q.doc.image.getchannel('R').getbbox(),q.status.get());q.apply();deadline=time.monotonic()+15
            while q.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertEqual(set(a.world.pbr_materials),{stem(p) for p in paths});q.request_surface(paths[0]);a.update();self.assertEqual(w.paint_window.active_surface,paths[0]);self.assertTrue(w.paint_window.brush.layers);w.paint_window.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()
