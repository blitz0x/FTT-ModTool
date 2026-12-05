import unittest, time
from unittest.mock import patch
from types import SimpleNamespace
from app import App
from core import Entry,World
from interiors import new_cell
from interior_assets import InteriorCatalog,interior_category
from preferences import read_settings
import test_core

class InteriorLibraryTests(unittest.TestCase):
    def setUp(self):
        f=self.f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        self.entries=[Entry(0x300+i,typ,name,'',model) for i,(typ,name,model) in enumerate([
            ('STAT','VaultFloor01','meshes/architecture/vault/floor01.nif'),('STAT','VaultWall01','meshes/architecture/vault/wall01.nif'),('DOOR','VaultDoor01',''),('STAT','VaultDoorFrame',''),('STAT','VaultCeiling',''),('STAT','VaultStair',''),('STAT','VaultRoomCorner',''),('STAT','Bathtub01',''),('STAT','XMarkerWall','')])]
        f.m.entries.update({e.id:e for e in self.entries})
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'settings.json')
        self.addCleanup(self.a.destroy);self.a.game_master=f.m;self.a.world=World(size=1);self.a.world.interiors.append(new_cell(self.a.world,'Room'));self.a.sync();self.d=self.a.open_interiors();self.a.update()
    def pump(self):
        end=time.monotonic()+.24
        while time.monotonic()<end:self.a.update();time.sleep(.01)
    def test_categories(self):
        self.assertEqual([interior_category(e) for e in self.entries[:8]],['Floors','Walls','Doors','Doorways & windows','Ceilings & roofs','Stairs & ramps','Rooms & building kits','Furniture'])
        c=InteriorCatalog(self.f.m);self.assertEqual([e.id for e in c.search('','Walls')],[self.entries[1].id]);self.assertIn(self.entries[2],c.search('','Doors'));self.assertEqual(c.search('0x00000300','Search all'),[self.entries[0]])
        self.assertEqual(c.search('','Search all'),[])
    def test_favorites_and_reopen(self):
        d=self.d;a=self.a;e=self.entries[0];d.category.set('Floors');self.assertTrue(d.select_by_id(e.id));d.toggle_favorite();self.assertIn(e.id,d.favorites);self.assertNotIn(e.id,a.favorites);d.category.set('Favorites');self.assertEqual(d.results,[e]);self.assertIn(e.id,read_settings(a.preferences_path)['interior_favorites']);d.close();d=a.open_interiors();self.assertIn(e.id,d.favorites);self.assertEqual(d.category.get(),'Favorites');self.assertEqual(d.results,[e]);d.select_by_id(e.id);d.toggle_favorite();self.assertEqual(d.results,[])
    def test_visual_gallery_favorite_place_and_recent(self):
        d=self.d;a=self.a;e=self.entries[1];d.category.set('Walls');g=d.open_gallery();g.geometry('1100x700');self.pump();self.assertEqual(g.rows,[e]);self.assertEqual(g.place_label,'Place in interior');self.assertFalse(g.allow_scatter);x,y=g.position(0);g.context(SimpleNamespace(x=x+15,y=y+15,x_root=100,y_root=100));g.menu.invoke(0);g.menu.unpost();self.assertIn(e.id,d.favorites);g.category.set('Favorites');self.pump();self.assertEqual(g.rows,[e]);g.select(e);g.place();self.assertIsNone(d.gallery);self.assertEqual(d.tool.get(),'Place');self.assertIsNone(a.pending);self.assertIsNone(d.grab_current());d.draw();x,y,_=d.camera.project(4096,4096,0);d.click(SimpleNamespace(x=x,y=y));self.assertEqual(d.cell()['objects'][0]['base'],e.id);self.assertIn(e.id,d.recent);self.assertFalse(a.world.objects);d.category.set('Recently used');self.assertEqual(d.results,[e])
    def test_fullscreen_fit(self):
        d=self.d;d.toggle_fullscreen();self.assertTrue(d.fullscreen);d.exit_fullscreen();self.assertFalse(d.fullscreen);d.cell()['objects']=[dict(slot=0,base=self.entries[0].id,x=3000,y=4000,offset=100,scale=1.,angle=0.)];d.fit();self.assertEqual((d.camera.x,d.camera.y,d.camera.z),(3000,4000,100));self.assertGreater(d.camera.zoom,10);self.assertFalse(d.winfo_toplevel().wm_transient())
    def test_gallery_search_independent(self):
        a=self.a;d=self.d;a.query.set('outdoor query');d.category.set('Search all');g=d.open_gallery();g.query.set('VaultDoor01');self.pump();self.assertEqual(g.rows,[self.entries[2]]);self.assertEqual(a.query.get(),'outdoor query');g.destroy();self.assertIsNone(d.grab_current())
