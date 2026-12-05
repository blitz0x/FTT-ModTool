import unittest,zipfile, time
from unittest.mock import patch
from PIL import Image
from test_asset_workshop import WorkshopTests
from core import World,export_archive,export,walk,U,string
from asset_variants import create, merge_assets
from asset_workshop import Variant
from asset_materials import paint_result, assign, decoded
from ftt.materials.pbr_materials import stem,pack_orm
from ftt.materials.texture_import import encode_dds
from meshes import MeshLibrary,model_path
from multiworld import add,switch,worlds
from world_records import attach
from interiors import new_cell
from storage_stats import measure
from edit_history import clone_world

class VariantTests(unittest.TestCase):
    def setUp(self):
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        self.master=f.f.m;self.root=f.root
        self.raw=f.src.read_bytes();self.nif=f.original.read_bytes()
    def variant(self,w,edid='MyVariant'):
        return create(w,self.master,Variant(self.f.idx,self.f.row,self.f.lib),edid)
    def test_roundtrip_and_multiple_worlds(self):
        w=add(World(size=1),'Canyon','Canyon',1);w,base=self.variant(w);self.assertEqual(len(w.variant_assets),1)
        from ftt.projects.project_asset_contents import rows
        listed,owned=rows(w);self.assertIn('variant:'+str(base),{r[0] for r in listed});self.assertEqual(set(owned.values()),{str(base)})
        w.objects=[dict(slot=0,base=base,x=100,y=200)];c=new_cell(w,'Room');c['objects']=[dict(slot=0,base=base,x=100,y=100,offset=0,angle=0,scale=1)];w.interiors.append(c)
        w=switch(w,0);w.objects=[dict(slot=0,base=base,x=100,y=200)];w=add(w,'Another','Another',1);self.assertTrue(all(str(base) in a.custom_records for a in worlds(w).values()))
        path=self.root/'variant.ftt';w.save(path);r=World.load(path);r.validate();self.assertEqual(w.variant_assets,r.variant_assets);self.assertEqual(dict(measure(path).categories)['Asset variants'],len(decoded(next(iter(r.variant_assets.values())))))
        m=attach(r,self.master);self.assertNotIn(base,self.master.entries);lib=MeshLibrary(self.root,r.variant_assets,r.pbr_materials);mesh=lib.load(m.entries[base].model);key=mesh.parts[0][2];self.assertEqual(mesh.textures[key],self.raw)
        entry=r.pbr_materials[stem(key)];blue=encode_dds(Image.new('RGBA',(8,8),'blue'));r.pbr_materials[stem(key)]=paint_result(entry,'Base Color',blue);material={'diffuse':'textures/test.dds','maps':{'orm':__import__('asset_materials').encoded(pack_orm(256,[None]*3,[1,.2,1]))},'scalars':{}};r.pbr_materials[stem(key)]=assign(r.pbr_materials[stem(key)],material,key)
        out=self.root/'variant.zip';report=export_archive(r,self.master,out)
        with zipfile.ZipFile(out) as z:
            records=list(walk(z.read(report['plugin'])));self.assertEqual(sum(rec.typ=='STAT' and rec.id==base for rec in records),1);self.assertEqual(sum(rec.typ=='REFR' and U('<I',rec.fields()['NAME'])[0]==base for rec in records),3);self.assertEqual(z.read(key),blue);self.assertIn(stem(key)+'_orm.dds',z.namelist());self.assertIn(model_path(m.entries[base].model),z.namelist());self.assertNotIn('textures/rock.dds',z.namelist())
        self.assertEqual(self.f.src.read_bytes(),self.raw);self.assertEqual(self.f.original.read_bytes(),self.nif)
        with self.assertRaisesRegex(ValueError,'ZIP or MO2'):export(r,self.master,self.root/'bad.esp')
        r.pbr_materials.pop(stem(key));with_error=self.root/'bad.zip'
        with self.assertRaisesRegex(ValueError,'Missing variant Base Color'):export_archive(r,self.master,with_error)
        self.assertFalse(with_error.exists())
    def test_two_variants_and_missing_source(self):
        original=World(size=1);w,b=self.variant(original);w,b2=self.variant(w,'SecondVariant');self.assertNotEqual(b,b2);self.assertFalse(original.custom_records);self.assertEqual(len(w.pbr_materials),2)
        self.assertEqual(len(w.variant_assets),2);self.f.src.unlink();self.f.original.unlink()
        with self.assertRaises(ValueError):self.variant(original)
        out=self.root/'portable.zip';export_archive(w,self.master,out);self.assertTrue(out.exists())
    def test_removal_and_mo2(self):
        from asset_variants import remove
        from mo2 import Connection
        from export_selection import location_key
        w=add(World(size=1),'Canyon','Canyon',1);w,b=self.variant(w);w,b2=self.variant(w,'SecondVariant');w.objects=[dict(slot=0,base=b,x=100,y=200)]
        with self.assertRaisesRegex(ValueError,'still placed'):remove(w,b)
        candidate=remove(w,b2);self.assertEqual(len(w.variant_assets),2);self.assertEqual(len(candidate.variant_assets),1);self.assertEqual(len(candidate.pbr_materials),1)
        candidate.export_exclusions=[location_key(0)];mods=self.root/'mods';mods.mkdir();profile=self.root/'Default';profile.mkdir();exe=self.root/'ModOrganizer.exe';exe.touch();(profile/'modlist.txt').touch();(profile/'plugins.txt').touch();c=Connection(str(exe),str(mods),str(profile),'NVForever','NVForever')
        with patch('mo2.require_closed'),patch('mo2.active_game',return_value=[]):report,folder,name=c.publish(candidate,self.master)
        self.assertTrue(all((folder/path).exists() for path in candidate.variant_assets));self.assertTrue(all((folder/entry['diffuse']).exists() for entry in candidate.pbr_materials.values()));self.assertTrue(any(r.id==b for r in walk((folder/name).read_bytes())))
    def test_ui_create_edit_and_undo(self):
        from app import App
        from ftt.records.record_ui import RecordStudio
        from asset_workshop_ui import AssetWorkshop
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        try:
            a.game_master=self.master;a.world=World(size=1);a.sync();s=RecordStudio(a,autoload=False);s.index=self.f.idx;s.selected=self.f.row;w=s.asset_workshop();a.update();w.edid.set('UIVariant');new=w.create_project_variant();self.assertIsInstance(new,AssetWorkshop);a.update();base=new.project_variant;self.assertEqual(a.current_asset().id,base);key=new.selected_target();self.assertTrue(key.startswith('textures/ftt_variants/'));raw=encode_dds(Image.new('RGBA',(8,8),'green'));new.commit_project(key,paint_result(new.project_entry(key),'Base Color',raw),new.project_source);a.update();self.assertEqual(new.current_texture(new.selected()),raw);self.assertEqual(a.mesh_library.read_asset(key),raw);new.destroy();a.undo_action();self.assertEqual(a.world.pbr_materials[stem(key)]['albedo'],__import__('asset_materials').encoded(self.raw));a.undo_action();self.assertFalse(a.world.variant_assets);a.redo_action();self.assertIn(str(base),a.world.custom_records);w=AssetWorkshop(s,self.f.row,base);self.assertEqual(w.selected_target(),key);w.destroy();s.close()
        finally:a.destroy()
