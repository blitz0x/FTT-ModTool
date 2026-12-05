import copy,unittest
from meshes import Mesh
from ftt.navigation.interior_navigation import generate,regions,validate,signature,pack_draft,unpack_draft,validate_saved
from interiors import new_cell
from core import World,export
from test_core import Tests

def floor(w=128,h=128,rise=0):
    return Mesh([(0,0,0),(w,0,rise),(w,h,rise),(0,h,0)],[(0,1,2),(0,2,3)])
def obj(slot,base=1,x=0,y=0,z=0):
    return dict(slot=slot,base=base,x=x,y=y,offset=z,scale=1.,angle=0.)
def gen(objects,models=None,**kw):
    models=models or {1:floor()};return generate({'objects':objects},models.get,lambda b:'Floors' if b==1 else 'Furniture',clearance=0,**kw)

class InteriorNavigation(unittest.TestCase):
    def test_stacked_floors(self):
        d=gen([obj(0,z=-256),obj(1,z=0)])
        self.assertEqual(len(d['faces']),16);self.assertEqual(sorted(regions(d)[1]),[8,8]);self.assertEqual({p[2] for f in d['faces'] for p in f[:3]},{-256,0})
    def test_ramp(self):
        d=gen([obj(0)],{1:floor(rise=64)})
        self.assertEqual(len(d['faces']),8);self.assertEqual(regions(d)[1],[8]);self.assertEqual({p[2] for f in d['faces'] for p in f[:3]},{0,32,64})
    def test_step_connection(self):
        d=gen([obj(0),obj(1,x=128,z=16)])
        self.assertEqual(regions(d)[1],[16]);d=gen([obj(0),obj(1,x=128,z=80)])
        self.assertEqual(sorted(regions(d)[1]),[8,8])
    def test_obstruction(self):
        wall=Mesh([(64,0,0),(64,128,0),(64,128,110),(64,0,110)],[(0,1,2),(0,2,3)])
        d=gen([obj(0),obj(1,2)],{1:floor(),2:wall});self.assertTrue(any(not f[3] for f in d['faces']))
        d=gen([obj(0),obj(1,z=64)]);self.assertTrue(any(not f[3] and f[0][2]==0 for f in d['faces']))
    def test_gap_and_manual(self):
        d=gen([obj(0),obj(1,x=256)]);self.assertEqual(sorted(regions(d)[1]),[8,8]);d['faces'][0][3]=0;validate(d);self.assertEqual(sum(regions(d)[1]),15)
    def test_missing_cancel_invalid(self):
        d=gen([obj(0),obj(1,2,x=50)]);self.assertEqual(d['missing'],[2]);self.assertRaises(InterruptedError,gen,[obj(0)],cancel=lambda:True)
        d['faces'][0][0][2]=float('nan');self.assertRaises(ValueError,validate,d)
    def test_explicit_support(self):
        c={'objects':[obj(0,2)]};self.assertFalse(generate(c,{2:floor()}.get,lambda b:'Rooms & building kits')['faces']);self.assertTrue(generate(c,{2:floor()}.get,lambda b:'Rooms & building kits',support_slots=(0,))['faces'])
    def test_compact_history(self):
        d=gen([obj(0)]);saved=pack_draft(d);self.assertEqual(unpack_draft(saved),d);self.assertIs(copy.deepcopy(saved)['geometry'],saved['geometry']);self.assertRaises(ValueError,validate_saved,dict(saved,states='1'));self.assertRaises(ValueError,validate_saved,dict(saved,geometry='[[]]'))
    def test_persistence_and_export_unchanged(self):
        fx=Tests();fx.setUp();self.addCleanup(fx.tearDown);w=World(size=1,auto_navigation=False);c=new_cell(w,'Nav room');w.interiors.append(c);c['objects']=[obj(0,0x101,x=1024,y=1024)];p=fx.root/'draft.esp';export(w,fx.m,p);before=p.read_bytes();d=generate(c,lambda _:floor(),lambda _:'Floors');c['navigation']=pack_draft(d);w.validate();q=fx.root/'draft.json';w.save(q);self.assertEqual(World.load(q).interiors,w.interiors);export(w,fx.m,p);self.assertEqual(before,p.read_bytes());c['objects'][0]['x']+=64;self.assertNotEqual(d['source'],signature(c))

if __name__=='__main__':unittest.main()

class StructuralKitNavigation(unittest.TestCase):
    def test_combined_room_low_floor_not_roof(self):
        # Room-kit models include both the floor and a ceiling despite a wall label.
        vertices=[(0,0,0),(256,0,0),(256,128,0),(0,128,0),(0,0,192),(256,0,192),(256,128,192),(0,128,192)]
        mesh=Mesh(vertices,[(0,1,2),(0,2,3),(4,5,6),(4,6,7),(0,1,5),(0,5,4)])
        report={};d=generate({'objects':[obj(0)]},lambda _:mesh,lambda _:'Walls',step=32,clearance=0,kit_floors=True,report=report)
        self.assertGreater(report['walkable'],0);self.assertEqual(report['kit_objects'],1)
        self.assertEqual({p[2] for f in d['faces'] for p in f[:3]},{0})
        self.assertFalse(generate({'objects':[obj(0)]},lambda _:mesh,lambda _:'Furniture',kit_floors=True)['faces'])
    def test_empty_and_blocked_diagnostics(self):
        from ftt.navigation.interior_navigation import generation_message
        r={};generate({'objects':[obj(0)]},lambda _:floor(),lambda _:'Other assets',report=r)
        self.assertIn('No usable floor surfaces',generation_message(r))
        r={};generate({'objects':[obj(0)]},lambda _:floor(16,16),lambda _:'Floors',report=r)
        self.assertIn('no complete grid triangles',generation_message(r))
        r={};generate({'objects':[obj(0),obj(1,z=64)]},lambda _:floor(),lambda _:'Floors',report=r)
        self.assertGreater(r['blocked'],0)
