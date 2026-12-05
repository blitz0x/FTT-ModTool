import unittest
from core import World
from meshes import Mesh
from ftt.navigation.nav_geometry import CollisionTiles

def obj(x=128,y=128,base=1,**kwargs):return dict(slot=0,base=base,x=x,y=y,offset=0,angle=0,scale=1)|kwargs

def wall():return Mesh([(0,0,0),(1000,0,0),(1000,0,160),(0,0,160)],[(0,1,2),(0,2,3)])

class GeometryNavigationTests(unittest.TestCase):
    def test_wall_beyond_origin_and_rotation(self):
        w=World(size=1,relief=0);g=CollisionTiles(w,[obj()],lambda _:wall());v=g.generate(0,0);self.assertEqual(v[3],0);self.assertEqual(v[6],1);self.assertEqual(v[16*3],1)
        g=CollisionTiles(w,[obj(angle=-90)],lambda _:wall());v=g.generate(0,0);self.assertEqual(v[16*3],0);self.assertEqual(v[3],1)
    def test_overhang_and_ground_surface(self):
        w=World(size=1,relief=0);m=Mesh([(0,0,0),(1000,0,0),(1000,1000,0),(0,1000,0)],[(0,1,2),(0,2,3)])
        for offset in (0,200):self.assertEqual(sum(CollisionTiles(w,[obj(offset=offset)],lambda _:m).generate(0,0)),256)
        self.assertLess(sum(CollisionTiles(w,[obj(offset=80)],lambda _:m).generate(0,0)),256)
    def test_cross_cell_and_missing(self):
        w=World(size=2,relief=0);g=CollisionTiles(w,[obj(x=3900),obj(x=6000,y=400,base=2)],lambda n:wall() if n==1 else None,targets=[(1,0)]);v=g.generate(1,0);self.assertEqual(v[0],0);self.assertEqual(v[7+16],0);self.assertEqual(g.missing,{2});self.assertEqual(g.loaded,1);self.assertEqual(sum(g.generate(0,0)),256)
    def test_ignore_lights_and_water(self):
        w=World(size=1,relief=0);w.water={'0,0':dict(height=800,type=0)};g=CollisionTiles(w,[obj()],lambda _:None,ignore=lambda o:True);self.assertEqual(sum(g.generate(0,0)),0);self.assertEqual(sum(g.generate(0,0,avoid_water=False)),256);self.assertFalse(g.missing)
    def test_async_generation_commit_and_cancel(self):
        import os,time,threading
        from unittest.mock import patch
        from test_core import Tests
        from app import App
        from test_gpu import textured_nif
        f=Tests();f.setUp();self.addCleanup(f.tearDown)
        (f.root/'meshes').mkdir();(f.root/'meshes'/'rock.nif').write_bytes(textured_nif())
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            a.game_master=f.m;a.world=World(size=1,relief=0);a.world.objects=[obj(base=0x101,offset=80)];a.sync();win=a.open_navigation();a.update()
            win.generate(False);self.assertIsNotNone(win.generation);deadline=time.monotonic()+5
            while win.generation and time.monotonic()<deadline:a.update();time.sleep(.01)
            self.assertIsNone(win.generation);self.assertLess(sum(win.cells()['0,0']),256);self.assertIn('1 model instances',win.status.get());before=list(win.cells()['0,0'])
            with patch('ftt.navigation.navigation_ui.messagebox.askyesno',return_value=True):win.generate(False);win.cancel_generation()
            deadline=time.monotonic()+5
            while win.generation and time.monotonic()<deadline:a.update();time.sleep(.01)
            self.assertIsNone(win.generation);self.assertEqual(win.cells()['0,0'],before);self.assertIn('canceled',win.status.get());win.close()
        finally:a.destroy()
