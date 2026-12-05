import unittest,time
from unittest.mock import patch
from copy import deepcopy
from core import World,export,walk,U,P,z
from records import Patch,Index
from ftt.projects.project_records import prepare,draft
from multiworld import add,switch,STRIDE
from interiors import new_cell
from ftt.records.record_usage import report,labels
from ftt.records.record_lists import dumps
import test_record_environment

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        f=test_record_environment.EnvironmentTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.root=f.root;self.m=f.m;self.idx=f.idx
    def definitions(self,w=None):
        p=Patch();ids={}
        for key,n in [('lighting',0x300),('weather',0x302),('climate',0x303),('acoustic',0x304),('water',0x305),('encounter',0x306),('music',0x310)]:
            changes={'EDID':'Custom'+key.title()}
            if key=='climate':changes['weather_entries']=dumps([[f"project:{ids['weather']:06X}",100]])
            ids[key]=p.stage(self.idx,self.f.row(n),changes,True)['local']
        return prepare(w or World(size=1),self.m,self.idx,p),ids
    def test_single_and_multiworld_assignment(self):
        w,ids=self.definitions();w.environment={k:ids[k] for k in ('climate','water','encounter','music')};w.environment['lod_water']=ids['water'];c=new_cell(w,'First interior');w.interiors.append(c);c['environment']={k:ids[k] for k in ('lighting','encounter','acoustic','music')}
        for i in range(2):
            if i:w=add(w,'Other','OtherWorld');w.environment={'climate':ids['climate']};c2=new_cell(w,'Second interior');c2['environment']={'lighting':ids['lighting']};w.interiors.append(c2)
            path=self.root/'p.ftt';w.save(path);w=World.load(path);out=self.root/'p.esp';export(w,self.m,out);rs={r.id:r for r in walk(out.read_bytes())};slot=1
            lookup=lambda key:next(r.id for r in rs.values() if r.fields().get('EDID')==z('Custom'+key.title()))
            wr=rs[(slot<<24)|0x800].fields();self.assertEqual({k:U('<I',wr[k])[0] for k in ('CNAM','NAM2','NAM3','XEZN','ZNAM')},{'CNAM':lookup('climate'),'NAM2':lookup('water'),'NAM3':lookup('water'),'XEZN':lookup('encounter'),'ZNAM':lookup('music')})
            cell=rs[(slot<<24)|0x4000].fields();self.assertEqual(cell['LTMP'],P('<I',lookup('lighting')));self.assertEqual(cell['LNAM'],P('<I',0x1ff));self.assertEqual(cell['XCAS'],P('<I',lookup('acoustic')));self.assertEqual(cell['XEZN'],P('<I',lookup('encounter')));self.assertEqual(cell['XCMO'],P('<I',lookup('music')))
            if i:self.assertEqual(rs[(slot<<24)|(0x800+STRIDE)].fields()['CNAM'],P('<I',lookup('climate')));self.assertEqual(rs[(slot<<24)|(0x4000+STRIDE)].fields()['LTMP'],P('<I',lookup('lighting')))
        # Removing a definition assigned in the inactive world must be rejected.
        p=draft(w.record_registry);p.data['edits']=[e for e in p.data['edits'] if e.get('local')!=ids['acoustic']]
        with self.assertRaisesRegex(ValueError,'assigned environment'):prepare(w,self.m,self.idx,p)
        # No accidental type substitution even if a saved project is malformed.
        w.environment={'climate':ids['music']}
        out.write_bytes(b'old output')
        with self.assertRaisesRegex(ValueError,'incompatible'):export(w,self.m,out)
        self.assertEqual(out.read_bytes(),b'old output')
    def test_dlc_assignment_and_archive(self):
        from core import record,group,export_archive,fields
        from test_records import plugin
        from dlc import load_data
        import zipfile
        dlc=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'CLMT',record('CLMT',0x01000320,[('EDID',z('DLCClimate')),('WLST',P('<IiI',0x302,100,0)),('TNAM',bytes([36,42,108,114,10,0]))]))]);self.idx=Index([self.f.base,dlc]);self.m=load_data(self.root)
        p=Patch();e=p.stage(self.idx,self.idx.by_key['deadmoney.esm',0x01000320],{'EDID':'DLCProjectClimate'},True);w=prepare(World(size=1),self.m,self.idx,p);w.environment={'climate':e['local']};w=add(w,'Other','OtherWorld');w.environment={'climate':e['local']};w.export_exclusions=['location:1']
        path=self.root/'env.zip';result=export_archive(w,self.m,path)
        with zipfile.ZipFile(path) as f:rs=list(walk(f.read(result['plugin'])))
        ctx=[b[:-1] for k,b in fields(rs[0].data()) if k=='MAST'];self.assertEqual(ctx,[b'FalloutNV.esm',b'DeadMoney.esm']);climate=next(r for r in rs if r.typ=='CLMT');self.assertEqual(climate.id>>24,2);worlds=[r for r in rs if r.typ=='WRLD'];self.assertEqual(len(worlds),1);self.assertEqual(worlds[0].fields()['CNAM'],P('<I',climate.id))
    def test_usage_and_legacy(self):
        w,ids=self.definitions();w.environment={'climate':ids['climate']};r,opaque=report(w,self.m,self.idx,('project',ids['climate']));self.assertIn(('Uses','CustomWeather · WTHR','WLST',('project',ids['weather'])),r);self.assertIn(('Used by',w.name,'Climate',('location',0,-1)),r);r,_=report(w,self.m,self.idx,('project',ids['weather']));self.assertIn(('Used by','CustomClimate · CLMT','WLST',('project',ids['climate'])),r);self.assertIn(('project',ids['climate']),[k for k,n,t,a in labels(w.record_registry)]);w.record_registry.pop('types');w.record_registry.pop('catalog');w.validate();self.assertTrue(labels(w.record_registry,self.idx));legacy=World(**{k:v for k,v in vars(World(size=1)).items() if k!='environment'});self.assertEqual(legacy.environment,{})
    def test_gui_assignment_usage_navigation(self):
        from app import App
        from dlc import load_data
        from ftt.projects.project_record_ui import open_environment
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=load_data(self.root);app.world,ids=self.definitions();app.sync(draw=False);dialog=open_environment(app);deadline=time.monotonic()+8
        while not dialog.picker and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertIsNotNone(dialog.picker);dialog.picker.tree.selection_set(str(ids['climate']));dialog.picker.select();dialog.commit();self.assertEqual(app.world.environment,{'climate':ids['climate']});app.undo_action();self.assertEqual(app.world.environment,{});app.redo_action();self.assertEqual(app.world.environment,{'climate':ids['climate']})
        studio=app.open_records();deadline=time.monotonic()+8
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy);studio.open_identity(('project',ids['climate']));self.assertEqual(studio.properties.local,ids['climate']);studio.refresh_usage();studio.refresh_graph();self.assertTrue(studio.graph_canvas.find_withtag('node10_0'));self.assertTrue(studio.graph_canvas.find_withtag('node430_0'));self.assertIn(('project',ids['weather']),studio.usage_targets.values());self.assertIn(('location',0,-1),studio.usage_targets.values());iid=next(k for k,v in studio.usage_targets.items() if v==('project',ids['weather']));studio.usage_tree.selection_set(iid);studio.open_usage();self.assertEqual(studio.properties.local,ids['weather']);studio.close()

