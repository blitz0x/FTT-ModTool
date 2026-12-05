"""NPC-private body paint must reach outfit skin, not garment diffuse slots."""
import unittest
from dataclasses import replace
from PIL import Image
from ftt.characters.character_preview import Piece, combine, load_pieces, outfits, outfit_skin_resource
from meshes import Mesh
import test_character_preview
from ftt.materials.texture_import import encode_dds

class OutfitSkinTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_character_preview.CharacterPreviewTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.c=self.fixture.c;self.r=next(r for r in self.c.resources if r.label.startswith('Body skin texture'))
        self.original=encode_dds(Image.new('RGBA',(8,8),(100,70,40,255)))
        self.edited=self.fixture.raw
        self.garment=encode_dds(Image.new('RGBA',(8,8),(0,150,0,255)))
    def test_exact_and_standard_skin_paths_with_garment_untouched(self):
        for path in (self.r.path,'textures/characters/female/upperbodyfemale.dds'):
            with self.subTest(path=path):
                cloth='textures/armor/upperbodyfemale.dds'
                mesh=Mesh([(0,0,0),(1,0,0),(0,1,0),(0,0,1),(1,0,1),(0,1,1)],[(0,1,2),(3,4,5)],[(0,0),(1,0),(0,1)]*2,[(0,1,path),(1,1,cloth)])
                mesh.textures={path:self.original,cloth:self.garment}
                pieces=[Piece('Inventory outfit: Test',mesh)]
                self.c.replace_private(self.r,self.edited)
                before=combine(self.c,pieces,False)[0];after=combine(self.c,pieces,True)[0]
                self.assertEqual(before.textures[before.parts[0][2]],self.original)
                self.assertEqual(after.textures[after.parts[0][2]],self.edited)
                self.assertEqual(after.textures[after.parts[1][2]],self.garment)
                self.assertEqual(before.faces,after.faces);self.assertEqual(before.uvs,after.uvs)
                self.assertIn(self.r,after.mapped_texture_resources)
                self.assertEqual(after.material_skin_ranges,{0})
                self.c.private_replacements.clear()
                self.assertEqual(combine(self.c,pieces,True)[0].parts,before.parts)
    def test_real_loaded_outfit_diffuse_path(self):
        # Fixture NIF has a single texture set. Change its embedded string to
        # an equal-length race diffuse path without touching any geometry.
        p=self.fixture.root/'meshes/outfit.nif'
        raw=p.read_bytes();p.write_bytes(raw.replace(b'textures\\rock.dds',b'textures\\body.dds'))
        pieces,_=load_pieces(self.c,outfits(self.c)[0]);self.assertNotIn('Upper body',[p.label for p in pieces])
        self.c.replace_private(self.r,self.edited)
        before=combine(self.c,pieces,False)[0];after=combine(self.c,pieces,True)[0]
        self.assertNotIn(self.edited,before.textures.values());self.assertIn(self.edited,after.textures.values());self.assertIn(self.r,after.mapped_texture_resources)
    def test_conflicting_slots_are_not_guessed(self):
        r2=replace(self.r,label='Upper body texture (shared race)',path='textures/another.dds',slot=999)
        self.c.resources.append(r2);self.c.private_replacements={self.r:self.edited,r2:self.original}
        self.assertIsNone(outfit_skin_resource(self.c,'textures/characters/female/upperbodyfemale.dds'))
        self.assertIsNone(outfit_skin_resource(self.c,'textures/armor/upperbodyfemale.dds'))
        self.assertIsNone(outfit_skin_resource(self.c,'textures/characters/male/upperbodymale.dds'))
