import unittest
from copy import deepcopy
from core import Master,World,record,group,z,P,U,walk,fields,export,fid,PERSIST
from ftt.actors.npc_services import configure,defaults,result,REPAIR
from test_npc_design import NPCDesignTests as Fixture
from narrative import state
from interiors import new_cell

class ServicesTests(unittest.TestCase):
    setUp=Fixture.setUp
    def setup_services(self):
        p=self.m.path;p.write_bytes(p.read_bytes()+group(0,'MISC',record('MISC',15,[('EDID',z('Caps001')),('FULL',z('Caps'))])))
        self.m=Master(p);c=new_cell(self.w,'Shop');self.w.interiors.append(c);self.d['placement']=dict(world=0,cell=c['slot'],x=4096,y=4096,z=8,angle=0)
        configure(self.d,state(self.w),{k:defaults(k) for k in ('repair','barber','surgeon','training')})
    def publish(self):
        out=self.root/'Services.esp';export(self.w,self.m,out);return {r.id:r for r in walk(out.read_bytes())}
    def test_native_services(self):
        self.setup_services();r=self.d['services'];recs=self.publish();form=lambda k:0x1000000|int(k)
        actor=recs[form(self.key)];ref=recs[actor.id+1];self.assertTrue(ref.flags&PERSIST);self.assertEqual(U('<I',actor.fields()['AIDT'],8)[0],REPAIR)
        for kind,expected in [('repair','1c0001007a110000'),('barber','f1110000'),('surgeon','f2110000')]:
            info=recs[form(r['entries'][kind]['topic'])+1];p=list(fields(info.data()));self.assertEqual([b for k,b in p if k=='SCDA'][-1],bytes.fromhex(expected));self.assertEqual(info.fields()['ANAM'],fid(actor.id))
            if kind=='repair':self.assertEqual(info.fields()['SCRO'],fid(ref.id))
        self.assertEqual(recs[form(r['quest'])].typ,'QUST')
    def test_training_guards(self):
        self.setup_services();r=self.d['services']['entries']['training'];recs=self.publish();info=recs[(0x1000000|int(r['topic']))+1];parts=list(fields(info.data()));conditions=[U('<B3xfIIIII',b) for k,b in parts if k=='CTDA'];self.assertEqual(conditions[1],(0xA0,74.,495,39,0,2,0x14));self.assertEqual(conditions[2],(0x60,100.,47,15,0,2,0x14));code=[b for k,b in parts if k=='SCDA'][-1];self.assertIn(bytes.fromhex('1c00010010100900020027006e01000000'),code);self.assertIn(bytes.fromhex('1c00010052100a0002007202006e64000000'),code);self.assertEqual([U('<I',b)[0] for k,b in parts if k=='SCRO'],[0x14,15]);self.assertIn(b'Player.GetPermanentActorValue Repair <= 74',info.fields()['SCTX']);self.assertIn(b'Player.GetItemCount Caps001 >= 100',info.fields()['SCTX'])
    def test_persist_and_edit(self):
        self.setup_services();p=self.root/'save.json';self.w.save(p);self.assertEqual(World.load(p).narrative,self.w.narrative);old=deepcopy(self.d['services']);v=defaults('training');v['price']=0;configure(self.d,state(self.w),{'training':v});new=self.d['services'];self.assertEqual(new['quest'],old['quest']);self.assertEqual(new['entries']['training']['topic'],old['entries']['training']['topic']);c,src=result('training',v);self.assertEqual(c.refs,(0x14,));self.assertNotIn('RemoveItem',src);self.publish();configure(self.d,state(self.w),{});self.assertNotIn(0x1000000|int(old['quest']),self.publish())
    def test_merchant_compatibility(self):
        from ftt.actors.npc_roles import configure as merchant,MASK
        self.setup_services();merchant(self.d,state(self.w),dict(stock=[dict(item=15,count=500)],flags=MASK,prompt='Trade?',response='Sure.'));recs=self.publish();actor=recs[0x1000000|int(self.key)];self.assertEqual(U('<I',actor.fields()['AIDT'],8)[0],MASK|REPAIR);self.assertIn('XMRC',recs[actor.id+1].fields())
    def test_validation(self):
        self.setup_services();self.d['services']['entries']['training']['gain']=101
        with self.assertRaisesRegex(ValueError,'Training gain'):self.publish()
        self.d['services']['entries']['training']['gain']=1;self.d['placement']=None
        with self.assertRaisesRegex(ValueError,'Place service NPC'):self.publish()
    def test_ui(self):
        import os
        from unittest.mock import patch
        from app import App
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        self.setup_services()
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.m;app.select_workflow(NARRATIVE);app.update();dlg=EditDialog(app.workflows.narrative_panel,'npcs',self.key);panel=dlg.services_panel;dlg.npc_tabs.select(panel);app.update();self.assertTrue(panel.winfo_viewable());panel.entries['training']['price'].set('150');dlg.save();app.update();self.assertEqual(app.world.narrative['npcs'][self.key]['services']['entries']['training']['price'],150);app.undo_action();app.update();self.assertEqual(app.world.narrative['npcs'][self.key]['services']['entries']['training']['price'],100)
