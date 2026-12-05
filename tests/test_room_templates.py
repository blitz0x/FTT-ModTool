import unittest
from unittest.mock import patch
import test_starter_templates as fixture
from core import Master, record,z,group,export,walk,World
from meshes import Mesh
from ftt.construction.room_layouts import plan_shell,candidates
from mesh_view import world_vertices
from ftt.construction.interior_floor import bounds

def box(x,y,z):
    from itertools import product
    return Mesh(list(product(x,y,z)),[(0,1,2)])

class Rooms(unittest.TestCase):
    def setUp(self):
        f=fixture.Templates();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.a=f.a
        p=f.f.m.path;p.write_bytes(p.read_bytes()+group(0,'STAT',*[record('STAT',n,[('EDID',z(name)),('MODL',z(name+'.nif'))]) for n,name in [(0x300,'KitFloor'),(0x301,'KitWall'),(0x302,'KitCeiling'),(0x303,'KitBrokenWall')]]));self.a.game_master=Master(p);self.a.sync();self.a.ensure_mesh_library()
        self.models={0x300:box((0,192),(0,192),(-12,0)),0x301:box((0,192),(-8,8),(0,192)),0x302:box((-96,96),(-96,96),(0,12))}
        self.mock=patch.object(self.a,'mesh_for',side_effect=lambda n,*a:self.models.get(n));self.mock.start();self.addCleanup(self.mock.stop)
        self.guide=f.room();self.cell=self.a.world.interiors[0]
    def test_shell_bounds_and_opening(self):
        self.assertEqual([e.id for e in candidates(self.a.game_master,'Wall panel')],[0x301]);p=plan_shell(self.cell,self.a.game_master,'Medium room',[0x300,0x301,0x302],self.models.get)
        self.assertEqual(len(p),29);x,y,z,_=self.cell['spawn'];floor=z-8
        b=[(o['base'],bounds(world_vertices(self.models[o['base']],o,o['offset']))) for o in p]
        self.assertEqual(sum(n==0x300 for n,_ in b),9);self.assertEqual(sum(n==0x301 for n,_ in b),11);self.assertEqual(sum(n==0x302 for n,_ in b),9)
        for n,a in b:
            if n==0x300:self.assertAlmostEqual(a[2][1],floor)
            elif n==0x301:self.assertAlmostEqual(a[2][0],floor);self.assertAlmostEqual(a[2][1],floor+192);self.assertFalse(a[0][0]<x<a[0][1] and a[1][0]<y-288<a[1][1])
            else:self.assertAlmostEqual(a[2][0],floor+192)
        self.assertFalse(self.cell['objects'])
    def test_build_save_undo_export(self):
        d=self.guide.open_templates();self.assertTrue(d.shell.get());self.assertTrue(d.submit());self.assertEqual(len(self.a.world.interiors[0]['objects']),32);self.assertTrue(self.a.save());w=World.load(self.a.project);self.assertEqual(len(w.interiors[0]['objects']),32)
        path=self.f.f.root/'Starter.esp';export(w,self.a.game_master,path);rs=list(walk(path.read_bytes()));self.assertEqual(sum(r.typ=='REFR' for r in rs),33);self.assertFalse(any(r.typ in ('WRLD','LAND') for r in rs));self.a.undo_action();self.assertFalse(self.a.world.interiors[0]['objects']);self.a.redo_action();self.assertEqual(len(self.a.world.interiors[0]['objects']),32)
    def test_invalid_geometry_cancel_and_open_ceiling(self):
        d=self.guide.open_templates();self.models[0x301]=box((0,192),(0,192),(0,192));self.assertFalse(d.submit());self.assertIn('straight upright',d.status.get());self.assertFalse(self.cell['objects']);d.destroy()
        self.models[0x301]=box((0,192),(-8,8),(0,192));d=self.guide.open_templates();d.parts[2][0].set('Leave ceiling open');[v.set('Skip this furnishing') for v,m in d.picks];self.assertTrue(d.submit());self.assertEqual(len(self.a.world.interiors[0]['objects']),20)
        d=self.guide.open_templates();self.assertFalse(d.submit());d.destroy()
    def test_direct_full_room(self):
        from ftt.construction.starter_templates_ui import FurnishingDialog
        self.guide.destroy();d=FurnishingDialog(app=self.a,task='interior');d.name.set('Complete room');self.assertTrue(d.shell.get());self.assertTrue(d.submit());self.assertEqual(len(self.a.world.interiors[1]['objects']),32);self.assertEqual(self.a.locations.active,(0,1));self.a.undo_action();self.assertEqual(len(self.a.world.interiors),1);self.a.redo_action();self.assertEqual(len(self.a.world.interiors[1]['objects']),32)
    def test_pending_cancel(self):
        d=self.guide.open_templates();self.models.pop(0x301);self.assertFalse(d.submit());self.assertIsNotNone(d.pending);d.destroy();self.a.update();self.assertFalse(self.cell['objects'])
if __name__=='__main__':unittest.main()
