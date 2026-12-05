import os,unittest,zipfile
from unittest.mock import patch
from core import Master,World,record,group,z,P,U,walk,fields,export,export_archive,fid,string
from narrative import allocate
from ftt.actors.npc_factions import FLAGS,warnings
from test_npc_design import NPCDesignTests as Fixture
from dlc import SLOTS,load_data

class FactionTests(unittest.TestCase):
    setUp=Fixture.setUp
    def prepare(self):
        p=self.m.path;p.write_bytes(p.read_bytes()+group(0,'FACT',record('FACT',0x950,[('EDID',z('VanillaFaction')),('FULL',z('Vanilla faction')),('DATA',b'\0'*4),('RNAM',P('<i',0)),('MNAM',z('Member')),('FNAM',z('Member'))])))
        self.m=Master(p);s=self.w.narrative;s['factions']={};self.a=allocate(s);self.b=allocate(s)
        for k,n in [(self.a,'Alpha'),(self.b,'Beta')]:s['factions'][k]=dict(edid=n+'Faction',name=n,ranks=[dict(rank=0,male='Member',female='Member'),dict(rank=1,male='Leader',female='Leader')],relations=[],**{f:False for f in FLAGS})
        s['factions'][self.a]['relations']=[dict(faction=self.b,reaction=1,modifier=-20),dict(faction=0x950,reaction=2,modifier=5)];s['factions'][self.a]['track_crime']=True
        self.d['factions']=[dict(faction=self.a,rank=1),dict(faction=self.b,rank=0),dict(faction=0x950,rank=0)]
    def test_export_and_roundtrip(self):
        self.prepare();self.assertTrue(any('Enemy memberships' in w for w in warnings(self.d['factions'],self.w.narrative,self.m)));p=self.root/'project.json';self.w.save(p);w=World.load(p);self.assertEqual(w.narrative,self.w.narrative)
        path=self.root/'Test.esp';export(w,self.m,path);rs=list(walk(path.read_bytes()));a=next(r for r in rs if r.id==0x1000000|int(self.a));self.assertEqual(a.typ,'FACT');self.assertEqual(a.fields()['DATA'],b'\0\1\0\0');self.assertEqual([U('<IiI',b) for k,b in fields(a.data()) if k=='XNAM'],[(0x950,5,2),(0x1000000|int(self.b),-20,1)]);self.assertEqual([U('<i',b)[0] for k,b in fields(a.data()) if k=='RNAM'],[0,1]);npc=next(r for r in rs if r.typ=='NPC_');self.assertEqual([U('<Ib',b) for k,b in fields(npc.data()) if k=='SNAM'],[(0x950,0),(0x1000000|int(self.a),1),(0x1000000|int(self.b),0)]);self.assertFalse(any(r.id==0x950 for r in rs))
    def test_invalid_and_faction_only(self):
        self.prepare();p=self.root/'Test.esp';export(self.w,self.m,p);before=p.read_bytes();s=self.w.narrative;d=s['factions'].pop(self.b)
        with self.assertRaises(ValueError):export(self.w,self.m,p)
        self.assertEqual(before,p.read_bytes());s['factions'][self.b]=d;self.d['factions'][0]['rank']=7
        with self.assertRaises(ValueError):export(self.w,self.m,p)
        s['npcs'].clear();export(self.w,self.m,p);self.assertEqual(sum(r.typ=='FACT' for r in walk(p.read_bytes())),2)
    def test_dlc_and_multiworld(self):
        self.prepare();from multiworld import add
        for name,deps in [('HonestHearts.esm',['FalloutNV.esm']),('DeadMoney.esm',['FalloutNV.esm','HonestHearts.esm'])]:
            h=[('HEDR',P('<fII',1.34,2,0x1000))]
            for dep in deps:h.extend([('MAST',z(dep)),('DATA',P('<Q',0))])
            (self.root/name).write_bytes(record('TES4',0,h,1)+group(0,'FACT',record('FACT',len(deps)<<24|0x123,[('EDID',z(name+'Faction')),('FULL',z('DLC faction')),('DATA',b'\0'*4)])))
        m=load_data(self.root);n=SLOTS['deadmoney.esm']<<24|0x123;self.d['factions'].append(dict(faction=n,rank=0));self.w.narrative['factions'][self.a]['relations'].append(dict(faction=n,reaction=3,modifier=10));w=add(self.w,'Second','Second',1);out=self.root/'Test.zip';rep=export_archive(w,m,out)
        with zipfile.ZipFile(out) as a:rs=list(walk(a.read(rep['plugin'])))
        self.assertEqual([string(b) for k,b in fields(rs[0].data()) if k=='MAST'],['FalloutNV.esm','HonestHearts.esm','DeadMoney.esm']);npc=next(r for r in rs if r.typ=='NPC_');self.assertIn((0x02000123,0),[U('<Ib',b) for k,b in fields(npc.data()) if k=='SNAM']);self.assertIn((0x03000000|int(self.a),1),[U('<Ib',b) for k,b in fields(npc.data()) if k=='SNAM']);a=next(r for r in rs if r.id==0x03000000|int(self.a));self.assertIn((0x02000123,10,3),[U('<IiI',b) for k,b in fields(a.data()) if k=='XNAM'])
    def test_appearance_preserves_memberships(self):
        self.prepare();from ftt.projects.project_npc_characters import key,configure,row_for
        from ftt.projects.project_characters import capture
        from records import Index
        from ftt.characters.character_workshop import Character
        from meshes import MeshLibrary
        k=key(self.key);idx=Index([self.m.path]);c=configure(Character(idx,row_for(idx,self.w,k),MeshLibrary(self.root)),self.w,self.m,k);c.hair_color=(200,100,50);d=capture(c);self.assertFalse(d['error'],d['error']);self.w.project_characters[k]=d;self.d['factions']=[dict(faction=self.b,rank=1)];out=self.root/'Test.zip';rep=export_archive(self.w,self.m,out)
        with zipfile.ZipFile(out) as a:r=next(r for r in walk(a.read(rep['plugin'])) if r.typ=='NPC_')
        self.assertEqual(r.fields()['HCLR'][:3],bytes((200,100,50)));self.assertEqual([U('<Ib',b) for k,b in fields(r.data()) if k=='SNAM'],[(0x1000000|int(self.b),1)])
    def test_ui(self):
        self.prepare();from app import App
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();panel=a.workflows.narrative_panel;self.assertEqual(len(panel.trees['factions'].get_children()),2)
        dlg=EditDialog(panel,'factions',None);dlg.vars['name'].set('Gamma');dlg.rank_panel.rank.set('1');dlg.rank_panel.male.set('Captain');dlg.rank_panel.female.set('Captain');dlg.rank_panel.add();dlg.save();a.update();self.assertEqual(len(a.world.narrative['factions']),3);key=next(k for k,d in a.world.narrative['factions'].items() if d['name']=='Gamma')
        dlg=EditDialog(panel,'npcs',self.key);p=dlg.faction_panel;dlg.npc_tabs.select(5);a.update();self.assertTrue(p.tree.winfo_viewable());p.pick.set(next(k for k,v in p.labels.items() if v==key));p.rank.set('1');p.add();dlg.save();a.update();self.assertIn(dict(faction=key,rank=1),a.world.narrative['npcs'][self.key]['factions']);a.undo_action();a.update();self.assertNotIn(dict(faction=key,rank=1),a.world.narrative['npcs'][self.key]['factions']);a.redo_action();a.update();self.assertIn(dict(faction=key,rank=1),a.world.narrative['npcs'][self.key]['factions'])
