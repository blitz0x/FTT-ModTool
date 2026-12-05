import unittest, zipfile
from threading import Event
from copy import deepcopy
from core import World, Master, export_archive, walk
from ftt.characters.character_preview import load_pieces, outfits, combine
from meshes import parse_nif
from ftt.projects.project_characters import dec
from ftt.characters.shared_bodies import capture,fit_outfits,retain_outfits,validate
import test_outfit_fit

class GlobalFitTests(unittest.TestCase):
    def setUp(self):
        self.f=test_outfit_fit.OutfitFitTests();self.f.setUp();self.addCleanup(self.f.doCleanups);self.c=self.f.c;self.root=self.f.f.root
        self.c.shape_values={'Waist':-180,'Hips':190};self.d=capture(self.c,load_pieces(self.c)[0])
    def test_fit_and_preview(self):
        d=fit_outfits(self.c,self.d);self.assertEqual(list(d['outfit_assets']),['meshes/outfit.nif']);self.assertEqual(d['outfit_report']['scanned'],1);self.assertEqual(d['outfit_report']['skipped'],{})
        raw=dec(d['outfit_assets']['meshes/outfit.nif']);mesh=parse_nif(raw);before=parse_nif(self.f.original);self.assertNotEqual(mesh.vertices,before.vertices);self.assertEqual(mesh.faces,before.faces);self.assertEqual(mesh.uvs,before.uvs);self.assertIn(b'unchanged-skin-data',raw)
        o=next(o for o in outfits(self.c) if o.flags&4);preview=combine(self.c,load_pieces(self.c,o)[0],True)[0]
        for a,b in zip(mesh.vertices,preview.vertices):
            for x,y in zip(a,b):self.assertAlmostEqual(x,y,places=4)
        self.assertEqual((self.root/'meshes/outfit.nif').read_bytes(),self.f.original)
        w=World(size=1,shared_bodies={'female':d});p=self.root/'global.zip';r=export_archive(w,Master(self.f.path),p);self.assertEqual(r['shared_outfit_assets'],1)
        with zipfile.ZipFile(p) as a:
            self.assertEqual(a.read('meshes/outfit.nif'),raw);self.assertNotIn('meshes/male.nif',a.namelist());self.assertNotIn('meshes/helmet.nif',a.namelist());self.assertFalse(any(x.typ in ('ARMO','NPC_','RACE') for x in walk(a.read(r['plugin']))))
    def test_missing_and_canceled(self):
        (self.root/'meshes/outfit.nif').unlink();d=fit_outfits(self.c,self.d);self.assertIn('Asset not found',d['outfit_report']['skipped']['meshes/outfit.nif']);self.assertEqual(d['outfit_assets'],{})
        cancel=Event();cancel.set()
        with self.assertRaises(InterruptedError):fit_outfits(self.c,self.d,cancel)
        self.assertNotIn('outfit_assets',self.d)
    def test_ambiguous_sex_path(self):
        from unittest.mock import patch
        read=self.c.index.read
        class Armor:
            def fields(self):return {'BMDT':b'\x04\0\0\0','MODL':b'outfit.nif\0','MOD3':b'outfit.nif\0'}
        with patch.object(self.c.index,'read',side_effect=lambda r:Armor() if r.typ=='ARMO' and r.object_id==0x205 else read(r)):
            d=fit_outfits(self.c,self.d)
        self.assertEqual(d['outfit_assets'],{});self.assertIn('Shared between sexes',d['outfit_report']['skipped']['meshes/outfit.nif'])
    def test_stale_fits_and_publishing_cleanup(self):
        from mo2 import Connection
        d=fit_outfits(self.c,self.d);self.assertEqual(retain_outfits(deepcopy(self.d),d)['outfit_assets'],d['outfit_assets']);w=World(size=1,shared_bodies={'female':d});p=self.root/'project.json';w.save(p);w=World.load(p);validate(w);self.assertEqual(w.shared_bodies['female'],d)
        mods=self.root/'mods';mods.mkdir();profile=self.root/'profile';profile.mkdir();exe=self.root/'ModOrganizer.exe';exe.touch();(profile/'modlist.txt').touch();(profile/'plugins.txt').write_text('FalloutNV.esm\n');c=Connection(str(exe),str(mods),str(profile));m=Master(self.f.path);r,folder,_=c.publish(w,m);self.assertEqual(r['published_resources'],2);self.assertEqual((folder/'meshes/outfit.nif').read_bytes(),dec(d['outfit_assets']['meshes/outfit.nif']))
        self.c.shape_values={'Waist':35};new=retain_outfits(capture(self.c,load_pieces(self.c)[0]),d);self.assertNotIn('outfit_assets',new);w.shared_bodies['female']=new;r,_,_=c.publish(w,m);self.assertEqual(r['removed_resources'],1);self.assertFalse((folder/'meshes/outfit.nif').exists());self.assertTrue((folder/'meshes/body.nif').exists())
    def test_ui_batch(self):
        from app import App
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        from types import SimpleNamespace
        from unittest.mock import patch
        import time
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        try:
            a.world=World(size=1);a.game_master=Master(self.f.path);win=CharacterWorkshop(SimpleNamespace(app=a,index=self.c.index,root=self.root),self.c.row,parent=a,shared_body='female')
            deadline=time.monotonic()+8
            while win.model_future and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(win.model_future);self.assertTrue(win.outfit_box.winfo_manager());win.shape_window.vars['Waist'].set(-175);win.shape_window.apply();d=win.fit_shared_dialog()
            while 'female' not in a.world.shared_bodies and time.monotonic()<deadline:a.update();time.sleep(.03)
            self.assertIn('meshes/outfit.nif',a.world.shared_bodies['female']['outfit_assets']);d.destroy();win.destroy()
        finally:a.destroy()
