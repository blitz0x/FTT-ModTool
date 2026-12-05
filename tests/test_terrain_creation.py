import os, unittest
from unittest.mock import patch
from types import SimpleNamespace
from core import Entry, World, export, walk, U
from location_creation import ground_materials
import test_core

class TerrainCreation(unittest.TestCase):
    def test_resolved_materials_preferred(self):
        master=SimpleNamespace(entries={1:Entry(1,'LTEX','Old',''),2:Entry(2,'LTEX','Dirt',''),3:Entry(3,'STAT','Rock','')},terrain_texture=1,landscape_paths={2:'textures/landscape/dirt.dds'})
        entries,preferred=ground_materials(master)
        self.assertEqual([e.id for e in entries],[2]);self.assertEqual(preferred.id,2)
        self.assertEqual(ground_materials(None),([],None))
    def test_create_select_persist_export(self):
        from app import App
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.update();errors=[];a.report_callback_exception=lambda *e:errors.append(e)
        a.new_named_project('Terrain',str(f.root))
        d=a.locations.new_location('Exterior',guided=True);a.update();self.assertFalse(d.ground_choice.get());d.submit();self.assertTrue(d.winfo_exists());self.assertIn('Select a base',d.error_text.get());d.destroy()
        f.m.entries[0x110]=Entry(0x110,'LTEX','AlternateDirt','Alternate Dirt');a.game_master=f.m;a.sync()
        d=a.locations.new_location('Interior',guided=True);a.update();self.assertFalse(d.ground_frame.winfo_ismapped());d.kind.set('Exterior');d.change_kind();a.update();self.assertTrue(d.ground_frame.winfo_ismapped());self.assertEqual(d.ground_entries[d.ground_choice.get()],0x100)
        d.ground_choice.set(next(k for k,v in d.ground_entries.items() if v==0x110));d.name.set('Outside');d.size.set('1');d.relief.set('0');d.submit();a.update();self.assertEqual(a.world.texture,0x110);self.assertTrue(a.land_textured.get());self.assertTrue(a.save());self.assertEqual(World.load(a.project).texture,0x110)
        p=f.root/'Terrain.esp';export(a.world,f.m,p);lands=[r for r in walk(p.read_bytes()) if r.typ=='LAND'];self.assertEqual(len(lands),1);self.assertEqual(U('<I',lands[0].fields()['BTXT'][:4])[0],0x110);self.assertFalse(errors,errors)
