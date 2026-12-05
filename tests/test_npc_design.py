import unittest,os
from unittest.mock import patch
from core import Master,World,record,group,z,fid,P,U,walk,fields,export
from narrative import state,allocate,clone_parts
from ftt.actors.npc_design import generic_seeds,armor_catalog,slot_description
from test_core import Tests as Fixture

class NPCDesignTests(unittest.TestCase):
    def setUp(self):
        f=Fixture();f.setUp();self.addCleanup(f.tearDown);self.root=f.root;p=f.m.path
        race=group(0,'RACE',record('RACE',0x910,[('EDID',z('HumanRace')),('FULL',z('Human'))]))
        def npc(n,female):return record('NPC_',n,[('EDID',z('GenericFemale' if female else 'GenericMale')),('FULL',z('Wastelander')),('ACBS',P('<I',female|4)+b'\0'*20),('RNAM',fid(0x910)),('VTCK',fid(0x911)),('CNTO',P('<Ii',0x920,1)),('COED',b'\0'*12),('CNTO',P('<Ii',0x930,2)),('CNTO',P('<Ii',0x931,1)),('AIDT',b'\0'*20),('FGGS',b'\0'*4),('FGGA',b'\0'*4),('FGTS',b'\0'*4)])
        def armor(n,name,mask):return record('ARMO',n,[('EDID',z(name)),('FULL',z(name)),('BMDT',P('<IB',mask,0)),('MODL',z('male.nif')),('MOD3',z('female.nif'))])
        p.write_bytes(p.read_bytes()+race+group(0,'NPC_',npc(0x912,0),npc(0x913,1))+group(0,'ARMO',armor(0x920,'Coat',4),armor(0x921,'Hat',1024),armor(0x922,'Dress',4))+group(0,'LVLI',record('LVLI',0x931,[('EDID',z('RandomClothes'))])))
        self.m=Master(p);self.w=World(size=1);s=self.w.narrative=state(self.w);self.key=allocate(s);self.d=s['npcs'][self.key]=dict(edid='NVFMT_TestNPC',name='New NPC',base=0x913,clone=True,origin='generic',race=0x910,female=True,outfit=[0x922,0x921],placement=None)
    def test_generic_export(self):
        self.assertEqual(generic_seeds(self.m),{(0x910,False):0x912,(0x910,True):0x913});p=self.root/'NPC.esp';export(self.w,self.m,p);npc=next(r for r in walk(p.read_bytes()) if r.typ=='NPC_');d=npc.fields();self.assertEqual(d['RNAM'],fid(0x910));self.assertEqual(U('<I',d['ACBS'])[0],1);self.assertEqual([U('<Ii',b) for k,b in fields(npc.data()) if k=='CNTO'],[(0x922,1),(0x921,1)]);self.assertNotIn('COED',d)
        p=self.root/'project.json';self.w.save(p);self.assertEqual(World.load(p).narrative,self.w.narrative)
    def test_template_clothing(self):
        self.d.update(origin='template');parts=clone_parts(self.m.npc_records[0x913],self.d,self.m);self.assertEqual([U('<Ii',b) for k,b in parts if k=='CNTO'],[(0x930,2),(0x922,1),(0x921,1)]);self.assertFalse(any(k=='COED' for k,b in parts));self.assertEqual(slot_description(self.m.npc_armor[0x922]),'Body')
    def test_invalid_designs(self):
        self.d['outfit']=[0x922,0x920]
        with self.assertRaisesRegex(ValueError,'overlaps'):clone_parts(self.m.npc_records[0x913],self.d,self.m)
        self.d['outfit']=[0x999]
        with self.assertRaisesRegex(ValueError,'missing'):clone_parts(self.m.npc_records[0x913],self.d,self.m)
        self.d['outfit']=[];self.d['female']=False
        with self.assertRaisesRegex(ValueError,'race and gender'):clone_parts(self.m.npc_records[0x913],self.d,self.m)
    def test_ui_create(self):
        from app import App
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();panel=a.workflows.narrative_panel
        dlg=EditDialog(panel,'npcs',None);a.update();dlg.vars['origin'].set('Generic race / gender');dlg.update_npc_origin();dlg.vars['gender'].set('Female');dlg.update_npc_origin();self.assertEqual(dlg.current_base(),0x913);dlg.vars['name'].set('Second NPC');dlg.npc_tabs.select(1);dlg.vars['outfit_mode'].set('Custom outfit');dlg.refresh_outfit();dlg.vars['outfit_item'].set(next(k for k,v in dlg.outfit_labels.items() if v==0x922));dlg.add_outfit();self.assertEqual(dlg.outfit_ids,[0x922]);a.update();self.assertTrue(dlg.add_outfit_btn.winfo_viewable());dlg.save();a.update();self.assertEqual(len(self.w.narrative['npcs']),2);new=next(d for d in self.w.narrative['npcs'].values() if d['name']=='Second NPC');self.assertEqual(new['outfit'],[0x922]);self.assertTrue(new['female'])
    def test_template_identity_and_name(self):
        from app import App
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        # A second race which sorts before the template race, to reproduce the
        # old incorrect default race and gender display.
        p=self.m.path
        other=[('EDID',z('OtherRace')),('FULL',z('A Other'))]
        parts=[(k,z('OtherFemale') if k=='EDID' else z('Other actor') if k=='FULL' else fid(0x940) if k=='RNAM' else b) for k,b in fields(self.m.npc_records[0x913].data())]
        p.write_bytes(p.read_bytes()+group(0,'RACE',record('RACE',0x940,other))+group(0,'NPC_',record('NPC_',0x941,parts)))
        self.m=Master(p)
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();panel=a.workflows.narrative_panel
        dlg=EditDialog(panel,'npcs',None);a.update()
        self.assertEqual(dlg.get('race'),'');self.assertEqual(dlg.get('gender'),'')
        def select_base(n):
            dlg.vars['base'].set(next(k for k,v in dlg.base_labels.items() if v==n));dlg.fill_npc()
        select_base(0x913);self.assertEqual(dlg.races[dlg.get('race')],0x910);self.assertEqual(dlg.get('gender'),'Female');self.assertEqual(dlg.get('name'),'Wastelander')
        select_base(0x941);self.assertEqual(dlg.get('name'),'Other actor');self.assertEqual(dlg.races[dlg.get('race')],0x940)
        dlg.name_entry.delete(0,'end');dlg.name_entry.insert(0,'My new merchant');select_base(0x913)
        self.assertEqual(dlg.get('name'),'My new merchant');self.assertEqual(dlg.get('gender'),'Female');self.assertTrue(dlg.race_combo.instate(['!disabled']))
        race=next(k for k,v in dlg.races.items() if v==0x940)
        with patch('narrative_ui.messagebox.askyesno',return_value=False):
            dlg.vars['race'].set(race);dlg.change_npc_traits()
        self.assertEqual(dlg.current_origin(),'template');self.assertEqual(dlg.current_base(),0x913);self.assertEqual(dlg.races[dlg.get('race')],0x910)
        with patch('narrative_ui.messagebox.askyesno',return_value=True):
            dlg.vars['race'].set(race);dlg.change_npc_traits()
        self.assertEqual(dlg.current_origin(),'generic');self.assertEqual(dlg.current_base(),0x941);self.assertEqual(dlg.get('name'),'My new merchant');self.assertEqual(dlg.get('gender'),'Female')
        dlg.save();a.update();key=next(k for k,d in self.w.narrative['npcs'].items() if d['name']=='My new merchant');d=self.w.narrative['npcs'][key];self.assertEqual((d['base'],d['race'],d['female']),(0x941,0x940,True))
        from core import string
        path=self.root/'Identity.esp';export(self.w,self.m,path);npc=next(r for r in walk(path.read_bytes()) if r.typ=='NPC_' and string(r.fields()['FULL'])=='My new merchant');self.assertEqual(npc.fields()['RNAM'],fid(0x940));self.assertEqual(U('<I',npc.fields()['ACBS'])[0]&1,1)
        dlg=EditDialog(panel,'npcs',key);a.update();self.assertEqual(dlg.get('name'),'My new merchant');self.assertEqual(dlg.get('race'),race);self.assertEqual(dlg.get('gender'),'Female');dlg.destroy()
        dlg=EditDialog(panel,'npcs',None);dlg.vars['origin'].set('Link existing actor');select_base(0x913);self.assertEqual(dlg.get('gender'),'Female');self.assertTrue(dlg.race_combo.instate(['disabled']));self.assertTrue(dlg.gender_combo.instate(['disabled']));dlg.destroy()
    def test_template_gender_change_preserves_custom_clothing(self):
        from app import App
        from workflows import NARRATIVE
        from narrative_ui import EditDialog
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.select_workflow(NARRATIVE);a.update();panel=a.workflows.narrative_panel
        self.d['origin']='template';dlg=EditDialog(panel,'npcs',self.key);a.update();self.assertEqual(dlg.get('gender'),'Female')
        with patch('narrative_ui.messagebox.askyesno',return_value=True):
            dlg.vars['gender'].set('Male');dlg.change_npc_traits()
        self.assertEqual(dlg.current_base(),0x912);self.assertEqual(dlg.outfit_ids,[0x922,0x921]);self.assertEqual(dlg.get('name'),'New NPC');dlg.save();a.update();self.assertEqual(self.w.narrative['npcs'][self.key]['female'],False)
