import unittest,zipfile
from copy import deepcopy
from core import World,walk,export,export_archive,U,fields,string
from ftt.projects.project_start import blank_world
from ftt.projects.project_transfer import copy_items
from narrative import state,allocate
from records import Patch
from ftt.projects.project_records import prepare,LOCAL_BASE
from ftt.records.record_lists import dumps
from ftt.actors.npc_inventory import PROJECT_BASE

class RecordTransfer(unittest.TestCase):
    def setUp(self):
        from test_record_lists import RecordListTests
        f=RecordListTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
    def test_transitive_container(self):
        f=self.f;p=Patch();e=p.stage(f.idx,f.row(0x200),{'EDID':'NewSupply'},True);p.stage(f.idx,f.row(0x202),{'EDID':'NewCrate','entries':dumps([[f"project:{e['local']:06X}",7]])},True)
        source=prepare(f.w,f.m,f.idx,p);oldbase=int(next(iter(source.custom_records)));source.objects=[dict(slot=0,base=oldbase,x=100,y=100)]
        q=Patch();q.new_global('ExistingGlobal',1);dest=prepare(blank_world('Destination'),f.m,f.idx,q);old=deepcopy(dest.__dict__);oldsource=deepcopy(source.__dict__)
        new,notes=copy_items(source,dest,[('location',0,-1)],f.m);self.assertEqual(dest.__dict__,old);self.assertEqual(source.__dict__,oldsource)
        self.assertEqual(len(new.record_registry['patch']['edits']),3);self.assertIn('NewSupply',' '.join(notes));out=f.root/'Transferred.esp';export(new,f.m,out);rs={r.typ:r for r in walk(out.read_bytes()) if r.typ in ('CONT','MISC','GLOB')};self.assertEqual(U('<Ii',rs['CONT'].fields()['CNTO']),(rs['MISC'].id,7));self.assertNotEqual(rs['MISC'].id&0xffffff,LOCAL_BASE+e['local'])
    def test_record_alone(self):
        f=self.f;p=Patch();p.new_global('OldGlobal',3);source=prepare(f.w,f.m,f.idx,p);new,_=copy_items(source,blank_world('Destination'),[('record',0x800)],f.m);self.assertEqual(new.record_registry['patch']['edits'][0]['value'],3)

class QuestTransfer(unittest.TestCase):
    def test_guided_quest_and_visit(self):
        from test_quest_sequence import SequenceTests
        from ftt.narrative.quest_sequence import build_sequence,MODES
        from ftt.narrative.quest_rewards import payment
        from interiors import new_cell
        f=SequenceTests();f.setUp();self.addCleanup(f.doCleanups);c=new_cell(f.w,'Room');f.w.interiors.append(c)
        s,q=build_sequence(f.w,'Visit',f.n,'Help?','Yes.',[dict(mode=MODES[3],objective='Visit room',destination=['interior',0,c['slot']]),f.task()],100,69,(),f.m);f.w.narrative=s
        dest=blank_world('Dest');ds=state(dest);allocate(ds);dest.narrative=ds
        new,notes=copy_items(f.w,dest,[('quest',q)],f.m);ns=state(new);newq=next(iter(ns['quests']));self.assertNotEqual(q,newq);self.assertEqual(payment(ns['quests'][newq],newq),(100,69));self.assertEqual(len(ns['npcs']),1);self.assertTrue(ns['visit_cells']);self.assertTrue(any(v.interiors for v in __import__("multiworld").worlds(new).values()))
        out=f.f.f.root/'Transferred.esp';export(new,f.m,out);self.assertTrue(any(r.typ=='SCPT' for r in walk(out.read_bytes())))
    def test_appearance_bundle(self):
        from test_project_npc_characters import IndependentNPCs
        from ftt.projects.project_characters import capture
        from ftt.projects.project_npc_characters import key
        f=IndependentNPCs();f.setUp();self.addCleanup(f.doCleanups);n=f.ids[0];c=f.character(n);c.replace(next(r for r in c.resources if r.editable),f.f.raw);a=capture(c);self.assertFalse(a['error']);f.w.project_characters[key(n)]=a
        dest=blank_world('Dest');ds=state(dest);allocate(ds);dest.narrative=ds
        new,_=copy_items(f.w,dest,[('npc',n),('location',0,-1)],f.f.m);newn=next(iter(state(new)['npcs']));self.assertNotEqual(n,newn);self.assertEqual(new.project_characters[key(newn)]['assets'],a['assets']);out=f.f.root/'transfer.zip';rep=export_archive(new,f.f.m,out)
        with zipfile.ZipFile(out) as z:self.assertTrue(any(r.typ=='EYES' for r in walk(z.read(rep['plugin']))))

