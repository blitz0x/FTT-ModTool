import time, unittest
from types import SimpleNamespace
from unittest.mock import patch
from app import App
from core import Entry, World
from interiors import new_cell
from test_meshes import fixture_nif
import test_core

class LivePreviewTests(unittest.TestCase):
    def setUp(self):
        f=self.f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        (f.root/'meshes').mkdir();(f.root/'meshes'/'rock.nif').write_bytes(fixture_nif());(f.root/'meshes'/'wall.nif').write_bytes(fixture_nif(True))
        self.first=Entry(0x301,'STAT','PreviewRock','Preview Rock','rock.nif')
        self.second=Entry(0x302,'STAT','PreviewWall','Preview Wall','wall.nif')
        self.missing=Entry(0x303,'STAT','PreviewMissing','Missing model','missing.nif')
        f.m.entries.update({e.id:e for e in (self.first,self.second,self.missing)})
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'settings.json')
        self.addCleanup(self.a.destroy);self.errors=[];self.a.report_callback_exception=lambda *e:self.errors.append(e)
        self.a.game_master=f.m;self.a.world=World(size=1);self.a.sync();self.a.update();self.a.query.set('Preview');self.a.open_gallery();self.g=self.a.gallery
        self.g.geometry('980x620');self.pump(lambda:len(self.g.tiles)>0)
    def pump(self,condition=lambda:False,timeout=3):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            self.a.update()
            if condition():return True
            time.sleep(.015)
        return False
    def test_single_live_popup_and_orbit(self):
        g=self.g;a=self.a;g.select(self.first);popup=g.preview_selected();self.assertIsNotNone(popup)
        self.assertTrue(self.pump(lambda:g.model_preview.mesh is not None and popup.mesh_preview.mesh is not None))
        self.assertIs(g.model_preview.mesh,popup.mesh_preview.mesh);self.assertIn('Preview Rock',popup.title());self.assertIsNone(a.grab_current())
        yaw=g.model_preview.camera.yaw;g.model_preview.start(SimpleNamespace(x=30,y=30));g.model_preview.drag(SimpleNamespace(x=90,y=40));self.assertNotEqual(g.model_preview.camera.yaw,yaw)
        zoom=g.model_preview.camera.zoom;g.model_preview.zoom(SimpleNamespace(delta=120));self.assertGreater(g.model_preview.camera.zoom,zoom)
        g.app.preview_link.reset(g.model_preview);self.assertEqual(g.model_preview.camera.yaw,yaw)
        popup.geometry('560x420');self.pump(lambda:popup.winfo_width()==560);g.select(self.second)
        self.assertTrue(self.pump(lambda:g.model_preview.mesh is not None and g.model_preview.mesh.faces==[(0,1,2),(2,1,3)] and popup.mesh_preview.mesh is g.model_preview.mesh))
        self.assertIs(g.preview_selected(),popup);self.assertEqual(popup.winfo_width(),560);self.assertIn('Preview Wall',popup.title())
        # Repeated refreshes must not redraw or reset camera.
        with patch.object(g.model_preview,'set',wraps=g.model_preview.set) as call:
            g.update_detail();g.update_detail();call.assert_not_called()
        self.assertGreater(g.preview_canvas.winfo_height(),95);self.assertTrue(g.place_button.winfo_ismapped());self.assertEqual(self.errors,[])
    def test_missing_clear_and_late_load(self):
        g=self.g;a=self.a;g.select(self.first);popup=g.preview_selected();g.select(self.missing)
        self.assertTrue(self.pump(lambda:self.missing.id in a.mesh_cache));self.assertIsNone(g.model_preview.mesh);self.assertIsNone(popup.mesh_preview.mesh);self.assertIn('Missing model',popup.title());g.mesh_ready(self.first.id);self.assertIsNone(g.model_preview.mesh)
        g.query.set('not a real model');self.assertTrue(self.pump(lambda:not g.rows));self.assertIn('No asset selected',popup.title());self.assertIsNone(popup.mesh_preview.mesh);a.preview_link.close();self.assertFalse(popup.winfo_exists());self.assertEqual(self.errors,[])
    def test_interior_live_popup_and_separate_context(self):
        a=self.a;self.g.select(self.first);outside=self.g.preview_selected();self.g.destroy()
        a.world.interiors.append(new_cell(a.world,'Room'));d=a.open_interiors();d.category.set('Search all');d.query.set('Preview');g=d.open_gallery();self.pump(lambda:len(g.rows)>=2)
        g.select(self.first);p=g.preview_selected();self.assertTrue(self.pump(lambda:p.mesh_preview.mesh is not None));self.assertIsNone(d.grab_current())
        g.select(self.second);self.assertTrue(self.pump(lambda:p.mesh_preview.mesh and p.mesh_preview.mesh.faces==[(0,1,2),(2,1,3)]));self.assertIs(g.preview_selected(),p);self.assertIn('Preview Wall',p.title());self.assertIn('Preview Rock',outside.title())
        g.destroy();self.assertTrue(p.winfo_exists());self.assertIsNone(d.grab_current());d.select_by_id(self.first.id);self.assertTrue(self.pump(lambda:'Preview Rock' in p.title()));self.assertIs(d.large_preview(),p);d.close();self.assertFalse(p.winfo_exists());self.assertTrue(outside.winfo_exists());self.assertEqual(self.errors,[])
