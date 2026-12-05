import unittest
from core import World,export,walk,U,P,z
from records import Patch,Index
from ftt.projects.project_records import prepare,draft
from ftt.actors.actor_placement import BASE,catalog
from world_records import attach
from interiors import new_cell
from multiworld import add
from ftt.records.record_lists import dumps
from ftt.records.record_usage import report
from asset_browser import Catalog
from interior_assets import InteriorCatalog
from test_record_actors import ActorRecordTests

class PlacementTests(unittest.TestCase):
    def setUp(self):
        self.f=ActorRecordTests();self.f.setUp();self.addCleanup(self.f.doCleanups);self.m=self.f.m;self.idx=self.f.idx;self.root=self.f.root
    def setup_world(self,dlc=False):
        p=Patch();b=p.stage(self.idx,self.f.row(0x30A),{'EDID':'CustomCreature'},True);c=p.stage(self.idx,self.f.row(0x30B),{'EDID':'CustomNPCPool','entries':dumps([['00000309',1,1]])},True);d=p.stage(self.idx,self.f.row(0x30C),{'EDID':'CustomCreaturePool','entries':dumps([[self.f.token(b),1,1]])},True)
        if dlc:
            p.stage(self.idx,self.idx.by_key['deadmoney.esm',0x01000350],{'EDID':'DLCList'},True)
            zone=p.stage(self.idx,self.idx.by_key['deadmoney.esm',0x01000351],{'EDID':'EncounterZone'},True)
        w=prepare(World(size=1),self.m,self.idx,p);ids=[BASE+e['local'] for e in (b,c,d)]
        if dlc:w.environment={'encounter':zone['local']}
        return w,ids
    def place(self,w,ids):
        c=new_cell(w,'Encounter Room');w.interiors.append(c)
        if w.environment.get('encounter'):c['environment']=dict(w.environment)
        for i,n in enumerate(ids):
            o=dict(slot=i,base=n,x=100+100*i,y=200,offset=0,angle=90,scale=1)
            w.objects.append(dict(o));c['objects'].append(dict(o))
    def check(self,w,ids,slot=1,count=2):
        out=self.root/'encounter.esp';export(w,self.m,out);rs=list(walk(out.read_bytes()));by={r.id:r for r in rs};expected=['ACRE','REFR','REFR']
        for n,t in zip(ids,expected):
            target=(slot<<24)|(n&0xffffff);self.assertIn(target,by);refs=[r for r in rs if r.typ in ('REFR','ACHR','ACRE') and r.fields().get('NAME')==P('<I',target)]
            self.assertEqual(len(refs),count);self.assertTrue(all(r.typ==t and r.path[-1][0]==9 for r in refs))
        return rs
    def test_catalog_save_publish_and_rename(self):
        w,ids=self.setup_world();m=attach(w,self.m);self.assertEqual({e.id for e in Catalog(m).search(category='Actors & encounters')},set(ids));self.assertEqual({e.id for e in InteriorCatalog(m).search('','Actors & encounters')},set(ids));self.place(w,ids);path=self.root/'encounter.ftt';w.save(path);w=World.load(path);self.check(w,ids)
        rows,_=report(w,self.m,self.idx,('project',ids[0]-BASE));self.assertEqual(sum(r[0]=='Used by' and r[2]=='1 placements' for r in rows),2)
        p=draft(w.record_registry);e=p.data['edits'][0];p.stage(self.idx,self.f.row(0x30A),{'EDID':'RenamedCreature'},True,e['local']);w=prepare(w,self.m,self.idx,p);self.assertEqual(catalog(w.record_registry)[ids[0]].edid,'RenamedCreature');self.check(w,ids)
    def test_multiworld_and_deletion(self):
        w,ids=self.setup_world();self.place(w,ids);w=add(w,'Other','OtherWorld',size=1);self.place(w,ids);self.check(w,ids,count=4)
        p=draft(w.record_registry);p.data['edits']=[e for e in p.data['edits'] if e['local']!=ids[2]-BASE]
        with self.assertRaisesRegex(ValueError,'Placed actor definition'):prepare(w,self.m,self.idx,p)
        w.objects[0]['base']=BASE+0x999;out=self.root/'bad.esp';out.write_bytes(b'old')
        with self.assertRaisesRegex(ValueError,'Placed actor definition'):export(w,self.m,out)
        self.assertEqual(out.read_bytes(),b'old')
    def test_dlc_relocation(self):
        from test_records import plugin
        from core import record,group
        from dlc import load_data
        path=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'LVLC',record('LVLC',0x01000350,[('EDID',z('DLCListBase')),('LVLD',b'\0'),('LVLF',b'\0'),('LVLO',P('<h2xIh2x',1,0x30A,1))])),group(0,'ECZN',record('ECZN',0x01000351,[('EDID',z('ZoneBase')),('DATA',P('<IbbBx',0,0,5,0))]))]);self.idx=Index([self.f.base,path]);self.m=load_data(self.root);w,ids=self.setup_world(True);self.place(w,ids);zone=w.environment['encounter'];w=add(w,'Second','SecondWorld',size=1);w.environment={'encounter':zone};self.place(w,ids);rs=self.check(w,ids,slot=2,count=4)
        for r in rs:
            if r.typ in ('REFR','ACRE') and r.fields().get('NAME') in [P('<I',0x02000000|(n&0xffffff)) for n in ids]:self.assertEqual(r.fields()['XEZN'],P('<I',0x02700000+zone))

    def test_mixed_custom_objects_and_archive(self):
        from core import export_archive
        from zipfile import ZipFile
        w,ids=self.setup_world();p=draft(w.record_registry);p.stage(self.idx,self.f.row(0x101),{'EDID':'CustomRock'},True);w=prepare(w,self.m,self.idx,p);self.place(w,ids)
        w.objects.append(dict(slot=10,base=int(next(iter(w.custom_records))),x=500,y=600,offset=0,scale=1,angle=0))
        self.check(w,ids);path=self.root/'encounters.zip';info=export_archive(w,self.m,path)
        with ZipFile(path) as f:
            self.assertIsNone(f.testzip());rows=list(walk(f.read(info['plugin'])))
        self.assertTrue(any(r.typ=='ACRE' for r in rows));self.assertTrue(any(r.fields().get('EDID')==z('CustomRock') for r in rows))
    def test_marker_and_registry_refresh(self):
        from unittest.mock import Mock,patch
        from ftt.actors.actor_placement import marker
        from app import App
        w,ids=self.setup_world();entry=catalog(w.record_registry)[ids[1]];canvas=Mock();cam=Mock();cam.width=800;cam.height=600;cam.project.return_value=(100,200,1);marker(canvas,cam,entry,(0,0,0),'obj:0')
        self.assertIn('NPC spawn',canvas.create_text.call_args.kwargs['text']);self.assertEqual(canvas.create_text.call_args.kwargs['tags'],'obj:0')
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=self.m;app.world=w;app.refresh_project_assets();self.assertTrue(set(ids)<=set(app.game_master.entries));app.world=World(size=1);app.refresh_project_assets();self.assertTrue(set(ids).isdisjoint(app.game_master.entries))
