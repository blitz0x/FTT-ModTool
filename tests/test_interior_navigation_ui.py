import unittest
from unittest.mock import patch
from types import SimpleNamespace
from core import World
from interiors import new_cell
from ftt.navigation.interior_navigation import pack_draft
from test_interior_navigation import gen,obj
import test_core

class InteriorNavigationUI(unittest.TestCase):
    def test_inspection_paint_history_and_stale(self):
        from app import App
        from ftt.navigation.interior_navigation_ui import InteriorNavigationEditor
        fx=test_core.Tests();fx.setUp();self.addCleanup(fx.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(fx.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=fx.m;app.world=World(size=1);c=new_cell(app.world,'Layers');c['objects']=[obj(0,0x101,x=1024,y=1024)];app.world.interiors.append(c);app.sync()
        win=InteriorNavigationEditor(app,c['slot']);app.interior_navigation_window=win;app.update()
        from ftt.navigation.interior_navigation import generate
        from test_interior_navigation import floor
        raw=pack_draft(generate(c,lambda _:floor(),lambda _:'Floors',clearance=0));self.assertTrue(win.commit('Generate interior navigation',raw));app.update();win.inspect();app.update();self.assertEqual(win.sizes,[8]);self.assertEqual(len(win.shown),8)
        item=win.canvas.find_withtag('face:0')[0];p=win.canvas.coords(item);win.paint(SimpleNamespace(x=sum(p[::2])/3,y=sum(p[1::2])/3));self.assertEqual(win.data()['faces'][0][3],0);self.assertIs(win.cell()['navigation']['geometry'],raw['geometry']);win.history(False);self.assertEqual(win.data()['faces'][0][3],1);win.history(True);self.assertEqual(win.data()['faces'][0][3],0);win.cell()['objects'][0]['x']+=64;win.refresh();self.assertIn('Scene geometry changed',win.status.get());win.close()

    def test_freeform_geometry_and_history(self):
        from app import App
        from ftt.navigation.interior_navigation_ui import InteriorNavigationEditor
        fx=test_core.Tests();fx.setUp();self.addCleanup(fx.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(fx.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=fx.m;app.world=World(size=1);c=new_cell(app.world,'Geometry');c['objects']=[obj(0,0x101,x=1024,y=1024)];app.world.interiors.append(c);app.sync()
        win=InteriorNavigationEditor(app,c['slot']);app.interior_navigation_window=win;app.update()
        from ftt.navigation.interior_navigation import generate
        from test_interior_navigation import floor
        raw=pack_draft(generate(c,lambda _:floor(),lambda _:'Floors',clearance=0));win.commit('Generate interior navigation',raw);win.mode.set('Move vertex');app.update()
        d=win.data();i=next(i for i,f in enumerate(d['faces']) if [1088,1088,0] in f[:3]);win.select_vertex(i,(1088,1088,0));x,y=win.project_point(win.vertex)
        win.click(SimpleNamespace(x=x,y=y));self.assertIsNotNone(win.drag);win.drag_vertex(SimpleNamespace(x=x+5,y=y-3));self.assertIs(win.cell()['navigation'],raw);win.release_vertex(SimpleNamespace(x=x+5,y=y-3));app.update();self.assertNotEqual(win.cell()['navigation']['geometry'],raw['geometry'])
        win.history(False);app.update();self.assertEqual(win.cell()['navigation'],raw);win.mode.set('Move vertex');app.update();win.select_vertex(i,(1088,1088,0));win.xyz[2].set('-8');win.apply_vertex();app.update();self.assertTrue(any([1088,1088,-8] in f[:3] for f in win.data()['faces']));win.history(False);app.update()
        win.mode.set('Split triangle');app.update();p=win.canvas.coords(win.canvas.find_withtag('face:0')[0]);win.click(SimpleNamespace(x=sum(p[::2])/3,y=sum(p[1::2])/3));win.split_selected();app.update();self.assertEqual(len(win.data()['faces']),10);win.history(False);self.assertEqual(win.cell()['navigation'],raw);win.history(True);self.assertEqual(len(win.data()['faces']),10);win.close()

    def test_door_report_worker_and_marker(self):
        import time
        from app import App
        from ftt.navigation.interior_navigation_ui import InteriorNavigationEditor
        from test_interior_nav_doors import room,face,link
        fx=test_core.Tests();fx.setUp();self.addCleanup(fx.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(fx.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=fx.m;app.world=World(size=1);a=room(app.world,'Room A',[face()]);b=room(app.world,'Room B',[face()]);app.world.door_links=[link((0,0),(1,0))];app.sync()
        win=InteriorNavigationEditor(app,a['slot']);app.interior_navigation_window=win;app.update();win.inspect_doors()
        deadline=time.monotonic()+5
        while win.job and time.monotonic()<deadline:app.update();time.sleep(.01)
        app.update();self.assertIsNone(win.job);self.assertEqual(len(win.door_rows),1);self.assertEqual(win.door_rows[0].status,'Both interior landings walkable');self.assertTrue(win.door_report.winfo_exists());self.assertTrue(win.canvas.find_withtag('nav-door'))
        app.workspace_revision+=1;win.refresh();app.update();self.assertFalse(win.canvas.find_withtag('nav-door'));self.assertIn('OUTDATED',win.door_report.title());win.close()

    def test_generate_kit_and_empty_retry_preserves_draft(self):
        import time
        from app import App
        from ftt.navigation.interior_navigation_ui import InteriorNavigationEditor
        from meshes import Mesh
        fx=test_core.Tests();fx.setUp();self.addCleanup(fx.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(fx.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=fx.m;app.world=World(size=1);c=new_cell(app.world,'Kit room');c['objects']=[obj(0,0x101,x=1024,y=1024)];app.world.interiors.append(c);app.sync()
        win=InteriorNavigationEditor(app,c['slot']);app.update();win.native_preflight();self.assertIn('No walkable triangles to check',win.status.get())
        win.native_export.set(True);win.toggle_native_export();self.assertFalse(win.native_export.get())
        mesh=Mesh([(0,0,0),(256,0,0),(256,128,0),(0,128,0),(0,0,192),(256,0,192),(256,128,192),(0,128,192)],[(0,1,2),(0,2,3),(4,5,6),(4,6,7)])
        def wait():
            deadline=time.monotonic()+5
            while win.job and time.monotonic()<deadline:app.update();time.sleep(.01)
            self.assertIsNone(win.job)
        with patch('meshes.MeshLibrary.read_asset',return_value=b'fixture'),patch('meshes.parse_nif',return_value=mesh),patch('interior_assets.interior_category',return_value='Walls'),patch('ftt.navigation.interior_navigation_ui.messagebox.askyesno',return_value=True):
            win.generate();wait();raw=win.cell()['navigation'];self.assertIn('1 structural kits',win.status.get());self.assertTrue(any(f[3] for f in win.data()['faces']))
            win.kit_floors.set(False);win.generate();wait();self.assertEqual(raw,win.cell()['navigation']);self.assertIn('Existing draft unchanged',win.status.get())
        win.close()

    def test_native_region_report_and_stitch_undo(self):
        import time
        from app import App
        from ftt.navigation.interior_navigation_ui import InteriorNavigationEditor
        from test_interior_nav_doors import room
        from test_interior_nav_regions import square
        fx=test_core.Tests();fx.setUp();self.addCleanup(fx.tearDown)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(fx.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=fx.m;app.world=World(size=1);c=room(app.world,'Step room',square()+square(64,16));app.sync();win=InteriorNavigationEditor(app,c['slot']);app.update()
        def wait():
            end=time.monotonic()+5
            while win.job and time.monotonic()<end:app.update();time.sleep(.01)
            self.assertIsNone(win.job);app.update()
        old=win.cell()['navigation'];win.native_preflight();wait();self.assertEqual(win.sizes,[2,2]);self.assertTrue(win.native_report.winfo_exists());self.assertTrue(win.color_regions.get())
        win.stitch_native_seam(win.native_details['seams'][0]);wait();self.assertEqual(win.sizes,[4]);self.assertIn('Seam stitched',win.status.get());win.history(False);app.update();self.assertEqual(win.cell()['navigation'],old);self.assertIsNone(win.native_details);win.close()
