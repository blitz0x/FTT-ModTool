"""Character Studio keeps common actions accessible without occupying the viewport."""
import time
import unittest
import test_character_release_polish as fixture

class CharacterWorkspacePolishTests(unittest.TestCase):
    setUp=fixture.CharacterReleasePolishTests.setUp
    wait_model=fixture.CharacterReleasePolishTests.wait_model
    def test_preview_modes_and_camera(self):
        w=self.w;a=self.a
        w.geometry('1100x700+0+0');a.update();time.sleep(.15);a.update()
        self.assertFalse(w.lighting_row.winfo_ismapped());self.assertFalse(w.animation.options.winfo_ismapped())
        width=w.models[1].canvas.winfo_width();height=w.models[1].canvas.winfo_height()
        old=(w.models[1].camera.yaw,w.models[1].camera.pitch,w.models[1].camera.zoom)
        w.compare_toggle.invoke();a.update();self.assertFalse(w.models[0].canvas.winfo_ismapped());self.assertGreater(w.models[1].canvas.winfo_width(),width*1.5)
        self.assertTrue(w.animation.visible());self.assertEqual(old,(w.models[1].camera.yaw,w.models[1].camera.pitch,w.models[1].camera.zoom))
        w.front_models();w.compare_toggle.invoke();a.update();self.assertTrue(w.models[0].canvas.winfo_ismapped());self.assertTrue(w.animation.visible());self.assertEqual(w.models[0].camera.yaw,w.models[1].camera.yaw)
        w.preview_settings_btn.invoke();a.update();self.assertTrue(w.lighting_row.winfo_ismapped());self.assertTrue(w.animation.options.winfo_ismapped());self.assertLess(w.models[1].canvas.winfo_height(),height)
        w.preview_settings_btn.invoke();a.update();self.assertFalse(w.lighting_row.winfo_ismapped());self.assertFalse(w.animation.options.winfo_ismapped());self.assertGreaterEqual(w.models[1].canvas.winfo_height(),height-2)
    def test_export_menu_actions(self):
        w=self.w
        self.assertTrue(w.export_btn.instate(['disabled']));self.assertTrue(w.shared_btn.instate(['disabled']))
        r=next(r for r in w.character.resources if r.editable)
        w.character.replace(r,w.character.texture(r));w.update_project_buttons();self.assertTrue(w.export_btn.instate(['!disabled']))
        self.assertEqual(w.export_menu.entrycget(w.export_btn.index,'state'),'normal')
        self.assertEqual(w.export_menu.entrycget(w.shared_btn.index,'state'),'disabled')
        self.assertTrue(w.project_btn.winfo_viewable());self.assertTrue(w.export_menu_btn.winfo_viewable())
