import os,unittest,zipfile
from unittest.mock import patch
from core import Master,World,record,group,z,P,U,walk,fields,export,export_archive,fid,string
from ftt.actors.npc_stats import defaults,apply,SKILL_INDEX
from narrative import clone_parts
from test_npc_design import NPCDesignTests as Fixture
from dlc import SLOTS,load_data

class StatsTests(unittest.TestCase):
    setUp=Fixture.setUp
    def prepare(self):
        p=self.m.path;raw=p.read_bytes();head=next(walk(raw));body=[]
        # Keep existing groups, replace only the original fixture NPC group.
        from multiworld_export import parse,encode,Group
        nodes=parse(raw)
        for node in nodes[1:]:
            if isinstance(node,Group) and node.kind==0 and node.label==b'NPC_':
                new=[]
                for r in self.m.npc_records.values():
                    a=P('<IHHHHHHfhH', 0x800|int(r.id==0x913),22,33,6,2,30,100,1.0,4,0)
                    parts=[(k,a if k=='ACBS' else b) for k,b in fields(r.data())]+[('CNAM',fid(0x950)),('DATA',P('<i',100)+bytes([5]*7)+b'\x99'),('DNAM',bytes(range(28)))];new.append(record('NPC_',r.id,parts))
                node.children=new
        p.write_bytes(b''.join(map(encode,nodes))+group(0,'CLAS',record('CLAS',0x950,[('EDID',z('TestClass')),('FULL',z('Test class'))])))
        self.m=Master(p);self.d['stats']=defaults(self.m.npc_records[self.d['base']],True);self.d['stats'].update(essential=True,respawn=True,auto_calc=False,scaled=True,level=1250,minimum=3,maximum=20,health=234,special=[2,3,4,5,6,7,8],skills=list(range(30,43)),**{'class':0x950})
    def test_export_roundtrip_and_isolation(self):
        self.prepare();p=self.root/'project.json';self.w.save(p);w=World.load(p);self.assertEqual(w.narrative,self.w.narrative)
        out=self.root/'Stats.esp';export(w,self.m,out);r=next(r for r in walk(out.read_bytes()) if r.typ=='NPC_');d=r.fields();a=d['ACBS'];self.assertEqual(U('<I',a)[0],0x800|1|2|8|128);self.assertEqual(U('<HHH',a,8),(1250,3,20));self.assertEqual(a[4:8],P('<HH',22,33));self.assertEqual(a[14:],self.m.npc_records[0x913].fields()['ACBS'][14:]);self.assertEqual(d['DATA'],P('<i',234)+bytes(range(2,9))+b'\x99');self.assertEqual([d['DNAM'][i] for i in SKILL_INDEX],list(range(30,43)));self.assertEqual(d['DNAM'][1],1);self.assertEqual(d['DNAM'][14:],bytes(range(14,28)));self.assertEqual(d['CNAM'],fid(0x950));self.assertEqual(self.m.npc_records[0x913].fields()['DATA'][:4],P('<i',100))
        self.d['stats']['auto_calc']=True;p=clone_parts(self.m.npc_records[0x913],self.d,self.m);d=dict(p);self.assertEqual(d['DATA'][4:11],bytes([5]*7));self.assertEqual(d['DNAM'],bytes(range(28)));self.assertTrue(U('<I',d['ACBS'])[0]&16)
    def test_bad_config_atomic(self):
        self.prepare();out=self.root/'Stats.esp';export(self.w,self.m,out);before=out.read_bytes();from copy import deepcopy
        original=deepcopy(self.d['stats'])
        for k,v in [('health',-1),('level',0),('minimum',21),('skills',[256]*13),('essential',1),('class',0x999)]:
            self.d['stats']=dict(original,**{k:v})
            with self.assertRaises(ValueError):export(self.w,self.m,out)
            self.assertEqual(out.read_bytes(),before)
    def test_class_dlc_multiworld_zip(self):
        self.prepare();from multiworld import add
        for name,deps in [('HonestHearts.esm',['FalloutNV.esm']),('DeadMoney.esm',['FalloutNV.esm','HonestHearts.esm'])]:
            h=[('HEDR',P('<fII',1.34,2,0x1000))]
            for dep in deps:h.extend([('MAST',z(dep)),('DATA',P('<Q',0))])
            (self.root/name).write_bytes(record('TES4',0,h,1)+group(0,'CLAS',record('CLAS',len(deps)<<24|0x123,[('EDID',z('DLCClass')),('FULL',z('DLC class'))])))
        m=load_data(self.root);n=SLOTS['deadmoney.esm']<<24|0x123;self.assertIn(n,m.npc_classes);self.d['stats']['class']=n
        for w in (self.w,add(self.w,'Second','Second',1)):
            out=self.root/'Stats.zip';rep=export_archive(w,m,out)
            with zipfile.ZipFile(out) as arc:r=list(walk(arc.read(rep['plugin'])))
            self.assertEqual([string(b) for k,b in fields(r[0].data()) if k=='MAST'],['FalloutNV.esm','HonestHearts.esm','DeadMoney.esm']);self.assertEqual(next(q for q in r if q.typ=='NPC_').fields()['CNAM'],fid(0x02000123))
    def test_ui_save_undo_redo(self):
        self.prepare();from app import App
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();dlg=EditDialog(a.workflows.narrative_panel,'npcs',self.key);p=dlg.stats_panel;dlg.npc_tabs.select(4);a.update();self.assertTrue(p.custom());self.assertEqual(p.vars['level'].get(),'1.25');self.assertTrue(p.controls['skill0'].winfo_viewable());p.vars['health'].set('555');p.vars['skill0'].set('75');dlg.save();a.update();self.assertEqual(a.world.narrative['npcs'][self.key]['stats']['health'],555);a.undo_action();a.update();self.assertEqual(a.world.narrative['npcs'][self.key]['stats']['health'],234);a.redo_action();a.update();self.assertEqual(a.world.narrative['npcs'][self.key]['stats']['health'],555)
        dlg=EditDialog(a.workflows.narrative_panel,'npcs',self.key);p=dlg.stats_panel;self.assertEqual(p.vars['skill0'].get(),'75');p.vars['auto_calc'].set(True);p.update_controls();self.assertTrue(p.controls['skill0'].instate(['disabled']));p.mode.set('Use starting stats');p.change_mode();dlg.save();a.update();self.assertNotIn('stats',a.world.narrative['npcs'][self.key])
    def test_appearance_bundle_preserves_current_stats(self):
        self.prepare();from ftt.projects.project_npc_characters import key,configure,row_for
        from ftt.projects.project_characters import capture
        from records import Index
        from ftt.characters.character_workshop import Character
        from meshes import MeshLibrary
        from ftt.projects.project_npc_characters import design
        k=key(self.key);idx=Index([self.m.path]);c=configure(Character(idx,row_for(idx,self.w,k),MeshLibrary(self.root)),self.w,self.m,k);c.hair_color=(200,100,50);d=capture(c);self.assertFalse(d['error'],d['error']);self.w.project_characters[k]=d;self.d['stats']['health']=777;self.assertEqual(d['project_design'],design(self.d));out=self.root/'stats.zip';rep=export_archive(self.w,self.m,out)
        with zipfile.ZipFile(out) as a:r=next(r for r in walk(a.read(rep['plugin'])) if r.typ=='NPC_')
        self.assertEqual(r.fields()['HCLR'][:3],bytes((200,100,50)));self.assertEqual(U('<i',r.fields()['DATA'])[0],777);self.assertEqual(U('<HHH',r.fields()['ACBS'],8),(1250,3,20));self.assertEqual(r.fields()['CNAM'],fid(0x950))
