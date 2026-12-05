import unittest, zipfile, struct
from test_obj_import import ObjTests
from test_asset_workshop import WorkshopTests
from model_import import read_model, create_import
from collision import generate, inspect_box, edges, commit_variant
from core import World, export_archive
from meshes import parse_nif
from asset_workshop import ModelCopy
from asset_materials import decoded

class CollisionTests(unittest.TestCase):
    def setUp(self):
        f=ObjTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.model=read_model(f.p)
    def test_native_blocks_and_geometry(self):
        model=generate(self.model,'Metal',2,1);mesh=parse_nif(self.model.raw);new=parse_nif(model.raw)
        self.assertEqual((mesh.vertices,mesh.faces,mesh.uvs,mesh.parts),(new.vertices,new.faces,new.uvs,new.parts))
        self.assertEqual(model.kinds[-4:],['bhkCollisionObject','bhkRigidBodyT','bhkBoxShape','BSXFlags'])
        self.assertEqual([len(x) for x in model.blocks[-4:]],[10,236,32,8]);self.assertEqual(struct.unpack_from('<I',model.blocks[-2])[0],5)
        self.assertEqual(struct.unpack('<iHi',model.blocks[-4]),(0,1,len(model.blocks)-3))
        self.assertEqual(model.blocks[-3][212:216],bytes([7,1,1,1]));self.assertEqual(struct.unpack_from('<I',model.blocks[-1],4)[0],2)
        for pair,want in zip(inspect_box(model),[(-2,12)]*3):
            for a,b in zip(pair,want):self.assertAlmostEqual(a,b,places=5)
        self.assertEqual(len(edges(inspect_box(model))),12);self.assertEqual(model.texture_hints,self.model.texture_hints)
    def test_invalid_and_existing(self):
        for p,m in [(-1,1),(float('nan'),1),(0,0),(0,float('inf'))]:
            with self.assertRaises(ValueError):generate(self.model,padding=p,minimum=m)
        with self.assertRaises(ValueError):generate(generate(self.model))
        self.assertIsNone(inspect_box(self.model))
    def test_planar_and_offset(self):
        p=self.f.root/'flat.obj';p.write_text('v 10 20 30\nv 20 20 30\nv 10 25 30\nvt 0 0\nvt 1 0\nvt 0 1\nf 1/1 2/2 3/3\n')
        model=read_model(p);box=inspect_box(generate(model,minimum=4))
        for pair,want in zip(box,[(10,20),(20,25),(28,32)]):
            for a,b in zip(pair,want):self.assertAlmostEqual(a,b,places=5)
    def test_project_save_publish(self):
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);master=f.f.m
        world,base=create_import(World(size=1),master,self.model,self.model.texture_hints,'FTT_CollisionTest');world.objects=[dict(slot=0,base=base,x=100,y=100)]
        new,model=commit_variant(world,base,'Wood');self.assertEqual(new.custom_records,world.custom_records);self.assertEqual(new.pbr_materials,world.pbr_materials)
        path=next(iter(world.variant_assets));self.assertIsNone(inspect_box(ModelCopy(decoded(world.variant_assets[path]))));self.assertIsNotNone(inspect_box(model))
        p=self.f.root/'collision.ftt';new.save(p);new=World.load(p);out=self.f.root/'publish.zip';export_archive(new,master,out)
        with zipfile.ZipFile(out) as z:
            self.assertEqual(z.read(path),model.raw);self.assertIsNotNone(inspect_box(ModelCopy(z.read(path))))
    def test_import_with_box(self):
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);model=generate(self.model);world,base=create_import(World(size=1),f.f.m,model,model.texture_hints,'FTT_WithBox')
        self.assertIsNotNone(inspect_box(ModelCopy(decoded(next(iter(world.variant_assets.values()))))))
    def test_studio_overlay_and_undo(self):
        from unittest.mock import patch
        from app import App
        from ftt.records.record_ui import RecordStudio
        from asset_workshop_ui import AssetWorkshop
        from model_import import variant_row
        from tkinter import ttk
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        try:
            a.game_master=f.f.m;a.world,b=create_import(World(size=1),f.f.m,self.model,self.model.texture_hints,'FTT_CollisionUi');a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx
            row=variant_row(s.index,a.world.custom_records[str(b)],b);w=AssetWorkshop(s,row,b);a.update();errors=[]
            with patch('collision_ui.messagebox.showerror',side_effect=lambda *args,**kw:errors.append(args)):
                d=w.collision_studio();a.update()
                def widgets(w):
                    for c in w.winfo_children():
                        yield c;yield from widgets(c)
                button=next(c for c in widgets(d) if isinstance(c,ttk.Button) and c.cget('text')=='Apply experimental collider');button.invoke();a.update()
                self.assertFalse(errors);self.assertTrue(w.collision_show.get());self.assertIsNotNone(w.preview.collision_box)
                path=next(iter(a.world.variant_assets));self.assertIsNotNone(inspect_box(ModelCopy(decoded(a.world.variant_assets[path]))));w.destroy();a.undo_action();self.assertIsNone(inspect_box(ModelCopy(decoded(a.world.variant_assets[path]))));a.redo_action();self.assertIsNotNone(inspect_box(ModelCopy(decoded(a.world.variant_assets[path]))));s.close()
        finally:a.destroy()
