import unittest, time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace
from app import App
from core import Entry, World
from gallery import filter_results, SIZES
import test_core

class GalleryTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_core.Tests();self.fixture.setUp();self.addCleanup(self.fixture.tearDown)
        self.a=App(self.fixture.root/'gallery-settings.json');self.addCleanup(self.a.destroy)
        self.a.game_master=self.fixture.m;self.a.world=World(size=1);self.a.sync()
        for i in range(500):self.fixture.m.entries[0x1000+i]=Entry(0x1000+i,'STAT',f'Rock{i:04}','Rock', '')
        self.a.kind.set('Rocks & terrain');self.a.refresh_assets();self.a.update();self.a.open_gallery();self.g=self.a.gallery
        self.g.geometry('1200x740');self.pump()
    def pump(self):
        end=time.monotonic()+.30
        while time.monotonic()<end:self.a.update();time.sleep(.01)
    def test_virtual_grid_scroll_and_resize(self):
        g=self.g;self.assertGreater(len(g.rows),500);self.assertLess(len(g.tiles),80);self.assertGreater(g.cols,1)
        g.scroll('moveto',.9);self.pump();self.assertGreater(min(g.tiles),300);self.assertLess(len(g.tiles),80)
        old=g.tw;g.size.set('Large');self.pump();self.assertGreater(g.tw,old)
    def test_favorite_filter_and_placement(self):
        g=self.g;a=self.a;asset=g.rows[75];g.select(asset);self.assertEqual(a.current_asset().id,asset.id)
        g.toggle_selected();self.assertIn(asset.id,a.favorites);g.category.set('Favorites');self.pump();self.assertEqual([x.id for x in g.rows],[asset.id]);g.select(asset);g.place();self.assertEqual(a.pending.id,asset.id)
        g.toggle_selected();self.pump();self.assertEqual(g.rows,[]);self.assertIsNone(g.selected());self.assertTrue(g.place_button.instate(['disabled']))
    def test_debounced_search_and_category(self):
        g=self.g;g.query.set('Rock0123');self.pump();self.assertEqual([a.edid for a in g.rows],['Rock0123']);g.query.set('Rock0124');g.category.set('Search all');self.pump();self.assertEqual(g.category.get(),'Search all');self.assertEqual([a.edid for a in g.rows],['Rock0124'])
        g.destroy();self.assertIsNone(self.a.gallery);self.a.open_gallery();self.pump();self.assertEqual(self.a.gallery.query.get(),'Rock0124')
    def test_context_menu_favorite(self):
        g=self.g;asset=g.rows[0];x,y=g.position(0)
        g.context(SimpleNamespace(x=x+15,y=y+15,x_root=120,y_root=120))
        self.assertEqual(g.selected_id,asset.id);self.assertEqual(g.menu.entrycget(0,'label'),'Add to favorites')
        g.menu.invoke(0);g.menu.unpost();self.assertIn(asset.id,self.a.favorites);self.pump()
        self.assertEqual(g.canvas.itemcget(g.tiles[0]['star'],'text'),'★')
    def test_sort_and_source(self):
        a,b=SimpleNamespace(id=1,name='Z',edid='a',source='FalloutNV.esm'),SimpleNamespace(id=2,name='A',edid='b',source='DLC.esm')
        self.assertEqual(filter_results([a,b],'DLC.esm'),[b]);self.assertEqual(filter_results([a,b],order='Display name'),[b,a])
