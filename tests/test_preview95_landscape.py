import os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from core import World, export, walk
from terrain_heightmaps import *
from paged_terrain import PagedTerrain, page_world
import test_core

class Heightmaps(unittest.TestCase):
    def test_roundtrip_rectangular(self):
        w=World(size=2,size_y=1,relief=0);w.heights=[[x+y*3-50 for x in range(w.n)] for y in range(w.ny)]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'terrain.png';bounds=export_heightmap(w,p);dims,metadata=image_info(p)
            self.assertEqual(dims,(65,33));self.assertEqual(bounds,metadata)
            self.assertEqual(import_heightmap(p,w.n,w.ny,*bounds),w.heights)
            self.assertEqual(import_heightmap(p,w.n,w.ny,*bounds,flip_y=True),w.heights[::-1])
    def test_flat_roundtrip(self):
        w=World(size=1,relief=0);w.heights=[[-12]*w.n for _ in range(w.ny)]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'flat.png';bounds=export_heightmap(w,p);self.assertEqual(import_heightmap(p,w.n,w.ny,*bounds),w.heights)
    def test_presets(self):
        for preset in PRESETS:
            rows=generate(97,65,preset,42,0,3000)
            self.assertEqual(rows,generate(97,65,preset,42,0,3000));self.assertEqual(len(rows),65);self.assertEqual(len(rows[0]),97)
            w=World(size=3,size_y=2,heights=rows);w.validate()
        self.assertNotEqual(generate(65,65,PRESETS[0],1,0,1000),generate(65,65,PRESETS[0],2,0,1000))
    def test_slope_guard(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'cliff.png';i=Image.new('L',(33,33));i.putpixel((16,16),255);i.save(p)
            with self.assertRaisesRegex(ValueError,'too steep'):import_heightmap(p,33,33,0,800000)
    def test_replacement_native_export(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        w=World(size=2,size_y=1,relief=0);w.texture=0x100
        rows=generate(w.n,w.ny,'Rolling hills',1,0,1000)
        c=replacement(w,rows);self.assertNotEqual(c.heights,w.heights);self.assertEqual(c.texture,w.texture)
        path=f.root/'new.esp';export(c,f.m,path);self.assertEqual(len([r for r in walk(path.read_bytes()) if r.typ=='LAND']),2)
    def test_replacement_preserves_scene_and_clears_stale_drafts(self):
        from roads import RoadSettings, update_saved_road
        from test_door_network import door
        w=World(size=2,relief=400);w.objects=[door(0,2000,2000)];w.water={'1,0':{'height':150,'type':0}}
        w=update_saved_road(w,name='A',points=[(512,1536),(7168,1536)],settings=RoadSettings(512,384,False,True,True),texture=100,base=99)[0]
        w.navigation={'cells':{'0,0':[1]*256},'export':True}
        c=replacement(w,generate(w.n,w.ny,'Flat',42,128,128))
        self.assertEqual(c.objects,w.objects);self.assertEqual(c.paint,w.paint);self.assertEqual(c.water,w.water);self.assertEqual(c.roads,[]);self.assertEqual(c.navigation,{'export':True});self.assertTrue(w.roads);self.assertTrue(w.navigation['cells'])
    def test_paged_replacement(self):
        w=World(size=8,relief=0);page_world(w)
        c=replacement(w,generate(w.n,w.ny,'Rolling hills',1,0,1000));self.assertIsInstance(c.heights,PagedTerrain);self.assertNotEqual(c.heights,w.heights)

class CreationUI(unittest.TestCase):
    def setUp(self):
        from app import App
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.f=f
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'settings.json')
        self.addCleanup(self.a.destroy);self.a.update();self.errors=[];self.a.report_callback_exception=lambda *e:self.errors.append(e);self.a.game_master=f.m
        self.assertTrue(self.a.new_named_project('Landscape',str(f.root)));self.a.sync();self.a.update()
    def test_home_create_default_and_paged(self):
        from workflow_wizards import launch_direct
        a=self.a;d=launch_direct(a,'exterior');a.update();self.assertTrue(d.exterior_only);self.assertTrue(d.ground_choice.get());d.submit();a.update();self.assertEqual(a.world.dimensions,(4,4));self.assertFalse(self.errors,self.errors)
        d=launch_direct(a,'exterior');a.update();d.size.set('8');d.submit();a.update();self.assertEqual(a.world.dimensions,(8,8));self.assertFalse(self.errors,self.errors)
        self.assertTrue(a.save());a.update();self.assertIsInstance(a.world.heights,PagedTerrain)
        with patch('app.messagebox.askyesno',return_value=True), patch('app.messagebox.askyesnocancel',return_value=True):a.open_project(a.project)
        a.update();self.assertIsInstance(a.world.heights,PagedTerrain)
        d=launch_direct(a,'exterior');a.update();d.size.set('2 x 3');d.submit();a.update();self.assertEqual(a.world.dimensions,(2,3));self.assertFalse(self.errors,self.errors)
    def test_creation_error_is_inline_and_retryable(self):
        a=self.a;d=a.locations.new_location('Exterior',guided=True,exterior_only=True);a.update()
        with patch.object(a.locations,'create_exterior',side_effect=OSError('test storage failure')):
            d.submit()
        self.assertTrue(d.winfo_exists());self.assertIn('test storage failure',d.error_text.get());self.assertFalse(d.create_button.instate(['disabled']));self.assertTrue(a.world.draft_anchor)
        d.size.set('1');d.submit();a.update();self.assertFalse(a.world.draft_anchor);self.assertFalse(self.errors,self.errors)
    def test_integrated_apply_undo(self):
        a=self.a;d=a.locations.new_location('Exterior',guided=True,exterior_only=True);d.size.set('1');d.submit();a.update()
        w=a.world;before=[list(r) for r in w.heights];d=a.open_heightmap_tools();self.assertIsNotNone(d);d.mode.set('Flat');d.low.set('80');d.high.set('80')
        with patch('terrain_heightmaps_ui.messagebox.askyesno',return_value=True):self.assertTrue(d.generate(),d.note.get())
        self.assertEqual(a.world.heights[0][0],10);a.undo_action();a.update();self.assertEqual(a.world.heights,before);a.redo_action();a.update();self.assertEqual(a.world.heights[0][0],10);self.assertFalse(self.errors,self.errors)
