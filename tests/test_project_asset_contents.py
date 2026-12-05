import unittest
from unittest.mock import patch
from test_location_workspace import IntegratedLocations
from test_asset_materials import color,PATH
from asset_materials import blank,paint_result
from ftt.materials.pbr_materials import stem

class ContentsTests(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    def test_existing_edit_open_remove_undo(self):
        a=self.a;e=a.workflows.explorer('Contents');key=stem(PATH);iid='material:'+key
        raw=color((20,30,40,255));entry=paint_result(blank(PATH),'Base Color',raw)
        a.snapshot_fields('Paint',shared=('pbr_materials',));a.world.pbr_materials={key:entry};a.finish_edit();a.workflows.refresh();a.update()
        self.assertTrue(e.tree.exists(iid));self.assertEqual(e.tree.set(iid,'include'),'Always');self.assertEqual(e.tree.item(iid,'values')[0],'Modified texture')
        e.toggle_include(e.tree,iid);self.assertFalse(a.world.export_exclusions)
        from unittest.mock import MagicMock
        win=MagicMock()
        with patch('pbr_materials_ui.open_studio',return_value=win):
            e.tree.selection_set(iid);e.open_selected();win.tree.selection_set.assert_called_once_with(key)
        with patch('ftt.projects.project_explorer.messagebox.askyesno',return_value=True):e.remove_selected()
        self.assertFalse(e.tree.exists(iid));self.assertNotIn(key,a.world.pbr_materials)
        a.undo_action();e.refresh();self.assertTrue(e.tree.exists(iid));self.assertEqual(a.world.pbr_materials[key],entry);self.assertFalse(self.errors)
    def test_metadata_roundtrip(self):
        from core import World
        from pathlib import Path
        key=stem(PATH);entry=paint_result(blank(PATH),'Base Color',color((20,30,40,255)));entry['asset_source']=['falloutnv.esm',0x1234]
        w=World(size=1,pbr_materials={key:entry});p=Path(self.a.preferences_path).parent/'paint.ftt';w.save(p);self.assertEqual(World.load(p).pbr_materials,w.pbr_materials)

class LegacyTextureResolutionTests(unittest.TestCase):
    def setUp(self):
        from test_asset_workshop import WorkshopTests
        self.f=WorkshopTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
    def test_legacy_exact_path_and_stale_source(self):
        from world_asset_edit import resolve_texture_source
        f=self.f;path='textures/rock.dds'
        self.assertEqual(resolve_texture_source(f.idx,f.lib,{'diffuse':path}),f.row)
        self.assertEqual(resolve_texture_source(f.idx,f.lib,{'diffuse':'textures/ROCK.dds','asset_source':['falloutnv.esm',0x108]}),f.row)
        self.assertIsNone(resolve_texture_source(f.idx,f.lib,{'diffuse':'textures/other/rock.dds'}))
        self.assertIsNone(resolve_texture_source(f.idx,f.lib,{'diffuse':'textures/no_model.dds'}))
    def test_actual_reopen_legacy_and_current(self):
        from app import App
        from core import World
        from asset_workshop_ui import AssetWorkshop
        f=self.f
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=f.f.m
        path='textures/rock.dds';key=stem(path);raw=color((20,30,40,255));entry=paint_result(blank(path),'Base Color',raw)
        a.world=World(size=1,pbr_materials={key:entry});a.sync();a.update()
        e=a.workflows.explorer('Contents');iid='material:'+key;e.tree.selection_set(iid)
        with patch('ftt.projects.project_explorer.messagebox.showerror',side_effect=AssertionError),patch('pbr_materials_ui.open_studio',side_effect=AssertionError('must open model')):
            win=e.open_selected();self.assertIsInstance(win,AssetWorkshop);self.assertEqual(win.selected_target(),path);self.assertEqual(win.current_texture(win.selected()),raw);self.assertNotIn('asset_source',a.world.pbr_materials[key]);win.destroy()
            a.world.pbr_materials[key]=dict(entry,asset_source=list(f.row.key));e.refresh();e.tree.selection_set(iid)
            win=e.open_selected();self.assertIsInstance(win,AssetWorkshop);self.assertEqual(win.selected_target(),path);win.destroy()
