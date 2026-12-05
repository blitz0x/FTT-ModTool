import unittest,struct
import test_outfit_fit as fixtures
from core import World,Master,walk,fields,P
from narrative import state,allocate
from ftt.projects.project_npc_characters import key,configure,row_for
from ftt.projects.project_characters import capture,dec
from ftt.characters.character_workshop import Character
from meshes import MeshLibrary,parse_nif
from mo2 import Connection
from outfit_playtest import inspect_published,commands
from ftt.characters.shared_bodies import capture as capture_shared,fit_outfits
from ftt.characters.character_preview import load_pieces

class CloneOutfitTests(unittest.TestCase):
    def setUp(self):
        f=fixtures.OutfitFitTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        self.m=Master(f.path);self.w=World(size=1);s=state(self.w);self.w.narrative=s
        self.local=allocate(s);self.identity=key(self.local)
        s['npcs'][self.local]=dict(base=0x202,clone=True,origin='template',name='Sunny Frowns',edid='SunnyFrowns',placement=dict(world=0,cell=-1,x=100,y=100,z=0,angle=0))
        self.c=configure(Character(f.idx,row_for(f.idx,self.w,self.identity),MeshLibrary(f.f.root)),self.w,self.m,self.identity)
        # Three independent configurations of the exact same template and clothing.
        f.c.shape_values={'Waist':-160,'Hips':180};self.w.shared_bodies['female']=fit_outfits(f.c,capture_shared(f.c,load_pieces(f.c)[0]))
        f.c.shape_values={'Waist':-95,'Hips':95};self.w.project_characters['falloutnv.esm:000202']=capture(f.c)
        self.c.shape_values={'Waist':-55,'Hips':35};self.w.project_characters[self.identity]=capture(self.c)
        for d in self.w.project_characters.values():self.assertFalse(d['error'],d['error'])
        root=f.f.root;mods=root/'mods';mods.mkdir();profile=root/'Profile';profile.mkdir();exe=root/'ModOrganizer.exe';exe.touch();(profile/'modlist.txt').touch();(profile/'plugins.txt').write_text('FalloutNV.esm\n');(profile/'loadorder.txt').write_text('FalloutNV.esm\n')
        self.conn=Connection(str(exe),str(mods),str(profile));_,self.folder,self.plugin=self.conn.publish(self.w,self.m);self.conn.activate(self.w)
    def test_three_distinct_meshes_and_reference(self):
        clone=inspect_published(self.w,self.conn,self.identity);source=inspect_published(self.w,self.conn,'falloutnv.esm:000202')
        self.assertEqual(clone['name'],'Sunny Frowns');self.assertEqual(clone['reference_local'],int(self.local)+1);self.assertEqual(len(clone['body_paths']),1)
        name,local,path=clone['outfits'][0];self.assertNotEqual(local,source['outfits'][0][1]);self.assertNotEqual(path,source['outfits'][0][2]);self.assertNotEqual(path,'meshes/outfit.nif')
        blobs=[(self.folder/p).read_bytes() for p in (path,source['outfits'][0][2],'meshes/outfit.nif')];self.assertEqual(len(set(blobs)),3);self.assertEqual(len({tuple(parse_nif(b).vertices) for b in blobs}),3)
        self.assertTrue(commands(local,clone['prefix'],clone['reference_local']).startswith(f"prid 01{int(self.local)+1:06X}\n"))
    def test_stale_private_mesh(self):
        r=inspect_published(self.w,self.conn,self.identity);(self.folder/r['body_paths'][0]).write_bytes(b'stale')
        with self.assertRaisesRegex(ValueError,'private mesh is missing or stale'):inspect_published(self.w,self.conn,self.identity)
    def test_stale_fitted_mesh(self):
        r=inspect_published(self.w,self.conn,self.identity);(self.folder/r['outfits'][0][2]).write_bytes(b'stale')
        with self.assertRaisesRegex(ValueError,'fitted mesh is missing or stale'):inspect_published(self.w,self.conn,self.identity)
