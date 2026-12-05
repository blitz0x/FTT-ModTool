import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
from obj_import import load_obj
from model_import import read_model,create_import
from meshes import parse_nif
from core import World,export_archive
from test_asset_workshop import WorkshopTests
import zipfile
OBJ='''mtllib test.mtl
v 0 0 0
v 10 0 0
v 0 10 0
v 0 0 10
vt 0 0
vt 1 0
vt 0 1
vn 0 0 1
usemtl Red
f 1/1/1 2/2/1 3/3/1
usemtl Blue
f -4/2 -2/3 -1/1
'''
class ObjTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.p=self.root/'test.obj';self.p.write_text(OBJ);(self.root/'test.mtl').write_text('newmtl Red\nmap_Kd red.png\nnewmtl Blue\nmap_Kd blue.png\n');
        for n in ('red','blue'):Image.new('RGBA',(8,8),n).save(self.root/(n+'.png'))
    def test_geometry(self):
        model=read_model(self.p,2);mesh=parse_nif(model.raw);self.assertEqual(len(mesh.parts),2);self.assertEqual(len(mesh.faces),2);self.assertEqual(mesh.bounds,((0,20),(0,20),(0,20)));self.assertEqual(mesh.uvs[:3],[(0,1),(1,1),(0,0)]);self.assertEqual(len(model.texture_hints),2)
    def test_reject(self):
        for text in ('f 1 2 3','f 1/1 2/2 3/3 4/1','f 99/1 2/2 3/3','f 1/1 1/2 1/3'):
            self.p.write_text(OBJ+text+'\n');
            with self.assertRaises(ValueError):load_obj(self.p)
        self.p.write_text(OBJ);(self.root/'test.mtl').write_text('newmtl Red\nmap_Kd ../outside.png\n');self.assertEqual(load_obj(self.p).texture_hints,{})
    def test_project_roundtrip(self):
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);m=read_model(self.p);w,b=create_import(World(size=1),f.f.m,m,m.texture_hints,'FTT_ObjTest');w.objects=[dict(slot=0,base=b,x=100,y=100)];p=self.root/'test.ftt';w.save(p);w=World.load(p);self.assertEqual(len(w.pbr_materials),2);out=self.root/'export.zip';export_archive(w,f.f.m,out)
        with zipfile.ZipFile(out) as z:
            nif=next(n for n in z.namelist() if n.endswith('.nif'));mesh=parse_nif(z.read(nif));self.assertEqual(len(mesh.faces),2);self.assertTrue(all(t in z.namelist() for _,_,t in mesh.parts))
