import unittest
import tkinter as tk
from tkinter import ttk, font
from wizard_steps import WizardSteps
from design_ui import configure_theme, SELECT, SUCCESS, MUTED
import test_companion_wizard
import test_home_wizard_polish
import test_npc_creation_wizard
import test_quest_polish

class WizardStepTests(unittest.TestCase):
    def test_shared_rail(self):
        root=tk.Tk();self.addCleanup(root.destroy);configure_theme(root);root.geometry('680x260')
        names=('Identity','Clothing','Equipment','Combat','Stats','Factions','Commands','Services','Routine','Placement','Review')
        w=WizardSteps(root,names);w.pack(fill='x');w.show(4);root.update()
        self.assertEqual(len(w.labels),11);self.assertEqual(int(w.labels[-1].grid_info()['row']),1)
        self.assertEqual(w.labels[0]['fg'],SUCCESS);self.assertEqual(w.labels[4]['bg'],SELECT);self.assertEqual(w.labels[5]['fg'],MUTED)
        self.assertEqual(float(w.progress['value']),5)
        for lab in w.labels:self.assertGreaterEqual(lab.winfo_width(),font.Font(font=lab['font']).measure(lab['text']))
        w.set_names(('Identity','Equipment','Review'));w.show(1);root.update();self.assertEqual(len(w.labels),3);self.assertEqual(float(w.progress['maximum']),3)
        w.show(0);self.assertEqual(w.labels[1]['fg'],MUTED)
    def test_home_states_and_reset(self):
        fixture=test_home_wizard_polish.HomeWizardPolish();fixture.setUp();self.addCleanup(fixture.doCleanups);fixture.test_progress_and_revalidation()
    def test_companion_identity_and_compact_review(self):
        fixture=test_companion_wizard.CompanionWizardTests();fixture.setUp();self.addCleanup(fixture.doCleanups);a,p=fixture.app();d=p.new_companion();a.update();d.geometry('800x600');a.update()
        d.vars['name'].set('');d.guide_next.invoke();self.assertEqual(d.guide_page,0);self.assertIn('name',d.guide_note['text'])
        d.vars['name'].set('Rail test');d.guide_next.invoke();a.update();self.assertEqual(d.guide_page,1);self.assertEqual(d.steps_ui.labels[0]['fg'],SUCCESS)
        d.detailed.set(True);d.change_detail();d.guide_show(d.guide_indices.index(10));a.update();self.assertEqual(len(d.steps_ui.labels),len(d.guide_indices));self.assertTrue(d.save_button.winfo_viewable());self.assertGreater(d.save_button.winfo_width(),50)
        d.toggle_guide();a.update();self.assertFalse(d.steps_ui.winfo_ismapped());d.toggle_guide();a.update();self.assertTrue(d.steps_ui.winfo_ismapped());d.destroy()
    def test_npc_advanced_and_back(self):
        fixture=test_npc_creation_wizard.CreationJourney();fixture.setUp();self.addCleanup(fixture.doCleanups);a=fixture.app();from workflow_wizards import open_task
        d=open_task(a,'npc');a.update();d.vars['name'].set('Rail test');d.next_page();self.assertEqual(d.steps_ui.labels[0]['fg'],SUCCESS);d.guide_show(0);self.assertEqual(d.steps_ui.labels[1]['fg'],MUTED);d.toggle_guide();a.update();self.assertFalse(d.steps_ui.winfo_ismapped());d.toggle_guide();a.update();self.assertTrue(d.steps_ui.winfo_ismapped());d.destroy()
