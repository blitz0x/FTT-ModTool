import unittest,zipfile
from core import record,group,fields,fid,z,P,U,walk,Master,World,export,export_archive
from narrative import state,allocate
from test_core import Tests as Fixture
from original_npcs import guard
from ftt.actors.npc_stats import defaults
from ftt.actors.npc_behavior import defaults as behavior_defaults

class OriginalNPCTests(unittest.TestCase):
    def setUp(self):
        f=Fixture();f.setUp();self.addCleanup(f.tearDown);self.root=f.root
        p=f.m.path
        self.parts=[('EDID',z('OriginalActor')),('FULL',z('Original Actor')),('ACBS',P('<I',2)+bytes(20)),('SNAM',P('<Ib3x',0x345,1)),('INAM',fid(0x345)),('RNAM',fid(0x123)),('SCRI',fid(0x124)),('CNTO',P('<Ii',0x345,1)),('AIDT',bytes(20)),('PKID',fid(0x125)),('PKID',fid(0x126)),('DATA',P('<i',100)+bytes([5]*7)),('DNAM',bytes(28)),('HCLR',bytes(4)),('NAM7',b'opaque')]
        p.write_bytes(p.read_bytes()+group(0,'NPC_',record('NPC_',0x777,self.parts,0x400)))
        self.m=Master(p);self.w=World(size=1);s=self.w.narrative=state(self.w);self.k=allocate(s);self.d=s['npcs'][self.k]=dict(edid='OriginalActor',name='Edited Actor',base=0x777,clone=False,origin='override',placement=None)
    def output(self):
        p=self.root/'Original.esp';export(self.w,self.m,p);return list(walk(p.read_bytes()))
    def test_preserve_original(self):
        self.d['stats']=defaults(self.m.npc_records[0x777]);self.d['stats']['health']=321
        self.d['behavior']=behavior_defaults(self.m.npc_records[0x777]);self.d['behavior']['energy']=50
        rs=self.output();npcs=[r for r in rs if r.typ=='NPC_'];self.assertEqual(len(npcs),1);r=npcs[0];self.assertEqual(r.id,0x777);self.assertEqual(r.flags,0x400);self.assertFalse(any(r.typ=='ACHR' for r in rs));new=list(fields(r.data()));self.assertEqual([x for x in new if x[0] in ('SCRI','PKID','INAM','CNTO','SNAM','NAM7')],[x for x in self.parts if x[0] in ('SCRI','PKID','INAM','CNTO','SNAM','NAM7')]);self.assertEqual(U('<i',r.fields()['DATA'])[0],321);self.assertEqual(r.fields()['AIDT'][2],50);self.assertEqual(r.fields()['FULL'],z('Edited Actor'))
        p=self.root/'Save.json';self.w.save(p);self.assertEqual(World.load(p).narrative,self.w.narrative)
    def test_explicit_clear_factions(self):
        self.d['factions']=[];r=next(r for r in self.output() if r.typ=='NPC_');self.assertNotIn('SNAM',r.fields())
    def test_block_later_override(self):
        from dlc import load_data
        p=self.root/'DeadMoney.esm';p.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,2,0x800)),('MAST',z('FalloutNV.esm')),('DATA',bytes(8))],1)+group(0,'NPC_',record('NPC_',0x777,self.parts)))
        m=load_data(self.root);self.assertEqual(m.npc_override_sources[0x777],p.name)
        with self.assertRaisesRegex(ValueError,'later loaded override'):guard(m,0x777)
    def test_duplicate_and_placement_rejected(self):
        from narrative import validate
        s=state(self.w);k=allocate(s);s['npcs'][k]=dict(self.d)
        with self.assertRaisesRegex(ValueError,'Duplicate original'):validate(self.w)
        del s['npcs'][k];self.d['placement']=dict(world=0,cell=-1,x=0,y=0,z=0,angle=0)
        with self.assertRaisesRegex(ValueError,'Only new NPCs'):validate(self.w)
    def test_appearance_and_current_stats_merge(self):
        from ftt.projects.project_npc_characters import key,configure,row_for
        from ftt.projects.project_characters import capture
        from records import Index
        from ftt.characters.character_workshop import Character
        from meshes import MeshLibrary
        k=key(self.k);idx=Index([self.m.path]);c=configure(Character(idx,row_for(idx,self.w,k),MeshLibrary(self.root)),self.w,self.m,k);c.hair_color=(200,100,50);d=capture(c);self.assertFalse(d['error'],d['error']);self.w.project_characters[k]=d;self.d['stats']=defaults(self.m.npc_records[0x777]);self.d['stats']['health']=777
        p=self.root/'Original.zip';rep=export_archive(self.w,self.m,p)
        with zipfile.ZipFile(p) as a:rs=list(walk(a.read(rep['plugin'])))
        r=next(r for r in rs if r.typ=='NPC_');self.assertEqual(r.id,0x777);self.assertEqual(r.fields()['HCLR'][:3],bytes((200,100,50)));self.assertEqual(U('<i',r.fields()['DATA'])[0],777);self.assertEqual(r.fields()['SCRI'],fid(0x124));self.assertEqual(len([x for x in rs if x.typ=='NPC_']),1)
    def test_ui_original_mode(self):
        import os
        from unittest.mock import patch
        from app import App
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();panel=a.workflows.narrative_panel;dlg=EditDialog(panel,'npcs',self.k);a.update();self.assertEqual(dlg.current_origin(),'override');self.assertEqual(dlg.npc_tabs.tab(2,'state'),'disabled');self.assertEqual(dlg.npc_tabs.tab(7,'state'),'disabled');self.assertEqual(dlg.npc_tabs.tab(4,'state'),'normal');dlg.vars['name'].set('Renamed');dlg.save();a.update();self.assertEqual(self.w.narrative['npcs'][self.k]['name'],'Renamed');self.assertNotIn('factions',self.w.narrative['npcs'][self.k]);a.undo_action();a.update();self.assertEqual(a.world.narrative['npcs'][self.k]['name'],'Edited Actor')

    def test_migrate_existing_appearance(self):
        import os
        from unittest.mock import patch
        from app import App
        from workflows import NARRATIVE
        from records import Index
        from ftt.characters.character_workshop import Character
        from meshes import MeshLibrary
        from ftt.projects.project_characters import capture
        from copy import deepcopy
        idx=Index([self.m.path]);c=Character(idx,idx.by_key[('falloutnv.esm',0x777)],MeshLibrary(self.root));c.hair_color=(20,40,60);draft=capture(c);self.assertFalse(draft['error']);self.w.project_characters['falloutnv.esm:000777']=draft
        candidate=deepcopy(self.w.narrative);self.w.narrative={}
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();a.workflows.narrative_panel.commit(candidate,'Original actor override',self.w)
        saved=self.w.project_characters['project:'+self.k];self.assertEqual(saved['token'],draft['token']);self.assertNotIn('falloutnv.esm:000777',self.w.project_characters)
        p=self.root/'Migration.zip';rep=export_archive(self.w,self.m,p)
        with zipfile.ZipFile(p) as a:rs=list(walk(a.read(rep['plugin'])))
        r=next(r for r in rs if r.typ=='NPC_');self.assertEqual(r.id,0x777);self.assertEqual(r.fields()['HCLR'][:3],bytes((20,40,60)))
    def test_mixed_clone_and_override_multiworld(self):
        from multiworld import add
        s=state(self.w);k=allocate(s);s['npcs'][k]=dict(edid='NewActor',name='Clone',base=0x777,clone=True,origin='template',placement=None)
        w=add(self.w,'Second','Second',1);p=self.root/'Mixed.zip';rep=export_archive(w,self.m,p)
        with zipfile.ZipFile(p) as a:rs=list(walk(a.read(rep['plugin'])))
        actors={r.id:r for r in rs if r.typ=='NPC_'};self.assertEqual(set(actors),{0x777,0x1000000|int(k)});self.assertIn('SCRI',actors[0x777].fields());self.assertNotIn('SCRI',actors[0x1000000|int(k)].fields())
