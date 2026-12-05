import unittest,os
from unittest.mock import patch
from core import World,Master,export,walk,fields,fid,U,PERSIST,z,record,group
from narrative import state,validate
from ftt.gameplay.gameplay_studio import candidate_script,open_studio
from ftt.gameplay.gameplay_examples import EXAMPLES,build
from ftt.gameplay.arrival_destination import prepare,create
from ftt.gameplay.script_references import index,display
from ftt.gameplay.script_reference_picker import open_target_picker
from ftt.gameplay.arrival_destination_ui import ArrivalDestinationPicker
from test_map_markers import MapMarkers

class DestinationTests(unittest.TestCase):
    def setUp(self):
        MapMarkers.setUp(self)
        path=self.m.path;path.write_bytes(path.read_bytes()+group(0,'MISC',record('MISC',15,[('EDID',z('Caps001'))])));self.m=Master(path)
    def make(self,loc,pose):
        key,storage,obj=prepare(self.w,self.m,loc,pose)
        if obj is None:self.w.original_areas=storage
        else:storage.append(obj)
        example=next(e for e in EXAMPLES if e.key=='new_game_start');d,b=build(example,key)
        self.w.narrative,k=candidate_script(state(self.w),None,'Start','FTT_Start',False,d,b)
        self.w.validate();return key
    def check(self,key,owner,xyz):
        export(self.w,self.m,self.p);rs=list(walk(self.p.read_bytes()));ref=next(r for r in rs if r.fields().get('EDID')==z(key));self.assertEqual(ref.typ,'REFR');self.assertTrue(ref.flags&PERSIST);self.assertEqual(ref.path[-2:],((6,fid(owner)),(8,fid(owner))));self.assertEqual(U('<6f',ref.fields()['DATA'])[:3],xyz);self.assertIn(fid(ref.id),[b for r in rs if r.typ=='SCPT' for k,b in fields(r.data()) if k=='SCRO']);self.assertNotIn('XMRK',ref.fields());p=self.f.root/'Saved.ftt';self.w.save(p);self.assertIn(key,index(World.load(p)))
    def test_custom_exterior(self):
        key=self.make((0,-1),dict(x=100,y=200,offset=520,angle=90));self.check(key,0x01000801,(100.,200.,520.))
    def test_original_exterior(self):
        from ftt.projects.project_start import blank_world
        self.w=blank_world('New start');self.w.auto_navigation=False
        key=self.make((-1,0x106),dict(x=100,y=200,offset=520,angle=90));self.check(key,0x105,(100.,200.,520.));self.assertIn('Arrival',display(self.w,self.m,key));self.assertFalse(any(r.typ=='WRLD' and r.id>>24 for r in walk(self.p.read_bytes())))
        self.w.original_areas.clear();self.assertRaisesRegex(ValueError,'removed or excluded',validate,self.w)
    def test_original_interior(self):
        key=self.make((-1,0x103),dict(x=-100,y=200,offset=20,angle=90));self.check(key,0x103,(-100.,200.,20.))
    def test_custom_interior(self):
        from ftt.navigation.interior_navigation import signature,generate
        from interiors import new_cell
        room=new_cell(self.w,'Room');self.w.interiors=[room]
        before=signature(room);key=self.make((0,0),dict(x=100,y=200,offset=20,angle=90));self.assertEqual(signature(room),before);self.assertFalse(generate(room,lambda _:None,lambda _:'Unclassified statics')['missing']);self.check(key,0x01004000,(100.,200.,20.))
    def test_secondary_world(self):
        from multiworld import add,switch,STRIDE
        self.w=switch(add(self.w,'Other','OtherWorld',1,42,0),0)
        key=self.make((1,-1),dict(x=300,y=400,offset=520,angle=90));self.check(key,0x01000801+STRIDE,(300.,400.,520.))
    def test_invalid_position_no_mutation(self):
        self.assertRaises(ValueError,prepare,self.w,self.m,(-1,0x106),dict(x=-1,y=200,offset=520,angle=90));self.assertFalse(self.w.original_areas)
    def test_map_and_3d(self):
        from app import App
        with patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        try:
            a.world=self.w;a.game_master=self.m;a.update();out=[];p=open_target_picker(a,a,out.append,'MoveTo','Alternate start');self.assertIsInstance(p,ArrivalDestinationPicker);mp=p.map();a.update();mp.selected=(0,0);mp.choose();a.update();v=a.grab_current();self.assertEqual(v.apply_btn.cget('text'),'Use this arrival point');v.apply();a.update();self.assertFalse(out);self.assertFalse(a.world.original_areas);v.update_target(dict(x=300.,y=400.,offset=520.,angle=90.));v.apply();a.update();self.assertEqual(len(out),1);self.assertIn(out[0],index(a.world));a.undo_action();self.assertNotIn(out[0],index(a.world))
        finally:a.destroy()
