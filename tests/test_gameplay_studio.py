import json,os,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from copy import deepcopy
from ftt.gameplay.gameplay_catalog import builtin,load_reference,SCHEMA
from ftt.gameplay.gameplay_studio import candidate_script,open_studio
from narrative import state,validate
from core import World,export,walk,fid
import test_narrative

class GameplayTests(unittest.TestCase):
    def test_catalogue(self):
        rows=builtin();self.assertEqual(sum(r.compiler for r in rows),74);self.assertEqual(sum(r.source_backend for r in rows),17);self.assertEqual(sum(r.runtime=='implemented' for r in rows),53);self.assertEqual(sum(r.attachment_only for r in rows),10);self.assertTrue(all(r.runtime in ('unknown','implemented') for r in rows if not r.source_backend))
        with TemporaryDirectory() as d:
            p=Path(d)/'functions.json';r={'schema':SCHEMA,'revision':'a'*40,'functions':[{'name':'ExampleExtender','runtime':'implemented','aliases':['ExampleAlias']}]};p.write_text(json.dumps(r));row=load_reference(p)[0];self.assertFalse(row.compiler);self.assertIsNone(row.signature);self.assertEqual(row.aliases,('ExampleAlias',));r['functions'].append(r['functions'][0]);p.write_text(json.dumps(r));self.assertRaises(ValueError,load_reference,p)
    def test_create_export_roundtrip(self):
        f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups);w=f.w;s=state(w);before=deepcopy(s)
        updated,key=candidate_script(s,None,'Starting bonus','FTT_Bonus',True,'short Granted','If Granted == 0\nPlayer.AddItem Caps001 100\nSet Granted to 1\nEndIf');self.assertEqual(before,s);w.narrative=updated;validate(w)
        p=f.root/'gameplay.ftt';w.save(p);self.assertEqual(World.load(p).narrative,updated)
        # Fixture lacks Caps001; a variable-only script tests actual export without inventing game data.
        updated,key=candidate_script(updated,key,'','',False,'short Granted','Set Granted to 1');w.narrative=updated
        path=f.root/'gameplay.esp';export(w,f.m,path);recs=list(walk(path.read_bytes()));q=next(r for r in recs if r.typ=='QUST' and r.id&0xffffff==int(key));sc=next(r for r in recs if r.typ=='SCPT' and r.id&0xffffff==int(key)+1);self.assertEqual(q.fields()['SCRI'],fid(sc.id));self.assertIn(b'Set Granted to 1',sc.fields()['SCTX'])
        self.assertRaises(ValueError,candidate_script,updated,key,'','',False,'short Granted','ImaginaryExtender 1')
    def test_gui(self):
        from app import App
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                a.geometry('1100x700');a.update();s=open_studio(a);s.geometry('1100x700');a.update();self.assertIs(s,open_studio(a));self.assertEqual(len(s.nav_buttons),8)
                s.example();self.assertTrue(s.dirty());self.assertFalse(a.publish_ready());self.assertIsNotNone(s.check());s.body.delete('1.0','end');s.body.insert('1.0','Set Granted to 1');s.save();a.update();self.assertFalse(s.dirty());self.assertTrue(a.publish_ready());self.assertEqual(len(state(a.world)['quests']),1)
                s.show('Variables');self.assertEqual(len(s.var_tree.get_children()),1);s.show('Events & actions');s.show('Scripts');s.body.insert('end','\nFakeExtender');self.assertIsNone(s.check());self.assertIn('Unsupported command',s.status.get());
                with patch('ftt.gameplay.gameplay_studio.messagebox.askyesno',return_value=False):self.assertFalse(a.close_gameplay_studio());self.assertTrue(s.winfo_exists())
                a.world=World(size=1);self.assertIsNone(s.check());self.assertIn('Project changed',s.status.get());s.destroy()
            finally:a.destroy()
    def test_home_contents_scripts(self):
        from app import App
        from export_selection import plan
        with TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            a=App(Path(d)/'settings.json')
            try:
                a.geometry('1100x700');a.update();e=a.workflows.explorer('Contents');s=open_studio(a)
                s.example();self.assertFalse(e.script_rows)
                s.body.delete('1.0','end');s.body.insert('1.0','Set Granted to 1');s.save();first=s.key;iid='quests:'+first
                self.assertTrue(e.tree.exists(iid));self.assertEqual(e.tree.set(iid,'type'),'Gameplay script');self.assertEqual(e.tree.set(iid,'include'),'☑')
                s.new();s.name.set('Second script');s.example();s.body.delete('1.0','end');s.body.insert('1.0','Set Granted to 2');s.save();second=s.key
                e.tree.selection_set(iid);e.update_actions();self.assertTrue(e.remove_btn.instate(['!disabled']));e.open_selected();self.assertEqual(s.key,first)
                s.body.insert('end','\n; draft');self.assertTrue(s.dirty());e.tree.selection_set('quests:'+second)
                with patch('ftt.gameplay.gameplay_studio.messagebox.askyesno',return_value=False):e.open_selected()
                self.assertEqual(s.key,first);self.assertTrue(s.dirty());s.reload(force=True)
                e.tree.selection_set(iid)
                with patch('ftt.projects.project_explorer.messagebox.askyesno',return_value=True):e.toggle_include(e.tree,iid)
                self.assertEqual(e.tree.set(iid,'include'),'☐');self.assertEqual(e.story_tree.set(iid,'include'),'☐');self.assertIn('Excluded',e.loc_hint.get());filtered,_,errors=plan(a.world);self.assertFalse(errors);self.assertNotIn(first,state(filtered)['quests']);self.assertIn(second,state(filtered)['quests'])
                e.toggle_include(e.story_tree,iid);self.assertEqual(e.tree.set(iid,'include'),'☑')
                p=Path(d)/'test.ftt';a.world.save(p);a.world=World.load(p);e.refresh();self.assertTrue(e.tree.exists(iid));self.assertTrue(e.tree.exists('quests:'+second))
            finally:a.destroy()
