import unittest
from unittest.mock import patch
from copy import copy
import test_location_workspace
from interior_assets import InteriorCatalog
from multiworld import worlds

class CreationTests(test_location_workspace.IntegratedLocations):
    def test_cancel_does_not_open_editor(self):
        a=self.a;before=len(a.world.interiors);d=a.locations.new_location('Interior');a.update()
        self.assertIsNone(a.interior_window);self.assertEqual(len(a.world.interiors),before)
        d.destroy();a.update();self.assertIsNone(a.interior_window);self.assertFalse(self.errors)
    def test_dialog_both_kinds(self):
        a=self.a;d=a.locations.new_location('Interior');a.update();d.name.set('New office');d.submit();a.update()
        self.assertEqual(a.interior_window.cell()['name'],'New office');self.assertEqual(a.locations.active,(0,2));self.assertEqual(len(a.world.interiors),3)
        catalog=a.interior_window.catalog
        d=a.locations.new_location('Interior');d.kind.set('Exterior');d.change_kind();a.update();self.assertTrue(d.extra.winfo_ismapped());d.name.set('New exterior');d.edid.set('NVFMT_NewExterior');d.size.set('1');d.relief.set('0');d.submit();a.update()
        self.assertEqual(a.world.name,'New exterior');self.assertEqual(a.world.edid,'NVFMT_NewExterior');self.assertEqual(a.locations.active,(1,-1));self.assertEqual(len(worlds(a.world)[0].interiors),3);self.assertEqual(len(a.world.interiors),0)
        self.assertTrue(a.locations.open((0,2)));a.update();self.assertEqual(a.interior_window.cell()['name'],'New office');self.assertIs(a.interior_window.catalog,catalog);self.assertFalse(self.errors)
    def test_invalid_exterior_stays_in_dialog(self):
        a=self.a;a.locations.open((0,0));d=a.locations.new_location('Exterior');d.size.set('65');d.submit();a.update()
        self.assertTrue(d.winfo_exists());self.assertIn('1–64',d.error_text.get());self.assertEqual(a.locations.active,(0,0));self.assertEqual(len(worlds(a.world)),1);d.destroy()
    def test_catalog_cache_invalidated_for_custom_overlay(self):
        master=self.a.game_master;first=InteriorCatalog.cached(master);other=copy(master);other.entries=dict(master.entries);other.entries.pop(0x101)
        second=InteriorCatalog.cached(other);self.assertIsNot(second,first);self.assertFalse(any(r[0].id==0x101 for r in second.rows));self.assertIs(InteriorCatalog.cached(master),first)
    def test_explorer_new_location(self):
        a=self.a;explorer=a.open_project_explorer();d=explorer.new();a.update();self.assertEqual(d.kind.get(),'Exterior');d.kind.set('Interior');d.change_kind();d.name.set('From explorer');d.submit();a.update();self.assertEqual(a.interior_window.cell()['name'],'From explorer');self.assertFalse(self.errors)
    def test_creation_undo_redo(self):
        a=self.a;self.assertTrue(a.locations.create_interior('Undo room'));a.update();a.undo_action();a.update();self.assertEqual(len(a.world.interiors),2);a.redo_action();a.update();self.assertEqual(len(a.world.interiors),3)
        self.assertTrue(a.locations.create_exterior('Undo exterior','NVFMT_UndoExterior',1,42,0));a.update();a.undo_action();a.update();self.assertEqual(len(worlds(a.world)),1);a.redo_action();a.update();self.assertEqual(worlds(a.world)[1].name,'Undo exterior');self.assertEqual(worlds(a.world)[1].edid,'NVFMT_UndoExterior');self.assertTrue(a.locations.open((1,-1)));a.update();self.assertFalse(self.errors)
