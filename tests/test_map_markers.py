import unittest,math
from core import World,Master,record,group,z,walk,export,U,fid,PERSIST,node_count
from ftt.travel.map_markers import put,rows,home_pose
from multiworld import add,switch,STRIDE
import test_core

class MapMarkers(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
        from test_npc_visual_placement import persistent_fixture
        m=persistent_fixture(self.f.m);m.path.write_bytes(m.path.read_bytes()+group('0' if False else 0,'STAT',record('STAT',0x3b,[('EDID',z('XMarkerHeading'))]),record('STAT',0x10,[('EDID',z('MapMarker'))])))
        self.m=Master(m.path);self.w=World(size=1,relief=0,auto_navigation=False);self.p=self.f.root/'Markers.esp'
    def check_marker(self,blob,flags,owner,name):
        rs={r.id:r for r in walk(blob)};mr=next(r for r in rs.values() if r.fields().get('FULL')==z(name) and 'XMRK' in r.fields());d=mr.fields();head=rs[U('<I',d['XLKR'])[0]]
        self.assertEqual(d['NAME'],fid(0x10));self.assertEqual(d['FNAM'],bytes([flags]));self.assertEqual(d['TNAM'],b'\x02\0');self.assertEqual(head.fields()['NAME'],fid(0x3b));self.assertEqual(head.fields()['DATA'],d['DATA']);self.assertEqual(mr.path[-2:],((6,fid(owner)),(8,fid(owner))));self.assertEqual(head.path,mr.path);self.assertTrue(mr.flags&PERSIST and head.flags&PERSIST);self.assertEqual(U('<I',rs[0].fields()['HEDR'],4)[0],node_count(blob)-1);return mr.id
    def test_native_and_save(self):
        key=put(self.w,0,None,'My home',dict(x=512,y=512,z=520,angle=90),flags=3)
        path=self.f.root/'Saved.ftt';self.w.save(path);w=World.load(path);self.assertEqual(rows(w),rows(self.w));export(w,self.m,self.p);old=self.check_marker(self.p.read_bytes(),3,0x01000801,'My home')
        put(w,0,None,'Renamed',dict(x=700,y=700,z=520,angle=180),flags=1,key=key);export(w,self.m,self.p);self.assertEqual(old,self.check_marker(self.p.read_bytes(),1,0x01000801,'Renamed'))
    def test_original_anchor(self):
        from ftt.projects.project_start import blank_world
        from original_locations import include
        w=blank_world('Home project');w.auto_navigation=False;include(w,self.m,0x106);put(w,0,0x106,'Mojave home',dict(x=400,y=600,z=520,angle=0));export(w,self.m,self.p);self.check_marker(self.p.read_bytes(),0,0x105,'Mojave home');self.assertFalse(any(r.typ=='WRLD' and r.id>>24 for r in walk(self.p.read_bytes())))
    def test_multiverse_and_exclusion(self):
        w=add(self.w,'Other','OtherWorld',1,42,0);w.auto_navigation=False;put(w,1,None,'Other home',dict(x=600,y=600,z=520,angle=0),flags=1);export(w,self.m,self.p);b=self.p.read_bytes();self.check_marker(b,1,0x01000801+STRIDE,'Other home');export(switch(w,0),self.m,self.p);self.assertEqual(b,self.p.read_bytes());w.export_exclusions=['location:1'];export(w,self.m,self.p);self.assertFalse(any('XMRK' in r.fields() for r in walk(self.p.read_bytes())))
    def test_invalid_and_atomic(self):
        with self.assertRaises(ValueError):put(self.w,0,None,'Bad',dict(x=-1,y=0,z=0,angle=0))
        self.assertFalse(rows(self.w));put(self.w,0,None,'Home',dict(x=100,y=100,z=520,angle=0));self.m.entries.pop(0x3b);self.p.write_bytes(b'old')
        with self.assertRaisesRegex(ValueError,'XMarkerHeading'):export(self.w,self.m,self.p)
        self.assertEqual(self.p.read_bytes(),b'old')
    def test_arrival_faces_door(self):
        d=dict(x=1000,y=1200,offset=0,angle=90);p=home_pose(self.w,d,False);self.assertAlmostEqual(p['x'],1096);self.assertAlmostEqual(p['angle'],270);self.assertEqual(p['z'],520)

class MarkerWizard(unittest.TestCase):
    def setUp(self):
        from test_player_home import PlayerHome
        self.f=PlayerHome();self.f.setUp();self.addCleanup(self.f.doCleanups);self.a=self.f.a
        m=self.a.game_master;m.path.write_bytes(m.path.read_bytes()+group(0,'STAT',record('STAT',0x3b,[('EDID',z('XMarkerHeading'))]),record('STAT',0x10,[('EDID',z('MapMarker'))])));self.a.game_master=Master(m.path);self.a.sync();self.a.update()
    def test_wizard_and_manager(self):
        from workflow_wizards import open_task
        from ftt.construction.housing_templates import copy_layout
        from ftt.travel.map_marker_ui import open_manager
        from ftt.construction.player_home import transform
        a=self.a;w=self.f.exterior();d=open_task(a,'home');a.update();d.house=a.game_master.entries[0x600];d.door=a.game_master.entries[0x102];d.house_pose=transform(0x600,dict(x=1800,y=2000,offset=w.height(1800,2000),angle=90),w);d.door_pose=transform(0x102,dict(x=2200,y=2000,offset=w.height(2200,2000),angle=90),w);d.set_layout(copy_layout(a.game_master,0x400));d.fast_travel.set(True);d.marker_name.set('Courier cabin');d.marker_availability.set('Fast travel immediately');self.assertTrue(d.submit());a.update();self.assertEqual(rows(a.world)['0']['name'],'Courier cabin');self.assertEqual(rows(a.world)['0']['flags'],3)
        a.undo_action();self.assertFalse(rows(a.world));a.redo_action();self.assertEqual(len(rows(a.world)),1)
        manager=open_manager(a);a.update();manager.tree.selection_set('0');manager.edit();a.update();draft=manager.grab_current();self.assertEqual(draft.name.get(),'Courier cabin');visual=draft.visual();a.update();self.assertIsNotNone(visual,draft.note.get());visual.update_target(dict(x=2400,y=2000,offset=528,angle=180));visual.apply();a.update();self.assertEqual(float(draft.pose['x'].get()),2400);draft.name.set('Cabin renamed');self.assertTrue(draft.save());a.update();self.assertEqual(rows(a.world)['0']['name'],'Cabin renamed');self.assertEqual(rows(a.world)['0']['x'],2400);manager.destroy()
    def test_original_wizard_marker(self):
        from workflow_wizards import open_task
        from ftt.construction.housing_templates import copy_layout
        from test_npc_visual_placement import persistent_fixture
        from ftt.travel.map_marker_ui import open_manager
        a=self.a;a.game_master=persistent_fixture(a.game_master);a.sync();a.update();d=open_task(a,'home');mp=d.choose_original();a.update();mp.selected=(0,0);mp.choose();a.update();d.house=a.game_master.entries[0x600];d.door=a.game_master.entries[0x102];d.house_pose=dict(base=0x600,x=1800,y=2000,offset=512,angle=90,scale=1.,angle_x=0.,angle_y=0.);d.door_pose=dict(base=0x102,x=2200,y=2000,offset=512,angle=90,scale=1.,angle_x=0.,angle_y=0.);d.set_layout(copy_layout(a.game_master,0x400));d.fast_travel.set(True);self.assertTrue(d.submit());a.update();self.assertEqual(rows(a.world)['0']['cell'],0x106);self.assertEqual(rows(a.world)['0']['name'],'My home');manager=open_manager(a);manager.tree.selection_set('0');manager.edit();a.update();draft=manager.grab_current();visual=draft.visual();a.update();self.assertIsNotNone(visual,draft.note.get());visual.update_target(dict(x=2400,y=2000,offset=520,angle=180));visual.apply();a.update();self.assertTrue(draft.save());a.update();self.assertEqual(rows(a.world)['0']['x'],2400);manager.destroy()

class MarkerLifecycle(MapMarkers):
    def test_copy_and_remove_exterior(self):
        from ftt.projects.project_transfer import copy_items
        from ftt.projects.project_content_removal import remove_location
        put(self.w,0,None,'Travel camp',dict(x=1000,y=1000,z=520,angle=0));target=World(name='Destination',edid='Destination',size=1)
        result=copy_items(self.w,target,[('location',0,-1)],self.m)
        dest=result[0] if isinstance(result,tuple) else result
        self.assertEqual(len(rows(dest)),1);item=next(iter(rows(dest).values()));self.assertEqual(item['name'],'Travel camp');self.assertEqual(item['world'],1)
        cleaned=remove_location(dest,1);self.assertFalse(rows(cleaned));self.assertEqual(len(rows(self.w)),1)
    def test_automatic_navigation_coverage(self):
        self.w.auto_navigation=True;put(self.w,0,None,'Camp',dict(x=1800,y=1800,z=520,angle=0));r=export(self.w,self.m,self.p);self.assertGreater(r['automatic_navigation']['exterior_cells'],0);self.assertFalse(r.get('map_marker_warnings'))
    def test_original_archive(self):
        import zipfile
        from core import export_archive
        from ftt.projects.project_start import blank_world
        from original_locations import include
        w=blank_world('Home project');w.auto_navigation=False;include(w,self.m,0x106);put(w,0,0x106,'My home',dict(x=600,y=700,z=520,angle=0));path=self.f.root/'Home.zip';r=export_archive(w,self.m,path);self.assertTrue(r['plugin'].endswith('.esp'))
        with zipfile.ZipFile(path) as zf:self.check_marker(zf.read(r['plugin']),0,0x105,'My home')
