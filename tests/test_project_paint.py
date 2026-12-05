"""Project-contained layered paint, and game export isolation."""
import io, unittest, time, gc, zipfile
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import numpy as np
from PIL import Image
from ftt.materials.paint_layers import LayerDocument
from ftt.materials.texture_import import encode_dds
from ftt.projects.project_characters import paint_entry, paint_archive, capture, restore, key, dec
from core import World, export_archive
from ftt.characters.character_workshop import Character
from meshes import MeshLibrary
import test_project_characters as fixtures

class ProjectPaintTests(unittest.TestCase):
    def test_roundtrip_and_stale_texture(self):
        f=fixtures.ProjectCharacterTests('test_shape_bake_and_round_trip');f.setUp();self.addCleanup(f.doCleanups)
        c=f.c;r=next(r for r in c.resources if r.kind=='texture' and r.label.startswith('Head texture'))
        with Image.open(io.BytesIO(c.texture(r))) as im:d=LayerDocument(im)
        def paint(color,opacity=1):
            d.begin();d.dab({(0,0):np.ones((16,16),np.float32)},color,opacity);d.finish()
        paint((255,0,0));d.edit('add','Eye makeup');paint((0,255,0),.7);d.target='Hide';paint((0,0,0),.5)
        raw=encode_dds(d.image);c.replace_private(r,raw);c.face_paint_layers=paint_entry(r,raw,d.archive_bytes());saved=capture(c);self.assertFalse(saved['error'],saved['error'])
        w=World(size=1,project_characters={key(c):saved});path=f.root/'paint-project.json';w.save(path);w=World.load(path);w.validate()
        fresh=Character(f.idx,c.row,MeshLibrary(f.root));restore(fresh,w.project_characters[key(c)]);rr=next(r for r in fresh.resources if r.kind=='texture' and r.label.startswith('Head texture'));archive=paint_archive(fresh,rr,fresh.texture(rr));loaded=LayerDocument.load(io.BytesIO(archive),d.image.size)
        self.assertEqual(loaded.image.tobytes(),d.image.tobytes());self.assertEqual(loaded.base.tobytes(),d.base.tobytes());self.assertEqual(loaded.layer().name,'Eye makeup');self.assertEqual(loaded.layer().mask[0,0].tobytes(),d.layer().mask[0,0].tobytes());self.assertEqual(fresh.texture(rr),raw)
        out=f.root/'paint.zip';export_archive(w,f.m,out)
        with zipfile.ZipFile(out) as z:self.assertFalse(any(n.endswith(('.nvpaint','.png','layers.json')) for n in z.namelist()));self.assertTrue(any(z.read(n)==raw for n in z.namelist() if n.endswith('.dds')))
        fresh.replace_private(rr,f.raw)
        with self.assertRaisesRegex(ValueError,'earlier head texture'):paint_archive(fresh,rr,fresh.texture(rr))
        self.assertIsNotNone(fresh.face_paint_layers)
        saved.pop('face_paint_layers');restore(fresh,saved);self.assertIsNone(fresh.face_paint_layers)

class ProjectPaintGuiTests(unittest.TestCase):
    def setUp(self):self.addCleanup(gc.collect)
    def test_apply_close_reopen_without_external_file(self):
        import tkinter as tk
        from native_gl import Renderer
        from ftt.characters.face_paint_ui import FacePaintStudio
        from test_face_paint import fixture
        root=tk.Tk()
        try:
            r=Renderer()
            try:
                root.models=[None,SimpleNamespace(renderer=r,preview_light=('Flat','100%','Front'),preview_materials=None,background_mode='Default')];root.front_angle=lambda mesh:0
                im=Image.new('RGBA',(128,128),(80,100,120,177));buf=io.BytesIO();im.save(buf,format='DDS');raw=buf.getvalue();applied=[]
                resource=SimpleNamespace(label='Head texture',path='textures/head.dds',row=SimpleNamespace(source='FalloutNV.esm',id=123),slot=1,tag='ICON')
                def mesh(raw):
                    m,_=fixture();m.textures={'head':raw};return m
                with ThreadPoolExecutor(1) as pool:
                    d=FacePaintStudio(root,mesh(raw),resource,raw,range(4),'head',lambda _:self.fail('legacy callback'),pool,project_apply=lambda *a:applied.append(a));root.update();d.fit_uv();d.opacity.set(100);d.hardness.set(100)
                    def wait():
                        until=time.monotonic()+10
                        while d.winfo_exists() and (d.paint_jobs or d.job) and time.monotonic()<until:root.update();time.sleep(.015)
                        root.update()
                    def stroke():
                        l,t,right,b=d.uv_rectangle();e=SimpleNamespace(x=int((l+right)/2),y=int((t+b)/2));d.uv_press(e);d.uv_release();wait()
                    stroke()
                    with patch('ftt.characters.face_paint_ui.simpledialog.askstring',return_value='Scars'):d.layer_action('add')
                    d.set_color('#ee1234');stroke();d.apply();wait();self.assertEqual(len(applied),1)
                    expected=d.doc.image.tobytes();raw,entry=applied[-1]
                    with patch('ftt.characters.face_paint_ui.messagebox.askyesno',side_effect=AssertionError('no external file prompt')),patch('ftt.characters.face_paint_ui.messagebox.askyesnocancel',side_effect=AssertionError('already applied')):self.assertTrue(d.close())
                    d=FacePaintStudio(root,mesh(raw),resource,raw,range(4),'head',lambda _:None,pool,layer_archive=dec(entry['archive']),project_apply=lambda *a:applied.append(a));root.update();self.assertEqual(d.doc.image.tobytes(),expected);self.assertEqual(len(d.doc.layers),2);self.assertEqual(d.doc.revision,d.saved_revision);d.fit_uv();d.set_color('#000000');stroke()
                    with patch('ftt.characters.face_paint_ui.messagebox.askyesnocancel',return_value=True):self.assertFalse(d.close());wait()
                    self.assertFalse(d.winfo_exists());self.assertEqual(len(applied),2)
            finally:r.close()
        finally:root.destroy()
