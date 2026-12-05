import unittest
from unittest.mock import patch
from core import World,record,group,P,U,fid,z,walk,export,fields,string
from dlc import load_data,SLOTS
from multiworld import add
from original_locations import include,browse_status,catalog,checked
import test_narrative
import test_location_sources
from test_original_scenery import place

class NpcDlcExport(unittest.TestCase):
    setUp=test_narrative.NarrativeTests.setUp
    write=test_location_sources.LocationSourceTests.write
    cell_group=test_location_sources.LocationSourceTests.cell_group
    def assign(self,cid):
        self.w.narrative['npcs'][self.n]['placement']=dict(world=-1,cell=cid,x=100,y=200,z=30,angle=90)
    def test_lonesome_road_winning_world_cell_npc_scenery_multiworld(self):
        wr=record('WRLD',0x104,[('EDID',z('WastelandNV')),('CNAM',fid(0x01000777))]);cell=record('CELL',0x106,[('DATA',b'\0'),('XCLC',P('<iii',0,0,0)),('XOWN',fid(0x01000999))]);body=group(0,'WRLD',wr,group(1,0x104,group(4,0,group(5,0,cell))));self.write('LonesomeRoad.esm',['FalloutNV.esm'],body)
        m=load_data(self.root);self.assertIn(0x106,m.location_blocked);self.assertEqual(browse_status(m,0x106,catalog(m)[0x106]),'NPC placement ready');self.assign(0x106)
        k=place(self.w,m,0x106);w=add(self.w,'Other','Other',1);p=self.root/'Test.esp';export(w,m,p);rs=list(walk(p.read_bytes()));by={r.id:r for r in rs};self.assertEqual([string(v) for k,v in fields(rs[0].data()) if k=='MAST'],['FalloutNV.esm','LonesomeRoad.esm']);self.assertEqual(by[0x106].fields()['XOWN'],fid(0x01000999));self.assertEqual(by[0x104].fields()['CNAM'],fid(0x01000777));a=by[0x02000000|int(self.n)+1];self.assertEqual(a.path[-2:],((6,fid(0x106)),(9,fid(0x106))));self.assertEqual(a.fields()['NAME'],fid(0x02000000|int(self.n)));self.assertEqual(by[0x02000000|int(k)].path[-2:],a.path[-2:]);self.assertEqual(sum(r.id==0x106 for r in rs),1)
    def test_dlc_interior_new_and_winning_base_interior(self):
        body=self.cell_group(0x01000400,name='DLC room',extra=[('XOWN',fid(0x01000999))])+self.cell_group(0x103,extra=[('XOWN',fid(0x01000998))]);self.write('HonestHearts.esm',['FalloutNV.esm'],body);m=load_data(self.root);cid=SLOTS['honesthearts.esm']<<24|0x400
        for target,local,owner in [(cid,0x01000400,0x01000999),(0x103,0x103,0x01000998)]:
            self.assign(target);checked(m,target);p=self.root/'Test.esp';export(self.w,m,p);rs=list(walk(p.read_bytes()));self.assertEqual(next(r for r in rs if r.id==local).fields()['XOWN'],fid(owner));a=next(r for r in rs if r.typ=='ACHR');self.assertEqual(a.path[-2:],((6,fid(local)),(9,fid(local))))
    def test_npc_only_pins_dlc_without_scenery(self):
        self.write('LonesomeRoad.esm',['FalloutNV.esm'],group(0,'WRLD',record('WRLD',0x104,[('EDID',z('WastelandNV')),('CNAM',fid(0x01000777))])));m=load_data(self.root);self.assign(0x106);p=self.root/'NPC.esp';export(self.w,m,p);rs=list(walk(p.read_bytes()));self.assertIn(('MAST',z('LonesomeRoad.esm')),list(fields(rs[0].data())));self.assertEqual(next(r for r in rs if r.id==0x104).fields()['CNAM'],fid(0x01000777))
    def test_deleted_location_stays_blocked(self):
        self.write('LonesomeRoad.esm',['FalloutNV.esm'],group(0,'CELL',group(2,0,group(3,0,record('CELL',0x103,[('DATA',b'\1')],0x20)))));m=load_data(self.root);self.assign(0x103);self.assertEqual(browse_status(m,0x103,catalog(m)[0x103]),'Preview only');p=self.root/'Test.esp';p.write_bytes(b'previous');self.assertRaises(ValueError,export,self.w,m,p);self.assertEqual(p.read_bytes(),b'previous')

class ProjectPlacementUI(unittest.TestCase):
    setUp=test_narrative.NarrativeTests.setUp
    def test_project_first_and_optional_other_locations(self):
        from app import App
        from narrative_ui import EditDialog
        include(self.w,self.m,0x103)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow('NPCs & Quests');a.update();dlg=EditDialog(a.workflows.narrative_panel,'npcs',self.n);dlg.npc_tabs.select(2);a.update()
        self.assertIn((-1,0x103),dlg.locations.values());self.assertNotIn((-1,0x106),dlg.locations.values());self.assertEqual(list(dlg.locations.values())[:2],[None,(0,-1)])
        dlg.all_locations.set(True);dlg.refresh_placement_locations();self.assertIn((-1,0x106),dlg.locations.values());label=next(k for k,v in dlg.locations.items() if v==(-1,0x106));dlg.vars['location'].set(label);dlg.location_changed();dlg.all_locations.set(False);dlg.refresh_placement_locations();self.assertEqual(dlg.locations[dlg.get('location')],(-1,0x106));dlg.destroy()
