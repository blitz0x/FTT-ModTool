import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch
from core import World,export,walk,U,z,land_parts,decode_height,fid
from world_capacity import parse_dimensions,expand_terrain,terrain_cell_id,terrain_nav_id
from world_allocation import ensure,canonical_id
from multiworld import add,switch,connect
from landscape import dab,preview_weights
from roads import RoadSettings,update_saved_road
from water import point_cell,stroke_cells
from cell_planner import CellIndex
from regional_view import RegionalView
from viewport import Camera
from gpu_view import terrain_mesh
from ftt.navigation.navigation import generate_cell
from ftt.travel.arrival import validate as validate_arrival
from placement import exterior_snap
from test_world_capacity import obj
import test_core

class RectangularWorldTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
    def test_dimensions_and_legacy(self):
        self.assertEqual(parse_dimensions('6 × 2'),(6,2));self.assertEqual(parse_dimensions('4'),(4,4))
        for text in ['0 x 4','64 x 65','4.5','4x','-1x2']:
            with self.assertRaises(ValueError):parse_dimensions(text)
        square=World(size=2,seed=77);legacy=deepcopy(vars(square));legacy.pop('size_y');self.assertEqual(World(**legacy).heights,square.heights)
        for x,y in [(1,6),(6,1),(3,5)]:
            w=World(size=x,size_y=y,relief=100);w.validate();self.assertEqual(len(w.heights),32*y+1);self.assertEqual(len(w.heights[-1]),32*x+1)
            self.assertEqual(w.height(x*4096,y*4096),w.heights[-1][-1]*8)
    def test_export_exact_cells_and_nav(self):
        for x,y in [(2,5),(5,2)]:
            w=World(size=x,size_y=y,relief=0,auto_navigation=False)
            w.objects=[obj(0,x=(x-.5)*4096,y=(y-.5)*4096)]
            w.water={f'{x-1},{y-1}':dict(height=600,type=0)}
            w.navigation={'export':True,'cells':{f'{x-1},{y-1}':[1]*256,f'{x-1},{y-2}':[1]*256}}
            p=self.f.root/f'{x}x{y}.esm';report=export(w,self.f.m,p);rs={r.id:r for r in walk(p.read_bytes())}
            self.assertEqual(report['records']['LAND'],x*y);self.assertEqual(report['records']['CELL'],x*y+1)
            self.assertIn(terrain_cell_id(x-1,y-1),rs);self.assertNotIn(terrain_cell_id(x,y-1),rs);self.assertNotIn(terrain_cell_id(x-1,y),rs)
            self.assertIn(terrain_nav_id(x-1,y-1),rs)
            wrld=next(r for r in rs.values() if r.typ=='WRLD');self.assertEqual(U('<iihhhh',wrld.fields()['MNAM']),(x*4096,y*4096,0,y-1,x-1,0))
            self.assertEqual(U('<ff',wrld.fields()['NAM9']),(x*4096,y*4096))
    def test_expand_axes_preserves_paint_roads_and_heights(self):
        w=World(size=2,size_y=3,relief=300);w.objects=[obj(0,x=6000,y=10000)];w.water={'1,2':dict(height=512,type=0)}
        w=update_saved_road(w,name='North road',points=[(512,9000),(6000,9000)],settings=RoadSettings(512,384,False,True,True),texture=100,base=99)[0]
        w.paint[str(70*w.n+15)]={'102':120};w.navigation={'cells':{'1,2':[1]*256}}
        orig=deepcopy(vars(w));t=expand_terrain(w,2,5);e=expand_terrain(t,4,5)
        self.assertEqual([r[:w.n] for r in e.heights[:w.ny]],w.heights)
        self.assertEqual(e.paint[str(70*e.n+15)],{'102':120});self.assertEqual(e.water,w.water);self.assertEqual(e.objects,w.objects);self.assertEqual(e.navigation,w.navigation)
        self.assertEqual(vars(w),orig)
        for kind in ('height_patch','paint_patch'):
            a=w.roads[0][kind];b=e.roads[0][kind];self.assertEqual([(divmod(k,w.n),v,u) for k,v,u in a],[(divmod(k,e.n),v,u) for k,v,u in b])
        e.validate();path=self.f.root/'rect.ftt';e.save(path);self.assertEqual(vars(World.load(path)),vars(e))
        with self.assertRaises(ValueError):expand_terrain(e,3,6)
        with self.assertRaises(ValueError):expand_terrain(e,4,5)
    def test_paint_water_navigation_and_placement_bounds(self):
        w=World(size=1,size_y=4,relief=0);dab(w,(2000,13000),256,20,100);self.assertTrue(w.paint);self.assertTrue(all(int(k)//w.n>32 for k in w.paint));self.assertTrue(preview_weights(w,16,102,3))
        self.assertEqual(point_cell(w,(2000,13000)),(0,3));self.assertIsNone(point_cell(w,(5000,2000)));self.assertEqual(stroke_cells(w,(2000,6000),(2000,13000)),{(0,1),(0,2),(0,3)})
        self.assertEqual(generate_cell(w,0,3),[1]*256)
        with self.assertRaises(ValueError):generate_cell(w,1,0)
        a=obj(0,x=2000,y=13000);w.objects=[a];w.validate();self.assertEqual(CellIndex(w).indices((0,3,0,3)),[0]);r=RegionalView();r.set(w,(0,3,0,3));self.assertTrue(r.contains(w,a));
        self.assertEqual(exterior_snap(w,a,1000,13000,lambda b:None,0,False)[:2],(1000,13000))
        with self.assertRaises(ValueError):r.set(w,(1,0,1,0))
        w.objects=[obj(0,x=5000,y=2000)];self.assertRaises(ValueError,w.validate)
    def test_rectangular_mesh_and_pick(self):
        for x,y in [(2,5),(5,2)]:
            w=World(size=x,size_y=y,relief=0);cam=Camera(width=900,height=600,pitch=90,yaw=0);cam.fit(w)
            mesh=terrain_mesh(w,cam,lambda h:'#123456',(512,512));self.assertTrue(mesh.vertices)
            self.assertLessEqual(max(v[0] for v in mesh.vertices),x*4096);self.assertLessEqual(max(v[1] for v in mesh.vertices),y*4096)
            pos=cam.project((x-.5)*4096,(y-.5)*4096,512);hit=cam.pick(w,*pos[:2],(512,512));self.assertIsNotNone(hit);self.assertAlmostEqual(hit[0],(x-.5)*4096,places=2);self.assertAlmostEqual(hit[1],(y-.5)*4096,places=2)
    def test_cross_world_allocation_expansion(self):
        w=World(size=1,size_y=2,relief=0,auto_navigation=False);w.objects=[obj(0,0x102,x=2000,y=6000)]
        for i in range(1,19):w=add(w,f'Area {i}',f'Area{i}',1,relief=0,size_y=2 if i==18 else None)
        w.objects=[obj(0,0x102,x=2000,y=6000)];connect(w,self.f.m,(0,-1,0),(18,-1,0));ensure(w)
        before=canonical_id(w,18,terrain_cell_id(0,1));w=expand_terrain(w,3,2);ensure(w);self.assertEqual(canonical_id(w,18,terrain_cell_id(0,1)),before)
        p=self.f.root/'rect-multi.esp';export(w,self.f.m,p);rs={r.id:r for r in walk(p.read_bytes())};self.assertIn(before,rs)
        self.assertEqual(sum(r.typ=='LAND' for r in rs.values()),2+17+6)
        w=switch(w,0);self.assertEqual(w.dimensions,(1,2))
    def test_ui_creation_planner_expand_undo_redo(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.f.m;a.world=World(size=2,size_y=5,relief=0);a.sync();a.select_workflow('World Builder');a.update();errors=[];a.report_callback_exception=lambda *e:errors.append(e)
        a.mode.set('Map');a.redraw();a.update();p=a.open_cell_planner();a.update();p.whole();self.assertEqual(p.area,(0,0,1,4));self.assertIn('2 × 5',p.summary.get());p.mode.set('Terrain elevation');p.draw();p.destroy()
        a.size.set('2 x 6');
        with patch('app.messagebox.askyesno',return_value=True):a.expand_world()
        self.assertEqual(a.world.dimensions,(2,6));a.undo_action();self.assertEqual(a.world.dimensions,(2,5));a.redo_action();self.assertEqual(a.world.dimensions,(2,6));a.update();self.assertFalse(errors,errors)
