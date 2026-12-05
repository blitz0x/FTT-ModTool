import unittest
import test_starter_templates as fixture
from workflow_wizards import open_task
from core import World

class DirectRoomTests(unittest.TestCase):
    def setUp(self):
        f=fixture.Templates();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.a=f.a
    def test_empty_cancel_and_create(self):
        a=self.a;d=open_task(a,'interior');self.assertIs(d,open_task(a,'interior'));self.assertTrue(d.new_room);self.assertFalse(a.world.interiors);d.destroy();self.assertFalse(a.world.interiors)
        d=open_task(a,'interior');d.blank.set(True);d.toggle_blank();self.assertFalse(d.submit());d.name.set('Empty room');self.assertTrue(d.submit());self.assertFalse(d.winfo_exists());self.assertEqual(a.locations.active,(0,0));self.assertEqual(a.world.interiors[0]['name'],'Empty room');self.assertFalse(a.world.interiors[0]['objects']);self.assertTrue(a.save());self.assertEqual(World.load(a.project).interiors[0]['name'],'Empty room')
        template=a.interior_window.open_starter_room();self.assertFalse(template.submit());template.destroy();self.assertEqual(len(a.world.interiors[0]['objects']),0)
    def test_empty_home_one_undo(self):
        a=self.a;d=open_task(a,'interior');d.blank.set(True);d.toggle_blank();d.name.set('New home');self.assertTrue(d.submit());self.assertEqual(len(a.world.interiors[0]['objects']),0);self.assertTrue(a.world.draft_anchor);a.undo_action();self.assertFalse(a.world.interiors);a.redo_action();self.assertEqual(len(a.world.interiors),1)
    def test_invalid_choices_leave_project_untouched(self):
        a=self.a;d=open_task(a,'interior');d.blank.set(False);d.toggle_blank();self.assertFalse(d.submit());self.assertFalse(a.world.interiors);d.destroy()
    def test_exterior_direct(self):
        a=self.a;d=open_task(a,'exterior');self.assertEqual(d.kind.get(),'Exterior');self.assertEqual(d.creation_task,'exterior');self.assertIs(d,open_task(a,'exterior'));d.destroy();self.assertTrue(a.world.draft_anchor)

    def test_exterior_only_size_and_advanced(self):
        a=self.a;d=open_task(a,'exterior');a.update()
        self.assertTrue(d.exterior_only);self.assertFalse(d.types.winfo_ismapped());self.assertEqual(d.types.winfo_children(),[])
        self.assertEqual(d.title(),'Create an outdoor area');self.assertTrue(d.cell_info.winfo_ismapped());self.assertIn('16 cells in total',d.size_hint.get())
        d.size_combo.current(0);d.size_combo.event_generate('<<ComboboxSelected>>');a.update();self.assertEqual(d.size.get(),'1');self.assertIn('1 cell in total',d.size_hint.get())
        d.size_combo.current(2);d.choose_size();self.assertEqual(d.size.get(),'8');self.assertIn('64 cells in total',d.size_hint.get())
        d.advanced.set(True);d.toggle_advanced();d.size.set('3');self.assertIn('9 cells in total',d.size_hint.get());d.advanced.set(False);d.toggle_advanced();self.assertEqual(d.simple_choice.get(),'Custom (3 × 3 cells)');self.assertEqual(d.size.get(),'3')
        d.size.set('17');self.assertIn('between 1 and 16',d.size_hint.get());d.size.set('1');d.name.set('Outdoor test');d.relief.set('0');d.submit();a.update();self.assertFalse(d.winfo_exists());self.assertEqual(a.world.name,'Outdoor test');self.assertEqual(a.world.size,1);self.assertFalse(a.world.interiors);self.assertFalse(a.world.draft_anchor)
    def test_shared_location_dialog_keeps_both_types(self):
        a=self.a;d=a.locations.new_location('Interior');a.update();self.assertTrue(d.types.winfo_ismapped());self.assertEqual(len(d.types.winfo_children()),2);self.assertFalse(d.cell_info.winfo_ismapped());d.kind.set('Exterior');d.change_kind();a.update();self.assertTrue(d.cell_info.winfo_ismapped());d.destroy()

if __name__=='__main__':unittest.main()
