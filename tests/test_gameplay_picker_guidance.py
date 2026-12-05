import os,unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from ftt.gameplay.target_guidance import guidance,empty_message,OBJECTS,ACTORS,ORIGINAL
from reference_script import INTERACTIONS
from ftt.gameplay.gameplay_examples import EXAMPLES
from ftt.gameplay.script_reference_picker import ReferenceTargetPicker
from ftt.gameplay.arrival_destination_ui import ArrivalDestinationPicker

class PickerGuidanceTests(unittest.TestCase):
    def test_all_commands_and_templates(self):
        for cmd in (*INTERACTIONS,None):
            g=guidance(cmd)
            self.assertIn(ORIGINAL,g.scopes)
            self.assertTrue(g.confirm and g.prompt and g.empty)
            self.assertIn('Clear the search',empty_message(g,g.scopes[0],'bad',True))
        for e in EXAMPLES:
            if '{actor}' in e.action:
                g=guidance(e.target_command or 'AddItem')
                self.assertEqual(g.scopes[0],OBJECTS if e.target_command=='MoveTo' else ACTORS)
    def test_empty_states_and_gallery(self):
        from app import App
        from ftt.gameplay.gameplay_studio import open_studio
        from ftt.narrative.quest_item_picker import QuestItemPicker
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                a.update();s=open_studio(a);a.update();g=s.open_examples();a.update();g.search.set('Skip optional tutorial');a.update()
                self.assertEqual(g.load_button.cget('text'),'Choose destination & load');g.load();a.update()
                p=next(w for w in g.winfo_children() if isinstance(w,ArrivalDestinationPicker));self.assertIn('player arrives',p.title());self.assertIn('Game setup',p.note.get());self.assertTrue(p.project_button.instate(['disabled']));self.assertTrue(p.map_button.instate(['disabled']));p.close();a.update()
                g.search.set('Field medic');a.update();self.assertEqual(g.load_button.cget('text'),'Choose character & load');g.load();a.update();p=next(w for w in g.winfo_children() if isinstance(w,ReferenceTargetPicker));self.assertEqual(p.scope.get(),ACTORS);self.assertIn('Create and place an NPC',p.status.get());p.destroy();g.destroy();a.update()
                p=ReferenceTargetPicker(s,a,lambda k:None,command='Lock');self.assertIn('doors',p.status.get());p.query.set('nonexistent');self.assertIn('Clear the search',p.status.get());p.destroy()
                p=QuestItemPicker(s,None,lambda k:None);a.update();self.assertTrue(p.choose_button.instate(['disabled']));self.assertIn('Game setup',p.status.cget('text'));p.destroy()
            finally:a.destroy()
    def test_shared_model_and_event_empty_states(self):
        from app import App
        from asset_visuals import choose_asset
        from ftt.gameplay.gameplay_studio import open_studio
        from ftt.gameplay.gameplay_events import KINDS
        from tkinter import ttk
        def widgets(w):
            for c in w.winfo_children():yield c;yield from widgets(c)
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                a.update();p=choose_asset(a,a,[],lambda k:None,title='Choose a house');a.update()
                labels=[str(w.cget('text')) for w in widgets(p) if isinstance(w,ttk.Label)]
                self.assertTrue(any('No eligible models' in t for t in labels),labels)
                use=next(w for w in widgets(p) if isinstance(w,ttk.Button) and w.cget('text')=='Use selected model');self.assertTrue(use.instate(['disabled']));p.destroy();a.update()
                s=open_studio(a);a.update();s.visual.event_dialog();p=s.visual.dialog;p.kind.set(KINDS[2]);p.build();a.update();self.assertTrue(any('No project quests' in str(w.cget('text')) for w in widgets(p) if isinstance(w,ttk.Label)));p.destroy()
            finally:a.destroy()
    def test_select_original_and_filter(self):
        from app import App
        import test_scripted_travel
        f=test_scripted_travel.TravelTests();f.setUp();self.addCleanup(f.doCleanups)
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(f.f.root/'settings.json')
        try:
            a.world=f.w;a.game_master=f.f.m;a.update();out=[];p=ReferenceTargetPicker(a,a,out.append,command='MoveTo');a.update();self.assertTrue(p.use.instate(['disabled']));p.change_scope(ORIGINAL);a.update();self.assertTrue(p.tree.exists(f.f.orig));self.assertFalse(p.tree.exists(f.f.actor));p.tree.selection_set(f.f.orig);a.update();self.assertFalse(p.use.instate(['disabled']));self.assertIn('Selected:',p.selected.get());p.choose();self.assertEqual(out,[f.f.orig])
        finally:a.destroy()
