import unittest, zipfile
from unittest.mock import patch
from core import World,export,export_archive,walk,U,fid,PERSIST,node_count
from multiworld import add,switch,worlds,STRIDE,connect,cross_pose
from ftt.travel.door_network import ref_id
from interiors import new_cell
from test_door_network import door
import test_core
class MultiWorldTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.w=World(size=1);self.w.objects=[door(0)];self.w=add(self.w,'Canyon','NVFMT_Canyon',2);self.w.objects=[door(0,2500,2600)]
    def test_save_switch_and_stable_ids(self):
        w=self.w;p=self.f.root/'project.json';w.save(p);r=World.load(p);r.validate();self.assertEqual(r.world_slot,1);self.assertEqual(worlds(r)[0].objects[0]['x'],1600);r=switch(r,0);self.assertEqual(r.size,1);self.assertEqual(switch(r,1).size,2)
        dest=self.f.root/'Project.esp';export(w,self.f.m,dest);first=dest.read_bytes();export(r,self.f.m,dest);self.assertEqual(first,dest.read_bytes());recs={a.id:a for a in walk(first)};self.assertIn(0x01000800,recs);self.assertIn(0x01000800+STRIDE,recs);self.assertEqual(sum(x.typ=='LAND' for x in recs.values()),5)
    def test_cross_world_teleports(self):
        w=self.w;l=connect(w,self.f.m,(0,-1,0),(1,-1,0),reverse_b=True);p=self.f.root/'Cross.esp';export(w,self.f.m,p);r={r.id:r for r in walk(p.read_bytes())};a=ref_id((-1,0));b=a+STRIDE
        self.assertTrue(r[a].flags&PERSIST);self.assertTrue(r[b].flags&PERSIST);self.assertEqual(r[a].path[-2:],((6,fid(0x01000801)),(8,fid(0x01000801))));self.assertEqual(r[b].path[-2:],((6,fid(0x01000801+STRIDE)),(8,fid(0x01000801+STRIDE))))
        self.assertEqual(U('<I',r[a].fields()['XTEL'])[0],b);self.assertEqual(U('<I',r[b].fields()['XTEL'])[0],a);self.assertAlmostEqual(U('<6f',r[a].fields()['XTEL'],4)[0],cross_pose(w,(1,-1,0),l,'b')[0]);self.assertEqual(U('<I',r[0].fields()['HEDR'],4)[0],node_count(p.read_bytes())-1)
    def test_shared_original_cell(self):
        w=self.w;w.route=dict(cell=0x103,door=0x102,x=800,y=200,z=10,angle=30);w.other_worlds['0']['route']=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30);p=self.f.root/'Shared.esp';export(w,self.f.m,p);r=list(walk(p.read_bytes()));self.assertEqual(sum(x.id==0x103 for x in r),1);self.assertEqual(sum(x.typ=='REFR' and 'XTEL' in x.fields() for x in r),4)
    def test_cross_interior_and_nav(self):
        w=self.w;c=new_cell(w,'Room');c['objects']=[door(0,4000,4000)];w.interiors.append(c);connect(w,self.f.m,(0,-1,0),(1,0,0));w.navigation={'export':True,'cells':{'0,0':[1]*256,'1,0':[1]*256}};p=self.f.root/'Indoor.esp';export(w,self.f.m,p);r={a.id:a for a in walk(p.read_bytes())};cell=0x01004000+STRIDE;self.assertEqual(r[ref_id((0,0))+STRIDE].path[-2:],((6,fid(cell)),(8,fid(cell))));self.assertEqual(U('<I',r[0x01030000+STRIDE].fields()['DATA'])[0],0x01001000+STRIDE);self.assertEqual(U('<I',r[0x01030000+STRIDE].fields()['NVEX'],4)[0],0x01030001+STRIDE)
    def test_archive_name_and_validation(self):
        w=self.w;p=self.f.root/'Multi.zip';export_archive(w,self.f.m,p)
        with zipfile.ZipFile(p) as f:self.assertEqual(f.namelist(),['NVFMT_Dustwater.esp'])
        old=p.read_bytes();w.edid='NVFMT_Dustwater';self.assertRaises(ValueError,export_archive,w,self.f.m,p);self.assertEqual(p.read_bytes(),old)
    def test_ui_switch_and_history(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.f.m;a.world=self.w;a.sync();a.update();d=a.open_project_explorer();a.update();self.assertEqual(len(d.tree.get_children()),2);a.select_workflow('World Builder');self.assertTrue(a.switch_exterior(0));self.assertEqual(a.world.size,1);a.snapshot('Change seed');a.world.seed=15;a.finish_edit();a.switch_exterior(1);a.undo_action();self.assertEqual(a.world.world_slot,0);self.assertEqual(a.world.seed,42);a.redo_action();self.assertEqual(a.world.seed,15)

import test_game_preview
class CrossPreviewTests(unittest.TestCase):
    setUp=test_game_preview.PreviewGUI.setUp
    def test_cross_world_roundtrip(self):
        from game_preview import EYE_HEIGHT
        a=self.a;w=a.world;w.objects=[door(0,2048,2248)];w.objects[0]['angle']=0
        w=add(w,'Canyon','NVFMT_Canyon',2,relief=0);w.objects=[door(0,3000,3000)];w.objects[0]['angle']=0
        connect(w,a.game_master,(0,-1,0),(1,-1,0));a.world=switch(w,0);a.sync();a.update();p=a.open_game_preview();a.update();p.camera.x=2048;p.camera.y=2088;p.camera.z=a.world.height(2048,2248)+32+EYE_HEIGHT;p.camera.yaw=0
        self.assertTrue(p.use_door());self.assertEqual(a.world.world_slot,0);self.assertEqual(p.scene_world().world_slot,1);self.assertFalse(p.readonly_scene());self.assertEqual((p.camera.x,p.camera.y),(3000,2840));p.draw();self.assertIsNotNone(p.ground);self.assertTrue(p.use_door());self.assertEqual(p.scene_world().world_slot,0);self.assertFalse(p.readonly_scene());p.close();self.assertFalse(self.errors)

class MultiWorldGraphTests(unittest.TestCase):
    setUp=MultiWorldTests.setUp
    def test_project_graph_and_remove(self):
        from multiworld import combined_graph,remove
        w=self.w;connect(w,self.f.m,(0,-1,0),(1,-1,0));nodes,edges,dist,keys=combined_graph(w,self.f.m);self.assertEqual(len(nodes),2);self.assertEqual(len(dist),2);self.assertEqual(len(edges),1);w=remove(w,1);self.assertEqual(w.world_slot,0);self.assertFalse(w.cross_links);self.assertEqual(w.next_world_slot,2);w=add(w,'Valley','Valley',1);self.assertEqual(w.world_slot,2)
