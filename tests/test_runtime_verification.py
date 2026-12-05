import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from unittest.mock import patch
from core import World,export_archive
from multiworld import add,switch
from runtime_verification import fingerprint, record_result, latest, history_text, cases
from ftt.projects.project_readiness import inspect
from ftt.narrative.quest_builder import build
import test_narrative

class RuntimeVerificationTests(unittest.TestCase):
    def setUp(self):
        f=self.f=test_narrative.NarrativeTests();f.setUp();self.addCleanup(f.doCleanups)
        self.w=f.w;self.m=f.m
    def test_evidence_persistence_and_revision(self):
        w=add(self.w,'Second','Second',size=1); rev=fingerprint(w)
        self.assertEqual(rev,fingerprint(switch(w,0)))
        case=cases(w,w)[0]
        record_result(w,case,rev,'0.8.87','MO2 test A','Fail','Save would not load')
        record_result(w,case,rev,'0.8.87','MO2 test A','Pass','Loaded and plugin appeared')
        self.assertEqual(rev,fingerprint(w));self.assertEqual(latest(w.runtime_results,rev,'0.8.87','MO2 test A')[case['id']]['status'],'Pass')
        self.assertEqual(len(w.runtime_results),2);self.assertFalse(latest(w.runtime_results,rev,'0.8.88','MO2 test A'))
        self.assertFalse(latest(w.runtime_results,rev,'0.8.87','MO2 test B'))
        p=self.f.root/'project.json';switch(w,0).save(p);reopened=World.load(p);reopened.validate();self.assertEqual(w.runtime_results,reopened.runtime_results)
        reopened.narrative['quests'][self.f.q]['name']='Revised';self.assertNotEqual(rev,fingerprint(reopened));self.assertIn('Save would not load',history_text(reopened.runtime_results))
    def test_no_fabricated_status_and_validation(self):
        r=inspect(self.w,self.m,rehearse=True);self.assertTrue(r['build']);self.assertTrue(r['runtime_cases']);self.assertEqual(self.w.runtime_results,[])
        c=r['runtime_cases'][0]
        for label,status,actual in [('', 'Pass','OK'),('A','Not run','OK'),('A','Pass','')]:
            with self.assertRaises(ValueError):record_result(self.w,c,r['revision'],'0.8.87',label,status,actual)
        self.assertEqual(self.w.runtime_results,[])
    def test_guided_rewards(self):
        self.w.narrative,q=build(self.w,'Reward test',self.f.n,'Speak','Help?','Yes','Done','Thanks',125,master=self.m,markers=True)
        r=inspect(self.w,self.m);reward=next(c for c in r['runtime_cases'] if c['id']=='reward:'+q)
        self.assertIn('125 XP and 0 caps',reward['expected']);self.assertIn('repeated completion',reward['expected'])
        self.assertIn('markers:'+q,{c['id'] for c in r['runtime_cases']})
    def test_excluded_appearance_and_globals(self):
        w=self.w;w.project_characters={'falloutnv.esm:000777':{'name':'Original NPC'},'project:7':{'name':'Clone'}}
        w.export_exclusions=['npc:falloutnv.esm:000777'];selected=deepcopy(w);selected.project_characters.pop('falloutnv.esm:000777');selected.shared_bodies={'female':{}}
        rows={c['id']:c for c in cases(w,selected)}
        self.assertIn('default equipment',rows['appearance:falloutnv.esm:000777']['expected']);self.assertIn('individual',rows['appearance:project:7']['expected'].lower());self.assertIn('fitted armor',rows['global:female']['expected'])
    def test_evidence_does_not_change_plugin(self):
        from core import export
        p=self.f.root/'a.esp';export(self.w,self.m,p);before=p.read_bytes()
        record_result(self.w,cases(self.w,self.w)[0],fingerprint(self.w),'0.8.87','A','Blocked','Not installed')
        export(self.w,self.m,p);self.assertEqual(before,p.read_bytes())
    def test_ui_record_and_reload(self):
        from app import App
        from workflows import NARRATIVE
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update()
        win=a.workflows.narrative_panel.readiness();a.update();win.build_label.set('Test A');win.runtime_tree.selection_set('launch');win.select_runtime();a.update()
        win.outcome.set('Blocked');win.observed.insert('1.0','Game not installed in test environment')
        with patch.object(a,'queue_project_autosave') as queue,patch.object(a,'autosave',side_effect=AssertionError('sync autosave')):win.record_runtime();queue.assert_called_once()
        self.assertEqual(win.runtime_tree.set('launch','status'),'Blocked');self.assertIn('Game not installed',win.history.get('1.0','end'))
        win.refresh();self.assertEqual(win.runtime_tree.set('launch','status'),'Blocked');win.build_label.set('Test B');self.assertEqual(win.runtime_tree.set('launch','status'),'Not run');win.destroy()
    def test_old_project_loads_without_evidence(self):
        import json
        p=self.f.root/'old.json';data=deepcopy(vars(self.w));data.pop('runtime_results');p.write_text(json.dumps(data));w=World.load(p);w.validate();self.assertEqual(w.runtime_results,[])
    def test_normal_exit_flushes_evidence(self):
        from app import App
        from session import load_session
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        a.project=self.f.root/'evidence.json';self.assertTrue(a.autosave())
        w=a.world;record_result(w,cases(w,w)[0],fingerprint(w),'0.8.87','Test A','Blocked','No NVForever runtime');a.queue_project_autosave()
        self.assertEqual(World.load(a.project).runtime_results,[]);a.close()
        self.assertEqual(World.load(a.project).runtime_results,w.runtime_results);self.assertEqual(load_session(a.session_path)['world']['runtime_results'],w.runtime_results)
    def test_cross_location_cases(self):
        from test_door_network import door
        from interiors import new_cell
        from multiworld import connect
        w=self.w;first=new_cell(w,'First room');first['objects']=[door(0,4000,4000)];w.interiors.append(first)
        w=add(w,'Second','Second',size=1);second=new_cell(w,'Second room');second['objects']=[door(0,4000,4000)];w.interiors.append(second)
        # The synthetic narrative fixture lacks a DOOR asset; the case generator only needs the stored endpoints.
        w.cross_links=[dict(a=[0,first['slot'],0],b=[1,second['slot'],0])]
        row=next(c for c in cases(w,w) if c['id'].startswith('cross:'));self.assertIn('First room',row['title']);self.assertIn('Second room',row['title'])
