import unittest,zipfile,struct
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from collision import generate,inspect_hulls,hulls,hull_edges,mesh_islands,commit_variant
from meshes import parse_nif,Mesh
from model_import import read_model,create_import
from asset_workshop import ModelCopy
from asset_materials import decoded
from core import World,export_archive

OBJ='''v 0 0 0
v 10 0 0
v 0 10 0
v 0 0 10
v 50 0 0
v 60 0 0
v 50 10 0
v 50 0 10
vt 0 0
vt 1 0
vt 0 1
f 1/1 3/2 2/3
f 1/2 2/1 4/3
f 1/1 4/2 3/3
f 2/1 3/2 4/3
f 5/1 7/2 6/3
f 5/2 6/1 8/3
f 5/1 8/2 7/3
f 6/1 7/2 8/3
'''
class HullTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);p=self.root/'compound.obj';p.write_text(OBJ);self.model=read_model(p)
    def test_single(self):
        m=generate(self.model,shape_type='Convex Hull');h=inspect_hulls(m);self.assertEqual(len(h),1);self.assertEqual(m.kinds[-2],'bhkConvexVerticesShape');self.assertTrue(hull_edges(h));self.assertEqual(parse_nif(m.raw).vertices,parse_nif(self.model.raw).vertices)
    def test_compound(self):
        mesh=parse_nif(self.model.raw);self.assertEqual(len(mesh_islands(mesh)),2)
        m=generate(self.model,'Metal',shape_type='Compound (Mesh Islands)');h=inspect_hulls(m);self.assertEqual(len(h),2);self.assertEqual([len(v) for v,p in h],[4,4]);self.assertEqual([len(p) for v,p in h],[4,4]);self.assertEqual(len(hull_edges(h)),12)
        self.assertLess(max(v[0] for v in h[0][0]),min(v[0] for v in h[1][0]));self.assertIn('bhkListShape',m.kinds)
        block=m.blocks[m.kinds.index('bhkListShape')];self.assertEqual(len(block),52);self.assertEqual(struct.unpack_from('<I',block)[0],2)
        new=parse_nif(m.raw);self.assertEqual((mesh.vertices,mesh.faces,mesh.uvs,mesh.parts),(new.vertices,new.faces,new.uvs,new.parts))
        with self.assertRaises(ValueError):generate(m,shape_type='Convex Hull')
    def test_planar(self):
        h=hulls(Mesh([(0,0,0),(10,0,0),(0,10,0)],[(0,1,2)]),minimum=4)[0];self.assertEqual(len(h[0]),6);self.assertAlmostEqual((max(v[2] for v in h[0])-min(v[2] for v in h[0]))*7,4,places=5)
        with self.assertRaises(ValueError):hulls(Mesh([(0,0,0),(1,0,0),(2,0,0)],[(0,1,2)]))
    def test_invalid(self):
        with self.assertRaises(ValueError):generate(self.model,padding=1,shape_type='Convex Hull')
        with self.assertRaises(ValueError):generate(self.model,minimum=float('nan'),shape_type='Convex Hull')
    def test_project_roundtrip(self):
        from test_asset_workshop import WorkshopTests
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);master=f.f.m
        from PIL import Image
        tex=self.root/'white.png';Image.new('RGB',(8,8),'white').save(tex)
        w,b=create_import(World(size=1),master,self.model,{slot:tex for slot,path in self.model.slots() if path},'FTT_Hull');w.objects=[dict(slot=0,base=b,x=100,y=100)]
        w,m=commit_variant(w,b,shape_type='Compound (Mesh Islands)');p=self.root/'hull.ftt';w.save(p);w=World.load(p);out=self.root/'hull.zip';export_archive(w,master,out)
        path=next(iter(w.variant_assets));self.assertEqual(len(inspect_hulls(ModelCopy(decoded(w.variant_assets[path])))),2)
        with zipfile.ZipFile(out) as z:self.assertEqual(z.read(path),m.raw)
    def test_compound_studio(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from asset_workshop_ui import AssetWorkshop
        from model_import import variant_row
        from tkinter import ttk
        from PIL import Image
        import time
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups)
        tex=self.root/'white.png';Image.new('RGB',(8,8),'white').save(tex)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        try:
            a.game_master=f.f.m;a.world,b=create_import(World(size=1),f.f.m,self.model,{slot:tex for slot,path in self.model.slots() if path},'FTT_HullUI');a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx
            w=AssetWorkshop(s,variant_row(s.index,a.world.custom_records[str(b)],b),b);a.update();errors=[]
            with patch('collision_ui.messagebox.showerror',side_effect=lambda *args,**kw:errors.append(args)):
                d=w.collision_studio();a.update()
                def widgets(w):
                    for c in w.winfo_children():yield c;yield from widgets(c)
                combo=next(c for c in widgets(d) if isinstance(c,ttk.Combobox) and 'Convex Hull' in c.cget('values'));combo.set('Compound (Mesh Islands)');time.sleep(.2);a.update()
                button=next(c for c in widgets(d) if isinstance(c,ttk.Button) and c.cget('text')=='Apply experimental collider');self.assertFalse(button.instate(['disabled']));button.invoke();a.update();self.assertFalse(errors);self.assertEqual(len(w.preview.collision_edges),12)
                path=next(iter(a.world.variant_assets));self.assertEqual(len(inspect_hulls(ModelCopy(decoded(a.world.variant_assets[path])))),2);w.destroy();a.undo_action();self.assertFalse(inspect_hulls(ModelCopy(decoded(a.world.variant_assets[path]))));a.redo_action();self.assertEqual(len(inspect_hulls(ModelCopy(decoded(a.world.variant_assets[path])))),2);s.close()
        finally:a.destroy()
