import unittest
from copy import deepcopy
from core import Master,World,record,group,z,P,U,walk,fields,export,fid,PERSIST
from ftt.actors.npc_roles import configure,MASK
from test_npc_design import NPCDesignTests as Fixture
from narrative import state
from interiors import new_cell

class RolesTests(unittest.TestCase):
    setUp=Fixture.setUp
    def setup_role(self):
        p=self.m.path;p.write_bytes(p.read_bytes()+group(0,'MISC',record('MISC',0xf,[('EDID',z('Caps001')),('FULL',z('Caps'))]),record('MISC',0x998,[('EDID',z('StockItem')),('FULL',z('Stock'))])))
        self.m=Master(p);c=new_cell(self.w,'Shop');self.w.interiors.append(c);self.d['placement']=dict(world=0,cell=c['slot'],x=4096,y=4096,z=8,angle=0)
        configure(self.d,state(self.w),dict(stock=[dict(item=0xf,count=500),dict(item=0x998,count=3)],flags=MASK,prompt='Trade?',response='Look around.'))
    def publish(self):
        out=self.root/'Merchant.esp';export(self.w,self.m,out);return {r.id:r for r in walk(out.read_bytes())}
    def test_stock_actor_dialogue(self):
        self.setup_role();r=self.d['merchant'];p=self.root/'save.json';self.w.save(p);self.assertEqual(World.load(p).narrative,self.w.narrative)
        recs=self.publish();form=lambda n:0x1000000|int(n);a=recs[form(self.key)];ref=recs[form(self.key)+1];stock=recs[form(r['container'])];stockref=recs[stock.id+1];info=recs[form(r['topic'])+1]
        self.assertEqual(ref.fields()['XMRC'],fid(stockref.id));self.assertEqual(stockref.fields()['NAME'],fid(stock.id));self.assertTrue(stockref.flags&PERSIST);self.assertEqual(stockref.path[-1][0],8)
        self.assertEqual([U('<Ii',b) for k,b in fields(stock.data()) if k=='CNTO'],[(15,500),(0x998,3)]);self.assertNotIn(0x998,[U('<I',b)[0] for k,b in fields(a.data()) if k=='CNTO']);self.assertEqual(U('<I',a.fields()['AIDT'],8)[0],MASK)
        self.assertEqual(info.fields()['ANAM'],fid(a.id));self.assertEqual(next(b for k,b in fields(info.data()) if k=='SCDA'),bytes.fromhex('7311070001006e00000000'))
        self.assertEqual(recs[form(r['quest'])].typ,'QUST')
        config={k:v for k,v in r.items() if k not in ('container','quest','topic')};config['response']='New stock.';configure(self.d,state(self.w),config);self.assertEqual(self.d['merchant']['topic'],r['topic']);self.assertEqual(self.publish()[info.id].fields()['NAM1'],z('New stock.'))
        configure(self.d,state(self.w),None);self.assertNotIn(stock.id,self.publish())
    def test_bad_placement_missing_stock(self):
        self.setup_role();self.d['placement']=None
        with self.assertRaisesRegex(ValueError,'Place merchant'):self.publish()
        self.d['placement']=dict(world=0,cell=0,x=4096,y=4096,z=8,angle=0);self.d['merchant']['stock'][0]['item']=0x888
        with self.assertRaisesRegex(ValueError,'missing'):self.publish()
    def test_dlc_and_multiworld(self):
        from dlc import load_data,SLOTS
        from multiworld import add,STRIDE
        self.setup_role();p=self.root/'HonestHearts.esm';p.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,2,0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))],1)+group(0,'MISC',record('MISC',0x1000999,[('EDID',z('DLCStock'))])))
        self.m=load_data(self.root);n=SLOTS['honesthearts.esm']<<24|0x999;self.d['merchant']['stock'].append(dict(item=n,count=9));self.w=add(self.w,'Second','Second',1);c=new_cell(self.w,'ShopTwo');self.w.interiors.append(c);self.w.narrative['npcs'][self.key]['placement']=dict(world=1,cell=c['slot'],x=4096,y=4096,z=8,angle=0)
        recs=self.publish();r=self.w.narrative['npcs'][self.key]['merchant'];base=0x2000000|int(r['container']);stock=recs[base];self.assertIn((0x1000999,9),[U('<Ii',b) for k,b in fields(stock.data()) if k=='CNTO']);self.assertEqual(recs[base+1].path[-2:],((6,fid(0x2004000+STRIDE)),(8,fid(0x2004000+STRIDE))))
    def test_original_interior(self):
        self.setup_role();self.d['placement']=dict(world=-1,cell=0x103,x=100,y=100,z=10,angle=0);r=self.d['merchant'];recs=self.publish();ref=recs[(0x1000000|int(r['container']))+1];self.assertEqual(ref.path[-2:],((6,fid(0x103)),(8,fid(0x103))))
    def test_ui(self):
        import os
        from unittest.mock import patch
        from app import App
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        self.setup_role()
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.m;app.select_workflow(NARRATIVE);app.update();dlg=EditDialog(app.workflows.narrative_panel,'npcs',self.key);panel=dlg.roles_panel;dlg.npc_tabs.select(panel);app.update();self.assertTrue(panel.tree.winfo_viewable());panel.response.set('New stock!');dlg.save();app.update();self.assertEqual(app.world.narrative['npcs'][self.key]['merchant']['response'],'New stock!');app.undo_action();app.update();self.assertEqual(app.world.narrative['npcs'][self.key]['merchant']['response'],'Look around.')
