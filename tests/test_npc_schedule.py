import os,unittest,zipfile
from unittest.mock import patch
from core import P,U,fid,z,record,group,walk,fields,World,export,export_archive
from narrative import allocate,condition,require_empty_location
from test_npc_design import NPCDesignTests as Fixture
from ftt.actors.npc_schedule import warnings,hours
from multiworld import add,switch,STRIDE
from interiors import new_cell

def row(s,**kw):return dict(id=allocate(s),type='Sandbox',day=-1,hour=-1,duration=24,target=['spawn'],radius=512,services=False,quest=None,stage=None)|kw
class ScheduleTests(unittest.TestCase):
    setUp=Fixture.setUp
    def prepare(self):
        s=self.w.narrative;self.d['placement']=dict(world=0,cell=-1,x=100,y=100,z=0,angle=0);self.w.interiors.append(new_cell(self.w,'Bedroom'));q=allocate(s);s['quests'][q]=dict(edid='QuestSchedule',name='Quest',priority=50,start=True,stages=[dict(index=10,flag=0,text='Start')],objectives=[],topics={});self.d['schedule']=[row(s,type='Sleep',hour=22,duration=8,target=['interior',0,0],radius=0),row(s,type='Eat',hour=6,duration=1),row(s,type='Work (sandbox)',hour=7,duration=10,target=['exterior',0,0,0],radius=0,services=True,quest=q,stage=10),row(s)];return q
    def test_export_roundtrip_order_conditions(self):
        q=self.prepare();p=self.root/'schedule.json';self.w.save(p);w=World.load(p);self.assertEqual(w.narrative,self.w.narrative);out=self.root/'schedule.esp';report=export(w,self.m,out);rs=list(walk(out.read_bytes()));n=next(r for r in rs if r.typ=='NPC_');packs={r.id:r for r in rs if r.typ=='PACK'};ids=[0x1000000|int(r['id']) for r in self.d['schedule']];self.assertEqual([U('<I',b)[0] for k,b in fields(n.data()) if k=='PKID'],ids);self.assertEqual(set(packs),set(ids));sleep,eat,work,fallback=[packs[i].fields() for i in ids];self.assertEqual(sleep['PKDT'],P('<IBxHH2x',0,4,0,0));self.assertEqual(sleep['PSDT'],P('<bbbbI',-1,-1,0,22,8));self.assertEqual(sleep['PLDT'],P('<IIi',1,0x1004000,0));self.assertEqual(eat['PTDT'],P('<iiif',2,18,1,0.));self.assertEqual(work['PKDT'],P('<IBxHH2x',1,12,0,3));self.assertEqual(work['CTDA'],condition(58,0x1000000|int(q),10));self.assertEqual(fallback['PSDT'],P('<bbbbI',-1,-1,0,-1,0));self.assertTrue(all(t in sleep for t in ('POBA','POEA','POCA')));self.assertTrue(report['npc_schedule_warnings']);self.assertEqual(len(hours(self.d['schedule'][0])),56)
    def test_multiworld_dlc_targets(self):
        from test_location_sources import LocationSourceTests
        from dlc import load_data,SLOTS
        from original_locations import include
        LocationSourceTests.write(self,'HonestHearts.esm',['FalloutNV.esm'],LocationSourceTests.cell_group(self,0x01000400,name='DLC room'));m=load_data(self.root);cid=SLOTS['honesthearts.esm']<<24|0x400;include(self.w,m,cid);w=add(self.w,'Second','Second',1);w.interiors.append(new_cell(w,'Second room'));s=w.narrative;d=s['npcs'][self.key];d['schedule']=[row(s,type='Travel',target=['interior',1,0],radius=0,hour=7,duration=3),row(s,type='Sleep',target=['original',cid],radius=0,hour=22,duration=8)];out=self.root/'schedule.zip';rep=export_archive(w,m,out)
        with zipfile.ZipFile(out) as a:rs=list(walk(a.read(rep['plugin'])))
        packs=[r for r in rs if r.typ=='PACK'];self.assertEqual([U('<IIi',r.fields()['PLDT']) for r in packs],[(1,0x02004000+STRIDE,0),(1,0x01000400,0)]);self.assertEqual([b for k,b in fields(rs[0].data()) if k=='MAST'],[z('FalloutNV.esm'),z('HonestHearts.esm')]);self.assertFalse(any(r.id==0x01000400 for r in rs));self.assertIn('no authored door route',' '.join(warnings(d,w,m))) if d.get('placement') else None
    def test_invalid_atomic_and_remove(self):
        self.prepare();out=self.root/'Schedule.esp';export(self.w,self.m,out);old=out.read_bytes();r=self.d['schedule'][0]
        for key,val in [('duration',0),('target',['interior',0,99]),('id',self.key),('day',9),('stage',10)]:
            prev=r[key];r[key]=val
            with self.assertRaises(ValueError):export(self.w,self.m,out)
            self.assertEqual(out.read_bytes(),old);r[key]=prev
        with self.assertRaisesRegex(ValueError,'schedule'):require_empty_location(self.w,0,0)
        self.d['schedule'].reverse();self.assertTrue(any('shadowed' in t for t in warnings(self.d,self.w,self.m)))
    def test_ui_save_undo_reopen(self):
        from app import App
        from narrative_ui import EditDialog
        from workflows import NARRATIVE
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();dlg=EditDialog(a.workflows.narrative_panel,'npcs',self.key);p=dlg.schedule_panel;dlg.npc_tabs.select(7);a.update();self.assertTrue(p.tree.winfo_viewable());p.vars['type'].set('Sleep');p.vars['hour'].set('22:00');p.controls();p.vars['duration'].set('8');p.add();a.update();p.vars['type'].set('Sandbox');p.vars['hour'].set('Any time');p.controls();p.add();a.update();p.move(-1);a.update();dlg.save();a.update();rs=a.world.narrative['npcs'][self.key]['schedule'];self.assertEqual([r['type'] for r in rs],['Sandbox','Sleep']);self.assertNotEqual(rs[0]['id'],rs[1]['id']);a.undo_action();a.update();self.assertNotIn('schedule',a.world.narrative['npcs'][self.key]);a.redo_action();a.update();dlg=EditDialog(a.workflows.narrative_panel,'npcs',self.key);p=dlg.schedule_panel;self.assertEqual(p.rows,rs);dlg.destroy()
    def test_appearance_preserves_latest_packages(self):
        from ftt.projects.project_npc_characters import key,configure,row_for
        from ftt.projects.project_characters import capture
        from records import Index
        from ftt.characters.character_workshop import Character
        from meshes import MeshLibrary
        s=self.w.narrative;self.d['schedule']=[row(s)];k=key(self.key);idx=Index([self.m.path]);c=configure(Character(idx,row_for(idx,self.w,k),MeshLibrary(self.root)),self.w,self.m,k);c.hair_color=(200,100,50);d=capture(c);self.assertFalse(d['error'],d['error']);self.w.project_characters[k]=d;self.d['schedule'].insert(0,row(s,type='Sleep',hour=22,duration=8));out=self.root/'schedule.zip';rep=export_archive(self.w,self.m,out)
        with zipfile.ZipFile(out) as a:r=next(r for r in walk(a.read(rep['plugin'])) if r.typ=='NPC_')
        self.assertEqual(r.fields()['HCLR'][:3],bytes((200,100,50)));self.assertEqual([U('<I',b)[0] for k,b in fields(r.data()) if k=='PKID'],[0x1000000|int(x['id']) for x in self.d['schedule']])
