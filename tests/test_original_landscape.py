import unittest,time
from unittest.mock import patch
from core import World,Master,record,group,z,P,U,fields,walk,export,export_archive,decode_height
from original_landscape import source,fresh,brush,edit_parts
from original_locations import include,exclude,modified,has_changes
from multiworld import add
from test_record_integration import IntegrationTests
from test_core import Tests

class LandscapeTests(unittest.TestCase):
    setUp=Tests.setUp
    tearDown=Tests.tearDown
    def test_bounded_height_and_texture_export(self):
        self.m.path.write_bytes(self.m.path.read_bytes()+group(0,'LTEX',record('LTEX',0x150,[('EDID',z('NewGround'))])))
        self.m=Master(self.m.path);w=World(size=1);include(w,self.m,0x106);r=source(self.m,0x106);d=brush(r,fresh(r),self.m,16,16,8,15);d['textures']['2']=0x150;w.original_areas['262']['landscape']=d
        old=r.fields();new=dict(edit_parts(r,d,self.m));h0=decode_height(old['VHGT']);h=decode_height(new['VHGT']);self.assertEqual(h[16][16],h0[16][16]+15);self.assertEqual(h[0],h0[0]);self.assertEqual(h[-1],h0[-1]);self.assertEqual([x[0] for x in h],[x[0] for x in h0]);self.assertEqual([x[-1] for x in h],[x[-1] for x in h0]);self.assertEqual(new['VNML'][:99],old['VNML'][:99]);self.assertEqual(new['VCLR'],old['VCLR']);self.assertIn(0x150,[U('<I',new['VTEX'],i)[0] for i in range(0,len(new['VTEX']),4)])
        self.assertFalse(exclude(w,0x106));self.assertTrue(has_changes(modified(w,self.m)['mojave',0,0]));w=add(w,'Another','Another');path=self.root/'test.ftt';w.save(path);w=World.load(path);out=self.root/'test.esp';export(w,self.m,out);land=next(r for r in walk(out.read_bytes()) if r.id==0x107);self.assertEqual(land.data(),b''.join(__import__('core').sub(k,b) for k,b in edit_parts(r,d,self.m)));self.assertEqual(land.path[-2:],((6,P('<I',0x106)),(9,P('<I',0x106))))
        from preview_travel import editable_cell_refs
        _,terrain,_,_,_=editable_cell_refs(w,0x106,self.m);self.assertEqual(terrain[0].vertices[16*33+16][2],h[16][16]*8)
        self.assertTrue(export_archive(w,self.m,self.root/'out.zip')['plugin'].endswith('.esp'))
        before=out.read_bytes();w.original_areas['262']['landscape']['source']='0'*64
        with self.assertRaisesRegex(ValueError,'LAND changed'):export(w,self.m,out)
        self.assertEqual(before,out.read_bytes())
    def test_invalid_slope_is_atomic(self):
        r=source(self.m,0x106);d=fresh(r);d['vertices']['544']=8192
        with self.assertRaisesRegex(ValueError,'slope'):edit_parts(r,d,self.m)
    def test_gui_save_undo_preview(self):
        from app import App
        from original_landscape_ui import open_editor
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=World(size=1);a.game_master=self.m;a.sync();a.set_original_area_included(0x106,True);a.locations.open((-1,0x106));a.update();scene=a.locations.original_editor.scene;old=scene.terrain[0].vertices[16*33+16][2];d=open_editor(scene);self.assertIsNotNone(d);d.apply_brush();d.commit();a.update();self.assertEqual(scene.terrain[0].vertices[16*33+16][2],old+64);a.undo_action();a.update();self.assertEqual(scene.terrain[0].vertices[16*33+16][2],old);a.redo_action();a.update();self.assertEqual(scene.terrain[0].vertices[16*33+16][2],old+64)

