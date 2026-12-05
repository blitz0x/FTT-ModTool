import unittest
from copy import deepcopy
from core import World,Master,record,group,z,P,U,fields,walk,fid,export,PERSIST
from test_npc_design import NPCDesignTests as Fixture
from narrative import state,validate,allocate
from ftt.actors.npc_companion import configure,defaults,result_parts
from interiors import new_cell

class CompanionTests(unittest.TestCase):
    setUp=Fixture.setUp
    def setup_role(self):
        c=new_cell(self.w,'Home');self.w.interiors.append(c);self.d['placement']=dict(world=0,cell=c['slot'],x=4096,y=4096,z=8,angle=0)
        configure(self.d,state(self.w),defaults())
    def publish(self):
        out=self.root/'Companion.esp';export(self.w,self.m,out);return {r.id:r for r in walk(out.read_bytes())}
    def test_export_records(self):
        self.setup_role();r=self.d['companion'];recs=self.publish();f=lambda n:0x1000000|int(n);a=recs[f(self.key)];ref=recs[a.id+1];script=recs[f(self.d['event_script_id'])]
        self.assertEqual(a.fields()['SCRI'],fid(script.id));self.assertEqual([b for t,b in fields(script.data()) if t=='SCVR'],[z(v) for v in ('Waiting','FollowerSwitchAggressive','IsFollowingLong','CombatStyleRanged')]);self.assertEqual([U('<I12xB7x',b) for t,b in fields(script.data()) if t=='SLSD'],[(i,1) for i in range(1,5)]);self.assertTrue(ref.flags&PERSIST);self.assertEqual(ref.path[-1][0],8)
        self.assertEqual([U('<I',b)[0] for k,b in fields(a.data()) if k=='PKID'],[f(r[k]) for k in ('follow_package','wait_package','home_package')])
        follow=recs[f(r['follow_package'])];wait=recs[f(r['wait_package'])];self.assertEqual(U('<iiif',follow.fields()['PTDT']),(0,0x14,256,0.));self.assertEqual(U('<IIi',wait.fields()['PLDT']),(2,0,128));self.assertEqual(U('<B3xfIIIII',wait.fields()['CTDA']),(0,1.,53,ref.id,1,0,0))
        for k in ('recruit','wait','follow','trade','dismiss'):
            info=recs[f(r[k])+1];self.assertEqual(info.fields()['SCRO'],fid(ref.id));self.assertEqual(info.fields()['ANAM'],fid(a.id));self.assertEqual(info.fields()['SCDA'],dict(result_parts(k,ref.id,self.d['edid']+'_REF'))['SCDA'])
        self.assertEqual(recs[f(r['recruit'])+1].fields()['SCDA'],bytes.fromhex('15000a00720100730100020020301c000100c511070001006e010000001c0001005e100000'))
        self.assertEqual(recs[f(r['trade'])+1].fields()['SCDA'],bytes.fromhex('1c000100c811070001006e01000000'))
    def test_schedule_events_and_stable_ids(self):
        self.setup_role();s=state(self.w);r=deepcopy(self.d['companion']);sid=self.d['event_script_id'];q=allocate(s);s['quests'][q]=dict(edid='AQuest',name='A Quest',start=True,priority=50,stages=[dict(index=10,text='Progress',flag=0)],objectives=[],topics={})
        from ftt.narrative.quest_actions import parse_source
        from ftt.actors.npc_events import update
        update(s,self.key,'OnDeath',parse_source('SetStage AQuest 10',s));self.assertEqual(self.d['event_script_id'],sid)
        pkg=allocate(s);self.d['schedule']=[dict(id=pkg,type='Sandbox',day=-1,hour=-1,duration=24,target=['spawn'],radius=256,services=False,quest=None,stage=None)]
        c=defaults();c['distance']=512;configure(self.d,s,c);self.assertEqual(self.d['companion']['recruit'],r['recruit']);p=self.root/'test.json';self.w.save(p);self.assertEqual(World.load(p).narrative,s)
        recs=self.publish();f=lambda n:0x1000000|int(n);self.assertNotIn(f(r['home_package']),recs);self.assertEqual([U('<I',b)[0] for k,b in fields(recs[f(self.key)].data()) if k=='PKID'],[f(r['follow_package']),f(r['wait_package']),f(pkg)]);script=recs[f(sid)];self.assertIn(b'Begin OnDeath',script.fields()['SCTX']);self.assertEqual(script.fields()['SCRO'],fid(f(q)))
        configure(self.d,s,None);recs=self.publish();self.assertNotIn(f(r['quest']),recs);self.assertIn(('SCVR',z('Waiting')),list(fields(recs[f(sid)].data())));self.assertIn(b'Begin OnDeath',recs[f(sid)].fields()['SCTX'])
    def test_placement_and_conflicts(self):
        self.setup_role();self.d['placement']=None
        with self.assertRaisesRegex(ValueError,'Place companion'):self.publish()
        self.d['companion']['distance']=1
        with self.assertRaisesRegex(ValueError,'distance'):validate(self.w)
        self.d['companion']['distance']=256;self.d['merchant']={}
        # Nonempty merchant is incompatible; validate companion directly.
        self.d['merchant']={'stock':[]}
        from ftt.actors.npc_companion import validate as check
        with self.assertRaisesRegex(ValueError,'merchant'):check(self.d)
    def test_exterior_and_original_interior(self):
        self.setup_role();f=lambda n:0x1000000|int(n);self.d['placement']=dict(world=0,cell=-1,x=100,y=100,z=10,angle=0);ref=self.publish()[f(self.key)+1];self.assertTrue(ref.flags&PERSIST);self.assertEqual(ref.path[-2:],((6,fid(f(0x801))),(8,fid(f(0x801)))))
        self.d['placement']=dict(world=-1,cell=0x103,x=100,y=100,z=10,angle=0);ref=self.publish()[f(self.key)+1];self.assertEqual(ref.path[-2:],((6,fid(0x103)),(8,fid(0x103))))
    def test_dlc_slots(self):
        from dlc import load_data,SLOTS
        self.setup_role();s=state(self.w);p=self.root/'HonestHearts.esm';p.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,2,0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))],1)+group(0,'MISC',record('MISC',0x1000999,[('EDID',z('DLCStock'))])))
        self.m=load_data(self.root);self.d['inventory']=[dict(item=SLOTS['honesthearts.esm']<<24|0x999,count=2)];self.d.pop('outfit',None)
        recs=self.publish();f=lambda n:0x2000000|int(n);r=self.d['companion'];ref=f(self.key)+1;self.assertEqual(recs[f(r['trade'])+1].fields()['SCRO'],fid(ref));self.assertEqual(U('<B3xfIIIII',recs[f(r['wait_package'])].fields()['CTDA'])[3],ref);self.assertTrue(recs[ref].flags&PERSIST)
    def test_appearance_preserves_role(self):
        from test_project_npc_characters import IndependentNPCs
        from ftt.projects.project_characters import capture
        from ftt.projects.project_npc_characters import key
        from core import export_archive
        import zipfile
        f=IndependentNPCs();f.setUp();self.addCleanup(f.doCleanups);n=f.ids[0];c=f.character(n);c.replace(next(r for r in c.resources if r.editable),f.f.raw);f.w.project_characters[key(n)]=capture(c)
        s=state(f.w);d=s['npcs'][n];d['placement']=dict(world=0,cell=-1,x=100,y=100,z=10,angle=0);configure(d,s,defaults());seed=f.f.m.npc_records[d['base']];f.f.m.npc_records[d['base']]=next(walk(record('NPC_',seed.id,[*fields(seed.data()),('AIDT',bytes(20))])));out=f.f.root/'companion.zip';rep=export_archive(f.w,f.f.m,out)
        with zipfile.ZipFile(out) as a:rs=list(walk(a.read(rep['plugin'])))
        npc=next(r for r in rs if r.typ=='NPC_' and r.id&0xffffff==int(n));slot=npc.id&0xff000000;self.assertEqual(npc.fields()['SCRI'],fid(slot|int(d['event_script_id'])));self.assertEqual([U('<I',b)[0] for k,b in fields(npc.data()) if k=='PKID'],[slot|int(d['companion'][k]) for k in ('follow_package','wait_package','home_package')])
    def test_ui(self):
        import os
        from unittest.mock import patch
        from app import App
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        self.setup_role()
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.m;app.select_workflow(NARRATIVE);app.update();dlg=EditDialog(app.workflows.narrative_panel,'npcs',self.key);panel=dlg.roles_panel;dlg.npc_tabs.select(panel);app.update();self.assertTrue(panel.companion_body.winfo_viewable());panel.distance.set('384');panel.companion_lines['recruit'][1].set('Ready.');dlg.save();app.update();self.assertEqual(app.world.narrative['npcs'][self.key]['companion']['distance'],384);self.assertEqual(app.world.narrative['npcs'][self.key]['companion']['lines']['recruit'][1],'Ready.');app.undo_action();app.update();self.assertEqual(app.world.narrative['npcs'][self.key]['companion']['distance'],256)
