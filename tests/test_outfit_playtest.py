import unittest
from test_outfit_fit import OutfitFitTests
from ftt.projects.project_characters import capture,key
from core import World,Master
from mo2 import Connection
from outfit_playtest import inspect_published,commands,profile_prefix
from pathlib import Path

class PlaytestTests(unittest.TestCase):
    def setUp(self):
        f=OutfitFitTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        self.identity=key(f.c);d=capture(f.c);self.assertFalse(d['error'],d['error']);self.w=World(size=1,project_characters={self.identity:d})
        root=f.f.root;mods=root/'mods';mods.mkdir();profile=root/'Profile';profile.mkdir();exe=root/'ModOrganizer.exe';exe.touch();(profile/'modlist.txt').touch();(profile/'plugins.txt').write_text('FalloutNV.esm\n');(profile/'loadorder.txt').write_text('FalloutNV.esm\n');self.conn=Connection(str(exe),str(mods),str(profile));_,self.folder,self.plugin=self.conn.publish(self.w,Master(f.path));self.conn.activate(self.w)
    def test_actual_combined_id_and_mesh(self):
        r=inspect_published(self.w,self.conn,self.identity);self.assertTrue(r['enabled']);self.assertEqual(r['prefix'],'01');name,local,p=r['outfits'][0];self.assertEqual(name,'Leather Armor');self.assertGreaterEqual(local,0xf00000);self.assertIn(f'equipitem 01{local:06X}',commands(local,r['prefix']));self.assertTrue((self.folder/p).is_file())
    def test_missing_mesh(self):
        r=inspect_published(self.w,self.conn,self.identity);(self.folder/r['outfits'][0][2]).unlink();with_error='missing or stale'
        with self.assertRaisesRegex(ValueError,with_error):inspect_published(self.w,self.conn,self.identity)
    def test_stale_draft(self):
        self.f.c.shape_values={'Waist':90};self.w.project_characters[self.identity]=capture(self.f.c)
        with self.assertRaisesRegex(ValueError,'missing or stale'):inspect_published(self.w,self.conn,self.identity)
    def test_no_guess(self):
        (Path(self.conn.profile)/'loadorder.txt').unlink();self.assertIsNone(profile_prefix(self.conn.profile,self.plugin))
        with self.assertRaises(ValueError):commands(0xf00001,'')
    def test_unfitted_draft(self):
        self.f.c.shape_values={'Cheek width':60};self.f.c.individual_body=False;self.w.project_characters[self.identity]=capture(self.f.c)
        with self.assertRaisesRegex(ValueError,'No fitted inventory outfits'):inspect_published(self.w,self.conn,self.identity)