class OriginalEnvironmentTests(unittest.TestCase):
    setUp=IntegrationTests.setUp
    definitions=IntegrationTests.definitions
    def test_original_environment_export_and_usage(self):
        from ftt.projects.project_records import prepare,draft
        from ftt.records.record_usage import report
        w,ids=self.definitions();include(w,self.m,0x103);include(w,self.m,0x106);w.original_areas['259']['environment']={'lighting':ids['lighting'],'music':ids['music']};w.original_areas['262']['environment']={'acoustic':ids['acoustic'],'encounter':ids['encounter']};w=add(w,'Other','Other');out=self.root/'original.esp';export(w,self.m,out);rs={r.id:r for r in walk(out.read_bytes())};lookup=lambda n:next(r.id for r in rs.values() if r.fields().get('EDID')==z('Custom'+n.title()));self.assertEqual(rs[0x103].fields()['LTMP'],P('<I',lookup('lighting')));self.assertEqual(rs[0x103].fields()['XCMO'],P('<I',lookup('music')));self.assertEqual(rs[0x103].fields()['DATA'],b'\1');self.assertEqual(rs[0x106].fields()['XCAS'],P('<I',lookup('acoustic')));self.assertEqual(rs[0x106].fields()['XEZN'],P('<I',lookup('encounter')));self.assertEqual(rs[0x104].fields()['CNAM'],P('<I',0x105));self.assertFalse(exclude(w,0x103));self.assertIn(('Used by',w.original_areas['259']['name'],'Lighting template',('location',-1,0x103)),report(w,self.m,self.idx,('project',ids['lighting']))[0]);p=draft(w.record_registry);p.data['edits']=[e for e in p.data['edits'] if e.get('local')!=ids['lighting']]
        with self.assertRaisesRegex(ValueError,'assigned environment'):prepare(w,self.m,self.idx,p)
        w.export_exclusions=['original:cell:259'];export(w,self.m,out);self.assertFalse(any(r.id==0x103 for r in walk(out.read_bytes())))
    def test_gui_original_assign_and_undo(self):
        from app import App
        from ftt.projects.project_record_ui import open_environment
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world,ids=self.definitions();a.game_master=self.m;a.sync();a.set_original_area_included(0x103,True);a.locations.open((-1,0x103));a.update();d=open_environment(a,0x103,True);deadline=time.monotonic()+8
        while not d.picker and time.monotonic()<deadline:a.update();time.sleep(.02)
        self.assertIsNotNone(d.picker);d.picker.tree.selection_set(str(ids['lighting']));d.picker.select();d.commit();a.update();self.assertEqual(a.world.original_areas['259']['environment'],{'lighting':ids['lighting']});a.undo_action();a.update();self.assertNotIn('environment',a.world.original_areas['259']);a.redo_action();a.update();self.assertEqual(a.world.original_areas['259']['environment'],{'lighting':ids['lighting']})

class OfficialEnvironmentTests(unittest.TestCase):
    setUp=IntegrationTests.setUp
    def test_official_only_no_registry_dlc_and_archive(self):
        from dlc import load_data
        from interiors import new_cell
        from location_environment import game_token
        from test_records import plugin
        plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'MUSC',record('MUSC',0x01000320,[('EDID',z('DLCMusic')),('FNAM',z('music\\test.mp3'))]))]);m=load_data(self.root);w=World(size=1);w.environment={'climate':game_token(0x303),'music':game_token(0x10000320)};c=new_cell(w,'Test');w.interiors.append(c);c['environment']={'lighting':game_token(0x300)};include(w,m,0x103);w.original_areas['259']['environment']={'music':game_token(0x10000320)};self.assertFalse(w.record_registry);out=self.root/'official.esp';export(w,m,out);rs={r.id:r for r in walk(out.read_bytes())};self.assertEqual(rs[0x02000800].fields()['ZNAM'],P('<I',0x01000320));self.assertEqual(rs[0x02004000].fields()['LTMP'],P('<I',0x300));self.assertEqual(rs[0x103].fields()['XCMO'],P('<I',0x01000320));self.assertTrue(export_archive(w,m,self.root/'off.zip')['plugin'].endswith('.esp'));before=out.read_bytes();w.environment['climate']=game_token(0x300)
        with self.assertRaisesRegex(ValueError,'incompatible official'):export(w,m,out)
        self.assertEqual(before,out.read_bytes())
    def test_official_and_project_mixed(self):
        from location_environment import game_token
        from ftt.records.record_usage import report
        w,ids=IntegrationTests.definitions(self);w.environment={'climate':ids['climate'],'music':game_token(0x310)};out=self.root/'mix.esp';export(w,self.m,out);rs={r.id:r for r in walk(out.read_bytes())};self.assertEqual(rs[0x01000800].fields()['ZNAM'],P('<I',0x310));self.assertIn(('Used by',w.name,'Music',('location',0,-1)),report(w,self.m,self.idx,('falloutnv.esm',0x310))[0])
    def test_readiness_warns_original_height(self):
        from ftt.projects.project_readiness import inspect
        w=World(size=1);include(w,self.m,0x106);r=source(self.m,0x106);w.original_areas['262']['landscape']=brush(r,fresh(r),self.m,16,16,5,8);self.assertTrue(any(x['area']=='Landscape' and x['level']=='Warning' for x in inspect(w,self.m)['issues']))
