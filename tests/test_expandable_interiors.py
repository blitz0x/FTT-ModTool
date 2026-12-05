import copy, unittest, struct
from unittest.mock import patch
from core import World,export,walk,U
from interiors import new_cell,extent,expand,required_extent,object_id,marker_id,cell_id,MAX_EXTENT
from ftt.navigation.interior_navigation import generate,pack_draft,unpack_draft,validate_saved,signature
from ftt.navigation.interior_nav_export import nav_id
from ftt.actors.npc_placement import placement_record
from ftt.travel.door_network import connect,ref_id
from test_interior_navigation import floor,obj
import test_interior_tools as fixture
import test_core

class ExpandableInteriors(unittest.TestCase):
    def setUp(self):
        self.fx=test_core.Tests();self.fx.setUp();self.addCleanup(self.fx.tearDown)
        self.w=World(size=1,relief=0,auto_navigation=False);self.c=new_cell(self.w,'Complex');self.w.interiors.append(self.c)
    def test_expansion_is_local_and_monotonic(self):
        c=self.c;other=new_cell(self.w,'Other');self.w.interiors.append(other)
        c['objects']=[obj(0,0x101,x=4000,y=4100)];before=copy.deepcopy(c)
        self.assertTrue(expand(c,MAX_EXTENT));self.assertEqual(extent(other),8192)
        self.assertEqual({k:v for k,v in c.items() if k!='extent'},before)
        self.assertFalse(expand(c,MAX_EXTENT))
        for value in (8192,MAX_EXTENT+128,8193,True):self.assertRaises(ValueError,expand,c,value)
        self.assertEqual(extent(c),MAX_EXTENT)
    def test_saved_draft_and_native_coordinates(self):
        c=self.c;c['objects']=[obj(0,0x101,x=4096,y=4096)]
        c['navigation']=pack_draft(generate(c,lambda _:floor(),lambda _:'Floors',clearance=0));old=unpack_draft(c['navigation']);before=signature(c)
        expand(c,65536);self.assertEqual(old['faces'],unpack_draft(c['navigation'])['faces']);self.assertEqual(before,signature(c))
        c['objects'].append(obj(1,0x101,x=32768,y=49152));c['spawn']=[32800,49184,8,0]
        draft=generate(c,lambda _:floor(),lambda _:'Floors',clearance=0);self.assertEqual(len(draft['faces']),16)
        c['navigation']=pack_draft(draft);c['navigation_export']=True
        self.assertRaises(ValueError,validate_saved,c['navigation'],extent=8192)
        self.w.validate();p=self.fx.root/'Expanded.json';self.w.save(p);self.assertEqual(World.load(p).interiors,self.w.interiors)
        p=self.fx.root/'Expanded.esm';export(self.w,self.fx.m,p);rs={r.id:r for r in walk(p.read_bytes())}
        self.assertEqual(U('<6f',rs[object_id(c,c['objects'][1])].fields()['DATA'])[:2],(32768.,49152.))
        self.assertEqual(U('<6f',rs[marker_id(c)].fields()['DATA'])[:2],(32800.,49184.))
        self.assertGreater(max(x for x,y,z in struct.iter_unpack('<3f',rs[nav_id(c)].fields()['NVVX'])),32768)
    def test_travel_and_actor_placement(self):
        c=self.c;expand(c,32768);c['objects']=[obj(0,0x102,x=16000,y=20000)];self.w.objects=[obj(0,0x102,x=2048,y=2048)]
        connect(self.w,self.fx.m,(-1,0),(0,0),landing_b=dict(x=16000,y=20200,z=8,angle=0))
        pose=placement_record(self.w,(0,0),(16000,20200,8));self.assertEqual(pose['y'],20200)
        self.assertRaises(ValueError,placement_record,self.w,(0,0),(32768,20200,8))
        p=self.fx.root/'Doors.esm';export(self.w,self.fx.m,p);rs={r.id:r for r in walk(p.read_bytes())}
        self.assertEqual(U('<I',rs[ref_id((-1,0))].fields()['XTEL'])[0],ref_id((0,0)))
        self.assertEqual(U('<6f',rs[ref_id((-1,0))].fields()['XTEL'],4)[:2],(16000.,20200.))
    def test_generated_door_beyond_legacy_boundary(self):
        c=self.c;expand(c,32768);o=obj(0,0x102,x=16000,y=16000);o['link']=dict(x=2048,y=2048,offset=8,angle=90,distance=160);c['objects']=[o]
        p=self.fx.root/'Generated.esm';export(self.w,self.fx.m,p)
        from interiors import exterior_id
        rs={r.id:r for r in walk(p.read_bytes())};self.assertEqual(U('<6f',rs[exterior_id(c,o)].fields()['XTEL'],4)[:2],(16000.,15840.))
    def test_default_and_required_extent(self):
        self.assertEqual(extent(self.c),8192);self.assertEqual(required_extent([],self.c['spawn']),8192)
        self.assertEqual(required_extent([obj(0,x=8192,y=10)],self.c['spawn']),8320)
        self.c['objects']=[obj(0,0x101,x=8192,y=10)];self.assertRaises(ValueError,self.w.validate)
        expand(self.c,8320);self.w.validate()

class ExpansionUI(unittest.TestCase):
    setUp=fixture.InteriorToolbarRegression.setUp
    event=fixture.InteriorToolbarRegression.event
    def test_expand_undo_redo_and_place(self):
        d=self.d;a=self.a;d.click(self.event(4096,4096));old=copy.deepcopy(d.cell()['objects']);n=len(a.undo)
        with patch('interior_ui.simpledialog.askstring',return_value='32768'):d.expand_area()
        self.assertEqual(extent(d.cell()),32768);self.assertEqual(d.cell()['objects'],old);self.assertEqual(len(a.undo),n+1)
        self.assertEqual(d.camera.extent,32768);d.history(False);self.assertEqual(extent(d.cell()),8192)
        d.history(True);self.assertEqual(extent(d.cell()),32768)
        d.camera.x=16384;d.camera.y=16384;d.tool.set('Place');d.draw();d.click(self.event(16384,16384));self.assertEqual(len(d.cell()['objects']),2)
        self.assertEqual((d.obj()['x'],d.obj()['y']),(16384,16384));d.duplicate();self.assertEqual(len(d.cell()['objects']),3)

class ExpandedActor(unittest.TestCase):
    from test_narrative import NarrativeTests
    setUp=NarrativeTests.setUp
    def test_actor_native_export(self):
        from ftt.actors.npc_placement import set_placement
        c=new_cell(self.w,'Large workshop');expand(c,65536);self.w.interiors.append(c)
        self.w.narrative=set_placement(self.w,self.n,(0,c['slot']),(20000,32000,42),90)
        p=self.root/'LargeActor.esp';export(self.w,self.m,p)
        r=next(r for r in walk(p.read_bytes()) if r.typ=='ACHR');self.assertEqual(U('<6f',r.fields()['DATA'])[:3],(20000.,32000.,42.))

class ExpandedArrival(unittest.TestCase):
    from test_map_markers import MapMarkers
    setUp=MapMarkers.setUp
    def test_script_arrival_creation(self):
        from ftt.gameplay.arrival_destination import prepare
        c=new_cell(self.w,'Room');expand(c,32768);self.w.interiors.append(c)
        key,rows,o=prepare(self.w,self.m,(0,c['slot']),dict(x=25000,y=17000,offset=8,angle=90));rows.append(o)
        self.assertEqual((o['x'],o['y']),(25000.,17000.));self.w.validate()
