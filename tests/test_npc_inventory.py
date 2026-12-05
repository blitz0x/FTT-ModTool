import unittest,os
from unittest.mock import patch
from core import Master,World,record,group,z,P,U,walk,fields,export,string
from dlc import load_data,SLOTS
from ftt.actors.npc_inventory import rows_from_parts,conflicts
from narrative import clone_parts
from test_npc_design import NPCDesignTests

class InventoryTests(unittest.TestCase):
    setUp=NPCDesignTests.setUp
    def prepare(self):
        p=self.m.path
        p.write_bytes(p.read_bytes()+group(0,'WEAP',record('WEAP',0x930,[('EDID',z('TestWeapon')),('FULL',z('Test gun'))]))+group(0,'AMMO',record('AMMO',0x932,[('EDID',z('TestAmmo')),('FULL',z('Test rounds'))])))
        self.m=Master(p)
    def test_inventory_replacement_persistence_and_empty(self):
        self.prepare();self.d.update(origin='template',inventory=[dict(item=0x930,count=2),dict(item=0x932,count=120),dict(item=0x920,count=1),dict(item=0x922,count=1)])
        p=self.root/'project.json';self.w.save(p);w=World.load(p);self.assertEqual(w.narrative,self.w.narrative)
        out=self.root/'Inventory.esp';export(w,self.m,out);npc=next(r for r in walk(out.read_bytes()) if r.typ=='NPC_');self.assertEqual(rows_from_parts(fields(npc.data())),self.d['inventory']);self.assertNotIn('COED',npc.fields());self.assertEqual(len(conflicts(self.d['inventory'],self.m)),1)
        self.d['inventory']=[];export(self.w,self.m,out);npc=next(r for r in walk(out.read_bytes()) if r.typ=='NPC_');self.assertEqual(rows_from_parts(fields(npc.data())),[])
    def test_invalid_quantities_and_missing_atomic(self):
        self.prepare();out=self.root/'Inventory.esp';export(self.w,self.m,out);before=out.read_bytes()
        for rows in [[dict(item=0x930,count=0)],[dict(item=0x930,count=True)],[dict(item=0x930,count=1)]*2,[dict(item=0x999,count=1)]]:
            self.d['inventory']=rows
            with self.assertRaises(ValueError):export(self.w,self.m,out)
            self.assertEqual(out.read_bytes(),before)
    def test_dlc_master_remap_and_multiworld(self):
        self.prepare()
        from multiworld import add
        def dlc(name,deps,item):
            h=[('HEDR',P('<fII',1.34,2,0x1000))]
            for dep in deps:h.extend([('MAST',z(dep)),('DATA',P('<Q',0))])
            (self.root/name).write_bytes(record('TES4',0,h,1)+group(0,'AMMO',record('AMMO',(len(deps)<<24)|item,[('EDID',z(name+'Ammo')),('FULL',z('DLC ammunition'))])))
        dlc('HonestHearts.esm',['FalloutNV.esm'],0x123);dlc('DeadMoney.esm',['FalloutNV.esm','HonestHearts.esm'],0x124);m=load_data(self.root)
        n=SLOTS['deadmoney.esm']<<24|0x124;self.assertIn(n,m.npc_items);self.d['inventory']=[dict(item=n,count=25),dict(item=0x932,count=40)]
        for w in (self.w,add(self.w,'Second','Second',1)):
            out=self.root/'Inventory.esp';export(w,m,out);recs=list(walk(out.read_bytes()));self.assertEqual([string(b) for k,b in fields(recs[0].data()) if k=='MAST'],['FalloutNV.esm','HonestHearts.esm','DeadMoney.esm']);npc=next(r for r in recs if r.typ=='NPC_');self.assertEqual(rows_from_parts(fields(npc.data())),[dict(item=0x02000124,count=25),dict(item=0x932,count=40)]);self.assertEqual(npc.id>>24,3)
    def test_ui_save_and_reopen(self):
        self.prepare()
        from app import App
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();owner=a.workflows.narrative_panel
        dlg=EditDialog(owner,'npcs',self.key);p=dlg.inventory_panel;dlg.npc_tabs.select(3);a.update();p.mode.set('Custom inventory');p.change_mode();self.assertEqual(dlg.npc_tabs.tab(1,'state'),'disabled');p.copy_starting();self.assertEqual(p.rows,[dict(item=0x922,count=1),dict(item=0x921,count=1)]);p.category.set('Ammunition');self.assertEqual(p.available.get_children(),('2354',));p.available.selection_set('2354');p.qty.set('50');p.add_item();p.qty.set('60');p.set_quantity();dlg.save();a.update();self.assertEqual(self.w.narrative['npcs'][self.key]['inventory'][-1],dict(item=0x932,count=60));dlg=EditDialog(owner,'npcs',self.key);self.assertTrue(dlg.inventory_panel.custom());self.assertEqual(dlg.inventory_panel.rows[-1],dict(item=0x932,count=60));dlg.destroy()