class NPCRegistryIntegrationTests(unittest.TestCase):
    def setUp(self):
        from test_npc_design import NPCDesignTests
        f=NPCDesignTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.root=f.root;self.m=f.m;self.w=f.w
        from core import Master,record,group
        p=self.m.path;p.write_bytes(p.read_bytes()+group(0,'MISC',record('MISC',0x950,[('EDID',z('TestSupply')),('FULL',z('Supplies')),('DATA',P('<If',5,1.))])))
        self.m=Master(p);self.idx=Index([p]);p=Patch();self.local=p.stage(self.idx,self.idx.by_key['falloutnv.esm',0x950],{'EDID':'CustomSupply','FULL':'Custom supplies'},True)['local'];self.w=prepare(self.w,self.m,self.idx,p)
        from ftt.actors.npc_inventory import PROJECT_BASE
        self.item=PROJECT_BASE+self.local
    def test_npc_project_inventory_export_and_guard(self):
        d=self.w.narrative['npcs'][self.f.key];d['inventory']=[dict(item=self.item,count=7),dict(item=0x920,count=1)]
        for w in (self.w,add(self.w,'Other','OtherWorld')):
            out=self.root/'npcs.esp';export(w,self.m,out);rs=list(walk(out.read_bytes()));npc=next(r for r in rs if r.typ=='NPC_');item=next(r for r in rs if r.typ=='MISC');self.assertEqual([U('<Ii',b) for k,b in __import__('core').fields(npc.data()) if k=='CNTO'],[(item.id,7),(0x920,1)])
        r,_=report(self.w,self.m,self.idx,('project',self.local));self.assertIn(('Used by',d['name'],'Inventory ×7',('npc',self.f.key)),r);p=draft(self.w.record_registry);p.data['edits'].clear()
        with self.assertRaisesRegex(ValueError,'project inventory item'):prepare(self.w,self.m,self.idx,p)
    def test_gui_project_items_first_and_save(self):
        from app import App
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.m;app.select_workflow(NARRATIVE);app.update();dlg=EditDialog(app.workflows.narrative_panel,'npcs',self.f.key);panel=dlg.inventory_panel;panel.mode.set('Custom inventory');panel.change_mode();panel.refresh_catalog();self.assertEqual(panel.available.get_children()[0],str(self.item));panel.available.selection_set(str(self.item));panel.qty.set('3');panel.add_item();dlg.save();app.update();self.assertEqual(app.world.narrative['npcs'][self.f.key]['inventory'],[dict(item=self.item,count=3)])

if __name__=="__main__":unittest.main()
