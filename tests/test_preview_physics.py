import unittest, math
from types import SimpleNamespace as E
from meshes import Mesh
from preview_physics import Scene,Geometry,Walker,CollisionCache,RADIUS,HEIGHT

def quad(a,b,c,d):
    m=Mesh([a,b,c,d],[(0,1,2),(0,2,3)]);return Geometry(m,m.vertices)
def flat(z,x0=-1000,x1=1000,y0=-1000,y1=1000):return quad((x0,y0,z),(x1,y0,z),(x1,y1,z),(x0,y1,z))
def wall(x,y0=-1000,y1=1000,z0=0,z1=250):return quad((x,y0,z0),(x,y1,z0),(x,y1,z1),(x,y0,z1))
class PhysicsTests(unittest.TestCase):
    def test_wall_and_sliding_sprint(self):
        s=Scene([flat(0),wall(100)]);w=Walker();p=w.move(s,(0,0,0),500,0,.12);self.assertLessEqual(p[0],100-RADIUS+1e-6);self.assertTrue(w.grounded);self.assertEqual(p[2],0)
        q=w.move(s,p,60,100,.12);self.assertGreater(q[1],p[1]);self.assertLessEqual(q[0],100-RADIUS+1e-6)
    def test_stairs_and_ceiling(self):
        s=Scene([flat(0),flat(24,100,200),wall(100,z1=24),flat(48,200,300),wall(200,z0=24,z1=48)])
        w=Walker();p=w.move(s,(0,0,0),250,0,1);self.assertAlmostEqual(p[0],250);self.assertEqual(p[2],48)
        s=Scene([flat(0),flat(HEIGHT-4,100,300)]);w=Walker();p=w.move(s,(0,0,0),200,0,.5);self.assertLessEqual(p[0],100-RADIUS+1e-6)
    def test_high_step_and_floor_above(self):
        s=Scene([flat(0),flat(80,100,200),wall(100,z1=80),flat(300)]);w=Walker();p=w.move(s,(0,0,0),200,0,.5);self.assertLessEqual(p[0],100-RADIUS+1e-6);self.assertEqual(p[2],0)
    def test_gravity_and_no_floor_recovery(self):
        s=Scene([flat(-150),flat(400)]);w=Walker();p=(0,0,80)
        for _ in range(60):p=w.move(s,p,0,0,.033)
        self.assertEqual(p[2],-150);self.assertTrue(w.grounded)
        w=Walker();p=(0,0,0)
        for _ in range(100):
            p=w.move(Scene(),p,0,0,.033)
            if w.suspended:break
        self.assertTrue(w.suspended);self.assertEqual(p,(0,0,0))
    def test_terrain_and_clearance(self):
        s=Scene(terrain=lambda x,y:x*.25,limits=(0,1000,0,1000));w=Walker();p=w.move(s,(100,100,25),200,0,1);self.assertEqual(p,(300,100,75))
        steep=Scene(terrain=lambda x,y:max(0,(x-100)*3));p=Walker().move(steep,(80,0,0),100,0,.5);self.assertLessEqual(p[0],108)
        s=Scene([flat(0),wall(50)]);self.assertIn('Clear',s.clearance(0,0,0));self.assertIn('Obstructed',s.clearance(50,0,0));self.assertIn('fall',s.clearance(0,0,100));self.assertIn('No loaded',Scene().clearance(0,0,0))
    def test_cache_tracks_transforms_and_negative_coordinates(self):
        from core import World
        from ftt.travel.door_network import VANILLA
        m=Mesh([(0,-100,0),(0,100,0),(0,100,200),(0,-100,200)],[(0,1,2),(0,2,3)])
        o=dict(slot=3,base=8,x=-100,y=-100,offset=0,angle=0,scale=1)
        p=E(app=E(world=World(size=1),mesh_epoch=0,mesh_cache={8:(m,'')},game_master=None),camera=E(x=-120,y=-100),location=lambda:VANILLA,original_terrain=None,original_location=VANILLA,objects=lambda:[o],z=lambda o:o['offset'])
        c=CollisionCache();s=c.scene(p);self.assertTrue(s.blocked(-100,-100,0));g=s.geometry[0];self.assertIs(c.scene(p).geometry[0],g)
        o['x']=-300;s=c.scene(p);self.assertFalse(s.blocked(-100,-100,0));self.assertTrue(s.blocked(-300,-100,0));self.assertIsNot(s.geometry[0],g)

class PhysicsGUI(unittest.TestCase):
    from test_game_preview import PreviewGUI
    setUp=PreviewGUI.setUp
    def test_walk_collision_and_fly_bypass(self):
        import time
        from game_preview import EYE_HEIGHT
        a=self.a;w=a.world;w.objects=[dict(slot=0,base=0x101,x=2048,y=2148,offset=0,scale=1,angle=0)]
        m=Mesh([(-100,0,0),(100,0,0),(100,0,200),(-100,0,200)],[(0,1,2),(0,2,3)]);a.mesh_cache[0x101]=(m,'')
        p=a.open_game_preview();a.update();p.camera.yaw=0;p.speed.set('1000');p.keys={'w'}
        if p.timer is not None:p.after_cancel(p.timer);p.timer=None
        p.last=time.monotonic()-.12;p.tick();self.assertLessEqual(p.camera.y,2148-RADIUS+1e-6)
        p.fly.set(True);p.physics_changed();p.last=time.monotonic()-.12;p.tick();self.assertGreater(p.camera.y,2148)
        p.close();self.assertFalse(self.errors)
    def test_toggle_and_clearance(self):
        p=self.a.open_game_preview();self.a.update();self.assertTrue(p.physics_active());p.check_clearance();self.assertIn('Clear',p.clearance_note);p.fly.set(True);p.physics_changed();self.assertFalse(p.physics_active());p.fly.set(False);p.collision.set(False);p.physics_changed();self.assertFalse(p.physics_active());p.collision.set(True);p.physics_changed();self.assertTrue(p.physics_active());p.close();self.assertFalse(self.errors)
if __name__=='__main__':unittest.main()
