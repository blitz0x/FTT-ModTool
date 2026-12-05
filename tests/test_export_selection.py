import unittest,zipfile
from copy import deepcopy
from unittest.mock import patch
from core import walk,export_archive,export,World,node_count,U
from export_selection import plan
from multiworld import add,switch
from test_narrative import NarrativeTests

class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.f=f=NarrativeTests();f.setUp();self.addCleanup(f.doCleanups);self.w=f.w;self.m=f.m
    def archive(self):
        p=self.f.root/'selected.zip';report=export_archive(self.w,self.m,p)
        with zipfile.ZipFile(p) as a:blob=a.read(report['plugin'])
        self.assertEqual(U('<I',next(walk(blob)).fields()['HEDR'],4)[0],node_count(blob)-1)
        return report,list(walk(blob))
    def test_quest_and_npc_excluded(self):
        self.w.export_exclusions=['quests:'+self.f.q,'npcs:'+self.f.n];before=deepcopy(vars(self.w));r,recs=self.archive()
        self.assertFalse(any(x.typ in ('NPC_','ACHR','QUST','INFO','DIAL') for x in recs));self.assertEqual(vars(self.w),before);self.assertTrue(r['plugin'].endswith('.esp'))
    def test_block_speaker(self):
        self.w.export_exclusions=['npcs:'+self.f.n]
        with self.assertRaisesRegex(ValueError,'requires an excluded NPC'):self.archive()
    def test_block_placement(self):
        self.w.export_exclusions=['location:0']
        with self.assertRaisesRegex(ValueError,'placement is excluded'):self.archive()
    def test_primary_and_secondary_stable(self):
        self.w=add(self.w,'Other','Other',1);self.w.narrative['npcs'][self.f.n]['placement']['world']=1
        _,allrecs=self.archive();self.w.export_exclusions=['location:0'];r,recs=self.archive()
        self.assertEqual([x.id for x in recs if x.typ=='ACHR'],[x.id for x in allrecs if x.typ=='ACHR']);self.assertEqual(len([x for x in recs if x.typ=='WRLD']),1);self.assertEqual(len([x for x in recs if x.typ=='LAND']),1);self.assertEqual(r['world_count'],1)
    def test_primary_only_excluded_no_world(self):
        self.w.narrative['npcs'][self.f.n].update(clone=False,placement=None);self.w.export_exclusions=['location:0'];r,recs=self.archive()
        self.assertFalse(any(x.typ in ('WRLD','CELL','LAND') for x in recs));self.assertTrue(any(x.typ=='QUST' for x in recs));self.assertIsNone(r['arrival'])
    def test_original_area_block(self):
        self.w.narrative['npcs'][self.f.n]['placement'].update(world=-1,cell=0x103)
        self.w.export_exclusions=['original:cell:259'];self.assertTrue(plan(self.w,self.m)[2])
    def test_save_switch(self):
        self.w.export_exclusions=['quests:'+self.f.q];self.w=add(self.w,'Other','Other',1);p=self.f.root/'saved.json';self.w.save(p);self.assertEqual(switch(World.load(p),0).export_exclusions,self.w.export_exclusions)
    def test_ui_undo(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.workflows.refresh();a.update();e=a.workflows.home_explorer;key='npcs:'+self.f.n
        self.assertEqual(e.story_tree.set(key,'include'),'☑')
        with patch('ftt.projects.project_explorer.messagebox.askyesno',return_value=True):e.change_include(key)
        self.assertEqual(e.story_tree.set(key,'include'),'☐');self.assertEqual(e.tree.set('npc:project:'+self.f.n,'include'),'☐');a.undo_action();self.assertEqual(e.story_tree.set(key,'include'),'☑')
    def test_interiors_and_connections(self):
        from interiors import new_cell
        from test_door_network import door
        from ftt.travel.door_network import connect
        self.w.objects=[door(0)];c=new_cell(self.w,'Room');c['objects']=[door(0,4000,4000)];self.w.interiors.append(c);connect(self.w,self.m,(-1,0),(c['slot'],0))
        self.w.export_exclusions=['location:0:'+str(c['slot'])];r,recs=self.archive()
        self.assertFalse(any('XTEL' in x.fields() for x in recs if x.typ=='REFR'));self.assertTrue(any('travel connection' in x for x in r['export_warnings']));self.assertEqual(len(self.w.door_links),1)
    def test_mo2_resource_cleanup(self):
        from test_mo2_resources import ResourcePublishTests
        from ftt.projects.project_characters import key
        f=ResourcePublishTests();f.setUp();self.addCleanup(f.doCleanups)
        r,folder,plugin=f.publish();self.assertGreater(r['published_resources'],0)
        f.w.export_exclusions=['npc:'+key(f.f.c)];r,folder2,plugin2=f.publish()
        self.assertEqual((folder,plugin),(folder2,plugin2));self.assertEqual(r['published_resources'],0);self.assertGreater(r['removed_resources'],0);self.assertTrue(f.w.project_characters)
    def test_shared_body_assets_filtered(self):
        from test_shared_bodies import SharedBodyTests
        f=SharedBodyTests();f.setUp();self.addCleanup(f.doCleanups)
        self.w=World(size=1,shared_bodies={'female':f.saved()},export_exclusions=['shared:female']);self.m=f.f.m
        r,_=self.archive();self.assertNotIn('shared_body_assets',r);self.assertIn('female',self.w.shared_bodies)
