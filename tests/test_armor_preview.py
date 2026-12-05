import io, struct, time, unittest
from pathlib import Path
from types import SimpleNamespace
from PIL import Image
from core import record,group,node_count,z,P
from ftt.characters.character_preview import preview_outfits, outfits, load_pieces, combine
from meshes import parse_nif, IDENTITY
from test_gpu import textured_nif
from test_character_preview import CharacterPreviewTests


def alpha_nif(flags,threshold):
    # Same stream-34 shape as the standard fixture, with an explicit alpha property.
    from meshes import Reader
    raw=textured_nif();r=Reader(raw);r.skip(raw.index(b'\n')+1);ver,endian,user,num,bs=r.get('IBIII');prefix=raw[:r.p-8];r.skip(3)
    types=[r.string() for _ in range(r.get('H'))];ids=[r.get('H') for _ in range(num)];sizes=[r.get('I') for _ in range(num)];assert r.get('III')==(0,0,0)
    blocks=[r.take(n) for n in sizes];roots=r.take(len(raw)-r.p)
    blocks[0]=P('<iiiI3f9ffI',-1,0,-1,14,0,0,0,*IDENTITY,1,2)+P('<iiii',2,4,-1,1)+P('<i',-1)
    types.append(b'NiAlphaProperty');ids.append(4);blocks.append(P('<iiiHB',-1,0,-1,flags,threshold))
    return raw[:raw.index(b'\n')+1]+P('<IBIII',ver,endian,user,5,bs)+b'\0\0\0'+P('<H',5)+b''.join(P('<I',len(t))+t for t in types)+P('<5H5I',*ids,*map(len,blocks))+P('<III',0,0,0)+b''.join(blocks)+roots

class AlphaTests(unittest.TestCase):
    def test_parse_alpha_policy(self):
        self.assertEqual(parse_nif(textured_nif()).alpha_modes,{})
        self.assertEqual(parse_nif(textured_nif(),True).alpha_modes,{0:None})
        self.assertEqual(parse_nif(alpha_nif(0x200|(4<<10),128),True).alpha_modes,{0:(0x204,128/255)})
        self.assertEqual(parse_nif(alpha_nif(1,0),True).alpha_modes,{0:(0x204,.1)})
    def test_opaque_and_cutout_pixels(self):
        from native_gl import Renderer
        from viewport import Camera
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close);cam=Camera(width=160,height=120,extent=200,exaggeration=1,pitch=85,yaw=0)
        f=io.BytesIO();Image.new('RGBA',(8,8),(255,0,0,0)).save(f,format='DDS');raw=f.getvalue()
        for mode,expected in [(textured_nif(),True),(alpha_nif(0x200|(4<<10),128),False)]:
            m=parse_nif(mode,True);m.textures['textures/rock.dds']=raw;r.begin(cam);r.draw(m);p=r.pixel(80,60,120);self.assertEqual((p&255)>100,expected)
    def test_combined_mesh_retains_alpha_policy(self):
        from ftt.characters.character_preview import Piece
        m=parse_nif(alpha_nif(0x200|(4<<10),64),True);opaque=parse_nif(textured_nif(),True)
        c=SimpleNamespace(shape_values={});merged,_,_=combine(c,[Piece('Head',opaque),Piece('Upper body',m)])
        self.assertEqual(merged.alpha_modes,{0:None,1:(0x204,64/255)})

class OutfitTests(unittest.TestCase):
    def setUp(self):
        f=CharacterPreviewTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.c=f.c
        def armor(id,name,path,flags=4):return record('ARMO',id,[('EDID',z('Armor'+str(id))),('FULL',z(name)),('BMDT',P('<I',flags)+bytes(4)),('MODL',z('male.nif')),('MOD3',z(path))])
        data=group(0,'ARMO',armor(0x100,'Combat Armor','combat.nif')+armor(0x101,'Metal Armor','metal.nif')+armor(0x102,'Helmet','helmet.nif',1)+armor(0x103,'Special outfit','special.nif'))
        p=f.root/'Extra.esm';p.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(data),0x1000))],1)+data);f.idx.add(p)
        for n in ('combat','metal','special'):(f.root/'meshes'/f'{n}.nif').write_bytes(textured_nif())
    def test_common_and_searchable_outfits(self):
        self.assertEqual([o.label for o in outfits(self.c)],['Wasteland clothing'])
        common=preview_outfits(self.c,True);self.assertIn('Combat Armor',[o.label for o in common]);self.assertIn('Metal Armor',[o.label for o in common]);self.assertNotIn('Special outfit',[o.label for o in common]);all_items=preview_outfits(self.c);self.assertNotIn('Helmet',[o.label for o in all_items]);o=next(o for o in all_items if o.label=='Special outfit');self.assertEqual(o.path,'meshes/special.nif');pieces,_=load_pieces(self.c,o);self.assertIn('Inventory outfit: Special outfit',[p.label for p in pieces]);self.assertNotIn('Upper body',[p.label for p in pieces])
    def test_picker_switches_both_models_without_editing_inventory(self):
        from unittest.mock import patch
        from app import App
        from ftt.records.record_ui import RecordStudio
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        f=self.f
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            a.game_master=SimpleNamespace(path=f.master);studio=RecordStudio(a,autoload=False);studio.index=f.idx;studio.root=f.root;win=CharacterWorkshop(studio,f.row)
            def wait():
                end=time.monotonic()+5
                while win.model_future and time.monotonic()<end:a.update();time.sleep(.02)
                self.assertIsNone(win.model_future)
            wait();self.assertIn('Try on: Combat Armor',win.outfit_values);self.assertTrue(win.browse_outfit_btn.winfo_ismapped());d=win.browse_outfits();a.update();self.assertTrue(d.winfo_exists());d.destroy();o=next(o for o in preview_outfits(win.character) if o.label=='Special outfit');original=f.idx.read(f.row).data();win.choose_preview_outfit(o);wait();self.assertEqual(win.outfit.get(),'Try on: Special outfit');self.assertEqual(win.models[0].mesh.faces,win.models[1].mesh.faces);self.assertEqual(f.idx.read(f.row).data(),original);self.assertFalse(win.character.replacements);win.destroy();studio.close()
        finally:a.destroy()
