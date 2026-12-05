"""Regression checks for idle saves, repeated lighting changes and mip reuse."""
import io,os,struct,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PIL import Image
from core import World
from meshes import Mesh
from viewport import Camera
from native_gl import Renderer
from ftt.materials.texture_import import encode_dds
from dds_preview import compressed_levels,thumbnail_source

class ResponsivenessTests(unittest.TestCase):
    def test_idle_autosave_skips_serialization_and_writes(self):
        from app import App
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            root=Path(tmp);a=App(root/'settings.json')
            try:
                a.world=World(size=1);a.sync();a.project=root/'test.nvfw.json';a.project_stamp=None
                self.assertTrue(a.autosave());self.assertFalse(a.recovery_changed())
                a.after_cancel(a.auto_timer);a.auto_timer=None
                with patch('app.encode',side_effect=AssertionError('idle serialization')),patch('app.atomic_text',side_effect=AssertionError('idle write')):
                    for _ in range(8):
                        a.view.camera.yaw+=1;a.autosave_tick();a.after_cancel(a.auto_timer);a.auto_timer=None
                a.world.heights[0][0]+=1 # direct mutation, no history transaction
                self.assertTrue(a.recovery_changed());a._next_autosave_check=0;a.autosave_tick();a._finish_narrative_autosave(wait=True)
                self.assertEqual(World.load(a.project).heights[0][0],a.world.heights[0][0]);self.assertFalse(a.recovery_changed())
                a.world.project_characters['test']={'payload':'x'*10000}
                self.assertTrue(a.recovery_changed());a.world.project_characters.clear();self.assertFalse(a.recovery_changed())
                a.view.camera.yaw=17;self.assertTrue(a.autosave());self.assertEqual(__import__('session').load_session(a.session_path)['view']['camera']['yaw'],17)
            finally:a.destroy()
    def test_dds_mips_for_thumbnails(self):
        raw=encode_dds(Image.new('RGBA',(256,128),(100,50,20,90)))
        levels=compressed_levels(raw);self.assertEqual(levels[0][:2],(256,128));self.assertEqual(levels[-1][:2],(1,1))
        small=thumbnail_source(raw,64)
        self.assertLess(len(small),len(raw));self.assertEqual(Image.open(io.BytesIO(small)).size,(64,32))
        self.assertEqual(Image.open(io.BytesIO(raw)).size,(256,128));self.assertEqual(len(compressed_levels(small)),1)
    def test_lighting_reuses_compressed_uploads_and_releases_geometry(self):
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close)
        if not r.compressed:self.skipTest('Compressed DDS upload unavailable')
        raw=encode_dds(Image.new('RGBA',(256,256),(150,80,50,255)))
        m=Mesh([(-50,-50,0),(50,-50,0),(0,50,0)],[(0,1,2)],[(0,0),(1,0),(.5,1)],[(0,1,'diff')]);m.textures={'diff':raw}
        c=Camera(width=100,height=100,extent=100,pitch=85,yaw=0,exaggeration=1)
        with patch('native_gl.CHARACTER_TEXTURE_CAP',64):
            for mode in ('Studio','Game','Soft','Flat','Game','Studio')*3:
                c.preview_light=(mode,'100%','Above');r.begin(c);r.draw(m);self.assertEqual(r.GetError(),0);self.assertTrue(r.last_draw_textures['diff'])
            self.assertEqual(r.texture_uploads,1);self.assertEqual(r.texture_evictions,0)
            self.assertEqual(sum(r.texture_sizes.values()),sum(n for w,h,_,n in compressed_levels(raw) if max(w,h)<=64))
            self.assertGreater(len(r.geometry),1);r.forget_mesh(m);self.assertFalse(r.geometry);self.assertFalse(r.buffers)
        self.assertEqual(m.textures['diff'],raw)
    def test_comparison_coalesces_redraws(self):
        import tkinter as tk
        from ftt.characters.character_workshop_ui import CharacterModelView
        root=tk.Tk()
        try:
            canvas=tk.Canvas(root,width=200,height=200);canvas.pack();view=CharacterModelView(canvas);root.update()
            with patch.object(view,'_draw_now',wraps=view._draw_now) as draw:
                for _ in range(20):view.draw()
                root.update();self.assertEqual(draw.call_count,1)
                view.draw();canvas.destroy();root.update();self.assertEqual(draw.call_count,1)
        finally:root.destroy()
