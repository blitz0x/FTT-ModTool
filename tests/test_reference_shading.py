import io
import unittest
from copy import deepcopy
from concurrent.futures import Future
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from meshes import Mesh
from reference_scene import RENDER_MODES, BG
from test_location_workspace import IntegratedLocations
from test_reference_scene import ReferenceTests


def sample_mesh():
    buf=io.BytesIO();Image.new('RGB',(4,4),(220,35,20)).save(buf,format='DDS')
    return Mesh([(-100,-100,0),(100,-100,0),(0,100,0)],[(0,1,2)],uvs=[(0,0),(1,0),(.5,1)],parts=[(0,1,'textures/test.dds')],textures={'textures/test.dds':buf.getvalue()})

class ReferenceShading(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    dock=ReferenceTests.dock
    def test_default_modes_and_no_project_changes(self):
        a=self.a;d=self.dock();self.assertEqual(d.mode.get(),'Shaded');self.assertEqual(tuple(d.mode_picker['values']),RENDER_MODES);self.assertTrue(d.load((0,0)));before=deepcopy(a.world.__dict__);camera=d.camera.x
        for mode in ('Solid','Wireframe','Shaded'):
            d.mode.set(mode);d.mode_picker.event_generate('<<ComboboxSelected>>');a.update();self.assertEqual(d.render_mode,mode);self.assertEqual(d.camera.x,camera);self.assertEqual(d.canvas['bg'],BG);self.assertEqual(a.world.__dict__,before)
        self.assertFalse(self.errors)
    def test_load_mode_and_stale_results(self):
        d=self.dock();a=self.a;a.world.interiors[0]['objects'][0]['base']=0x101;d.load((0,0));job=Future();job.set_running_or_notify_cancel();jobs=[]
        def submit(*args,**kwargs):jobs.append(kwargs);return job
        d.loader=SimpleNamespace(submit=submit,shutdown=lambda **kw:None);d.load_library=SimpleNamespace(load=lambda *a,**kw:None);d.request_mesh(0x101);self.assertTrue(jobs[-1]['load_textures']);d.mode.set('Solid');d.change_mode();d.mode.set('Shaded');d.change_mode();job.set_result(sample_mesh());d.collect_mesh();self.assertNotIn(0x101,d.local_meshes)
        d.mode.set('Wireframe');d.change_mode();d.request_mesh(0x101);self.assertFalse(jobs[-1]['load_textures'])
    def test_texture_admission_bounded_and_deduplicated(self):
        d=self.dock();m=sample_mesh();d.admit_textures(m);w=d.texture_weight;self.assertGreater(w,0);m2=sample_mesh();d.admit_textures(m2);self.assertEqual(d.texture_weight,w);self.assertIs(m.textures['textures/test.dds'],m2.textures['textures/test.dds'])
        with patch('reference_scene.REFERENCE_TEXTURE_LIMIT',w):
            m3=sample_mesh();m3.textures={'textures/other.dds':next(iter(m3.textures.values()))};d.admit_textures(m3);self.assertFalse(m3.textures);self.assertTrue(d.texture_limited)
    def test_gl_texture_and_wire_switch(self):
        a=self.a;d=self.dock();a.use_gl.set(True);a.initialize_renderer();r=a.renderer
        if not r:self.skipTest(a.renderer_error)
        a.world.interiors[0]['objects'][0].update(base=0x101,angle=0,offset=0);d.load((0,0));d.cut.set(False);d.camera.pitch=90;d.camera.yaw=0;d.camera.x=d.camera.y=4000;d.camera.z=0;d.camera.extent=300
        m=sample_mesh();d.admit_textures(m);d.local_meshes[0x101]=m;original=dict(r.textures);d.draw();self.assertFalse(d.gl_failed);self.assertTrue(any(d.render_textures.values()));self.assertEqual(dict(r.textures),original);self.assertIn('Shaded',d.render_note.get())
        for mode,wire in [('Solid',False),('Wireframe',True)]:
            d.mode.set(mode);d.change_mode()
            with patch.object(r,'begin',wraps=r.begin) as begin,patch.object(r,'texture',wraps=r.texture) as texture:
                d.draw();self.assertEqual(begin.call_args.kwargs['wire'],wire);texture.assert_not_called()
        x,y,_=d.camera.project(4000,4000,0);d.pick(SimpleNamespace(x=int(x),y=int(y)));self.assertEqual(d.selected,0)
        a.locations.close_reference();self.assertFalse(d.render_textures);self.assertEqual(dict(r.textures),original);self.assertFalse(self.errors)
    def test_terrain_texture_worker(self):
        from reference_scene import terrain_textures
        m=sample_mesh();m.textures={};raw=next(iter(sample_mesh().textures.values()));loaded=terrain_textures(SimpleNamespace(read_asset=lambda p:raw),m);self.assertEqual(loaded.textures,{'textures/test.dds':raw});self.assertFalse(m.textures)
