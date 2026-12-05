import os,unittest,zipfile
from unittest.mock import patch
from core import Master,World,record,group,z,P,U,walk,fields,export,export_archive,fid,string
from ftt.actors.npc_behavior import defaults,PRESETS,validate
from narrative import clone_parts
from test_npc_design import NPCDesignTests as Fixture
from dlc import SLOTS,load_data

class BehaviorTests(unittest.TestCase):
    setUp=Fixture.setUp
    def prepare(self):
        from multiworld_export import parse,encode,Group
        p=self.m.path;nodes=parse(p.read_bytes());self.seed_bytes=bytes([1,2,55,70,5,8,9,10])+P('<I',0x12345678)+bytes([7,40,1,0x80])+P('<i',512)
        for node in nodes[1:]:
            if isinstance(node,Group) and node.kind==0 and node.label==b'NPC_':
                node.children=[record('NPC_',r.id,[(k,self.seed_bytes if k=='AIDT' else b) for k,b in fields(r.data())]+[('ZNAM',fid(0x950))]) for r in self.m.npc_records.values()]
        p.write_bytes(b''.join(map(encode,nodes))+group(0,'CSTY',record('CSTY',0x950,[('EDID',z('TestCombatStyle'))])))
        self.m=Master(p);self.d['behavior']=defaults(self.m.npc_records[self.d['base']]);self.d['behavior'].update(PRESETS['Guard'],radius_enabled=True,radius=750,style=0x950)
    def test_presets_native_and_roundtrip(self):
        self.prepare();p=self.root/'project.json';self.w.save(p);w=World.load(p);self.assertEqual(w.narrative,self.w.narrative)
        out=self.root/'Behavior.esp';export(w,self.m,out);d=next(r for r in walk(out.read_bytes()) if r.typ=='NPC_').fields();b=d['AIDT'];self.assertEqual(b[:5],bytes([1,3,80,90,0]));self.assertEqual(b[5:14],self.seed_bytes[5:14]);self.assertEqual(b[14:16],bytes([2,0x81]));self.assertEqual(U('<i',b,16)[0],750);self.assertEqual(d['ZNAM'],fid(0x950));self.assertEqual(self.m.npc_records[0x913].fields()['AIDT'],self.seed_bytes)
        for preset in PRESETS.values():
            self.d['behavior'].update(preset);validate(self.d);self.assertEqual(dict(clone_parts(self.m.npc_records[0x913],self.d,self.m))['AIDT'][0],preset['aggression'])
        self.d['behavior']['style']=0;self.assertNotIn('ZNAM',dict(clone_parts(self.m.npc_records[0x913],self.d,self.m)))
        del self.d['behavior'];self.assertEqual(dict(clone_parts(self.m.npc_records[0x913],self.d,self.m))['AIDT'],self.seed_bytes)
    def test_invalid_atomic(self):
        self.prepare();out=self.root/'Behavior.esp';export(self.w,self.m,out);before=out.read_bytes();original=dict(self.d['behavior'])
        for k,v in [('aggression',4),('confidence',5),('assistance',-1),('mood',8),('energy',101),('responsibility',True),('radius',-1),('radius_enabled',1),('style',0x999)]:
            self.d['behavior']=dict(original,**{k:v})
            with self.assertRaises(ValueError):export(self.w,self.m,out)
            self.assertEqual(out.read_bytes(),before)
    def test_dlc_multiworld(self):
        self.prepare();from multiworld import add
        for name,deps in [('HonestHearts.esm',['FalloutNV.esm']),('DeadMoney.esm',['FalloutNV.esm','HonestHearts.esm'])]:
            h=[('HEDR',P('<fII',1.34,2,0x1000))]
            for dep in deps:h.extend([('MAST',z(dep)),('DATA',P('<Q',0))])
            (self.root/name).write_bytes(record('TES4',0,h,1)+group(0,'CSTY',record('CSTY',len(deps)<<24|0x123,[('EDID',z('DLCCombatStyle'))])))
        m=load_data(self.root);n=SLOTS['deadmoney.esm']<<24|0x123;self.assertIn(n,m.npc_combat_styles);self.d['behavior']['style']=n
        for w in (self.w,add(self.w,'Second','Second',1)):
            out=self.root/'Behavior.zip';rep=export_archive(w,m,out)
            with zipfile.ZipFile(out) as arc:r=list(walk(arc.read(rep['plugin'])))
            self.assertEqual([string(b) for k,b in fields(r[0].data()) if k=='MAST'],['FalloutNV.esm','HonestHearts.esm','DeadMoney.esm']);self.assertEqual(next(q for q in r if q.typ=='NPC_').fields()['ZNAM'],fid(0x02000123))
    def test_ui_save_undo_redo(self):
        self.prepare();from app import App
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();dlg=EditDialog(a.workflows.narrative_panel,'npcs',self.key);p=dlg.behavior_panel;dlg.npc_tabs.select(6);a.update();self.assertTrue(p.controls['style'].winfo_viewable());self.assertEqual(p.vars['confidence'].get(),'Brave');p.preset.set('Civilian');p.apply_preset();p.vars['energy'].set('72');dlg.save();a.update();self.assertEqual(a.world.narrative['npcs'][self.key]['behavior']['aggression'],0);a.undo_action();a.update();self.assertEqual(a.world.narrative['npcs'][self.key]['behavior']['aggression'],1);a.redo_action();a.update();self.assertEqual(a.world.narrative['npcs'][self.key]['behavior']['energy'],72)
        dlg=EditDialog(a.workflows.narrative_panel,'npcs',self.key);p=dlg.behavior_panel;self.assertEqual(p.vars['energy'].get(),'72');p.mode.set('Use starting behavior');p.change_mode();dlg.save();a.update();self.assertNotIn('behavior',a.world.narrative['npcs'][self.key])
    def test_appearance_bundle_preserves_current_behavior(self):
        self.prepare();from ftt.projects.project_npc_characters import key,configure,row_for,design
        from ftt.projects.project_characters import capture
        from records import Index
        from ftt.characters.character_workshop import Character
        from meshes import MeshLibrary
        k=key(self.key);idx=Index([self.m.path]);c=configure(Character(idx,row_for(idx,self.w,k),MeshLibrary(self.root)),self.w,self.m,k);c.hair_color=(200,100,50);d=capture(c);self.assertFalse(d['error'],d['error']);self.w.project_characters[k]=d;self.d['behavior'].update(PRESETS['Frenzied attacker'],style=0);self.assertEqual(d['project_design'],design(self.d));out=self.root/'behavior.zip';rep=export_archive(self.w,self.m,out)
        with zipfile.ZipFile(out) as a:r=next(r for r in walk(a.read(rep['plugin'])) if r.typ=='NPC_')
        self.assertEqual(r.fields()['HCLR'][:3],bytes((200,100,50)));self.assertEqual(r.fields()['AIDT'][:5],bytes([3,4,100,0,6]));self.assertNotIn('ZNAM',r.fields())
