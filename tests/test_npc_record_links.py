import unittest
from unittest.mock import patch
from core import Master,record,group,z,fid,P,U,walk,fields,export,World
from records import Index,Patch
from ftt.projects.project_records import prepare,draft
from ftt.actors.npc_inventory import PROJECT_BASE
from ftt.actors.npc_record_links import form
from test_npc_roles import RolesTests
from ftt.records.record_usage import report
from multiworld import add

class ActorLinkTests(unittest.TestCase):
    def setUp(self):
        f=RolesTests();f.setUp();self.addCleanup(f.doCleanups);f.setup_role();self.f=f;self.root=f.root;self.key=f.key
        path=f.m.path
        defs=[('CLAS',0xA00,[('DATA',P('<iiiiIIbB2x',32,34,35,-1,0,0,7,50)),('ATTR',bytes([5]*7))]),('CSTY',0xA01,[('CSSD',bytes(64))]),('FACT',0xA02,[('DATA',bytes(4)),('RNAM',P('<i',0)),('MNAM',z('Member')),('FNAM',z('Member'))]),('SPEL',0xA03,[('SPIT',P('<IIIB3x',4,0,0,0))]),('PACK',0xA04,[('PKDT',P('<IBxHH2x',0,12,0,0)),('PSDT',P('<bbBbi',-1,-1,0,-1,0)),('PLDT',P('<IIi',3,0,128))]),('MISC',0xA05,[('DATA',P('<If',5,1.))])]
        path.write_bytes(path.read_bytes()+b''.join(group(0,t,record(t,n,[('EDID',z('Base'+t)),('FULL',z('Base '+t)),*parts])) for t,n,parts in defs));self.m=Master(path);self.idx=Index([path]);p=Patch();self.ids={t:p.stage(self.idx,self.idx.by_key['falloutnv.esm',n],{'EDID':'Custom'+t},True)['local'] for t,n,_ in defs};self.ids['RACE']=p.stage(self.idx,self.idx.by_key['falloutnv.esm',0x910],{'EDID':'CustomRACE'},True)['local'];self.ids['PACK2']=p.stage(self.idx,self.idx.by_key['falloutnv.esm',0xA04],{'EDID':'CustomPACK2'},True)['local'];self.w=prepare(f.w,self.m,self.idx,p)
    def assign(self):
        a=self.ids;d=self.w.narrative['npcs'][self.key];d['record_links']={'race':a['RACE'],'class':a['CLAS'],'style':a['CSTY'],'factions':[{'id':a['FACT'],'rank':0}],'abilities':[a['SPEL']],'packages':[a['PACK2'],a['PACK']]};d['merchant']['stock']=[{'item':PROJECT_BASE+a['MISC'],'count':7}];return d
    def test_publish_and_reload(self):
        d=self.assign();path=self.root/'p.ftt';self.w.save(path);w=World.load(path);self.assertEqual(w.narrative,self.w.narrative)
        for w in (w,add(w,'Other','OtherWorld')):
            out=self.root/'p.esp';export(w,self.m,out);rs={r.id:r for r in walk(out.read_bytes())};npc=next(r for r in rs.values() if r.typ=='NPC_');slot=npc.id>>24;ids={k:form(n,slot) for k,n in self.ids.items()};self.assertEqual(npc.fields()['RNAM'],fid(ids['RACE']));self.assertEqual(npc.fields()['CNAM'],fid(ids['CLAS']));self.assertEqual(npc.fields()['ZNAM'],fid(ids['CSTY']));self.assertEqual(npc.fields()['SNAM'],P('<Ib3x',ids['FACT'],0));self.assertEqual(npc.fields()['SPLO'],fid(ids['SPEL']));self.assertEqual([U('<I',b)[0] for k,b in fields(npc.data()) if k=='PKID'],[ids['PACK2'],ids['PACK']]);stock=rs[(slot<<24)|int(d['merchant']['container'])];self.assertEqual(stock.fields()['CNTO'],P('<Ii',ids['MISC'],7));self.assertTrue(all(n in rs for n in ids.values()))
    def test_usage_and_deletion(self):
        d=self.assign()
        for t in ('RACE','CLAS','CSTY','FACT','SPEL','PACK','MISC'):
            n=self.ids[t];r,_=report(self.w,self.m,self.idx,('project',n));self.assertTrue(any(x[3]==('npc',self.key) for x in r));p=draft(self.w.record_registry);p.data['edits']=[e for e in p.data['edits'] if e.get('local')!=n]
            with self.assertRaisesRegex(ValueError,'missing or incompatible project'):prepare(self.w,self.m,self.idx,p)
        d['record_links']['class']=self.ids['CSTY']
        with self.assertRaisesRegex(ValueError,'incompatible project actor'):self.w.validate()
    def test_race_compatibility(self):
        from ftt.actors.npc_record_links import check_race
        d=self.assign();check_race(self.w,d,self.m.npc_records[d['base']])
        with self.assertRaisesRegex(ValueError,'starting race'):check_race(self.w,d,None)
    def test_archive_with_appearance(self):
        import zipfile
        from core import export_archive
        from ftt.projects.project_npc_characters import key,configure,row_for
        from ftt.projects.project_characters import capture
        from ftt.characters.character_workshop import Character
        from meshes import MeshLibrary
        d=self.assign();k=key(self.key);c=configure(Character(self.idx,row_for(self.idx,self.w,k),MeshLibrary(self.root)),self.w,self.m,k);c.hair_color=(200,100,50);draft_appearance=capture(c);self.assertFalse(draft_appearance['error'],draft_appearance['error']);self.w.project_characters[k]=draft_appearance
        out=self.root/'p.zip';result=export_archive(self.w,self.m,out)
        with zipfile.ZipFile(out) as a:rs=list(walk(a.read(result['plugin'])))
        npc=next(r for r in rs if r.typ=='NPC_');self.assertEqual(npc.fields()['RNAM'],fid(form(self.ids['RACE'],npc.id>>24)));self.assertEqual(npc.fields()['HCLR'][:3],bytes((200,100,50)))
    def test_gui_assignment(self):
        from app import App
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.m;app.select_workflow(NARRATIVE);app.update();dlg=EditDialog(app.workflows.narrative_panel,'npcs',self.key);panel=dlg.actor_links_panel;dlg.npc_tabs.select(panel);app.update();self.assertTrue(panel.winfo_viewable());panel.picker.tree.selection_set(str(self.ids['CLAS']));panel.picker.select();panel.add();panel.field.set('AI package');panel.change();panel.picker.tree.selection_set(str(self.ids['PACK']));panel.picker.select();panel.add();dlg.save();app.update();self.assertEqual(app.world.narrative['npcs'][self.key]['record_links'],{'class':self.ids['CLAS'],'packages':[self.ids['PACK']]});app.undo_action();self.assertNotIn('record_links',app.world.narrative['npcs'][self.key])

    def test_equipment_shortcut_and_merchant_picker(self):
        from app import App
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.m;app.select_workflow(NARRATIVE);app.update();dlg=EditDialog(app.workflows.narrative_panel,'npcs',self.key);starting=dlg.inventory_panel.starting();dlg.project_equipment();self.assertTrue(dlg.inventory_panel.custom());self.assertEqual(dlg.inventory_panel.rows,starting);dlg.npc_tabs.select(dlg.roles_panel);picker=dlg.roles_panel.pick();n=PROJECT_BASE+self.ids['MISC'];self.assertEqual(picker.tree.get_children()[0],str(n));picker.tree.selection_set(str(n));picker.qty.set('4');picker.choose();self.assertIn({'item':n,'count':4},dlg.roles_panel.rows);dlg.save();app.update();self.assertIn({'item':n,'count':4},app.world.narrative['npcs'][self.key]['merchant']['stock'])

if __name__=='__main__':unittest.main()
