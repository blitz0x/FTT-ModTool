import unittest
from unittest.mock import patch
from core import group,record,z,World
from records import Index
from asset_workshop import Variant,paintable_record
from ftt.records.record_ui import browse_records
import test_asset_workshop
from asset_materials import blank,paint_result
from ftt.materials.texture_import import encode_dds
from PIL import Image
from ftt.materials.pbr_materials import stem
from world_asset_edit import resolve_texture_source

class AssetAccessTests(unittest.TestCase):
    def setUp(self):
        self.f=test_asset_workshop.WorkshopTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        path=self.f.f.m.path
        path.write_bytes(path.read_bytes()+b''.join(group(0,t,record(t,i,[('EDID',z(t+'Test')),('MODL',z('rock.nif'))]+extra)) for t,i,extra in [('AMMO',0x710,[]),('WEAP',0x711,[('MOD2',z('alternate.nif'))]),('ARMO',0x712,[]),('STAT',0x713,[('MODS',b'\x01\x00\x00\x00')]),('LIGH',0x714,[]),('MISC',0x715,[]) ]))
        self.idx=Index([path]);self.rows=[self.idx.by_key['falloutnv.esm',i] for i in range(0x710,0x716)]
    def test_access_and_copy_guard(self):
        for row in self.rows:
            with self.subTest(typ=row.typ):
                self.assertTrue(paintable_record(self.idx,row));self.assertIn(row,browse_records(self.idx,scope='Paintable assets'))
                v=Variant(self.idx,row,self.f.lib,allow_shared=True);self.assertTrue(v.preview().parts)
                if row.typ!='MISC':
                    self.assertFalse(v.copy_allowed)
                    with self.assertRaises(ValueError):v.replace((3,0),b'bad')
                    with self.assertRaises(ValueError):Variant(self.idx,row,self.f.lib)
                else:self.assertTrue(v.copy_allowed)
                self.assertEqual(resolve_texture_source(self.idx,self.f.lib,{'diffuse':'textures/rock.dds','asset_source':list(row.key)}),row)
    def test_ammo_button_and_project_save(self):
        from app import App
        from ftt.records.record_ui import RecordStudio
        from asset_workshop_ui import AssetWorkshop
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.f.f.m;a.world=World(size=1);a.sync();s=RecordStudio(a,autoload=False);s.index=self.idx;s.query.set('AMMOTest');s.filter();s.table.selection_set('0');s.inspect();a.update()
        self.assertEqual(s.selected,self.rows[0]);self.assertFalse(s.retexture_btn.instate(['disabled']))
        w=s.asset_workshop();self.assertIsInstance(w,AssetWorkshop);self.assertFalse(w.can_copy);self.assertEqual(w.mode.get(),'Project textures')
        path=w.selected_target();raw=encode_dds(Image.new('RGBA',(8,8),'green'));w.commit_project(path,paint_result(blank(path),'Base Color',raw),w.project_source)
        self.assertEqual(w.current_texture(w.selected()),raw);self.assertEqual(a.world.pbr_materials[stem(path)]['asset_source'],list(self.rows[0].key))
        saved=self.f.root/'ammo.ftt';a.world.save(saved);self.assertEqual(World.load(saved).pbr_materials,a.world.pbr_materials)
        w.destroy();s.close()
