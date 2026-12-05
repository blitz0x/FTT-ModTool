import unittest,zipfile
from copy import deepcopy
from unittest.mock import patch
from core import World,walk,U,fid,export_archive
from original_scenery import allowed_base
from test_original_scenery import place
from world_records import attach
from world_asset_edit import isolated_copy,placement,original_placement_key,open_asset
from multiworld import add,switch
import test_asset_workshop

class OriginalVariantParity(unittest.TestCase):
    def setUp(self):
        f=test_asset_workshop.WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.m=f.f.m
    def make(self,w,cid=0x103):
        k=place(w,self.m,cid);key=(-1,cid,int(k));before=deepcopy(placement(w,key));new,b=isolated_copy(w,self.m,self.f.idx,self.f.root,0x101,key,before)
        self.assertEqual(placement(w,key),before);self.assertEqual(placement(new,key),dict(before,base=b));return new,b,key
    def test_original_variant_export_both_locations(self):
        w=World(size=1);w,b,key=self.make(w);k=place(w,self.m,0x106,base=b);w=add(w,'Other','Other',1);w=switch(w,0);w.validate();self.assertTrue(allowed_base(attach(w,self.m),b));self.assertFalse(allowed_base(self.m,b))
        saved=self.f.root/'save.ftt';w.save(saved);w=World.load(saved);out=self.f.root/'Mod.zip';report=export_archive(w,self.m,out)
        with zipfile.ZipFile(out) as z:
            records=list(walk(z.read(report['plugin'])));by={r.id:r for r in records};self.assertEqual(by[b].typ,'STAT');self.assertEqual(U('<I',by[0x01000000|key[2]].fields()['NAME'])[0],b);self.assertEqual(U('<I',by[0x01000000|int(k)].fields()['NAME'])[0],b);self.assertEqual(by[0x01000000|int(k)].path[-2:],((6,fid(0x106)),(9,fid(0x106))));self.assertTrue(all(p in z.namelist() for p in w.variant_assets))
        from asset_variants import remove
        with self.assertRaisesRegex(ValueError,'referenced'):remove(w,b)
        with self.assertRaisesRegex(ValueError,'shared project asset'):bad=deepcopy(w);placement(bad,key)['base']=0x01812345;bad.validate()
    def test_dlc_formid_remapping(self):
        from core import record,group,z,P,node_count,fields,string
        from dlc import load_data,SLOTS
        body=group(0,'STAT',record('STAT',0x01000401,[('EDID',z('DLCRock'))]))
        (self.f.root/'HonestHearts.esm').write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))],1)+body)
        w,b,key=self.make(World(size=1));m=load_data(self.f.root);place(w,m,0x103,base=(SLOTS['honesthearts.esm']<<24)|0x401);out=self.f.root/'DLC.zip';report=export_archive(w,m,out)
        with zipfile.ZipFile(out) as zf:
            rs=list(walk(zf.read(report['plugin'])));self.assertEqual([string(v) for k,v in fields(rs[0].data()) if k=='MAST'],['FalloutNV.esm','HonestHearts.esm']);by={r.id:r for r in rs};target=0x02000000|b&0xffffff;self.assertEqual(by[target].typ,'STAT');self.assertEqual(U('<I',by[0x02000000|key[2]].fields()['NAME'])[0],target)
    def test_ui_live_catalog_and_isolation(self):
        from app import App
        from asset_workshop_ui import AssetWorkshop
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.m;a.world=World(size=1);a.sync();a.geometry('1500x850');a.update();a.set_original_area_included(0x103,True);a.locations.open((-1,0x103));a.update();s=a.locations.original_editor.scene
        s.category.set('Search all');s.query.set('TestRock');self.assertTrue(s.select_by_id(0x101));k=s.add_at(100,200,12);key=(-1,0x103,int(k));self.assertEqual(original_placement_key(s,s.target()),key);self.assertIsNone(original_placement_key(s,dict(s.target(),ref=0x500)));self.assertIsNone(original_placement_key(s,dict(s.target(),disabled=True)))
        before=deepcopy(placement(a.world,key));s.camera.x=4321;errors=[]
        with patch('dark_dialogs.messagebox.showerror',side_effect=lambda *args,**kw:errors.append(args)):
            win=open_asset(a,0x101,key,True,before);self.assertIsInstance(win,AssetWorkshop,errors);b=win.project_variant;win.destroy();a.update();self.assertIs(a.locations.original_editor.scene,s);self.assertEqual(s.camera.x,4321);self.assertEqual(s.target()['base'],b)
            s.query.set('');s.category.set('Custom objects');self.assertTrue(s.select_by_id(b));k2=s.add_at(200,300,12);self.assertEqual(s.area()['objects'][k2]['base'],b);s.select_editable();self.assertEqual(set(s.selection_keys()),{-int(k),-int(k2)});a.undo_action();a.update();self.assertNotIn(k2,s.area()['objects']);a.undo_action();a.update();self.assertEqual(placement(a.world,key),before);self.assertFalse(a.world.variant_assets);self.assertFalse(s.results);a.redo_action();a.update();self.assertEqual(placement(a.world,key)['base'],b);self.assertTrue(s.select_by_id(b));self.assertFalse(errors)
        a.set_original_area_included(0x106,True);self.assertTrue(a.locations.open((-1,0x106)));a.update();s=a.locations.original_editor.scene;s.category.set('Custom objects');self.assertTrue(s.select_by_id(b));k3=s.add_at(200,300,12);self.assertEqual(s.area()['objects'][k3]['base'],b)
