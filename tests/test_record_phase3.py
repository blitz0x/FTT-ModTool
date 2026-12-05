import unittest,time
from unittest.mock import patch
from core import record,group,z,P,U,walk,fields,node_count,World,Master,export
from records import Index,Patch,editable_fields
from ftt.records.record_lists import dumps
from ftt.projects.project_records import prepare,LOCAL_BASE,draft
from test_core import Tests as CoreFixture
from test_records import plugin

class Phase3Tests(unittest.TestCase):
    def setUp(self):
        f=CoreFixture();f.setUp();self.addCleanup(f.tearDown);self.root=f.root;self.base=f.m.path
        head=next(walk(self.base.read_bytes()));body=self.base.read_bytes()[24+len(head.raw):]
        body+=group(0,'MISC',record('MISC',0x200,[('EDID',z('Supply')),('FULL',z('Supply')),('DATA',P('<if',1,1.))]))
        body+=group(0,'AMMO',record('AMMO',0x201,[('EDID',z('Ammo'))]))
        body+=group(0,'WEAP',record('WEAP',0x202,[('EDID',z('Weapon')),('NAM0',P('<I',0x201))]))
        body+=group(0,'GLOB',record('GLOB',0x203,[('EDID',z('Chance')),('FNAM',b'f'),('FLTV',P('<f',10.))]))
        body+=group(0,'LVLI',record('LVLI',0x204,[('EDID',z('Loot')),('OBND',b'\0'*12),('LVLD',b'\x0a'),('LVLF',b'\x80'),('LVLG',P('<I',0x203)),('LVLO',P('<h2xIh2x',1,0x200,2))]),record('LVLI',0x205,[('EDID',z('OwnedLoot')),('LVLO',P('<h2xIh2x',1,0x200,1)),('COED',b'\0'*12)]))
        body+=group(0,'RCCT',record('RCCT',0x206,[('EDID',z('RecipeCategory')),('FULL',z('Category')),('DATA',b'\0')]))
        body+=group(0,'RCPE',record('RCPE',0x207,[('EDID',z('Recipe')),('FULL',z('Recipe')),('DATA',P('<iIII',41,20,0x206,0)),('RCIL',P('<I',0x200)),('RCQY',P('<I',3)),('RCOD',P('<I',0x201)),('RCQY',P('<I',2))]),record('RCPE',0x209,[('EDID',z('MalformedRecipe')),('RCIL',P('<I',0x200))]))
        body+=group(0,'NPC_',record('NPC_',0x208,[('EDID',z('TestNPC')),('AIDT',b'\0'*20)]))
        self.base.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body)
        self.m=Master(self.base);self.idx=Index([self.base]);self.w=World(size=1)
    def row(self,n):return self.idx.by_key['falloutnv.esm',n]
    def test_full_export(self):
        p=Patch();ammo=p.stage(self.idx,self.row(0x201),{'EDID':'NewAmmo'},True);token=f"project:{ammo['local']:06X}";p.new_global('NewChance',25);g=f"project:{p.data['edits'][-1]['local']:06X}"
        p.stage(self.idx,self.row(0x202),{'NAM0':token});loot=p.stage(self.idx,self.row(0x204),{'EDID':'NewLoot','LVLD.chance':'25','LVLF.all_levels':'1','LVLF.each':'1','LVLG':g,'entries':dumps([[token,5,10],['00000200',2,1]])},True);lt=f"project:{loot['local']:06X}"
        p.stage(self.idx,self.row(0x208),{'entries':dumps([[lt,1]])});cat=p.stage(self.idx,self.row(0x206),{'EDID':'NewCategory'},True);p.stage(self.idx,self.row(0x207),{'EDID':'NewRecipe','DATA.level':'35','DATA.category':f"project:{cat['local']:06X}",'ingredients':dumps([[token,3],['00000200',1]]),'outputs':dumps([[token,8]])},True)
        w=prepare(self.w,self.m,self.idx,p);path=self.root/'project.ftt';w.save(path);w=World.load(path);out=self.root/'out.esp';export(w,self.m,out);rs={r.typ:r for r in walk(out.read_bytes()) if r.typ in ('AMMO','WEAP','LVLI','GLOB','RCPE','NPC_')};a=rs['AMMO'].id;self.assertEqual(a&0xffffff,LOCAL_BASE+ammo['local']);self.assertEqual(U('<I',rs['WEAP'].fields()['NAM0'])[0],a);self.assertEqual(rs['LVLI'].fields()['LVLF'],b'\x83');self.assertEqual(U('<I',rs['LVLI'].fields()['LVLG'])[0],rs['GLOB'].id);self.assertEqual([b for k,b in fields(rs['LVLI'].data()) if k=='LVLO'],[P('<h2xIh2x',10,a,5),P('<h2xIh2x',1,0x200,2)]);self.assertEqual(rs['NPC_'].fields()['CNTO'],P('<Ii',rs['LVLI'].id,1));self.assertEqual([(k,U('<I',b)[0]) for k,b in fields(rs['RCPE'].data()) if k in ('RCIL','RCOD','RCQY')],[('RCIL',a),('RCQY',3),('RCIL',0x200),('RCQY',1),('RCOD',a),('RCQY',8)]);self.assertEqual(U('<iIII',rs['RCPE'].fields()['DATA']),(41,35,(rs['RCPE'].id&0xff000000)|(LOCAL_BASE+cat['local']),0));q=draft(w.record_registry);q.data['edits']=[e for e in q.data['edits'] if e.get('local')!=ammo['local']];self.assertRaises(ValueError,prepare,w,self.m,self.idx,q)
    def test_bounds_and_opaque(self):
        r=self.row(0x204)
        for changes in ({'entries':dumps([['00000200',32768,1]])},{'entries':dumps([['00000200',1,0]])},{'LVLD.chance':'101'},{'LVLG':'project:000800'}):self.assertRaises(ValueError,Patch().stage,self.idx,r,changes)
        self.assertNotIn('entries',editable_fields(self.idx.read(self.row(0x205))));self.assertNotIn('ingredients',editable_fields(self.idx.read(self.row(0x209))))
    def test_recipe_empty_ingredients(self):
        p=Patch();p.stage(self.idx,self.row(0x207),{'ingredients':'[]','outputs':dumps([['00000200',4]])});_,blob,_=p.build(self.idx);r=next(r for r in walk(blob) if r.typ=='RCPE');self.assertEqual([(k,U('<I',b)[0]) for k,b in fields(r.data()) if k in ('RCIL','RCOD','RCQY')],[('RCOD',0x200),('RCQY',4)])
    def test_recursive_loot(self):
        p=Patch();a=p.stage(self.idx,self.row(0x204),{'EDID':'LootA'},True);b=p.stage(self.idx,self.row(0x204),{'EDID':'LootB','entries':dumps([[f"project:{a['local']:06X}",1,1]])},True)
        p.stage(self.idx,self.row(0x204),{'EDID':'LootA','entries':dumps([[f"project:{b['local']:06X}",1,1]])},True,a['local']);self.assertRaisesRegex(ValueError,'Recursive leveled loot',p.build,self.idx)
        p=Patch();p.stage(self.idx,self.row(0x204),{'entries':dumps([['00000204',1,1]])});self.assertRaisesRegex(ValueError,'Recursive leveled loot',p.build,self.idx)
    def test_compound_references_and_dlc(self):
        dlc=plugin(self.root/'DeadMoney.esm',['FalloutNV.esm'],[group(0,'RCCT',record('RCCT',0x01000200,[('EDID',z('DLCCategory')),('DATA',b'\1')]))]);idx=Index([self.base,dlc]);p=Patch();category=p.stage(idx,self.row(0x206),{'EDID':'NewCategory'},True);p.stage(idx,self.row(0x207),{'DATA.category':f"project:{category['local']:06X}",'DATA.subcategory':'deadmoney.esm:000200','DATA.level':'50'});_,blob,ctx=p.build(idx);self.assertEqual(ctx,('falloutnv.esm','deadmoney.esm'));r=next(r for r in walk(blob) if r.typ=='RCPE');self.assertEqual(U('<iIII',r.fields()['DATA']),(41,50,0x02000000|category['local'],0x01000200))
    def test_gui_leveled(self):
        from app import App
        from dlc import load_data
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.root/'settings.json')
        self.addCleanup(app.destroy);app.game_master=load_data(self.root);studio=app.open_records();deadline=time.monotonic()+5
        while studio.busy and time.monotonic()<deadline:app.update();time.sleep(.02)
        self.assertFalse(studio.busy);props=studio.properties;props.show(studio.index.by_key['falloutnv.esm',0x204]);props.choose_list('entries');d=props.model_picker;app.update();d.q.set('Supply');d.refresh();d.available.selection_set('0');d.qty.set('4');d.level.set('7');d.add();self.assertEqual(d.rows[-1][1:],[4,7]);d.commit();props.commit();self.assertEqual(app.world.record_registry['patch']['edits'][0]['changes']['entries'],dumps([['00000200',2,1],['falloutnv.esm:000200',4,7]]));studio.close()