class VariantTransfer(unittest.TestCase):
    def test_model_resources(self):
        from test_asset_variants import VariantTests
        from asset_variants import items,merge_assets
        f=VariantTests();f.setUp();self.addCleanup(f.doCleanups);source,base=f.variant(World(size=1));source.objects=[dict(slot=0,base=base,x=100,y=200)]
        target=blank_world('Target');new,notes=copy_items(source,target,[('location',0,-1)],f.master);newbase,definition=next(iter(items(new).items()));self.assertNotEqual(int(newbase),base);self.assertNotEqual(definition['variant_token'],items(source)[str(base)]['variant_token']);self.assertFalse(set(new.variant_assets)&set(source.variant_assets));self.assertFalse(set(new.pbr_materials)&set(source.pbr_materials));assets={};merge_assets(new,assets);out=f.root/'Transfer.zip';report=export_archive(new,f.master,out)
        with zipfile.ZipFile(out) as z:self.assertTrue(set(new.variant_assets)<=set(z.namelist()));self.assertTrue(all(entry['diffuse'] in z.namelist() for entry in new.pbr_materials.values()))

class NarrativeDependencies(unittest.TestCase):
    def test_gameplay_record_calls(self):
        from test_gameplay_records import GameplayRecords
        from ftt.gameplay.gameplay_studio import candidate_script
        from narrative import is_background_script
        f=GameplayRecords();f.setUp();self.addCleanup(f.doCleanups);f.w.narrative,k=candidate_script(f.s,None,'Records','FTTRecords',True,'long Choice','ShowMessage FTTWelcome\nPlaySound FTTSound\nAddNote FTTLog\nSet Choice to GetButtonPressed\nIf GetHasNote FTTLog == 1\nRemoveNote FTTLog\nEndIf')
        dest=blank_world('Dest');new,notes=copy_items(f.w,dest,[('quest',k)],f.f.m);q=next(iter(state(new)['quests'].values()));self.assertTrue(is_background_script(q));self.assertEqual(len(new.record_registry['patch']['edits']),3)
        out=f.f.root/'copied.esp';export(new,f.f.m,out);rs=list(walk(out.read_bytes()));forms={r.id for r in rs if r.typ in f.ids};refs={U('<I',b)[0] for r in rs if r.typ=='SCPT' for tag,b in fields(r.data()) if tag=='SCRO'};self.assertEqual(refs,forms)
    def test_npc_custom_inventory(self):
        from test_record_integration import NPCRegistryIntegrationTests
        f=NPCRegistryIntegrationTests();f.setUp();self.addCleanup(f.doCleanups);f.w.narrative['npcs'][f.f.key]['inventory']=[dict(item=f.item,count=7)]
        p=Patch();p.new_global('Existing',1);dest=prepare(blank_world('Dest'),f.m,f.idx,p);new,_=copy_items(f.w,dest,[('npc',f.f.key)],f.m);out=f.root/'copied.esp';export(new,f.m,out);rs=list(walk(out.read_bytes()));item=next(r for r in rs if r.typ=='MISC');npc=next(r for r in rs if r.typ=='NPC_');self.assertEqual(U('<Ii',npc.fields()['CNTO']),(item.id,7))
    def test_faction_dependency(self):
        from test_npc_factions import FactionTests
        f=FactionTests();f.setUp();self.addCleanup(f.doCleanups);f.prepare();dest=blank_world('Dest');ds=state(dest);allocate(ds);dest.narrative=ds
        new,_=copy_items(f.w,dest,[('npc',f.key)],f.m);s=state(new);self.assertEqual(len(s['factions']),2);a,b=[next(k for k,d in s['factions'].items() if d['name']==n) for n in ('Alpha','Beta')];self.assertEqual(s['factions'][a]['relations'][0]['faction'],b);out=f.root/'factions.esp';export(new,f.m,out);self.assertEqual(sum(r.typ=='FACT' for r in walk(out.read_bytes())),2)
