import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from ftt.narrative.voice_rights import review_audio, SHARING, OPTIONAL
from portable_release import readme
from app import App

def project(npcs=None,quests=None,excluded=()):
    return SimpleNamespace(narrative={'npcs':npcs or {},'quests':quests or {}}, export_exclusions=list(excluded))

class VoiceRightsTests(unittest.TestCase):
    def test_no_audio_no_gate_even_with_assignment(self):
        ask=Mock(return_value=False)
        self.assertTrue(review_audio(project({'1':{'cloned_voice':'legacy'}}),None,ask))
        ask.assert_not_called()
    def test_existing_audio_paths_require_confirmation(self):
        for w in [project({'1':{'role_voice':{'merchant':{'wav':'legacy'}}}}),project({'1':{'inherited_voice':{'1':{}}}}),project({'1':{'private_voice':{'takes':{}}}}),project(quests={'1':{'topics':{'2':{'voice_audio':{'wav':'legacy'}}}}})]:
            with self.subTest(w=w):
                ask=Mock(return_value=False)
                self.assertFalse(review_audio(w,None,ask));ask.assert_called_once()
                text=ask.call_args.args[1]
                self.assertIn('cannot verify',text);self.assertIn('Do not publish',text);self.assertIn('project files',text)
                ask.return_value=True;self.assertTrue(review_audio(w,None,ask))
    def test_ui_unfiltered_review(self):
        obj=SimpleNamespace(world=project({'1':{'role_voice':{'x':1}}}))
        with patch('app.messagebox.askyesno',return_value=False) as ask:
            self.assertFalse(App.confirm_export_selection(obj,None));ask.assert_called_once()
    def test_ui_filtered_review(self):
        obj=SimpleNamespace(world=project({'1':{'role_voice':{'x':1}}},excluded=['npcs:1']))
        with patch('background_publish.run_project_check',return_value=(project(),[],[])),patch('app.messagebox.askyesno',return_value=False) as ask:
            self.assertTrue(App.confirm_export_selection(obj,None));ask.assert_not_called()
        with patch('background_publish.run_project_check',return_value=(obj.world,[],[])),patch('app.messagebox.askyesno',return_value=False) as ask:
            self.assertFalse(App.confirm_export_selection(obj,None));ask.assert_called_once()
    def test_distribution_readme(self):
        report={'package_manifest':{'plugin':'Example.esp','editor_version':'preview','required_masters':[],'archive_sha256':'test'}}
        self.assertNotIn(SHARING,readme(report))
        report['voice_assets']=1;self.assertIn(SHARING,readme(report))
        self.assertIn('optional',OPTIONAL)

if __name__=='__main__':unittest.main()
