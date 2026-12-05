import struct, unittest, zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from collision import generate, inspect_hulls, commit_variant, hull_edges, SCALE
from collision_surface import read_proxy, surface_hulls, SHAPE
from meshes import Mesh, parse_nif
from asset_workshop import ModelCopy
from asset_materials import decoded
from model_import import create_import, read_model
from core import World, export_archive

# Continuous facade with a real central opening. No UVs needed for a proxy.
DOOR='''v 0 0 0
v 10 0 0
v 30 0 0
v 40 0 0
v 0 0 30
v 10 0 30
v 30 0 30
v 40 0 30
v 0 0 40
v 10 0 40
v 30 0 40
v 40 0 40
f 1 2 6
f 1 6 5
f 3 4 8
f 3 8 7
f 5 6 10
f 5 10 9
f 6 7 11
f 6 11 10
f 7 8 12
f 7 12 11
'''

def inside(point,hull):
    _,planes=hull
    return all(sum(x*y/SCALE for x,y in zip(point,p[:3]))+p[3]<=1e-6 for p in planes)

class SurfaceTests(unittest.TestCase):
    def setUp(self):
        from test_obj_import import ObjTests
        f=ObjTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.model=read_model(f.p)
        self.p=f.root/'door_collision.obj';self.p.write_text(DOOR)
    def test_connected_doorway(self):
        proxy=read_proxy(self.p);m=generate(self.model,minimum=2,shape_type=SHAPE,proxy=proxy);h=inspect_hulls(m)
        self.assertEqual(len(h),10);self.assertTrue(all(len(v)==6 and len(p)==5 for v,p in h));self.assertEqual(len(hull_edges(h)),90)
        self.assertFalse(any(inside((20,0,15),x) for x in h));self.assertTrue(any(inside((5,0,15),x) for x in h));self.assertTrue(any(inside((20,0,35),x) for x in h))
        self.assertFalse(any(inside((5,3,15),x) for x in h));self.assertTrue(any(inside((5,.9,15),x) for x in h))
        original=parse_nif(self.model.raw);new=parse_nif(m.raw);self.assertEqual((original.vertices,original.faces,original.uvs,original.parts),(new.vertices,new.faces,new.uvs,new.parts))
        self.assertIn('bhkListShape',m.kinds);self.assertNotIn('bhkMoppBvTreeShape',m.kinds)
    def test_model_geometry(self):
        m=generate(self.model,shape_type=SHAPE);self.assertEqual(len(inspect_hulls(m)),len(parse_nif(self.model.raw).faces))
    def test_invalid(self):
        for mesh in (Mesh([],[]),Mesh([(0,0,0),(1,0,0),(2,0,0)],[(0,1,2)]),Mesh([(0,0,0)],[(0,1,2)]),Mesh([(0,0,0),(1,0,0),(0,1,0)],[(0,1,2)]*65)):
            with self.assertRaises(ValueError):surface_hulls(mesh,1)
        with self.assertRaises(ValueError):generate(self.model,shape_type='Box',proxy=read_proxy(self.p))
        with self.assertRaises(ValueError):generate(self.model,shape_type=SHAPE,minimum=float('nan'))
        with self.assertRaises(ValueError):generate(generate(self.model,shape_type=SHAPE),shape_type=SHAPE)
    def test_proxy_geometry_only(self):
        self.p.write_text('mtllib missing.mtl\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf -3 -2 -1\n');m=read_proxy(self.p,2)
        self.assertEqual(m.vertices[1],(2,0,0));self.assertEqual(m.faces,[(0,1,2)])
        for bad in ('f 1 2 3 4','f 1 2 7','f 0 1 2','v nan 0 0'):
            self.p.write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\n'+bad+'\n')
            with self.assertRaises(ValueError):read_proxy(self.p)
    def test_persistent_proxy(self):
        from test_asset_workshop import WorkshopTests
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);master=f.f.m
        w,b=create_import(World(size=1),master,self.model,self.model.texture_hints,'FTT_Surface');w.objects=[dict(slot=0,base=b,x=100,y=100)]
        w,m=commit_variant(w,b,shape_type=SHAPE,proxy=read_proxy(self.p));self.p.unlink();p=self.f.root/'surface.ftt';w.save(p);w=World.load(p);out=self.f.root/'surface.zip';export_archive(w,master,out)
        path=next(iter(w.variant_assets));self.assertEqual(len(inspect_hulls(ModelCopy(decoded(w.variant_assets[path])))),10)
        with zipfile.ZipFile(out) as z:self.assertEqual(z.read(path),m.raw)
    def test_ui_proxy_and_undo(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from asset_workshop_ui import AssetWorkshop
        from model_import import variant_row
        from tkinter import ttk
        import time
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        try:
            a.game_master=f.f.m;a.world,b=create_import(World(size=1),f.f.m,self.model,self.model.texture_hints,'FTT_SurfaceUI');a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx
            w=AssetWorkshop(s,variant_row(s.index,a.world.custom_records[str(b)],b),b);a.update();errors=[]
            with patch('collision_ui.messagebox.showerror',side_effect=lambda *args,**kw:errors.append(args)),patch('collision_ui.filedialog.askopenfilename',return_value=str(self.p)):
                d=w.collision_studio();a.update()
                def widgets(w):
                    for c in w.winfo_children():yield c;yield from widgets(c)
                load=next(c for c in widgets(d) if isinstance(c,ttk.Button) and c.cget('text')=='Load collision proxy OBJ…');load.invoke();time.sleep(.2);a.update()
                button=next(c for c in widgets(d) if isinstance(c,ttk.Button) and c.cget('text')=='Apply experimental collider');self.assertFalse(button.instate(['disabled']));self.p.unlink();button.invoke();a.update();self.assertFalse(errors);self.assertEqual(len(w.preview.collision_edges),90)
                path=next(iter(a.world.variant_assets));self.assertEqual(len(inspect_hulls(ModelCopy(decoded(a.world.variant_assets[path])))),10);w.destroy();a.undo_action();self.assertFalse(inspect_hulls(ModelCopy(decoded(a.world.variant_assets[path]))));a.redo_action();self.assertEqual(len(inspect_hulls(ModelCopy(decoded(a.world.variant_assets[path])))),10);s.close()
        finally:a.destroy()
