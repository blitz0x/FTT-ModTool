import unittest,math
from copy import deepcopy
from types import SimpleNamespace
from core import Master,World,record,z,PERSIST,fid,walk,export,U
from multiworld_export import parse,encode,find_group
import test_npc_design
from narrative import state,validate
from ftt.actors.npc_companion import configure,defaults

def persistent_fixture(m):
    nodes=parse(m.path.read_bytes());g=find_group(nodes,1,m.mojave.id)
    g.children.insert(0,record('CELL',0x105,[('EDID',z('MojavePersistent')),('DATA',b'\0')],PERSIST))
    m.path.write_bytes(b''.join(map(encode,nodes)))
    return Master(m.path)

class VisualPlacement(unittest.TestCase):
    setUp=test_npc_design.NPCDesignTests.setUp
    def test_original_outdoor_companion_export_and_reopen(self):
        self.m=persistent_fixture(self.m);self.d['placement']=dict(world=-1,cell=0x106,grid=[0,0],x=500,y=700,z=48,angle=90);configure(self.d,state(self.w),defaults());validate(self.w)
        path=self.root/'Saved.ftt';self.w.save(path);w=World.load(path);out=self.root/'Companion.esp';export(w,self.m,out);rs=list(walk(out.read_bytes()));a=next(r for r in rs if r.typ=='ACHR');self.assertTrue(a.flags&PERSIST);self.assertEqual(a.path,((0,b'WRLD'),(1,fid(0x104)),(6,fid(0x105)),(8,fid(0x105))));self.assertEqual(U('<6f',a.fields()['DATA'])[:3],(500,700,48));self.assertAlmostEqual(U('<6f',a.fields()['DATA'])[-1],math.pi/2,places=5);self.assertEqual(sum(r.id==0x105 for r in rs),1);self.assertEqual(next(r for r in rs if r.id==0x105).data(),self.m.mojave_persistent.data());r=self.d['companion'];self.assertEqual(next(x for x in rs if x.id==0x1000000|int(r['recruit'])+1).fields()['SCRO'],fid(a.id))
    def test_missing_persistent_cell_fails_without_overwriting(self):
        self.d['placement']=dict(world=-1,cell=0x106,grid=[0,0],x=500,y=700,z=48,angle=90);configure(self.d,state(self.w),defaults());out=self.root/'Existing.esp';out.write_bytes(b'old')
        with self.assertRaisesRegex(ValueError,'persistent cell'):export(self.w,self.m,out)
        self.assertEqual(out.read_bytes(),b'old')
    def test_proxy_and_scrubbing_draft(self):
        from app import App
        from unittest.mock import patch
        from narrative_ui import EditDialog
        from ftt.actors.npc_placement_proxy import human_proxy
        from mesh_view import world_vertices
        mesh=human_proxy();self.assertEqual(mesh.bounds[2][0],0);self.assertGreater(mesh.bounds[2][1],140);self.assertLess(len(mesh.faces),2000)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.world=self.w;a.game_master=self.m;a.sync();a.select_workflow('NPCs & Quests');a.update();d=EditDialog(a.workflows.narrative_panel,'npcs',self.key,guided=True);a.update();before=deepcopy(self.w.narrative)
        p=d.visual_location((-1,0x106),'Mojave');a.update();p.mode.set('Plane');p.plane.set('48');p.camera.x,p.camera.y,p.camera.z=500,700,48;p.camera.extent=800;p.tool.set('Place');p.draw();x,y,_=p.camera.project(500,700,48);p.click(SimpleNamespace(x=x,y=y,state=0));p.draw();self.assertTrue(any(o.get('npc_preview') for _,o in p.pick_scene));self.assertFalse(any(m is mesh for m,o in p.geometry_faces));self.assertIsNotNone(p.actor_model_hit)
        for key,delta,modifier,expected in [('x',10,0,520),('y',10,1,702),('offset',5,0,58),('angle',20,0,10)]:
            old=p.target()[key];p.placement_scrub_start(SimpleNamespace(x_root=100),key);p.placement_scrub_move(SimpleNamespace(x_root=100+delta,state=modifier));p.placement_scrub_end();self.assertAlmostEqual(p.target()[key],expected if key!='angle' else (old+10)%360,places=2)
        p.draw();self.assertEqual(self.w.narrative,before);p.apply();a.update();self.assertEqual(float(d.get('x')),520);self.assertEqual(float(d.get('z')),58);self.assertEqual(self.w.narrative,before)
    def test_wizard_companion_save(self):
        from app import App
        from unittest.mock import patch
        from workflow_wizards import open_task
        self.m=persistent_fixture(self.m)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.m;a.sync();a.update();self.assertTrue(a.new_named_project('Companion guide',self.root));d=open_task(a,'npc');d.vars['name'].set('Mojave recruit');d.roles_panel.companion_enabled.set(True);d.roles_panel.refresh();a.update();p=d.visual_location((-1,0x106),'Mojave');a.update();p.mode.set('Plane');p.plane.set('48');p.camera.x,p.camera.y,p.camera.z=500,700,48;p.tool.set('Place');p.draw();x,y,_=p.camera.project(500,700,48);p.click(SimpleNamespace(x=x,y=y,state=0));p.apply();a.update();d.guide_show(6);d.save();a.update();self.assertFalse(d.winfo_exists());npc=next(iter(state(a.world)['npcs'].values()));self.assertTrue(npc['companion']);self.assertEqual(npc['placement']['grid'],[0,0]);out=self.root/'Guide.esp';export(a.world,self.m,out);self.assertTrue(next(r for r in walk(out.read_bytes()) if r.typ=='ACHR').flags&PERSIST)
    def test_companion_with_gate_and_second_world(self):
        from multiworld import add
        self.m=persistent_fixture(self.m);self.d['placement']=dict(world=-1,cell=0x106,grid=[0,0],x=500,y=700,z=48,angle=90);configure(self.d,state(self.w),defaults())
        self.w.route=dict(kind='mojave',cell=0x105,door=0x102,x=100,y=200,z=10,angle=0);w=add(self.w,'Other world','OtherWorld',size=1)
        out=self.root/'WithGate.esp';export(w,self.m,out);rs=list(walk(out.read_bytes()));self.assertEqual(sum(r.id==0x105 for r in rs),1);a=next(r for r in rs if r.typ=='ACHR');self.assertEqual(a.path[-2:],((6,fid(0x105)),(8,fid(0x105))));self.assertEqual(sum(r.typ=='REFR' and r.path[-2:]==a.path[-2:] for r in rs),1)
    def test_winning_persistent_cell_context(self):
        from core import group,P,fields,string
        from dlc import load_data
        self.m=persistent_fixture(self.m);base=self.m.path;mod=self.root/'PersistentEdit.esp';mod.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,3,0x1000)),('MAST',z('FalloutNV.esm')),('DATA',bytes(8))])+group(0,'WRLD',group(1,0x104,record('CELL',0x105,[('EDID',z('MojavePersistent')),('DATA',b'\0'),('XOWN',fid(0x01000999))],PERSIST))))
        self.m=load_data(self.root,[base,mod]);self.d['placement']=dict(world=-1,cell=0x106,grid=[0,0],x=500,y=700,z=48,angle=90);configure(self.d,state(self.w),defaults());out=self.root/'Profile.esp';export(self.w,self.m,out);rs=list(walk(out.read_bytes()));self.assertEqual([string(b) for k,b in fields(rs[0].data()) if k=='MAST'],['FalloutNV.esm','PersistentEdit.esp']);self.assertEqual(next(r for r in rs if r.id==0x105).fields()['XOWN'],fid(0x01000999));self.assertEqual(next(r for r in rs if r.typ=='ACHR').id>>24,2)
