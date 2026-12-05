import unittest,json,struct
from types import SimpleNamespace
from pathlib import Path
from core import World,Entry,export,walk,fields,record,group,z,P,fid
from water import stroke_cells,set_cells,water_mesh,wet_polygons
from app import App
import test_core

class WaterTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
    def test_cells_and_shoreline(self):
        w=World(size=2,relief=0);cells=stroke_cells(w,(5,5),(8000,8000));self.assertEqual(cells,{(0,0),(1,1)})
        self.assertTrue(set_cells(w,cells,{'height':600,'type':0}));self.assertFalse(set_cells(w,cells,{'height':600,'type':0}));self.assertEqual(len(water_mesh(w).faces),4)
        self.assertTrue(list(wet_polygons(w)));set_cells(w,cells,{'height':400,'type':0});self.assertFalse(list(wet_polygons(w)));set_cells(w,cells,None);self.assertEqual(w.water,{})
    def test_export_and_persistence(self):
        w=World(size=2,water={'1,0':{'height':600.5,'type':0x123},'0,1':{'height':500,'type':0}});self.f.m.entries[0x123]=Entry(0x123,'WATR','TestWater','');p=self.f.root/'water.esm';export(w,self.f.m,p)
        cells={struct.unpack('<iiI',d['XCLC'])[:2]:d for r in walk(p.read_bytes()) if r.typ=='CELL' and 'XCLC' in (d:=r.fields())}
        self.assertEqual(cells[1,0]['DATA'],b'\2');self.assertEqual(cells[1,0]['XCLW'],P('<f',600.5));self.assertEqual(cells[1,0]['XCWT'],fid(0x123));self.assertNotIn('XCWT',cells[0,1]);self.assertEqual(cells[0,0]['DATA'],b'\0');self.assertNotIn('XCLW',cells[0,0]);self.assertEqual(cells[1,1]['DATA'],b'\0')
        q=self.f.root/'w.json';w.save(q);self.assertEqual(World.load(q).water,w.water);data=json.loads(q.read_text());data.pop('water');q.write_text(json.dumps(data));self.assertEqual(World.load(q).water,{})
        w.water['9,9']={'height':0,'type':0};self.assertRaises(ValueError,w.validate)
    def test_dlc_water(self):
        from dlc import load_data
        body=group(0,'WATR',record('WATR',0x01000123,[('EDID',z('DLCWater'))]))
        (self.f.root/'DeadMoney.esm').write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,2,0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))],1)+body)
        m=load_data(self.f.root);self.assertEqual(m.entries[0x10000123].typ,'WATR');w=World(size=1,water={'0,0':{'height':500,'type':0x10000123}});p=self.f.root/'dlc.esm';export(w,m,p);r=next(r for r in walk(p.read_bytes()) if r.typ=='CELL' and 'XCWT' in r.fields());self.assertEqual(r.fields()['XCWT'],fid(0x01000123));self.assertIn(('MAST',z('DeadMoney.esm')),list(fields(next(walk(p.read_bytes())).data())))
    def test_gui_stroke_undo_restore(self):
        a=App(self.f.root/'settings.json')
        try:
            a.world=World(size=2,relief=0);a.select_workflow('World Builder');a.mode.set('Map');a.sync();a.update();a.water_height.set('600');a.activate_water('Water');a.water_click((100,100),'Water');a.water_dab((6000,100));a.end_stroke();a.redraw();self.assertEqual(len(a.world.water),2);self.assertTrue(a.canvas.find_withtag('water'));a.undo_action();self.assertFalse(a.world.water);a.redo_action();self.assertEqual(len(a.world.water),2);a.water_grid.set(True);a.redraw();self.assertTrue(a.canvas.find_withtag('water_grid'));self.assertTrue(a.autosave())
        finally:a.destroy()
        b=App(self.f.root/'settings.json')
        try:self.assertEqual(len(b.world.water),2)
        finally:b.destroy()
    def test_gl_water_occlusion(self):
        from native_gl import Renderer
        from viewport import Camera
        from meshes import Mesh
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close)
        w=World(size=1,relief=0,water={'0,0':{'height':600,'type':0}})
        cam=Camera(width=120,height=120,extent=4096,exaggeration=1,pitch=85,yaw=0,x=2048,y=2048,z=512)
        for height,blue in [(512,True),(700,False)]:
            ground=Mesh([(0,0,height),(4096,0,height),(4096,4096,height),(0,4096,height)],[(0,1,2),(0,2,3)]);ground.unlit=True;ground.colors=[(.7,.5,.2)]*4
            r.begin(cam);r.draw(ground,terrain=True);r.draw(water_mesh(w),terrain=True);p=r.pixel(60,60,120)
            self.assertEqual((p>>16)> (p&255),blue)
