"""Existing Character Studio workflow: compact layout, safe draft handling and entry parity."""
import time,unittest
from concurrent.futures import Future
from unittest.mock import patch
from tkinter import ttk
from types import SimpleNamespace
import test_project_characters as fixtures
from core import World

class CharacterReleasePolishTests(unittest.TestCase):
    def setUp(self):
        f=self.f=fixtures.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups)
        from app import App
        self.a=App(f.root/'settings.json');self.addCleanup(self.a.destroy);self.a.world=World(size=1);self.a.game_master=f.m
        self.ctx=SimpleNamespace(app=self.a,index=f.idx,root=f.root,busy=False,err=self.a.error)
        self.w=self.a.workflows.open_character(self.ctx,f.c.row)
        self.wait_model()
    def wait_model(self):
        end=time.monotonic()+12
        while self.w.model_future and time.monotonic()<end:self.a.update();time.sleep(.01)
        self.assertIsNone(self.w.model_future)
    def test_compact_layout_and_sections(self):
        w=self.w;a=self.a
        for size in ('1100x700','1340x820','1920x1000'):
            w.geometry(size+'+0+0');w.open_textures();a.update()
            for row in w.compare_tab.winfo_children():
                for button in row.winfo_children():
                    if isinstance(button,(ttk.Button,ttk.Checkbutton,ttk.Combobox)) and button.winfo_ismapped():
                        self.assertGreaterEqual(button.winfo_width(),button.winfo_reqwidth()-3,str(button))
            self.assertGreater(w.tree.winfo_height(),130)
            self.assertGreater(w.models[0].canvas.winfo_height(),125)
            for button in (w.import_btn,w.save_btn,w.remaster_btn,w.playtest_btn,w.export_menu_btn,w.project_btn,w.facegen_toggle,w.outfit_tools,w.animation.library_btn,w.animation.idle_btn):
                self.assertTrue(button.winfo_ismapped(),str(button));self.assertGreaterEqual(button.winfo_width(),button.winfo_reqwidth()-3,str(button))
            for open_section in (w.open_face,w.open_body):
                open_section();a.update();self.assertTrue(w.shape_window.winfo_ismapped());self.assertGreater(w.shape_window.winfo_height(),130);self.assertGreater(w.models[0].canvas.winfo_height(),125)
                import tkinter as tk
                slider_page=w.shape_window.tabs.nametowidget(w.shape_window.tabs.select());slider_canvas=next(c for c in slider_page.winfo_children() if isinstance(c,tk.Canvas));self.assertTrue(slider_canvas.winfo_ismapped());self.assertGreater(slider_canvas.winfo_height(),140)
            w.open_face();a.update();w.face_options_btn.invoke();a.update();self.assertTrue(w.native_btn.winfo_ismapped());self.assertTrue(w.texture_only_btn.winfo_ismapped());self.assertFalse(w.shape_window.winfo_ismapped());w.face_options_btn.invoke();a.update();self.assertTrue(w.shape_window.winfo_ismapped())
    def test_one_editor_and_pending_paint_guard(self):
        w=self.w;a=self.a;f=self.f
        self.assertIs(a.workflows.open_character(self.ctx,f.c.row),w)
        from ftt.records.record_ui import RecordStudio
        r=RecordStudio(a,autoload=False);r.index=f.idx;r.root=f.root;r.selected=f.c.row
        self.assertIs(r.asset_workshop(),w)
        w.open_textures();res=next(r for r in w.character.resources if r.kind=='texture' and r.editable);w.tree.selection_set(str(w.character.resources.index(res)));w.inspect();w.paint_selected_texture();p=w.texture_painter
        p.doc.begin(2,(255,0,0),100);p.doc.segment((3,3),(3,3));p.doc.finish();self.assertTrue(p.dirty)
        self.assertFalse(w.save_project());self.assertIn('2D texture painting',w.status.get());self.assertFalse(a.world.project_characters)
        with patch('ftt.materials.texture_paint_ui.messagebox.askyesno',return_value=False):w.close();self.assertTrue(w.winfo_exists());self.assertTrue(p.winfo_exists())
        p.commit();self.assertFalse(p.winfo_exists());self.assertTrue(w.character.replacements);self.assertTrue(w.save_project());__import__('test_character_save').wait_save(w);self.assertIn(w.project_key,a.world.project_characters)
        r.close()
    def test_loading_and_pending_slider_action_state(self):
        w=self.w;f=Future();w.future=f;w.inspect()
        for button in (w.project_btn,w.playtest_btn,w.paint_btn,w.import_btn,w.remaster_btn,w.outfit_box,w.facegen_toggle,w.hair_btn,w.paint_3d_btn):self.assertTrue(button.instate(['disabled']),str(button))
        self.assertFalse(w.save_project());w.future=None;w.inspect();self.assertTrue(w.playtest_btn.instate(['!disabled']));self.assertTrue(w.outfit_box.instate(['!disabled']))
        self.assertTrue(w.project_btn.instate(['disabled']));w.shape_window.vars['Waist'].set(35);w.shape_window.changed('Waist',35);self.assertTrue(w.project_btn.instate(['!disabled']));w.shape_window.flush();self.assertEqual(w.character.shape_values['Waist'],35)

    def test_first_use_scope_and_preview_clarity(self):
        w=self.w;a=self.a
        w.open_textures();a.update()
        self.assertEqual(w.tree.heading('scope','text'),'Who is affected')
        self.assertIn('only',w.scope_hint.get())
        self.assertEqual(w.tree.item(w.tree.selection()[0],'values')[0],'This NPC')
        head=next(r for r in w.character.resources if r.label.startswith('Head texture'))
        w.tree.selection_set(str(w.character.resources.index(head)));w.inspect()
        self.assertTrue(w.paint_3d_btn.instate(['!disabled']))
        other=next(r for r in w.character.resources if r!=head and r.kind=='texture' and r.editable)
        w.tree.selection_set(str(w.character.resources.index(other)));w.inspect()
        self.assertTrue(w.paint_3d_btn.instate(['disabled']))
        self.assertTrue(w.paint_btn.instate(['!disabled']))
        w.scope_filter.set('Shared textures');w.fill_resources()
        self.assertTrue(w.tree.get_children());self.assertTrue(all(w.tree.item(i,'values')[0]=='Shared' for i in w.tree.get_children()))
        self.assertIn('ALL characters',w.edit_scope.get());self.assertTrue(w.paint_3d_btn.instate(['disabled']))
        w.open_textures();self.assertEqual(w.draft_status.get(),'No unsaved edits')
        w.shape_window.vars['Waist'].set(50);w.shape_window.changed('Waist',50)
        self.assertEqual(w.draft_status.get(),'Unsaved edits');w.shape_window.flush()
        w.model_status.set('FaceGen: reference fallback • 7 components • 4 warning(s)')
        self.assertIn('reference head',w.preview_status.get());self.assertNotIn('7 components',w.preview_status.get());self.assertIn('4 warning(s)',w.model_status.get())
        self.assertFalse(w.models[0].show_render_details)
        self.assertEqual(w.project_btn.cget('style'),'Accent.TButton');self.assertNotEqual(w.playtest_btn.cget('style'),'Accent.TButton')
