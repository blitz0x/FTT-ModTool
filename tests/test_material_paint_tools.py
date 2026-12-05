import unittest,time
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
import numpy as np
from PIL import Image
from ftt.characters.face_paint import Projection, UVProjection, replay_stroke
from ftt.materials.material_paint_tools import FaceGroups, Selection, Pattern, MaskedProjection, hit_face, fill, read_pattern
from ftt.materials.material_layers import doc_from_mask
from test_face_paint import fixture

class MaterialPaintToolsTests(unittest.TestCase):
    def test_face_island_and_occlusion(self):
        m,c=fixture(True);g=FaceGroups(m,range(4));p=Projection(m,c,range(4))
        self.assertIsNone(hit_face(p,160,160));self.assertIn(hit_face(p,100,100),(0,1));self.assertEqual(g.island(0),{0,1});self.assertEqual(g.island(2),{2,3});self.assertEqual(g.island(4),set())
        a=np.asarray(g.selection({0,1}).mask((256,256)));self.assertTrue(a[:,:115].any());self.assertFalse(a[:,116:].any());self.assertEqual(a[128,64],255)
        self.assertEqual(g.selection({0}).mask((256,256)).getpixel((64,25)),0)
    def test_wrapped_uv(self):
        t=[[(.75,.25),(1.25,.25),(1.25,.75)]]
        a=Selection(t,True).mask((128,128));self.assertTrue(a.crop((0,0,32,128)).getbbox());self.assertTrue(a.crop((96,0,128,128)).getbbox());self.assertFalse(a.crop((32,0,96,128)).getbbox())
        self.assertFalse(Selection(t,False).mask((128,128)).crop((0,0,32,128)).getbbox())
    def test_fill_erase_and_undo(self):
        m,c=fixture();g=FaceGroups(m,range(4));d=doc_from_mask(Image.new('L',(256,256)));s=g.selection({0,1});self.assertTrue(fill(d,s,None,(255,255,255),.5));first=d.image.copy();self.assertEqual(first.getpixel((64,128))[0],128);self.assertEqual(first.getpixel((200,128))[0],0);self.assertTrue(d.undo());self.assertFalse(d.image.getchannel('R').getbbox());self.assertTrue(d.redo());self.assertEqual(d.image.tobytes(),first.tobytes());self.assertTrue(fill(d,s,None,(0,0,0),1));self.assertFalse(d.image.getchannel('R').getbbox())
    def test_stencil_and_resolution(self):
        p=Pattern(np.ones((8,8)),2,0,False,(.5,.5));size=(256,256);d=doc_from_mask(Image.new('L',size));s=Selection([[(0,0),(1,0),(1,1)],[(0,0),(1,1),(0,1)]]);fill(d,s,p,(255,255,255),1);self.assertEqual(d.image.getchannel('R').getbbox(),(64,64,192,192))
        m,c=fixture();g=FaceGroups(m,range(4));sel=g.selection({0,1});pattern=Pattern(np.array([[0.,1.],[1.,0.]]),4,45);proj=MaskedProjection(UVProjection((0,0,256,256)),sel,pattern);points=[(80,120),(160,120)];settings=(45,.8,(255,255,255),1)
        a=doc_from_mask(Image.new('L',(512,512)));b=doc_from_mask(Image.new('L',(512,512)));replay_stroke(a,proj,points,settings,None);replay_stroke(b,proj.worker_copy(),points,settings,None);self.assertEqual(a.image.tobytes(),b.image.tobytes());arr=np.asarray(a.image)[:,:,0];self.assertFalse(arr[:,231:].any());self.assertGreater(len(np.unique(arr)),10)
    def test_editor_select_fill_switch_apply(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from pbr_library import Library
        from test_material_brush import material
        from test_asset_materials import PATH,color
        from ftt.materials.pbr_materials import stem
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);f.src.write_bytes(color((200,30,20,255)))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            lib=Library(Path(a.preferences_path).parent/'MaterialLibrary');lib.save('Example',material());a.game_master=f.f.m;a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();p=w.open_material_brush();a.update();p.view.camera.pitch=85;p.invalidate_projection();a.update();p.set_select_tool('Select Face');event=SimpleNamespace(x=p.canvas.winfo_width()//2,y=p.canvas.winfo_height()//2,state=0);p.press(event);p.release();a.update();self.assertEqual(len(p.selected_faces),1);self.assertFalse(p.doc.image.getchannel('R').getbbox());p.fill_selected();a.update();self.assertTrue(p.doc.image.getchannel('R').getbbox());self.assertFalse(a.world.pbr_materials);p.undo();a.update();self.assertFalse(p.doc.image.getchannel('R').getbbox());p.redo();a.update();self.assertTrue(p.doc.image.getchannel('R').getbbox());p.apply();deadline=time.monotonic()+15
            while p.job and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIn(stem(PATH),a.world.pbr_materials);self.assertTrue(a.world.pbr_materials[stem(PATH)]['paint_layers']['layers']);p.clear_selection();self.assertFalse(p.selected_faces);p.open_pattern();a.update();self.assertTrue(p.pattern_window.winfo_exists());p.pattern_window.destroy();p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()
