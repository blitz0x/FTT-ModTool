import unittest,zipfile
from unittest.mock import patch
from types import SimpleNamespace as E
from PIL import Image
import test_asset_workshop
from core import World,export_archive,walk,U
from interiors import new_cell
from world_records import attach
from world_asset_edit import isolated_copy,placement,start_right,move_right,end_right,open_asset
from asset_materials import paint_result,assign,encoded
from ftt.materials.pbr_materials import stem,pack_orm
from ftt.materials.texture_import import encode_dds
from multiworld import add,switch

class WorldAssetEdit(unittest.TestCase):
    def setUp(self):
        f=test_asset_workshop.WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.master=f.f.m
    def test_isolation_roundtrip(self):
        w=World(size=1);w.objects=[dict(slot=4,base=0x101,x=100,y=100,offset=3,angle=40,scale=1),dict(slot=8,base=0x101,x=200,y=200,offset=2,angle=0,scale=1)]
        c=new_cell(w,'Room');c['objects']=[dict(slot=4,base=0x101,x=100,y=100,offset=0,angle=0,scale=1)];w.interiors.append(c)
        key=(0,-1,4);before=dict(placement(w,key));new,b=isolated_copy(w,self.master,self.f.idx,self.f.root,0x101,key,before)
        self.assertEqual(placement(w,key),before);self.assertEqual(placement(new,key),dict(before,base=b));self.assertEqual(new.objects[1],w.objects[1]);self.assertEqual(new.interiors,w.interiors)
        path=new.custom_records[str(b)]['variant_colors'][0];blue=encode_dds(Image.new('RGBA',(8,8),'blue'));e=paint_result(new.pbr_materials[stem(path)],'Base Color',blue);mat={'diffuse':'textures/test.dds','maps':{'orm':encoded(pack_orm(256,[None]*3,[1,.2,1]))},'scalars':{}};new.pbr_materials[stem(path)]=assign(e,mat,path)
        new.objects[1]['base']=b
        clone,b2=isolated_copy(new,attach(new,self.master),self.f.idx,self.f.root,b,key,dict(placement(new,key)))
        path2=clone.custom_records[str(b2)]['variant_colors'][0];self.assertNotEqual(path,path2);self.assertEqual(clone.pbr_materials[stem(path2)],dict(new.pbr_materials[stem(path)],diffuse=path2));self.assertEqual(clone.objects[1]['base'],b);self.assertEqual(new.objects[0]['base'],b)
        p=self.f.root/'clone.ftt';clone.save(p);r=World.load(p);r.validate();out=self.f.root/'clone.zip';report=export_archive(r,self.master,out)
        with zipfile.ZipFile(out) as z:
            self.assertEqual(z.read(path2),blue);self.assertEqual(z.read(path),blue);self.assertIn(stem(path2)+'_orm.dds',z.namelist());recs=list(walk(z.read(report['plugin'])));self.assertEqual(sum(rec.typ=='REFR' and U('<I',rec.fields()['NAME'])[0]==b2 for rec in recs),1)
    def test_inactive_world_interior_and_stale(self):
        w=World(size=1);c=new_cell(w,'Room');c['objects']=[dict(slot=4,base=0x101,x=100,y=100,offset=0,angle=0,scale=1)];w.interiors.append(c);w=add(w,'Other','Other',1);key=(0,c['slot'],4);before=dict(placement(w,key));n,b=isolated_copy(w,self.master,self.f.idx,self.f.root,0x101,key,before);self.assertEqual(placement(w,key),before);self.assertEqual(placement(n,key),dict(before,base=b));self.assertFalse(n.objects);self.assertIn(str(b),switch(n,0).custom_records)
        with self.assertRaisesRegex(ValueError,'Placement changed'):isolated_copy(w,self.master,self.f.idx,self.f.root,0x101,key,dict(before,x=999))
    def test_gesture(self):
        owner=E(tool=E(get=lambda:'Select'));start_right(owner,E(x=10,y=10,state=0));self.assertTrue(move_right(owner,E(x=11,y=11)));self.assertTrue(end_right(owner,E(x=11,y=11)));start_right(owner,E(x=10,y=10,state=0));self.assertFalse(move_right(owner,E(x=30,y=10)));self.assertFalse(end_right(owner,E(x=30,y=10)))
    def test_direct_open_undo_redo(self):
        from app import App
        from asset_workshop_ui import AssetWorkshop
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.master;a.world=World(size=1);a.world.objects=[dict(slot=4,base=0x101,x=100,y=100,offset=3,angle=40,scale=1)];a.sync();a.update()
        key=(0,-1,4);before=dict(placement(a.world,key));errors=[]
        with patch('dark_dialogs.messagebox.showerror',side_effect=lambda *args,**kw:errors.append(args)):
            win=open_asset(a,0x101,key,expected=before);self.assertIsInstance(win,AssetWorkshop,errors);self.assertIsNone(win.project_variant);win.destroy()
            win=open_asset(a,0x101,key,True,before);self.assertIsInstance(win,AssetWorkshop,errors);base=win.project_variant;self.assertEqual(placement(a.world,key)['base'],base);self.assertEqual(len(a.undo),1);win.destroy();a.undo_action();self.assertEqual(placement(a.world,key),before);self.assertFalse(a.world.variant_assets);a.redo_action();self.assertEqual(placement(a.world,key)['base'],base)
            win=open_asset(a,base,key,expected=dict(placement(a.world,key)));self.assertIsInstance(win,AssetWorkshop,errors);self.assertEqual(win.project_variant,base);win.destroy();self.assertFalse(errors)
