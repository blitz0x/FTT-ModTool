import math,time,unittest
from types import SimpleNamespace
from unittest.mock import patch
from copy import deepcopy
from meshes import Mesh
from viewport import Camera
from ftt.actors.npc_world_preview import assemble,scene_rows,screen_bounds,transform,shared_assets,MAX_VISIBLE
from test_project_npc_characters import IndependentNPCs
from ftt.projects.project_characters import capture
from ftt.projects.project_npc_characters import key
from ftt.actors.npc_placement import set_placement
from narrative import state
from interiors import new_cell

class WorldActorTests(unittest.TestCase):
    setUp=IndependentNPCs.setUp
    character=IndependentNPCs.character
    def test_assembly_appearance_and_missing_asset(self):
        n=self.ids[0];f=self.f;before=assemble(f.idx,f.root,f.m,self.w,n)
        self.assertEqual(before.bounds[2][0],0);self.assertTrue(before.faces)
        c=self.character(n);c.shape_values={'Waist':40};d=capture(c);self.assertFalse(d['error'],d['error']);self.w.project_characters[key(n)]=d
        after=assemble(f.idx,f.root,f.m,self.w,n);self.assertNotEqual(after.vertices,before.vertices)
        self.assertEqual(assemble(f.idx,f.root,f.m,self.w,self.ids[1]).vertices,before.vertices)
        (f.root/'meshes'/'head.nif').unlink()
        with self.assertRaisesRegex(ValueError,'Incomplete'):assemble(f.idx,f.root,f.m,self.w,n)
    def test_transform_and_cut(self):
        mesh=Mesh([(-5,-5,0),(5,5,100),(5,-5,50)],[(0,1,2)]);mesh.world_heading_offset=270
        p=dict(x=100,y=200,z=0,angle=90);t=transform(mesh,p,50);self.assertEqual(t,(100,200,50,0.,1.,0.,0.));cam=Camera(x=100,y=200,z=50,width=800,height=600,extent=300,exaggeration=1,pitch=0)
        b=screen_bounds(mesh,t,cam);cut=screen_bounds(mesh,t,cam,75);self.assertLess(b[1],cut[1]);self.assertIsNone(screen_bounds(mesh,t,cam,49))
    def test_visibility_priority_and_distance(self):
        class Cache:
            def begin_frame(self,keys):self.keys=list(keys)
            def get(self,w,k,d,s):return Mesh([(-1,0,0),(1,0,0),(0,0,100)],[(0,1,2)]),''
        c=Cache();cam=Camera(x=100,y=100,z=0,width=800,height=600,extent=1000,exaggeration=1,pitch=0);rows,msg=scene_rows(c,self.w,(0,-1),cam,self.ids[1]);self.assertEqual([r[0] for r in rows],self.ids[::-1]);self.assertEqual(rows[0][2][2],self.w.height(200,100))
        cam.extent=100000;self.assertEqual(scene_rows(c,self.w,(0,-1),cam),([],{}));self.assertFalse(c.keys)
    def test_shared_assets_excludes_private_bundles(self):
        self.w.shared_bodies={'male':{'assets':{'meshes/body.nif':'A'},'outfit_assets':{'meshes/coat.nif':'B'}}};self.w.project_characters={'project:1':{'assets':{'textures/private.dds':'PRIVATE'},'rows':[['shared','textures/shared.dds','C'],['shared_mesh',['body','meshes/body2.nif'],'D'],['private',['head','textures/head.dds'],'E']]}}
        self.assertEqual(shared_assets(self.w),{'meshes/body.nif':'A','meshes/coat.nif':'B','textures/shared.dds':'C','meshes/body2.nif':'D'})
    def test_live_world_and_interior_cache_toggle_selection(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'0'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy)
        if not a.renderer:self.skipTest('OpenGL unavailable')
        a.world=self.w;a.game_master=self.f.m;a.world.interiors.append(new_cell(a.world,'Test room'));a.sync();a.select_workflow('World Builder');a.geometry('1280x800');a.update();errors=[];a.report_callback_exception=lambda *e:errors.append(e)
        n=self.ids[0];ctl=a.locations.npcs;ctl.open(n);a.mode.set('3D terrain');a.view.camera.x=100;a.view.camera.y=100;a.view.camera.z=self.w.height(100,100)+50;a.view.camera.zoom=24
        def wait_until(pred,draw):
            end=time.monotonic()+6
            while time.monotonic()<end:
                a.update();draw()
                if pred():return
                time.sleep(.035)
            self.fail('Actor preview did not become ready: '+str(ctl.model_messages))
        wait_until(lambda:n in dict(ctl.model_hits),a.redraw)
        mesh=next(m for k,m,t,b in ctl.model_rows if k==n);bounds=dict(ctl.model_hits)[n];ctl.key=self.ids[1];ctl.click(SimpleNamespace(x=int((bounds[0]+bounds[2])/2),y=int((bounds[1]+bounds[3])/2)));self.assertEqual(ctl.key,n)
        self.assertFalse(a.world.objects)
        ctl.show_models.set(False);ctl.toggle_models();a.redraw();self.assertFalse(ctl.model_hits);self.assertTrue(a.canvas.find_withtag('npc:'+n))
        ctl.show_models.set(True);ctl.toggle_models();a.redraw();self.assertIs(next(m for k,m,t,b in ctl.model_rows if k==n),mesh)
        a.world.narrative=set_placement(a.world,n,(0,0),(3000,3000,20),90);self.assertTrue(a.locations.open((0,0)));a.update();ed=a.interior_window;ed.camera.x=3000;ed.camera.y=3000;ed.camera.z=70;ed.camera.zoom=30;ed.cut.set(False)
        wait_until(lambda:n in dict(ctl.model_hits),ed.draw);row=next(r for r in ctl.model_rows if r[0]==n);self.assertIs(row[1],mesh);self.assertEqual(row[2][:3],(3000,3000,20));self.assertFalse(ed.cell()['objects'])
        self.assertFalse(errors,errors)
    def test_original_location_draft_model(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'0'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy)
        if not a.renderer:self.skipTest('OpenGL unavailable')
        a.world=self.w;a.game_master=self.f.m;a.sync();a.select_workflow('World Builder');a.update();errors=[];a.report_callback_exception=lambda *e:errors.append(e)
        self.assertTrue(a.set_original_area_included(0x103,True));self.assertTrue(a.locations.open((-1,0x103)));a.update();v=a.locations.original_editor;v.edit();a.update();ed=v.scene;n=v.actor;before=deepcopy(state(a.world)['npcs'][n]['placement'])
        for k,val in dict(x=-123,y=56,z=24,angle=90).items():ed.vars[k].set(str(val))
        ed.camera.x=-123;ed.camera.y=56;ed.camera.z=74;ed.camera.zoom=24;ed.cut.set(False)
        end=time.monotonic()+6
        while time.monotonic()<end:
            a.update();ed.draw()
            if ed.actor_model_hit is not None:break
            time.sleep(.035)
        self.assertIsNotNone(ed.actor_model_hit);self.assertEqual(state(a.world)['npcs'][n]['placement'],before)
        self.assertTrue(any(o.get('npc_preview') for _,o in ed.pick_scene));a.locations.npcs.show_models.set(False);ed.draw();self.assertIsNone(ed.actor_model_hit);self.assertFalse(any(o.get('npc_preview') for _,o in ed.pick_scene));self.assertFalse(errors,errors)
