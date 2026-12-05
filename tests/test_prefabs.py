from world_capacity import MAX_EXTERIOR_OBJECTS
import unittest, math
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from core import World, Entry, export, walk
from ftt.construction.prefabs import capture, instantiate, new_entry, save_library, load_library, import_prefab, export_prefab
from app import App
import test_core

class PrefabTests(unittest.TestCase):
    def setUp(self):
        self.w=World(size=1,relief=700)
        self.w.objects=[dict(slot=0,base=0x101,x=1024,y=1024,offset=100,angle=35,angle_x=12,scale=1),dict(slot=1,base=0x10000102,x=1536,y=1024,offset=200,angle=15,scale=.5)]
        self.m=SimpleNamespace(entries={0x101:Entry(0x101,'STAT','Wall',''),0x10000102:Entry(0x10000102,'STAT','DLCWall','','','DeadMoney.esm')})
        self.p=capture(self.w,self.w.objects,self.m,' Camp ')
    def test_rigid_placement(self):
        o=instantiate(self.w,self.p,self.m,2048,2048,90,2,40)
        self.assertEqual([a['slot'] for a in o],[2,3]);self.assertEqual([a['base'] for a in o],[0x101,0x10000102]);self.assertAlmostEqual(o[0]['x'],2048);self.assertAlmostEqual(o[0]['y'],2560);self.assertAlmostEqual(o[1]['y'],1536)
        self.assertEqual(o[0]['angle'],125);self.assertEqual(o[0]['angle_x'],12);self.assertEqual(o[1]['scale'],1)
        for a,b in zip(o,self.p['objects']):self.assertAlmostEqual(self.w.height(a['x'],a['y'])+a['offset'],self.w.height(2048,2048)+40+b['z']*2)
        self.assertEqual(len(self.w.objects),2)
    def test_reject_invalid_and_missing_assets(self):
        for args in [(20,20,0,1),(2048,2048,0,11),(2048,2048,0,float('nan'))]:
            with self.assertRaises(ValueError):instantiate(self.w,self.p,self.m,*args)
        self.m.entries.pop(0x10000102)
        with self.assertRaisesRegex(ValueError,'DeadMoney'):instantiate(self.w,self.p,self.m,2048,2048)
        self.assertEqual(len(self.w.objects),2)
    def test_capacity(self):
        self.w.objects=[dict(slot=i) for i in range(MAX_EXTERIOR_OBJECTS-1)]
        with self.assertRaisesRegex(ValueError,'slots'):instantiate(self.w,self.p,self.m,2048,2048)
    def test_library_and_sharing(self):
        with TemporaryDirectory() as t:
            path=Path(t)/'prefabs.json';p=new_entry(self.p);save_library(path,[p]);self.assertEqual(load_library(path),[p]);out=Path(t)/'camp.nvfprefab';export_prefab(out,p);q=import_prefab(out);self.assertNotEqual(q['id'],p['id']);self.assertEqual(q['objects'],p['objects']);self.assertEqual(q['name'],'Camp')
            with self.assertRaises(ValueError):save_library(path,[p,p])
            self.assertEqual(load_library(path),[p])
    def test_gui_place_preview_undo_and_persistence(self):
        f=test_core.Tests();f.setUp();a=App(f.root/'settings.json')
        try:
            f.m.entries[0x101]=Entry(0x101,'STAT','Wall','');a.game_master=f.m;a.world=World(size=1,relief=0);a.world.objects=[dict(o,base=0x101) for o in self.w.objects];a.select_workflow('World Builder');a.mode.set('Map');a.sync();a.update();a.select_many([0,1]);a.refresh_objects()
            with patch('ftt.construction.prefab_ui.simpledialog.askstring',return_value='Camp'):a.prefab_capture()
            self.assertEqual(len(a.prefabs),1);a.prefab_place_mode();self.assertEqual(a.tool.get(),'Prefab');a.prefab_preview((2048,2048));self.assertTrue(a.canvas.find_withtag('prefab_preview'))
            x0,y0,s=a.mapbox;a.click(SimpleNamespace(x=x0+s/2,y=y0+s/2,state=0));self.assertEqual(len(a.world.objects),4);self.assertEqual(a.selected_indices(),[2,3]);self.assertEqual(len(a.undo),1)
            a.undo_action();self.assertEqual(len(a.world.objects),2);a.redo_action();self.assertEqual(len(a.world.objects),4);a.prefab_cancel();self.assertEqual(a.tool.get(),'Select');self.assertFalse(a.canvas.find_withtag('prefab_preview'));a.autosave()
            path=f.root/'Prefab.esm';export(a.world,f.m,path);self.assertTrue(path.exists())
        finally:a.destroy()
        b=App(f.root/'settings.json')
        try:self.assertEqual(len(b.prefabs),1);self.assertEqual(len(b.world.objects),4)
        finally:b.destroy();f.tearDown()
